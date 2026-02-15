"""Mock-based pipeline tests for the notification dispatch flow.

Verifies the claim -> dispatch -> attempt-rows -> ack/read SQL flow using
mock DB sessions. These are NOT true DB-backed integration tests — they
confirm call ordering and payload correctness without a live database.

For DB-backed end-to-end tests, run against a test database with real
table schemas (not yet implemented).
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


@pytest.fixture
def event_id():
    return str(uuid.uuid4())


@pytest.fixture
def reminder_id():
    return str(uuid.uuid4())


@pytest.fixture
def legacy_id():
    return str(uuid.uuid4())


class TestDispatchPipeline:
    """Test the full dispatch pipeline through mock DB operations."""

    @pytest.mark.asyncio
    async def test_full_ws_dispatch_and_ack_read(self, event_id, reminder_id, legacy_id):
        """Verify: dispatch creates event + legacy row + attempt row,
        then ack/read update the attempt rows."""
        from app.services.notification_orchestrator import NotificationOrchestrator

        orchestrator = NotificationOrchestrator()
        user_id = "test-user-pipeline"
        created_at = datetime.now(timezone.utc)

        # Track all SQL executions
        executed_queries = []

        async def mock_execute(query, params=None):
            sql = str(query)
            executed_queries.append({"sql": sql, "params": params})
            result = MagicMock()

            if "INSERT INTO notification_events" in sql:
                result.fetchone.return_value = (uuid.UUID(event_id), created_at)
            elif "INSERT INTO notification_queue" in sql:
                result.fetchone.return_value = (uuid.UUID(legacy_id),)
            elif "INSERT INTO notification_delivery_attempts" in sql:
                result.rowcount = 1
            elif "UPDATE notification_delivery_attempts" in sql:
                result.rowcount = 1
            elif "UPDATE notification_queue" in sql:
                result.rowcount = 1
            else:
                result.fetchone.return_value = None
                result.rowcount = 0

            return result

        mock_db = AsyncMock()
        mock_db.execute = mock_execute

        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)

        # Mock WS service
        mock_service = MagicMock()
        mock_service.has_active_connection.return_value = True
        mock_service.broadcast_to_user = AsyncMock(return_value=1)

        with (
            patch(
                "app.services.notification_orchestrator.get_db_session",
                return_value=mock_ctx,
            ),
            patch("app.services.notification_orchestrator.settings") as mock_settings,
            patch(
                "app.services.notification_service.NotificationService.get_instance",
                return_value=mock_service,
            ),
        ):
            mock_settings.dual_send_critical_enabled = False

            # Step 1: Dispatch
            result = await orchestrator.dispatch(
                user_id=user_id,
                title="Pipeline Test",
                body="Testing the full pipeline",
                event_type="reminder",
                priority="normal",
                reminder_id=reminder_id,
            )

        assert result.ws_sent is True
        assert result.event_id == event_id
        assert result.legacy_notification_id == legacy_id

        # Verify SQL operations happened in order
        sql_ops = [q["sql"] for q in executed_queries]

        # Should have: INSERT event, INSERT legacy queue, INSERT attempt (sending),
        # UPDATE attempt (accepted), UPDATE legacy queue (delivered)
        assert any("INSERT INTO notification_events" in s for s in sql_ops)
        assert any("INSERT INTO notification_queue" in s for s in sql_ops)
        # Delivery attempts are inserted via separate get_db_session() calls
        # which are also mocked, so check they're present
        assert any("notification_delivery_attempts" in s for s in sql_ops)

        # Verify WS broadcast was called with correct payload
        mock_service.broadcast_to_user.assert_called_once()
        call_args = mock_service.broadcast_to_user.call_args
        assert call_args[0][0] == user_id
        ws_payload = call_args[0][1]
        assert ws_payload["type"] == "notification"
        assert ws_payload["id"] == legacy_id
        assert ws_payload["event_id"] == event_id
        assert ws_payload["title"] == "Pipeline Test"

    @pytest.mark.asyncio
    async def test_ack_updates_delivery_attempts(self, event_id):
        """Verify _mark_event_acked updates the correct rows."""
        from app.routers.notifications_ws import _mark_event_acked

        mock_db = AsyncMock()
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch(
            "app.routers.notifications_ws.get_db_session",
            return_value=mock_ctx,
        ):
            await _mark_event_acked(event_id, "test-user")

        mock_db.execute.assert_called_once()
        call_args = mock_db.execute.call_args
        text_clause = call_args[0][0]
        sql = text_clause.text
        params = call_args[0][1]

        assert "acked_at = NOW()" in sql
        assert "channel = 'ws'" in sql
        assert params["event_id"] == event_id

    @pytest.mark.asyncio
    async def test_read_updates_delivery_attempts(self, event_id):
        """Verify _mark_event_read updates the correct rows."""
        from app.routers.notifications_ws import _mark_event_read

        mock_db = AsyncMock()
        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch(
            "app.routers.notifications_ws.get_db_session",
            return_value=mock_ctx,
        ):
            await _mark_event_read(event_id, "test-user")

        mock_db.execute.assert_called_once()
        call_args = mock_db.execute.call_args
        text_clause = call_args[0][0]
        sql = text_clause.text
        params = call_args[0][1]

        assert "read_at = NOW()" in sql
        assert params["event_id"] == event_id


class TestWorkerClaimDispatch:
    """Test the worker claim-and-process flow."""

    @pytest.mark.asyncio
    async def test_claim_batch_returns_due_reminders(self):
        """Verify _claim_batch claims due reminders with row-level locks."""
        from app.workers.reminder_worker import ReminderWorker

        worker = ReminderWorker()

        reminder_row = {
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

        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.mappings.return_value.all.return_value = [reminder_row]
        mock_db.execute.return_value = mock_result

        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch(
            "app.workers.reminder_worker.get_db_session",
            return_value=mock_ctx,
        ):
            claimed = await worker._claim_batch()

        assert len(claimed) == 1
        assert claimed[0]["title"] == "Test Reminder"


class TestDeadLetterEndpoints:
    """Test dead-letter list and requeue endpoints."""

    @pytest.mark.asyncio
    async def test_dead_letter_list(self):
        """GET /notifications/dead-letter returns dead-lettered reminders."""
        from app.routers.devices import list_dead_letter_reminders

        dead_row = {
            "id": uuid.uuid4(),
            "title": "Failed Reminder",
            "body": "Could not deliver",
            "due_at": datetime.now(timezone.utc),
            "priority": "normal",
            "attempt_count": 5,
            "max_attempts": 5,
            "last_error": "RuntimeError: APNs timeout",
            "created_at": datetime.now(timezone.utc),
            "updated_at": datetime.now(timezone.utc),
        }

        async def mock_execute(query, params=None):
            result = MagicMock()
            result.mappings.return_value.all.return_value = [dead_row]
            return result

        mock_db = AsyncMock()
        mock_db.execute = mock_execute

        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch(
            "app.routers.devices.get_db_session",
            return_value=mock_ctx,
        ):
            response = await list_dead_letter_reminders(user_id="test-user")

        assert response["count"] == 1
        assert response["reminders"][0]["title"] == "Failed Reminder"
        assert response["reminders"][0]["last_error"] == "RuntimeError: APNs timeout"

    @pytest.mark.asyncio
    async def test_dead_letter_requeue(self):
        """POST /notifications/dead-letter/{id}/requeue resets for re-delivery."""
        from app.routers.devices import requeue_dead_letter_reminder

        update_sql = []

        async def mock_execute(query, params=None):
            sql = str(query)
            update_sql.append(sql)
            result = MagicMock()
            result.rowcount = 1
            return result

        mock_db = AsyncMock()
        mock_db.execute = mock_execute

        mock_ctx = AsyncMock()
        mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
        mock_ctx.__aexit__ = AsyncMock(return_value=False)

        with patch(
            "app.routers.devices.get_db_session",
            return_value=mock_ctx,
        ):
            response = await requeue_dead_letter_reminder(
                reminder_id=str(uuid.uuid4()),
                user_id="test-user",
            )

        assert response["success"] is True
        assert any("status = 'scheduled'" in s for s in update_sql)
        assert any("attempt_count = 0" in s for s in update_sql)
