"""Tests for cooperative task cancellation (stop endpoint + executor behavior)."""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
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

    def test_task_response_hides_stale_running_and_stale_stop_flag(self):
        """Lease-expired rows should not appear as running/stopping in API responses."""
        from app.routers.scheduled_tasks import _task_response

        now = datetime.now(timezone.utc)
        row = {
            "id": uuid.uuid4(),
            "name": "Lease Expired Task",
            "description": None,
            "schedule_mode": "daily",
            "status": "active",
            "is_running": True,
            "prompt": "do work",
            "tool_allowlist": None,
            "max_iterations": 10,
            "timeout_seconds": 120,
            "timezone": "America/New_York",
            "due_at": None,
            "time_of_day": "09:00",
            "day_of_week": None,
            "day_of_month": None,
            "interval_minutes": None,
            "cron_expression": None,
            "last_run_at": None,
            "last_run_status": None,
            "last_run_summary": None,
            "last_error": None,
            "next_run_at": None,
            "run_count": 0,
            "error_count": 0,
            "consecutive_errors": 0,
            "notify_on_failure": True,
            "notify_on_success": False,
            "metadata": {},
            "execution_preset": "short",
            "continuation_enabled": False,
            "max_total_runtime_seconds": None,
            "cancellation_requested_at": now,
            "current_execution_id": uuid.uuid4(),
            "lease_expires_at": now - timedelta(minutes=1),
            "created_at": now,
            "updated_at": now,
        }

        resp = _task_response(row)
        assert resp["is_running"] is False
        assert resp["cancellation_requested_at"] is None

    @pytest.mark.asyncio
    async def test_stop_query_skips_lease_expired_running_rows(self):
        """Stop endpoint should only target active leases or continuation gaps."""
        from app.routers.scheduled_tasks import stop_task

        task_id = uuid.uuid4()

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row=None),
            _make_result(row={"id": task_id}),
        ]

        with patch("app.routers.scheduled_tasks.get_db_session", return_value=ctx):
            resp = await stop_task(task_id, user_id="test-user")

        assert resp["status"] == "not_running"
        sql_text = str(session.execute.call_args_list[0][0][0])
        assert "lease_expires_at > NOW()" in sql_text

    @pytest.mark.asyncio
    async def test_pause_query_sets_cancellation_only_for_cancellable_runs(self):
        """Pause endpoint should not keep stale stop flags from expired leases."""
        from app.routers.scheduled_tasks import pause_task

        task_id = uuid.uuid4()
        row = {
            "id": task_id,
            "name": "My Task",
            "status": "paused",
            "is_running": False,
            "schedule_mode": "daily",
        }

        ctx, session = _mock_db_session()
        session.execute.return_value = _make_result(row=row)

        with (
            patch("app.routers.scheduled_tasks.get_db_session", return_value=ctx),
            patch(
                "app.routers.scheduled_tasks._task_response", side_effect=lambda r: r
            ),
        ):
            resp = await pause_task(task_id, user_id="test-user")

        assert resp["status"] == "paused"
        sql_text = str(session.execute.call_args[0][0])
        assert "lease_expires_at > NOW()" in sql_text
        assert "ELSE NULL" in sql_text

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

    @pytest.mark.asyncio
    async def test_pause_sets_cancellation_flag_when_running(self):
        """Pausing a running task should request cooperative cancellation."""
        from app.routers.scheduled_tasks import pause_task

        task_id = uuid.uuid4()
        row = {
            "id": task_id,
            "name": "My Task",
            "status": "paused",
            "is_running": True,
            "schedule_mode": "daily",
        }

        ctx, session = _mock_db_session()
        session.execute.return_value = _make_result(row=row)

        with (
            patch("app.routers.scheduled_tasks.get_db_session", return_value=ctx),
            patch(
                "app.routers.scheduled_tasks._task_response", side_effect=lambda r: r
            ),
        ):
            resp = await pause_task(task_id, user_id="test-user")

        sql_text = str(session.execute.call_args[0][0])
        assert "cancellation_requested_at = CASE" in sql_text
        assert resp["status"] == "paused"

    @pytest.mark.asyncio
    async def test_resume_clears_cancellation_flag(self):
        """Resuming should clear any pending cancellation flag."""
        from app.routers.scheduled_tasks import resume_task

        task_id = uuid.uuid4()
        current_row = {
            "id": task_id,
            "name": "My Task",
            "status": "paused",
            "schedule_mode": "daily",
            "timezone": "America/New_York",
            "time_of_day": "09:00",
            "due_at": None,
            "day_of_week": None,
            "day_of_month": None,
            "interval_minutes": None,
            "cron_expression": None,
            "last_run_at": None,
            "created_at": datetime.now(timezone.utc),
        }
        updated_row = {**current_row, "status": "active"}

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row=current_row),
            _make_result(row=updated_row),
        ]

        with (
            patch("app.routers.scheduled_tasks.get_db_session", return_value=ctx),
            patch(
                "app.routers.scheduled_tasks.compute_next_run",
                return_value=datetime.now(timezone.utc),
            ),
            patch(
                "app.routers.scheduled_tasks._task_response", side_effect=lambda r: r
            ),
        ):
            resp = await resume_task(task_id, user_id="test-user")

        update_sql_text = str(session.execute.call_args_list[1][0][0])
        assert "cancellation_requested_at = NULL" in update_sql_text
        assert resp["status"] == "active"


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


class TestSpreadsheetWriteVerification:
    """Ensure side-effect spreadsheet actions are verified before success."""

    @pytest.mark.asyncio
    async def test_slice_tracks_unverified_sheet_write(self):
        executor = TaskExecutor()

        write_call = SimpleNamespace(
            id="tc-write",
            function=SimpleNamespace(
                name="gcloud_sheets_update_values", arguments="{}"
            ),
        )

        llm = MagicMock()
        llm.get_completion = AsyncMock(
            side_effect=[
                {"content": "writing", "tool_calls": [write_call]},
                {"content": "done", "tool_calls": None},
            ]
        )

        state = {
            "messages": [],
            "next_iteration": 0,
            "total_tool_calls": 0,
            "total_iterations": 0,
            "total_runtime_ms": 0,
            "checkpoint": {},
        }

        with (
            patch("app.services.llm_service.get_llm_service", return_value=llm),
            patch(
                "app.services.coordinator_prompts.build_system_prompt",
                return_value="sys",
            ),
            patch(
                "app.routers.chat.initialize_tools_cache",
                new=AsyncMock(return_value=[]),
            ),
            patch(
                "app.routers.chat.execute_tool_call",
                new=AsyncMock(return_value={"content": "ok"}),
            ),
        ):
            result = await executor._run_coordinator_slice(
                prompt="test",
                tool_allowlist=None,
                max_iterations=5,
                user_id="test-user",
                state=state,
            )

        verification = result["sheet_write_verification"]
        assert verification["total_writes"] == 1
        assert verification["verified_writes"] == 0
        assert verification["pending_writes"] == 1

    @pytest.mark.asyncio
    async def test_slice_tracks_verified_sheet_write(self):
        executor = TaskExecutor()

        write_call = SimpleNamespace(
            id="tc-write",
            function=SimpleNamespace(
                name="gcloud_sheets_update_values", arguments="{}"
            ),
        )
        verify_call = SimpleNamespace(
            id="tc-verify",
            function=SimpleNamespace(name="gcloud_sheets_get_values", arguments="{}"),
        )

        llm = MagicMock()
        llm.get_completion = AsyncMock(
            side_effect=[
                {"content": "writing", "tool_calls": [write_call]},
                {"content": "verifying", "tool_calls": [verify_call]},
                {"content": "done", "tool_calls": None},
            ]
        )

        state = {
            "messages": [],
            "next_iteration": 0,
            "total_tool_calls": 0,
            "total_iterations": 0,
            "total_runtime_ms": 0,
            "checkpoint": {},
        }

        with (
            patch("app.services.llm_service.get_llm_service", return_value=llm),
            patch(
                "app.services.coordinator_prompts.build_system_prompt",
                return_value="sys",
            ),
            patch(
                "app.routers.chat.initialize_tools_cache",
                new=AsyncMock(return_value=[]),
            ),
            patch(
                "app.routers.chat.execute_tool_call",
                new=AsyncMock(return_value={"content": "ok"}),
            ),
        ):
            result = await executor._run_coordinator_slice(
                prompt="test",
                tool_allowlist=None,
                max_iterations=5,
                user_id="test-user",
                state=state,
            )

        verification = result["sheet_write_verification"]
        assert verification["total_writes"] == 1
        assert verification["verified_writes"] == 1
        assert verification["pending_writes"] == 0

    @pytest.mark.asyncio
    async def test_failed_verify_call_does_not_count_as_verified(self):
        executor = TaskExecutor()

        write_call = SimpleNamespace(
            id="tc-write",
            function=SimpleNamespace(
                name="gcloud_sheets_update_values", arguments="{}"
            ),
        )
        verify_call = SimpleNamespace(
            id="tc-verify",
            function=SimpleNamespace(name="gcloud_sheets_get_values", arguments="{}"),
        )

        llm = MagicMock()
        llm.get_completion = AsyncMock(
            side_effect=[
                {"content": "writing", "tool_calls": [write_call]},
                {"content": "verifying", "tool_calls": [verify_call]},
                {"content": "done", "tool_calls": None},
            ]
        )

        state = {
            "messages": [],
            "next_iteration": 0,
            "total_tool_calls": 0,
            "total_iterations": 0,
            "total_runtime_ms": 0,
            "checkpoint": {},
        }

        tool_results = [
            {"success": True, "content": "write ok"},
            {"success": False, "error": "verify failed"},
        ]

        with (
            patch("app.services.llm_service.get_llm_service", return_value=llm),
            patch(
                "app.services.coordinator_prompts.build_system_prompt",
                return_value="sys",
            ),
            patch(
                "app.routers.chat.initialize_tools_cache",
                new=AsyncMock(return_value=[]),
            ),
            patch(
                "app.routers.chat.execute_tool_call",
                new=AsyncMock(side_effect=tool_results),
            ),
        ):
            result = await executor._run_coordinator_slice(
                prompt="test",
                tool_allowlist=None,
                max_iterations=5,
                user_id="test-user",
                state=state,
            )

        verification = result["sheet_write_verification"]
        assert verification["total_writes"] == 1
        assert verification["verified_writes"] == 0
        assert verification["pending_writes"] == 1
        assert verification["read_calls"] == 0

    @pytest.mark.asyncio
    async def test_markdown_wrapped_verify_failure_does_not_count_as_verified(self):
        executor = TaskExecutor()

        write_call = SimpleNamespace(
            id="tc-write",
            function=SimpleNamespace(
                name="gcloud_sheets_update_values", arguments="{}"
            ),
        )
        verify_call = SimpleNamespace(
            id="tc-verify",
            function=SimpleNamespace(name="gcloud_sheets_get_values", arguments="{}"),
        )

        llm = MagicMock()
        llm.get_completion = AsyncMock(
            side_effect=[
                {"content": "writing", "tool_calls": [write_call]},
                {"content": "verifying", "tool_calls": [verify_call]},
                {"content": "done", "tool_calls": None},
            ]
        )

        state = {
            "messages": [],
            "next_iteration": 0,
            "total_tool_calls": 0,
            "total_iterations": 0,
            "total_runtime_ms": 0,
            "checkpoint": {},
        }

        tool_results = [
            {"success": True, "content": "write ok"},
            {
                "success": True,
                "content": '### Result\n```json\n{"success": false, "error": "Invalid range"}\n```',
            },
        ]

        with (
            patch("app.services.llm_service.get_llm_service", return_value=llm),
            patch(
                "app.services.coordinator_prompts.build_system_prompt",
                return_value="sys",
            ),
            patch(
                "app.routers.chat.initialize_tools_cache",
                new=AsyncMock(return_value=[]),
            ),
            patch(
                "app.routers.chat.execute_tool_call",
                new=AsyncMock(side_effect=tool_results),
            ),
        ):
            result = await executor._run_coordinator_slice(
                prompt="test",
                tool_allowlist=None,
                max_iterations=5,
                user_id="test-user",
                state=state,
            )

        verification = result["sheet_write_verification"]
        assert verification["total_writes"] == 1
        assert verification["verified_writes"] == 0
        assert verification["pending_writes"] == 1
        assert verification["read_calls"] == 0

    @pytest.mark.asyncio
    async def test_slice_tracks_pagespeed_urls_from_parallel_calls(self):
        executor = TaskExecutor()

        ps_call_a = SimpleNamespace(
            id="tc-ps-a",
            function=SimpleNamespace(
                name="gcloud_pagespeed_compare_mobile_desktop",
                arguments='{"url": "https://www.gatedepot.com/"}',
            ),
        )
        ps_call_b = SimpleNamespace(
            id="tc-ps-b",
            function=SimpleNamespace(
                name="gcloud_pagespeed_compare_mobile_desktop",
                arguments='{"url": "https://www.gatedepot.com/roll-up-doors"}',
            ),
        )

        llm = MagicMock()
        llm.get_completion = AsyncMock(
            side_effect=[
                {"content": "analyze", "tool_calls": [ps_call_a, ps_call_b]},
                {"content": "done", "tool_calls": None},
            ]
        )

        state = {
            "messages": [],
            "next_iteration": 0,
            "total_tool_calls": 0,
            "total_iterations": 0,
            "total_runtime_ms": 0,
            "checkpoint": {},
        }

        execute_mock = AsyncMock(
            side_effect=[
                {"success": True, "content": "ok"},
                {"success": True, "content": "ok"},
            ]
        )

        with (
            patch("app.services.llm_service.get_llm_service", return_value=llm),
            patch(
                "app.services.coordinator_prompts.build_system_prompt",
                return_value="sys",
            ),
            patch(
                "app.routers.chat.initialize_tools_cache",
                new=AsyncMock(return_value=[]),
            ),
            patch(
                "app.routers.chat.execute_tool_call",
                new=execute_mock,
            ),
        ):
            result = await executor._run_coordinator_slice(
                prompt="test",
                tool_allowlist=None,
                max_iterations=5,
                user_id="test-user",
                state=state,
            )

        verification = result["sheet_write_verification"]
        assert verification["analyzed_url_count"] == 2
        assert set(verification["analyzed_pagespeed_urls"]) == {
            "https://www.gatedepot.com/",
            "https://www.gatedepot.com/roll-up-doors",
        }
        assert execute_mock.await_count == 2

    @pytest.mark.asyncio
    async def test_execute_task_fails_when_url_coverage_is_incomplete(self):
        executor = TaskExecutor()
        task = _make_task(
            is_running=True,
            notify_on_failure=False,
            notify_on_success=False,
            prompt=(
                "Run PageSpeed compare once per URL:\n"
                "https://www.gatedepot.com/\n"
                "https://www.gatedepot.com/roll-up-doors\n"
            ),
        )
        execution_id = uuid.uuid4()

        executor._heartbeat_loop = AsyncMock()
        executor._run_coordinator_slice = AsyncMock(
            return_value={
                "finished": True,
                "content": "done",
                "messages": [],
                "tool_calls": 3,
                "iterations": 2,
                "total_tool_calls": 3,
                "total_iterations": 2,
                "sheet_write_verification": {
                    "total_writes": 1,
                    "verified_writes": 1,
                    "pending_writes": 0,
                    "read_calls": 1,
                    "rows_written": 1,
                    "analyzed_url_count": 2,
                    "analyzed_pagespeed_urls": [
                        "https://www.gatedepot.com/",
                        "https://www.gatedepot.com/roll-up-doors",
                    ],
                },
            }
        )
        executor._record_slice = AsyncMock()
        executor._complete_execution = AsyncMock()
        executor._clear_execution_state = AsyncMock()
        executor._update_task_success = AsyncMock()
        executor._update_task_failure = AsyncMock()
        executor._release_task = AsyncMock()

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row={"slice_count": 0}),
            _make_result(),
        ]

        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._execute_task(
                task,
                manual=True,
                pre_claimed_execution_id=execution_id,
            )

        complete_call = executor._complete_execution.call_args
        assert complete_call.args[1] == "error"
        assert (
            "analyzed 2 URLs but only wrote 1 spreadsheet rows"
            in complete_call.kwargs["error"]
        )
        executor._update_task_failure.assert_called_once()
        executor._update_task_success.assert_not_called()

    @pytest.mark.asyncio
    async def test_execute_task_fails_when_sheet_writes_unverified(self):
        executor = TaskExecutor()
        task = _make_task(
            is_running=True,
            notify_on_failure=False,
            notify_on_success=False,
        )
        execution_id = uuid.uuid4()

        executor._heartbeat_loop = AsyncMock()
        executor._run_coordinator_slice = AsyncMock(
            return_value={
                "finished": True,
                "content": "done",
                "messages": [],
                "tool_calls": 1,
                "iterations": 1,
                "total_tool_calls": 1,
                "total_iterations": 1,
                "sheet_write_verification": {
                    "total_writes": 1,
                    "verified_writes": 0,
                    "pending_writes": 1,
                },
            }
        )
        executor._record_slice = AsyncMock()
        executor._complete_execution = AsyncMock()
        executor._clear_execution_state = AsyncMock()
        executor._update_task_success = AsyncMock()
        executor._update_task_failure = AsyncMock()
        executor._release_task = AsyncMock()

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row={"slice_count": 0}),
            _make_result(),
        ]

        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._execute_task(
                task,
                manual=True,
                pre_claimed_execution_id=execution_id,
            )

        complete_call = executor._complete_execution.call_args
        assert complete_call.args[1] == "error"
        assert "without read-back verification" in complete_call.kwargs["error"]
        executor._update_task_failure.assert_called_once()
        failure_msg = executor._update_task_failure.call_args.args[1]
        assert "without read-back verification" in failure_msg
        executor._update_task_success.assert_not_called()

    @pytest.mark.asyncio
    async def test_execute_task_succeeds_when_sheet_writes_verified(self):
        executor = TaskExecutor()
        task = _make_task(
            is_running=True,
            notify_on_failure=False,
            notify_on_success=False,
        )
        execution_id = uuid.uuid4()

        executor._heartbeat_loop = AsyncMock()
        executor._run_coordinator_slice = AsyncMock(
            return_value={
                "finished": True,
                "content": "done",
                "messages": [],
                "tool_calls": 2,
                "iterations": 2,
                "total_tool_calls": 2,
                "total_iterations": 2,
                "sheet_write_verification": {
                    "total_writes": 1,
                    "verified_writes": 1,
                    "pending_writes": 0,
                },
            }
        )
        executor._record_slice = AsyncMock()
        executor._complete_execution = AsyncMock()
        executor._clear_execution_state = AsyncMock()
        executor._update_task_success = AsyncMock()
        executor._update_task_failure = AsyncMock()
        executor._release_task = AsyncMock()

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row={"slice_count": 0}),
            _make_result(),
        ]

        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._execute_task(
                task,
                manual=True,
                pre_claimed_execution_id=execution_id,
            )

        complete_call = executor._complete_execution.call_args
        assert complete_call.args[1] == "ok"
        executor._update_task_success.assert_called_once()
        executor._update_task_failure.assert_not_called()

    @pytest.mark.asyncio
    async def test_execute_task_fails_when_summary_claims_changes_without_writes(self):
        executor = TaskExecutor()
        task = _make_task(
            is_running=True,
            notify_on_failure=False,
            notify_on_success=False,
        )
        execution_id = uuid.uuid4()

        executor._heartbeat_loop = AsyncMock()
        executor._run_coordinator_slice = AsyncMock(
            return_value={
                "finished": True,
                "content": (
                    "**Rows added by priority:**\n"
                    "- High: 0\n"
                    "- Medium: 0\n"
                    "- Low: 0\n\n"
                    "**Rows updated by priority:**\n"
                    "- High: 5\n"
                    "- Medium: 0\n"
                    "- Low: 0\n"
                ),
                "messages": [],
                "tool_calls": 3,
                "iterations": 3,
                "total_tool_calls": 3,
                "total_iterations": 3,
                "sheet_write_verification": {
                    "total_writes": 0,
                    "verified_writes": 0,
                    "pending_writes": 0,
                    "read_calls": 2,
                },
            }
        )
        executor._record_slice = AsyncMock()
        executor._complete_execution = AsyncMock()
        executor._clear_execution_state = AsyncMock()
        executor._update_task_success = AsyncMock()
        executor._update_task_failure = AsyncMock()
        executor._release_task = AsyncMock()

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row={"slice_count": 0}),
            _make_result(),
        ]

        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._execute_task(
                task,
                manual=True,
                pre_claimed_execution_id=execution_id,
            )

        complete_call = executor._complete_execution.call_args
        assert complete_call.args[1] == "error"
        assert "claims spreadsheet row changes" in complete_call.kwargs["error"]
        executor._update_task_failure.assert_called_once()
        executor._update_task_success.assert_not_called()

    @pytest.mark.asyncio
    async def test_execute_task_fails_when_prompt_requires_writes_but_none_executed(
        self,
    ):
        executor = TaskExecutor()
        task = _make_task(
            is_running=True,
            notify_on_failure=False,
            notify_on_success=False,
            prompt="Upsert logic: update metrics and append a new row when needed",
        )
        execution_id = uuid.uuid4()

        executor._heartbeat_loop = AsyncMock()
        executor._run_coordinator_slice = AsyncMock(
            return_value={
                "finished": True,
                "content": "",
                "messages": [],
                "tool_calls": 2,
                "iterations": 2,
                "total_tool_calls": 2,
                "total_iterations": 2,
                "sheet_write_verification": {
                    "total_writes": 0,
                    "verified_writes": 0,
                    "pending_writes": 0,
                    "read_calls": 2,
                },
            }
        )
        executor._record_slice = AsyncMock()
        executor._complete_execution = AsyncMock()
        executor._clear_execution_state = AsyncMock()
        executor._update_task_success = AsyncMock()
        executor._update_task_failure = AsyncMock()
        executor._release_task = AsyncMock()

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row={"slice_count": 0}),
            _make_result(),
        ]

        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._execute_task(
                task,
                manual=True,
                pre_claimed_execution_id=execution_id,
            )

        complete_call = executor._complete_execution.call_args
        assert complete_call.args[1] == "error"
        assert "requires spreadsheet write operations" in complete_call.kwargs["error"]
        executor._update_task_failure.assert_called_once()
        executor._update_task_success.assert_not_called()

    @pytest.mark.asyncio
    async def test_execute_task_pagespeed_failure_runs_fallback_same_pass(self):
        executor = TaskExecutor()
        task = _make_task(
            is_running=True,
            notify_on_failure=False,
            notify_on_success=False,
            prompt=(
                "Run PageSpeed via Google APIs only and write to spreadsheet Gate Depot Reports. "
                "Upsert logic: update metrics and append a new row when needed."
            ),
        )
        execution_id = uuid.uuid4()

        executor._heartbeat_loop = AsyncMock()
        executor._run_coordinator_slice = AsyncMock(
            return_value={
                "finished": True,
                "content": "analysis complete",
                "messages": [],
                "tool_calls": 4,
                "iterations": 3,
                "total_tool_calls": 4,
                "total_iterations": 3,
                "sheet_write_verification": {
                    "total_writes": 0,
                    "verified_writes": 0,
                    "pending_writes": 0,
                    "read_calls": 2,
                    "rows_written": 0,
                    "analyzed_url_count": 5,
                },
            }
        )
        executor._run_pagespeed_sheet_fallback = AsyncMock(
            return_value={
                "success": True,
                "content": "Backend workflow complete (no browser).",
            }
        )
        executor._record_slice = AsyncMock()
        executor._complete_execution = AsyncMock()
        executor._clear_execution_state = AsyncMock()
        executor._update_task_success = AsyncMock()
        executor._update_task_failure = AsyncMock()
        executor._release_task = AsyncMock()
        executor._save_execution_state = AsyncMock()

        ctx, session = _mock_db_session()
        session.execute.side_effect = [
            _make_result(row={"slice_count": 0}),
            _make_result(),
        ]

        with patch("app.workers.task_executor.get_db_session", return_value=ctx):
            await executor._execute_task(
                task,
                manual=True,
                pre_claimed_execution_id=execution_id,
            )

        executor._run_pagespeed_sheet_fallback.assert_awaited_once()
        executor._save_execution_state.assert_not_called()
        complete_call = executor._complete_execution.call_args
        assert complete_call.args[1] == "ok"
        assert "Backend workflow complete" in (
            complete_call.kwargs.get("summary") or ""
        )
        executor._update_task_success.assert_called_once()
        executor._update_task_failure.assert_not_called()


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
