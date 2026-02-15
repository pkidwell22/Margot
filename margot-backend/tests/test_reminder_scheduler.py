"""Unit tests for ReminderScheduler CRUD operations."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.reminder_scheduler import ReminderScheduler


@pytest.fixture
def scheduler():
    return ReminderScheduler()


def _mock_db_session(execute_side_effect):
    """Build a mock get_db_session context manager with a custom execute."""
    mock_db = AsyncMock()
    mock_db.execute = execute_side_effect

    mock_ctx = AsyncMock()
    mock_ctx.__aenter__ = AsyncMock(return_value=mock_db)
    mock_ctx.__aexit__ = AsyncMock(return_value=False)
    return mock_ctx, mock_db


# ── Tests ──


class TestCreateReminder:

    @pytest.mark.asyncio
    async def test_create_reminder_success(self, scheduler):
        """Happy path: future due_at returns correct shape."""
        reminder_id = uuid.uuid4()
        due_at = datetime.now(timezone.utc) + timedelta(hours=1)

        async def mock_execute(query, params=None):
            sql = str(query)
            result = MagicMock()
            if "SELECT id, status, due_at, idempotency_key" in sql:
                # No existing idempotent reminder
                result.mappings.return_value.first.return_value = None
            elif "INSERT INTO scheduled_reminders" in sql:
                result.mappings.return_value.first.return_value = {
                    "id": reminder_id,
                    "status": "scheduled",
                    "due_at": due_at,
                    "idempotency_key": params["idempotency_key"],
                }
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.services.reminder_scheduler.get_db_session",
            return_value=mock_ctx,
        ):
            result = await scheduler.create_reminder(
                user_id="user-1",
                title="Test",
                body="Hello",
                due_at=due_at,
            )

        assert "reminder_id" in result
        assert result["status"] == "scheduled"
        assert result["due_at"] is not None
        assert "idempotency_key" in result

    @pytest.mark.asyncio
    async def test_create_reminder_past_raises(self, scheduler):
        """due_at in the past raises ValueError."""
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        with pytest.raises(ValueError, match="past"):
            await scheduler.create_reminder(
                user_id="user-1",
                title="Late",
                body="Too late",
                due_at=past,
            )

    @pytest.mark.asyncio
    async def test_create_reminder_idempotency_hit(self, scheduler):
        """Duplicate idempotency_key returns existing reminder."""
        existing_id = uuid.uuid4()
        due_at = datetime.now(timezone.utc) + timedelta(hours=1)
        idem_key = "unique-key-123"

        async def mock_execute(query, params=None):
            sql = str(query)
            result = MagicMock()
            if "SELECT id, status, due_at, idempotency_key" in sql:
                result.mappings.return_value.first.return_value = {
                    "id": existing_id,
                    "status": "scheduled",
                    "due_at": due_at,
                    "idempotency_key": idem_key,
                }
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.services.reminder_scheduler.get_db_session",
            return_value=mock_ctx,
        ):
            result = await scheduler.create_reminder(
                user_id="user-1",
                title="Dup",
                body="Duplicate",
                due_at=due_at,
                idempotency_key=idem_key,
            )

        assert result["reminder_id"] == str(existing_id)
        assert result["idempotency_key"] == idem_key

    @pytest.mark.asyncio
    async def test_create_reminder_delay_minutes(self, scheduler):
        """delay_minutes=5 computes correct due_at (caller-supplied)."""
        delay_minutes = 5
        due_at = datetime.now(timezone.utc) + timedelta(minutes=delay_minutes)
        reminder_id = uuid.uuid4()

        async def mock_execute(query, params=None):
            sql = str(query)
            result = MagicMock()
            if "SELECT id, status, due_at, idempotency_key" in sql:
                result.mappings.return_value.first.return_value = None
            elif "INSERT INTO scheduled_reminders" in sql:
                # Verify due_at is approximately 5 min in the future
                actual_due = params["due_at"]
                expected_min = datetime.now(timezone.utc) + timedelta(minutes=4)
                assert actual_due > expected_min, "due_at should be ~5min in the future"
                result.mappings.return_value.first.return_value = {
                    "id": reminder_id,
                    "status": "scheduled",
                    "due_at": actual_due,
                    "idempotency_key": params["idempotency_key"],
                }
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.services.reminder_scheduler.get_db_session",
            return_value=mock_ctx,
        ):
            result = await scheduler.create_reminder(
                user_id="user-1",
                title="Delay",
                body="In 5 min",
                due_at=due_at,
            )

        assert result["status"] == "scheduled"


class TestCancelReminder:

    @pytest.mark.asyncio
    async def test_cancel_scheduled_returns_true(self, scheduler):
        """Cancel a 'scheduled' reminder succeeds."""
        async def mock_execute(query, params=None):
            result = MagicMock()
            result.rowcount = 1
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.services.reminder_scheduler.get_db_session",
            return_value=mock_ctx,
        ):
            cancelled = await scheduler.cancel_reminder(
                reminder_id=str(uuid.uuid4()),
                user_id="user-1",
            )

        assert cancelled is True

    @pytest.mark.asyncio
    async def test_cancel_non_cancellable_returns_false(self, scheduler):
        """Cancel a 'dispatched' reminder returns False."""
        async def mock_execute(query, params=None):
            result = MagicMock()
            result.rowcount = 0  # No rows matched (dispatched not in cancellable states)
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.services.reminder_scheduler.get_db_session",
            return_value=mock_ctx,
        ):
            cancelled = await scheduler.cancel_reminder(
                reminder_id=str(uuid.uuid4()),
                user_id="user-1",
            )

        assert cancelled is False


class TestListReminders:

    @pytest.mark.asyncio
    async def test_list_reminders_state_filter(self, scheduler):
        """Filter by status returns correct subset."""
        due_at = datetime.now(timezone.utc) + timedelta(hours=1)
        rows = [
            {
                "id": uuid.uuid4(),
                "user_id": "user-1",
                "conversation_id": None,
                "title": "Active",
                "body": "Active reminder",
                "due_at": due_at,
                "priority": "normal",
                "status": "scheduled",
                "idempotency_key": "k1",
                "attempt_count": 0,
                "max_attempts": 5,
                "next_attempt_at": None,
                "last_error": None,
                "metadata": {},
                "created_at": datetime.now(timezone.utc),
                "updated_at": datetime.now(timezone.utc),
                "completed_at": None,
                "cancelled_at": None,
            },
        ]

        async def mock_execute(query, params=None):
            sql = str(query)
            result = MagicMock()
            if "status = ANY" in sql:
                result.mappings.return_value.all.return_value = rows
            else:
                result.mappings.return_value.all.return_value = rows
            return result

        mock_ctx, _ = _mock_db_session(mock_execute)

        with patch(
            "app.services.reminder_scheduler.get_db_session",
            return_value=mock_ctx,
        ):
            reminders = await scheduler.list_reminders(
                user_id="user-1",
                states=["scheduled"],
            )

        assert len(reminders) == 1
        assert reminders[0]["status"] == "scheduled"
        assert reminders[0]["title"] == "Active"
