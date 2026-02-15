"""Unit tests for ReminderWorker: claim, dispatch, retry, dead-letter, backoff, recovery."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.workers.reminder_worker import ReminderWorker


@pytest.fixture
def worker():
    """Fresh worker with config patched to avoid real settings."""
    with patch("app.config.settings") as mock_settings:
        mock_settings.worker_batch_size = 100
        mock_settings.worker_lease_seconds = 30
        w = ReminderWorker()
    return w


def _mock_db_session(execute_fn):
    """Build a mock get_db_session context manager."""
    mock_db = AsyncMock()
    mock_db.execute = execute_fn

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)
    return mock_ctx, mock_db


def _make_reminder(**overrides):
    """Build a minimal reminder dict for _process_reminder."""
    base = {
        "id": uuid.uuid4(),
        "user_id": "test-user",
        "title": "Test Reminder",
        "body": "Don't forget",
        "due_at": datetime.now(timezone.utc),
        "priority": "normal",
        "status": "processing",
        "conversation_id": None,
        "attempt_count": 0,
        "max_attempts": 5,
    }
    base.update(overrides)
    return base


# ── Tests ──


class TestClaimBatch:
    @pytest.mark.asyncio
    async def test_claim_batch_skip_locked(self, worker):
        """SQL contains FOR UPDATE SKIP LOCKED."""
        executed_sql = []

        async def mock_execute(query, params=None):
            sql = str(query)
            executed_sql.append(sql)
            result = MagicMock()
            result.mappings.return_value.all.return_value = []
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.workers.reminder_worker.get_db_session",
            return_value=mock_ctx,
        ):
            await worker._claim_batch()

        assert len(executed_sql) == 1
        assert "FOR UPDATE SKIP LOCKED" in executed_sql[0]


class TestProcessReminder:
    @pytest.mark.asyncio
    async def test_process_dispatches_via_orchestrator(self, worker):
        """With orchestrator enabled, dispatch() called, status -> dispatched."""
        reminder = _make_reminder()
        dispatch_result = MagicMock()
        dispatch_result.event_id = "ev-123"
        dispatch_result.ws_sent = True
        dispatch_result.apns_sent = False
        dispatch_result.has_retryable_failure = False

        mock_orchestrator = MagicMock()
        mock_orchestrator.dispatch = AsyncMock(return_value=dispatch_result)

        update_sql = []

        async def mock_execute(query, params=None):
            sql = str(query)
            update_sql.append(sql)
            result = MagicMock()
            result.rowcount = 1
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with (
            patch("app.workers.reminder_worker.get_db_session", return_value=mock_ctx),
            patch("app.config.settings") as mock_settings,
            patch(
                "app.services.notification_orchestrator.NotificationOrchestrator.get_instance",
                return_value=mock_orchestrator,
            ),
        ):
            mock_settings.notification_orchestrator_enabled = True
            await worker._process_reminder(reminder)

        mock_orchestrator.dispatch.assert_called_once()
        assert any("status = 'dispatched'" in s for s in update_sql)

    @pytest.mark.asyncio
    async def test_process_stub_when_disabled(self, worker):
        """With orchestrator disabled, log-only stub fires."""
        reminder = _make_reminder()

        update_sql = []

        async def mock_execute(query, params=None):
            sql = str(query)
            update_sql.append(sql)
            result = MagicMock()
            result.rowcount = 1
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with (
            patch("app.workers.reminder_worker.get_db_session", return_value=mock_ctx),
            patch("app.config.settings") as mock_settings,
        ):
            mock_settings.notification_orchestrator_enabled = False
            await worker._process_reminder(reminder)

        # Should still mark dispatched (stub path)
        assert any("status = 'dispatched'" in s for s in update_sql)


class TestFailureHandling:
    @pytest.mark.asyncio
    async def test_failure_retries_with_backoff(self, worker):
        """After failure: status=retry_wait, next_attempt_at in future."""
        reminder = _make_reminder(attempt_count=1, max_attempts=5)
        exc = RuntimeError("APNs connection failed")

        update_params = {}

        async def mock_execute(query, params=None):
            sql = str(query)
            result = MagicMock()
            result.rowcount = 1
            if params:
                update_params.update(params)
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.workers.reminder_worker.get_db_session",
            return_value=mock_ctx,
        ):
            await worker._handle_failure(reminder, exc)

        assert update_params.get("attempt_count") == 2
        assert update_params.get("next_attempt_at") is not None
        assert update_params["next_attempt_at"] > datetime.now(timezone.utc)

    @pytest.mark.asyncio
    async def test_failure_dead_letters_at_max(self, worker):
        """attempt_count >= max_attempts -> status=dead_letter."""
        reminder = _make_reminder(attempt_count=4, max_attempts=5)
        exc = RuntimeError("Permanent failure")

        update_sql = []

        async def mock_execute(query, params=None):
            sql = str(query)
            update_sql.append(sql)
            result = MagicMock()
            result.rowcount = 1
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.workers.reminder_worker.get_db_session",
            return_value=mock_ctx,
        ):
            await worker._handle_failure(reminder, exc)

        assert any("status = 'dead_letter'" in s for s in update_sql)


class TestBackoffBounds:
    def test_backoff_bounds(self, worker):
        """Verify backoff timing at different attempt counts."""
        # Attempt 1: base delay = 2s, jitter up to 0.4s
        t1 = worker._next_retry_time(1)
        now = datetime.now(timezone.utc)
        delta1 = (t1 - now).total_seconds()
        assert 1.5 <= delta1 <= 3.0, f"Attempt 1 delay {delta1}s not in [1.5, 3.0]"

        # Attempt 5: base delay = 600s, jitter up to 120s
        t5 = worker._next_retry_time(5)
        delta5 = (t5 - now).total_seconds()
        assert 550 <= delta5 <= 780, f"Attempt 5 delay {delta5}s not in [550, 780]"

        # Attempt 10: clamped to last schedule entry (600s)
        t10 = worker._next_retry_time(10)
        delta10 = (t10 - now).total_seconds()
        assert 550 <= delta10 <= 780, f"Attempt 10 delay {delta10}s not in [550, 780]"


class TestRecoverExpiredLeases:
    @pytest.mark.asyncio
    async def test_recover_expired_leases(self, worker):
        """Expired 'processing' rows reset to retry_wait."""
        update_sql = []

        async def mock_execute(query, params=None):
            sql = str(query)
            update_sql.append(sql)
            result = MagicMock()
            result.rowcount = 2  # 2 expired leases recovered
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.workers.reminder_worker.get_db_session",
            return_value=mock_ctx,
        ):
            await worker.recover_expired_leases()

        assert len(update_sql) == 1
        assert "status = 'retry_wait'" in update_sql[0]
        assert "lock_expires_at < NOW()" in update_sql[0]


class TestMaintenanceCleanup:
    @pytest.mark.asyncio
    async def test_maintenance_cleanup(self, worker):
        """Old events/attempts deleted during maintenance."""
        # Force maintenance to run by setting _last_maintenance to 0
        worker._last_maintenance = 0.0

        delete_sql = []

        async def mock_execute(query, params=None):
            sql = str(query)
            delete_sql.append(sql)
            result = MagicMock()
            result.rowcount = 5
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.workers.reminder_worker.get_db_session",
            return_value=mock_ctx,
        ):
            await worker._maybe_run_maintenance()

        # Should have 2 DELETEs: delivery_attempts first, then events
        assert len(delete_sql) == 2
        assert "notification_delivery_attempts" in delete_sql[0]
        assert "notification_events" in delete_sql[1]
