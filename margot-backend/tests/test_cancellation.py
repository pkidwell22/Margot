"""Tests for cooperative task cancellation (stop endpoint + executor behavior)."""

import asyncio
import uuid
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.workers.task_executor import TaskExecutor, TaskCancelled


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_task(**overrides) -> dict:
    """Build a minimal task dict for testing."""
    base = {
        "id": uuid.uuid4(),
        "user_id": "test-user",
        "name": "Test Task",
        "prompt": "Do something",
        "status": "active",
        "schedule_mode": "daily",
        "timezone": "America/New_York",
        "time_of_day": "09:00",
        "is_running": False,
        "current_execution_id": None,
        "execution_preset": "short",
        "timeout_seconds": 120,
        "max_iterations": 10,
        "continuation_enabled": False,
        "max_total_runtime_seconds": None,
        "consecutive_errors": 0,
        "error_count": 0,
        "run_count": 0,
        "notify_on_failure": True,
        "notify_on_success": False,
        "tool_allowlist": None,
        "cancellation_requested_at": None,
        "last_run_status": None,
    }
    base.update(overrides)
    return base


class FakeDBSession:
    """Minimal async context manager that captures SQL queries."""

    def __init__(self, rows=None):
        self.executed = []
        self._rows = rows or []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass

    async def execute(self, stmt, params=None):
        self.executed.append((str(stmt), params))
        return FakeResult(self._rows)


class FakeResult:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return self._rows

    def scalar(self):
        return self._rows[0] if self._rows else 0

    @property
    def rowcount(self):
        return len(self._rows)


# ---------------------------------------------------------------------------
# Phase 7A: Stop endpoint tests
# ---------------------------------------------------------------------------


def _mock_db_session():
    """Create a properly-mocked get_db_session context manager.

    Returns (patch_obj, session_mock) where session_mock.execute is an AsyncMock.
    result.mappings() is synchronous (MagicMock), matching real SQLAlchemy behavior.
    """
    session = AsyncMock()

    # get_db_session is an async context manager
    ctx = AsyncMock()
    ctx.__aenter__ = AsyncMock(return_value=session)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return ctx, session


def _make_result(row=None, rows=None):
    """Create a mock result whose .mappings().first() / .all() work synchronously."""
    result = MagicMock()
    mapping = MagicMock()
    mapping.first.return_value = row
    mapping.all.return_value = rows or ([] if row is None else [row])
    result.mappings.return_value = mapping
    result.scalar.return_value = row if isinstance(row, (int, float)) else 0
    result.rowcount = len(rows) if rows else (1 if row else 0)
    return result


class TestStopEndpoint:
    """Tests for POST /{task_id}/stop."""

    @pytest.mark.asyncio
    async def test_stop_running_task_sets_flag(self):
        """Task with is_running=TRUE returns stop_requested."""
        from app.routers.scheduled_tasks import stop_task

        task_id = uuid.uuid4()
        mock_row = {
            "id": task_id,
            "name": "My Task",
            "current_execution_id": uuid.uuid4(),
        }

        ctx, session = _mock_db_session()
        session.execute.return_value = _make_result(row=mock_row)

        with patch("app.routers.scheduled_tasks.get_db_session", return_value=ctx):
            resp = await stop_task(task_id, user_id="test-user")

        assert resp["status"] == "stop_requested"
        assert resp["task_id"] == str(task_id)

    @pytest.mark.asyncio
    async def test_stop_not_running_returns_not_running(self):
        """Task with is_running=FALSE and no current_execution_id returns not_running."""
        from app.routers.scheduled_tasks import stop_task

        task_id = uuid.uuid4()

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row=None),  # UPDATE RETURNING → no match
            _make_result(row={"id": task_id}),  # SELECT → task exists
        ]

        with patch("app.routers.scheduled_tasks.get_db_session", return_value=ctx):
            resp = await stop_task(task_id, user_id="test-user")

        assert resp["status"] == "not_running"

    @pytest.mark.asyncio
    async def test_stop_nonexistent_task_returns_404(self):
        """Nonexistent task returns 404."""
        from fastapi import HTTPException
        from app.routers.scheduled_tasks import stop_task

        task_id = uuid.uuid4()

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row=None),  # UPDATE RETURNING → no match
            _make_result(row=None),  # SELECT → not found
        ]

        with patch("app.routers.scheduled_tasks.get_db_session", return_value=ctx):
            with pytest.raises(HTTPException) as exc_info:
                await stop_task(task_id, user_id="test-user")
            assert exc_info.value.status_code == 404


# ---------------------------------------------------------------------------
# Phase 7B: Executor cancellation tests
# ---------------------------------------------------------------------------


class TestCancellationBehavior:
    """Tests for executor cancellation paths."""

    @pytest.mark.asyncio
    async def test_early_cancel_skips_execution_row_when_none_exists(self):
        """Fresh scheduled claim with flag set should NOT call _complete_execution."""
        executor = TaskExecutor()
        task = _make_task(
            cancellation_requested_at=datetime.now(timezone.utc),
            is_running=True,
        )

        executor._update_task_cancelled = AsyncMock()
        executor._release_task = AsyncMock()
        executor._complete_execution = AsyncMock()
        executor._clear_execution_state = AsyncMock()
        executor._heartbeat_loop = AsyncMock()

        with patch("app.workers.task_executor.get_db_session"):
            await executor._execute_task(task)

        # _complete_execution should NOT be called (no execution row)
        executor._complete_execution.assert_not_called()
        executor._update_task_cancelled.assert_called_once()
        executor._release_task.assert_called_once()

    @pytest.mark.asyncio
    async def test_early_cancel_writes_execution_status_for_continuation(self):
        """Continuation with flag set should call _complete_execution with 'cancelled'."""
        executor = TaskExecutor()
        exec_id = uuid.uuid4()
        task = _make_task(
            cancellation_requested_at=datetime.now(timezone.utc),
            current_execution_id=exec_id,
            is_running=True,
        )

        executor._load_execution_state = AsyncMock(
            return_value={
                "messages": [{"role": "system", "content": "test"}],
                "next_iteration": 1,
                "total_tool_calls": 3,
                "total_iterations": 5,
                "total_runtime_ms": 10000,
                "checkpoint": {},
            }
        )
        executor._update_task_cancelled = AsyncMock()
        executor._release_task = AsyncMock()
        executor._complete_execution = AsyncMock()
        executor._clear_execution_state = AsyncMock()
        executor._heartbeat_loop = AsyncMock()

        with patch("app.workers.task_executor.get_db_session"):
            await executor._execute_task(task)

        # _complete_execution SHOULD be called for continuation
        executor._complete_execution.assert_called_once()
        call_args = executor._complete_execution.call_args
        assert call_args[0][1] == "cancelled"
        executor._update_task_cancelled.assert_called_once()

    @pytest.mark.asyncio
    async def test_early_cancel_writes_execution_status_for_pre_claimed(self):
        """Pre-claimed manual run with flag set should call _complete_execution."""
        executor = TaskExecutor()
        exec_id = uuid.uuid4()
        task = _make_task(
            cancellation_requested_at=datetime.now(timezone.utc),
            is_running=True,
        )

        executor._update_task_cancelled = AsyncMock()
        executor._release_task = AsyncMock()
        executor._complete_execution = AsyncMock()
        executor._clear_execution_state = AsyncMock()
        executor._heartbeat_loop = AsyncMock()

        with patch("app.workers.task_executor.get_db_session"):
            await executor._execute_task(
                task, manual=True, pre_claimed_execution_id=exec_id
            )

        executor._complete_execution.assert_called_once()
        call_args = executor._complete_execution.call_args
        assert call_args[0][1] == "cancelled"

    def test_task_cancelled_exception_exists(self):
        """TaskCancelled exception can be raised and caught."""
        with pytest.raises(TaskCancelled):
            raise TaskCancelled("test cancellation")

    @pytest.mark.asyncio
    async def test_cancel_event_in_coordinator_slice_raises(self):
        """cancel_event.set() causes TaskCancelled in _run_coordinator_slice."""
        executor = TaskExecutor()
        cancel_event = asyncio.Event()
        cancel_event.set()

        state = {
            "messages": [],
            "next_iteration": 0,
            "total_tool_calls": 0,
            "total_iterations": 0,
            "total_runtime_ms": 0,
            "checkpoint": {},
        }

        with pytest.raises(TaskCancelled):
            await executor._run_coordinator_slice(
                prompt="test",
                tool_allowlist=None,
                max_iterations=5,
                user_id="test-user",
                state=state,
                cancel_event=cancel_event,
            )

    @pytest.mark.asyncio
    async def test_manual_run_clears_stale_flag_in_snapshot(self):
        """POST /run on task with stale cancellation_requested_at clears it in
        the snapshot passed to the executor, preventing immediate early-cancel."""
        from app.routers.scheduled_tasks import run_task
        from fastapi import BackgroundTasks

        task_id = uuid.uuid4()
        stale_task_row = {
            "id": task_id,
            "user_id": "test-user",
            "name": "Stale Flag Task",
            "status": "active",
            "is_running": False,
            "current_execution_id": None,
            "lease_expires_at": None,
            "cancellation_requested_at": datetime.now(timezone.utc),  # stale flag
            "prompt": "do something",
            "execution_preset": "short",
            "timeout_seconds": 120,
            "max_iterations": 10,
            "continuation_enabled": False,
            "max_total_runtime_seconds": None,
        }

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row=stale_task_row),  # SELECT ... FOR UPDATE
            _make_result(row=0),  # daily count scalar
            _make_result(),  # INSERT execution row
            _make_result(),  # UPDATE scheduled_tasks claim
        ]
        bg = BackgroundTasks()

        with (
            patch("app.routers.scheduled_tasks.get_db_session", return_value=ctx),
            patch("app.workers.task_executor.TaskExecutor") as MockExecutor,
        ):
            mock_instance = MockExecutor.return_value
            mock_instance.execute_task = AsyncMock()

            resp = await run_task(task_id, background_tasks=bg, user_id="test-user")
            assert isinstance(resp, dict)
            assert resp["status"] == "started"
            assert len(bg.tasks) == 1

            # Run queued background closure so we can inspect exact executor args.
            await bg.tasks[0]()

        mock_instance.execute_task.assert_awaited_once()
        called_task = mock_instance.execute_task.call_args.args[0]
        called_kwargs = mock_instance.execute_task.call_args.kwargs

        assert stale_task_row["cancellation_requested_at"] is not None
        assert called_task["cancellation_requested_at"] is None
        assert called_kwargs["manual"] is True
        assert str(called_kwargs["pre_claimed_execution_id"]) == resp["execution_id"]


# ---------------------------------------------------------------------------
# Phase 7C: Signal clearing tests
# ---------------------------------------------------------------------------


class TestCancellationFlagClearing:
    """Verify cancellation_requested_at is properly cleared."""

    @pytest.mark.asyncio
    async def test_update_task_cancelled_clears_flag(self):
        """_update_task_cancelled sets cancellation_requested_at = NULL."""
        executor = TaskExecutor()
        task = _make_task()

        ctx, session = _mock_db_session()
        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._update_task_cancelled(task)

        call_args = session.execute.call_args
        sql_text = str(call_args[0][0])
        assert "cancellation_requested_at = NULL" in sql_text

    @pytest.mark.asyncio
    async def test_release_task_terminal_scheduled_clears_flag(self):
        """Terminal scheduled release includes cancellation_requested_at = NULL."""
        executor = TaskExecutor()
        task = _make_task()

        mock_row = {
            "id": task["id"],
            "status": "active",
            "schedule_mode": "daily",
            "timezone": "America/New_York",
            "time_of_day": "09:00",
            "run_count": 1,
            "last_run_status": "ok",
            "last_run_at": None,
            "created_at": datetime.now(timezone.utc),
            "due_at": None,
            "day_of_week": None,
            "day_of_month": None,
            "interval_minutes": None,
            "cron_expression": None,
        }

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row=mock_row),  # SELECT
            _make_result(),  # UPDATE
        ]

        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._release_task(task, manual=False, continuation=False)

        update_call = session.execute.call_args_list[1]
        sql_text = str(update_call[0][0])
        assert "cancellation_requested_at = NULL" in sql_text

    @pytest.mark.asyncio
    async def test_release_task_manual_clears_flag(self):
        """Manual release includes cancellation_requested_at = NULL."""
        executor = TaskExecutor()
        task = _make_task()

        ctx, session = _mock_db_session()
        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._release_task(task, manual=True)

        call_args = session.execute.call_args
        sql_text = str(call_args[0][0])
        assert "cancellation_requested_at = NULL" in sql_text

    @pytest.mark.asyncio
    async def test_cancelled_once_task_marked_completed(self):
        """schedule_mode='once' + last_run_status='cancelled' → status='completed'."""
        executor = TaskExecutor()
        task = _make_task(schedule_mode="once")

        mock_row = {
            "id": task["id"],
            "status": "active",
            "schedule_mode": "once",
            "timezone": "America/New_York",
            "time_of_day": None,
            "run_count": 1,
            "last_run_status": "cancelled",
            "last_run_at": None,
            "created_at": datetime.now(timezone.utc),
            "due_at": None,
            "day_of_week": None,
            "day_of_month": None,
            "interval_minutes": None,
            "cron_expression": None,
        }

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row=mock_row),  # SELECT
            _make_result(),  # UPDATE
        ]

        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._release_task(task, manual=False)

        update_call = session.execute.call_args_list[1]
        params = update_call[0][1]
        assert params["status"] == "completed"
