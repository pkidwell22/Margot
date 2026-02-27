"""Task Executor Worker V2 — slice-based execution with continuations.

Modeled on the ReminderWorker pattern. Runs as a co-located asyncio task in the
FastAPI lifespan.

V2 features:
- Execution presets (short/standard/long/extended/custom)
- Slice-based execution with continuation support
- Lease heartbeat mechanism for stale task recovery
- Execution state persistence for cross-slice continuations
- Atomic claim with stale lease recovery
- Run deduplication (manual /run endpoint pre-claims)
"""

import asyncio
import json
import logging
import os
import re
import socket
import time
import uuid as _uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text

from app.config import settings
from app.database import get_db_session
from app.workers.execution_presets import resolve_preset

logger = logging.getLogger(__name__)


class TaskCancelled(Exception):
    """Raised when a task's cancellation_requested_at flag is detected."""

    pass


# Spreadsheet actions that mutate external state and therefore require
# read-back verification before we can trust a successful completion.
SHEETS_WRITE_TOOLS = {
    "gcloud_sheets_update_values",
    "gcloud_sheets_append_values",
    "gcloud_sheets_batch_update",
    "gcloud_sheets_clear_range",
    "gcloud_sheets_copy_paste_range",
    "gcloud_sheets_spreadsheet_batch_update",
}

# Read-style verification tools that can confirm write effects.
SHEETS_VERIFY_TOOLS = {
    "gcloud_sheets_get_values",
    "gcloud_sheets_get_multiple_ranges",
    "gcloud_sheets_get_metadata",
}

# Safe high-latency tools that can run concurrently within one model turn.
PARALLEL_SAFE_TOOLS = {
    "gcloud_pagespeed_compare_mobile_desktop",
}


class TaskExecutor:
    """Polls scheduled_tasks for due items, claims them with row-level locks,
    executes the coordinator with the task prompt, and records results."""

    POLL_INTERVAL_BUSY = 2.0  # seconds between polls when work was found
    POLL_INTERVAL_IDLE = 15.0  # seconds between polls when no work
    MAINTENANCE_INTERVAL = 86400  # 24 hours — prune old executions

    def __init__(self):
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._last_maintenance: float = 0.0
        self._batch_size = settings.task_executor_batch_size
        self._lease_seconds = settings.task_executor_lease_seconds
        self._max_daily_executions = settings.task_executor_max_daily_executions
        self._heartbeat_interval = settings.task_executor_lease_heartbeat_seconds
        self._worker_id = (
            f"task-exec-{socket.gethostname()}-{os.getpid()}-{_uuid.uuid4().hex[:8]}"
        )
        logger.info(f"[TASK_EXEC] Initialized worker_id={self._worker_id}")

    async def start(self):
        """Start the poll loop as a background asyncio task."""
        self._running = True
        self._task = asyncio.create_task(self._poll_loop())
        logger.info(f"[TASK_EXEC] Poll loop started (worker_id={self._worker_id})")

    async def stop(self):
        """Gracefully stop the poll loop."""
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info(f"[TASK_EXEC] Poll loop stopped (worker_id={self._worker_id})")

    # ── Public (used by manual /run endpoint) ──

    async def execute_task(
        self,
        task: dict,
        manual: bool = False,
        pre_claimed_execution_id: Optional[_uuid.UUID] = None,
    ):
        """Execute a single task. Called by the poll loop or manual trigger."""
        await self._execute_task(
            task, manual=manual, pre_claimed_execution_id=pre_claimed_execution_id
        )

    # ── Internal ──

    async def _poll_loop(self):
        """Main loop: claim → execute → schedule next → sleep."""
        while self._running:
            try:
                await self._maybe_run_maintenance()

                claimed = await self._claim_batch()
                if claimed:
                    for task in claimed:
                        await self._execute_task(task)
                    await asyncio.sleep(self.POLL_INTERVAL_BUSY)
                else:
                    await asyncio.sleep(self.POLL_INTERVAL_IDLE)
            except asyncio.CancelledError:
                break
            except Exception:
                logger.exception("[TASK_EXEC] Unexpected error in poll loop")
                await asyncio.sleep(self.POLL_INTERVAL_IDLE)

    async def _claim_batch(self) -> list[dict]:
        """Atomically claim a batch of due tasks using FOR UPDATE SKIP LOCKED.

        V2: Also recovers tasks with stale leases (lease_expires_at < NOW()).
        Uses SKIP LOCKED so manual /run (which uses FOR UPDATE) is never blocked.
        """
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    WITH claimable AS (
                        SELECT id
                        FROM scheduled_tasks
                        WHERE status = 'active'
                          AND next_run_at <= NOW()
                          AND (is_running = FALSE
                               OR (is_running = TRUE AND lease_expires_at < NOW()))
                        ORDER BY next_run_at ASC
                        LIMIT :batch_size
                        FOR UPDATE SKIP LOCKED
                    )
                    UPDATE scheduled_tasks st
                    SET is_running = TRUE,
                        running_worker_id = :worker_id,
                        lease_expires_at = NOW() + make_interval(secs => :lease_seconds),
                        lease_heartbeat_at = NOW(),
                        updated_at = NOW()
                    FROM claimable
                    WHERE st.id = claimable.id
                    RETURNING st.*
                """),
                {
                    "batch_size": self._batch_size,
                    "worker_id": self._worker_id,
                    "lease_seconds": self._lease_seconds,
                },
            )
            rows = result.mappings().all()
            if rows:
                logger.info(f"[TASK_EXEC] Claimed {len(rows)} tasks")
            return [dict(r) for r in rows]

    async def _execute_task(
        self,
        task: dict,
        manual: bool = False,
        pre_claimed_execution_id: Optional[_uuid.UUID] = None,
    ):
        """Run coordinator with task prompt using slice-based execution model.

        Three entry paths:
        1. Continuation: current_execution_id set AND state exists → resume
        2. Manual (pre-claimed): pre_claimed_execution_id provided → exec row exists
        3. Scheduled (new): create new execution row
        """
        task_id = task["id"]
        user_id = task["user_id"]
        started_at = datetime.now(timezone.utc)
        heartbeat_task: Optional[asyncio.Task] = None
        released = False  # Track whether _release_task was already called
        cancel_event = asyncio.Event()

        # Determine execution context
        is_continuation = False
        existing_state = None

        if task.get("current_execution_id"):
            # Check if state exists (continuation vs pre-claimed manual)
            existing_state = await self._load_execution_state(
                task["current_execution_id"]
            )
            if existing_state:
                is_continuation = True
                execution_id = task["current_execution_id"]
            elif pre_claimed_execution_id:
                # Manual pre-claimed: exec row already exists
                execution_id = pre_claimed_execution_id
            else:
                # Stale lease recovery or scheduled claim with leftover current_execution_id
                # Clear it and start fresh
                execution_id = _uuid.uuid4()
        elif pre_claimed_execution_id:
            execution_id = pre_claimed_execution_id
        else:
            execution_id = _uuid.uuid4()

        preset = resolve_preset(task)
        label = (
            "[continuation]"
            if is_continuation
            else ("[manual]" if manual else "[scheduled]")
        )

        logger.info(
            f"[TASK_EXEC] Executing task {task_id} ({task['name']}) "
            f"{label} preset={task.get('execution_preset', 'short')}"
        )

        # Early cancellation check — catches stop between continuation slices
        if task.get("cancellation_requested_at") is not None:
            logger.info(
                f"[TASK_EXEC] Task {task_id} has pending cancellation, skipping"
            )
            # Only write execution terminal status if an execution row exists
            if is_continuation or pre_claimed_execution_id:
                await self._complete_execution(
                    execution_id,
                    "cancelled",
                    summary="Execution stopped by user (detected at start)",
                    duration_ms=0,
                )
                await self._clear_execution_state(execution_id)
            await self._update_task_cancelled(task)
            await self._release_task(task, manual=manual)
            released = True
            return

        try:
            # Daily cap check — only for new executions (not continuations or pre-claimed)
            if not is_continuation and not pre_claimed_execution_id:
                async with get_db_session() as db:
                    exec_count = await db.execute(
                        text("""
                            SELECT COUNT(*) FROM task_executions
                            WHERE user_id = :uid AND created_at >= NOW() - INTERVAL '24 hours'
                        """),
                        {"uid": user_id},
                    )
                    daily_count = exec_count.scalar() or 0
                    if daily_count >= self._max_daily_executions:
                        logger.warning(
                            f"[TASK_EXEC] Daily limit reached for user {user_id}, skipping task {task_id}"
                        )
                        await self._release_task(task, manual=manual)
                        released = True
                        return

                # Insert execution row
                async with get_db_session() as db:
                    await db.execute(
                        text("""
                            INSERT INTO task_executions (id, task_id, user_id, status, started_at)
                            VALUES (:id, :task_id, :user_id, 'running', :started_at)
                        """),
                        {
                            "id": execution_id,
                            "task_id": task_id,
                            "user_id": user_id,
                            "started_at": started_at,
                        },
                    )

                # Set current_execution_id on task
                async with get_db_session() as db:
                    await db.execute(
                        text("""
                            UPDATE scheduled_tasks
                            SET current_execution_id = :eid, updated_at = NOW()
                            WHERE id = :id
                        """),
                        {"eid": execution_id, "id": task_id},
                    )

            # Start heartbeat
            heartbeat_task = asyncio.create_task(
                self._heartbeat_loop(task_id, cancel_event)
            )

            # Load or initialize state
            state = existing_state or {
                "messages": [],
                "next_iteration": 0,
                "total_tool_calls": 0,
                "total_iterations": 0,
                "total_runtime_ms": 0,
                "checkpoint": {},
            }

            # Run coordinator slice
            slice_started = datetime.now(timezone.utc)
            try:
                slice_result = await asyncio.wait_for(
                    self._run_coordinator_slice(
                        prompt=task["prompt"],
                        tool_allowlist=task.get("tool_allowlist"),
                        max_iterations=preset["attempt_max_iterations"],
                        user_id=user_id,
                        state=state,
                        cancel_event=cancel_event,
                    ),
                    timeout=preset["attempt_timeout_seconds"],
                )
                slice_status = "ok" if slice_result["finished"] else "yielded"
            except asyncio.TimeoutError:
                slice_result = {
                    "finished": False,
                    "content": "",
                    "messages": state["messages"],
                    "tool_calls": 0,
                    "iterations": 0,
                    "total_tool_calls": state["total_tool_calls"],
                    "total_iterations": state["total_iterations"],
                }
                slice_status = "timeout"

            slice_duration_ms = int(
                (datetime.now(timezone.utc) - slice_started).total_seconds() * 1000
            )

            # Update cumulative state
            state["messages"] = slice_result["messages"]
            state["total_tool_calls"] = slice_result["total_tool_calls"]
            state["total_iterations"] = slice_result["total_iterations"]
            state["total_runtime_ms"] += slice_duration_ms
            checkpoint = dict(state.get("checkpoint") or {})
            if slice_result.get("sheet_write_verification"):
                checkpoint["sheet_write_verification"] = slice_result[
                    "sheet_write_verification"
                ]
            state["checkpoint"] = checkpoint

            # Get current slice index
            async with get_db_session() as db:
                sc_result = await db.execute(
                    text("SELECT slice_count FROM task_executions WHERE id = :eid"),
                    {"eid": execution_id},
                )
                row = sc_result.mappings().first()
                slice_index = row["slice_count"] if row else 0

            # Record slice
            await self._record_slice(
                execution_id=execution_id,
                task_id=task_id,
                user_id=user_id,
                slice_index=slice_index,
                status=slice_status,
                summary=self._extract_summary(slice_result)
                if slice_result.get("content")
                else None,
                error=None
                if slice_status != "timeout"
                else f"Slice timed out after {preset['attempt_timeout_seconds']}s",
                tool_calls=slice_result["tool_calls"],
                iterations=slice_result["iterations"],
                duration_ms=slice_duration_ms,
            )

            # Branch: finished, yielded, or timed out
            finished = slice_result["finished"]
            should_continue = (
                not finished
                and preset["continuation_enabled"]
                and state["total_runtime_ms"]
                < preset["max_total_runtime_seconds"] * 1000
            )
            max_runtime_reached = (
                not finished
                and preset["continuation_enabled"]
                and state["total_runtime_ms"]
                >= preset["max_total_runtime_seconds"] * 1000
            )

            if should_continue:
                # Save state for continuation
                await self._save_execution_state(execution_id, task_id, user_id, state)

                # Update execution row with slice/continuation counts
                async with get_db_session() as db:
                    await db.execute(
                        text("""
                            UPDATE task_executions
                            SET slice_count = slice_count + 1,
                                continuation_count = continuation_count + 1,
                                tool_calls = :tc,
                                iterations = :iters,
                                duration_ms = :dur
                            WHERE id = :eid
                        """),
                        {
                            "eid": execution_id,
                            "tc": state["total_tool_calls"],
                            "iters": state["total_iterations"],
                            "dur": state["total_runtime_ms"],
                        },
                    )

                # Release task for re-queue with immediate next_run_at
                await self._release_task(task, manual=manual, continuation=True)
                released = True

                logger.info(
                    f"[TASK_EXEC] Task {task_id} yielded slice {slice_index}, "
                    f"re-queued for continuation (runtime={state['total_runtime_ms']}ms)"
                )
                return  # Skip the terminal finally block's release

            # Terminal completion (finished, max_runtime, or non-continuation timeout/error)
            total_duration_ms = state["total_runtime_ms"]
            full_content = slice_result.get("content") or ""
            summary = self._extract_summary(slice_result) if full_content else None
            verification_error_msg: Optional[str] = None
            verification_state = (state.get("checkpoint") or {}).get(
                "sheet_write_verification"
            ) or {}
            total_writes = int(verification_state.get("total_writes", 0))
            verified_writes = int(verification_state.get("verified_writes", 0))
            pending_writes = int(verification_state.get("pending_writes", 0))
            sheet_read_calls = int(verification_state.get("read_calls", 0))
            rows_written = int(verification_state.get("rows_written", 0))
            analyzed_url_count = int(verification_state.get("analyzed_url_count", 0))
            expected_url_count = self._extract_expected_url_count(task.get("prompt"))
            claimed_row_changes = self._extract_claimed_sheet_row_changes(
                full_content or summary
            )
            expected_sheet_writes = self._task_requires_sheet_writes(task.get("prompt"))

            if total_writes > 0:
                summary = self._append_verification_note(
                    summary,
                    total_writes=total_writes,
                    verified_writes=verified_writes,
                    pending_writes=pending_writes,
                    read_calls=sheet_read_calls,
                    rows_written=rows_written,
                    analyzed_url_count=analyzed_url_count,
                    expected_url_count=expected_url_count,
                )

            final_status = (
                "ok"
                if finished
                else (
                    "timeout"
                    if max_runtime_reached or slice_status == "timeout"
                    else "error"
                )
            )

            if finished and total_writes > 0 and pending_writes > 0:
                final_status = "error"
                verification_error_msg = (
                    "Task completed without read-back verification for one or more "
                    "spreadsheet write actions"
                )
                summary = self._append_verification_note(
                    summary,
                    total_writes=total_writes,
                    verified_writes=verified_writes,
                    pending_writes=pending_writes,
                    read_calls=sheet_read_calls,
                    rows_written=rows_written,
                    analyzed_url_count=analyzed_url_count,
                    expected_url_count=expected_url_count,
                    failed=True,
                )

            if (
                finished
                and claimed_row_changes > 0
                and total_writes == 0
                and sheet_read_calls > 0
            ):
                final_status = "error"
                verification_error_msg = (
                    "Task summary claims spreadsheet row changes, but no successful "
                    "spreadsheet write tool calls were executed"
                )
                summary = self._append_verification_note(
                    summary,
                    total_writes=total_writes,
                    verified_writes=verified_writes,
                    pending_writes=pending_writes,
                    read_calls=sheet_read_calls,
                    claimed_row_changes=claimed_row_changes,
                    rows_written=rows_written,
                    analyzed_url_count=analyzed_url_count,
                    expected_url_count=expected_url_count,
                    failed=True,
                )

            if (
                finished
                and expected_sheet_writes
                and total_writes == 0
                and sheet_read_calls > 0
            ):
                final_status = "error"
                verification_error_msg = (
                    "Task prompt requires spreadsheet write operations, but no "
                    "successful spreadsheet write tool calls were executed"
                )
                summary = self._append_verification_note(
                    summary,
                    total_writes=total_writes,
                    verified_writes=verified_writes,
                    pending_writes=pending_writes,
                    read_calls=sheet_read_calls,
                    claimed_row_changes=claimed_row_changes,
                    rows_written=rows_written,
                    analyzed_url_count=analyzed_url_count,
                    expected_url_count=expected_url_count,
                    failed=True,
                )

            if (
                verification_error_msg is None
                and finished
                and expected_url_count > 0
                and analyzed_url_count >= expected_url_count
                and rows_written < expected_url_count
            ):
                final_status = "error"
                verification_error_msg = (
                    f"Task analyzed {analyzed_url_count} URLs but only wrote "
                    f"{rows_written} spreadsheet rows (expected at least "
                    f"{expected_url_count})"
                )
                summary = self._append_verification_note(
                    summary,
                    total_writes=total_writes,
                    verified_writes=verified_writes,
                    pending_writes=pending_writes,
                    read_calls=sheet_read_calls,
                    claimed_row_changes=claimed_row_changes,
                    rows_written=rows_written,
                    analyzed_url_count=analyzed_url_count,
                    expected_url_count=expected_url_count,
                    failed=True,
                )

            checkpoint = dict(state.get("checkpoint") or {})
            verification_retry_count = int(
                checkpoint.get("verification_retry_count", 0)
            )
            is_pagespeed_sheet_workflow = (
                self._task_looks_like_pagespeed_sheet_workflow(task.get("prompt"))
            )
            should_retry_for_verification = (
                finished
                and final_status == "error"
                and verification_error_msg is not None
                and self._is_verification_error_retryable(verification_error_msg)
                and not is_pagespeed_sheet_workflow
                and preset["continuation_enabled"]
                and state["total_runtime_ms"]
                < preset["max_total_runtime_seconds"] * 1000
                and verification_retry_count < 2
            )

            if should_retry_for_verification:
                checkpoint["verification_retry_count"] = verification_retry_count + 1
                state["checkpoint"] = checkpoint
                state_messages = list(state.get("messages") or [])
                state_messages.append(
                    {
                        "role": "system",
                        "content": self._build_verification_retry_instruction(
                            total_writes=total_writes,
                            verified_writes=verified_writes,
                            pending_writes=pending_writes,
                            rows_written=rows_written,
                            analyzed_url_count=analyzed_url_count,
                            expected_url_count=expected_url_count,
                        ),
                    }
                )
                state["messages"] = state_messages

                await self._save_execution_state(execution_id, task_id, user_id, state)

                async with get_db_session() as db:
                    await db.execute(
                        text(
                            """
                            UPDATE task_executions
                            SET slice_count = slice_count + 1,
                                continuation_count = continuation_count + 1,
                                tool_calls = :tc,
                                iterations = :iters,
                                duration_ms = :dur
                            WHERE id = :eid
                        """
                        ),
                        {
                            "eid": execution_id,
                            "tc": state["total_tool_calls"],
                            "iters": state["total_iterations"],
                            "dur": state["total_runtime_ms"],
                        },
                    )

                await self._release_task(task, manual=manual, continuation=True)
                released = True
                logger.warning(
                    "[TASK_EXEC] Verification guard failed for task %s; "
                    "queued continuation retry %s/2",
                    task_id,
                    checkpoint["verification_retry_count"],
                )
                return

            should_use_pagespeed_fallback = (
                is_pagespeed_sheet_workflow
                and final_status in {"error", "timeout"}
                and (
                    verification_error_msg is not None
                    or max_runtime_reached
                    or slice_status == "timeout"
                )
            )

            if should_use_pagespeed_fallback:
                fallback_result = await self._run_pagespeed_sheet_fallback(
                    prompt=task.get("prompt") or "",
                    user_id=user_id,
                    connection_id=(task.get("metadata") or {}).get("connection_id"),
                )
                if fallback_result.get("success"):
                    final_status = "ok"
                    verification_error_msg = None
                    fallback_summary = fallback_result.get("content")
                    if isinstance(fallback_summary, str) and fallback_summary.strip():
                        summary = fallback_summary.strip()[:4000]
                    else:
                        summary = (summary or "Task completed").strip()[:4000]

            # Update execution row with final counts
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE task_executions
                        SET slice_count = slice_count + 1,
                            max_runtime_reached = :mrr
                        WHERE id = :eid
                    """),
                    {"eid": execution_id, "mrr": max_runtime_reached},
                )

            await self._complete_execution(
                execution_id,
                final_status,
                summary=summary,
                error=verification_error_msg,
                duration_ms=total_duration_ms,
                tool_calls=state["total_tool_calls"],
                iterations=state["total_iterations"],
            )

            # Clear continuation state
            await self._clear_execution_state(execution_id)

            if finished and final_status == "ok":
                await self._update_task_success(task, summary or "Task completed")
                if task.get("notify_on_success"):
                    await self._notify_success(
                        task, summary or "Task completed", execution_id
                    )
            elif final_status == "error":
                error_msg = (
                    verification_error_msg
                    or "Task did not finish and continuation is not enabled"
                )
                await self._update_task_failure(task, error_msg)
                if task.get("notify_on_failure"):
                    await self._notify_failure(task, error_msg, execution_id)
            elif max_runtime_reached:
                error_msg = f"Max runtime ({preset['max_total_runtime_seconds']}s) reached after {slice_index + 1} slices"
                await self._update_task_failure(task, error_msg)
                if task.get("notify_on_failure"):
                    await self._notify_failure(task, error_msg, execution_id)
            elif slice_status == "timeout":
                error_msg = (
                    f"Execution timed out after {preset['attempt_timeout_seconds']}s"
                )
                await self._update_task_failure(task, error_msg)
                if task.get("notify_on_failure"):
                    await self._notify_failure(task, error_msg, execution_id)

            logger.info(
                f"[TASK_EXEC] Task {task_id} completed (status={final_status}, "
                f"duration={total_duration_ms}ms, tools={state['total_tool_calls']}, "
                f"iterations={state['total_iterations']}, slices={slice_index + 1})"
            )

        except TaskCancelled:
            duration_ms = int(
                (datetime.now(timezone.utc) - started_at).total_seconds() * 1000
            )
            try:
                await self._complete_execution(
                    execution_id,
                    "cancelled",
                    summary="Execution stopped by user",
                    duration_ms=duration_ms,
                )
                await self._clear_execution_state(execution_id)
                await self._update_task_cancelled(task)
            except Exception:
                logger.exception(
                    f"[TASK_EXEC] Error during cancellation handling for task {task_id}"
                )
            logger.info(f"[TASK_EXEC] Task {task_id} cancelled by user")

        except Exception as e:
            duration_ms = int(
                (datetime.now(timezone.utc) - started_at).total_seconds() * 1000
            )
            error_msg = f"{type(e).__name__}: {e}"

            try:
                await self._complete_execution(
                    execution_id,
                    "error",
                    error=error_msg,
                    duration_ms=duration_ms,
                )
                await self._clear_execution_state(execution_id)
                await self._update_task_failure(task, error_msg)
                if task.get("notify_on_failure"):
                    await self._notify_failure(task, error_msg, execution_id)
            except Exception:
                logger.exception(
                    f"[TASK_EXEC] Error during failure handling for task {task_id}"
                )

            logger.error(f"[TASK_EXEC] Task {task_id} failed: {error_msg}")

        finally:
            # Cancel heartbeat
            if heartbeat_task and not heartbeat_task.done():
                heartbeat_task.cancel()
                try:
                    await heartbeat_task
                except asyncio.CancelledError:
                    pass

            # Release task (terminal path — skip if continuation already released)
            if not released:
                await self._release_task(task, manual=manual)

    # ── Heartbeat ──

    async def _heartbeat_loop(self, task_id, cancel_event: asyncio.Event):
        """Refresh lease_expires_at periodically to prevent stale lease recovery.

        Also checks cancellation_requested_at and signals cancel_event if set.
        """
        while True:
            await asyncio.sleep(self._heartbeat_interval)
            try:
                async with get_db_session() as db:
                    result = await db.execute(
                        text("""
                            UPDATE scheduled_tasks
                            SET lease_expires_at = NOW() + make_interval(secs => :lease),
                                lease_heartbeat_at = NOW()
                            WHERE id = :id AND is_running = TRUE
                            RETURNING cancellation_requested_at
                        """),
                        {"id": task_id, "lease": self._lease_seconds},
                    )
                    row = result.mappings().first()
                    if row and row["cancellation_requested_at"] is not None:
                        logger.info(
                            f"[TASK_EXEC] Cancellation detected via heartbeat for task {task_id}"
                        )
                        cancel_event.set()
            except Exception:
                logger.warning(f"[TASK_EXEC] Heartbeat failed for task {task_id}")

    # ── Coordinator slice ──

    async def _run_coordinator_slice(
        self,
        prompt: str,
        tool_allowlist: Optional[list[str]],
        max_iterations: int,
        user_id: str,
        state: dict,
        cancel_event: Optional[asyncio.Event] = None,
    ) -> dict:
        """Execute a non-streaming ReAct loop slice.

        If state["messages"] is non-empty, resumes from that transcript.
        Otherwise initializes with system prompt + user prompt.

        Returns:
            finished: bool — True if coordinator produced final answer
            content: str — final text
            messages: list — updated message list
            tool_calls: int — this slice's tool call count
            iterations: int — this slice's iteration count
            total_tool_calls: int — cumulative
            total_iterations: int — cumulative
        """
        from app.services.llm_service import get_llm_service
        from app.services.coordinator_prompts import build_system_prompt
        from app.routers.chat import initialize_tools_cache, execute_tool_call

        llm = get_llm_service()

        # Load tools (filtered by allowlist if set)
        all_tools = await initialize_tools_cache() or []
        if tool_allowlist:
            tools = [t for t in all_tools if t["function"]["name"] in tool_allowlist]
        else:
            tools = list(all_tools)

        # Initialize or resume messages
        messages = state["messages"]
        if not messages:
            system_prompt = build_system_prompt()
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ]

        slice_tool_calls = 0
        slice_iterations = 0
        content = ""
        verification_checkpoint = (state.get("checkpoint") or {}).get(
            "sheet_write_verification"
        ) or {}
        pending_sheet_writes = int(verification_checkpoint.get("pending_writes", 0))
        verified_sheet_writes = int(verification_checkpoint.get("verified_writes", 0))
        total_sheet_writes = int(verification_checkpoint.get("total_writes", 0))
        sheet_read_calls = int(verification_checkpoint.get("read_calls", 0))
        total_sheet_rows_written = int(verification_checkpoint.get("rows_written", 0))
        analyzed_pagespeed_urls = set(
            verification_checkpoint.get("analyzed_pagespeed_urls", [])
        )

        for _ in range(max_iterations):
            # Cancellation checkpoint — before each LLM call
            if cancel_event and cancel_event.is_set():
                raise TaskCancelled(
                    f"Cancellation detected before iteration {slice_iterations + 1}"
                )

            slice_iterations += 1

            response = await llm.get_completion(
                messages=messages,
                tools=tools if tools else None,
                tool_choice="auto" if tools else None,
            )

            content = response.get("content") or ""
            tool_calls = response.get("tool_calls")

            if not tool_calls:
                # No more tool calls — finished
                break

            # Append assistant message with tool calls
            assistant_msg = {"role": "assistant", "content": content}
            tc_list = []
            for tc in tool_calls:
                tc_list.append(
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                )
            assistant_msg["tool_calls"] = tc_list
            messages.append(assistant_msg)

            parsed_calls = []
            for tc in tool_calls:
                try:
                    args = (
                        json.loads(tc.function.arguments)
                        if isinstance(tc.function.arguments, str)
                        else tc.function.arguments
                    )
                except (json.JSONDecodeError, TypeError):
                    args = {}
                parsed_calls.append((tc, args if isinstance(args, dict) else {}))

            async def _execute_single_tool_call(tool_call, tool_args):
                tool_name = tool_call.function.name
                result = None
                try:
                    result = await execute_tool_call(
                        function_name=tool_name,
                        arguments=tool_args,
                        user_query=prompt,
                        user_id=user_id,
                        source="task_executor",
                    )
                    result_content = (
                        result.get("content", str(result))
                        if isinstance(result, dict)
                        else str(result)
                    )
                except Exception as e:
                    result_content = f"Tool error: {type(e).__name__}: {e}"

                tool_succeeded = not result_content.startswith("Tool error:")
                if tool_succeeded and isinstance(result, dict):
                    if result.get("success") is False:
                        tool_succeeded = False
                    else:
                        nested_success = self._extract_nested_success_flag(
                            result.get("content")
                        )
                        if nested_success is False:
                            tool_succeeded = False

                return {
                    "tool_call_id": tool_call.id,
                    "tool_name": tool_name,
                    "args": tool_args,
                    "result": result if isinstance(result, dict) else None,
                    "result_content": result_content,
                    "tool_succeeded": tool_succeeded,
                }

            tool_names = [tc.function.name for tc, _ in parsed_calls]
            run_parallel = self._should_run_tool_calls_in_parallel(tool_names)

            if run_parallel:
                if cancel_event and cancel_event.is_set():
                    raise TaskCancelled(
                        "Cancellation detected before parallel tool batch"
                    )
                tool_outcomes = await asyncio.gather(
                    *[_execute_single_tool_call(tc, args) for tc, args in parsed_calls]
                )
            else:
                tool_outcomes = []
                for tc, args in parsed_calls:
                    if cancel_event and cancel_event.is_set():
                        raise TaskCancelled(
                            f"Cancellation detected before tool call {tc.function.name}"
                        )
                    tool_outcomes.append(await _execute_single_tool_call(tc, args))

            for outcome in tool_outcomes:
                tool_name = outcome["tool_name"]
                result = outcome["result"]
                tool_succeeded = outcome["tool_succeeded"]
                args = outcome["args"]

                if tool_succeeded and tool_name in SHEETS_WRITE_TOOLS:
                    total_sheet_writes += 1
                    pending_sheet_writes += 1
                    total_sheet_rows_written += self._extract_sheet_rows_written(
                        result=result,
                        arguments=args,
                    )
                elif tool_succeeded and tool_name in SHEETS_VERIFY_TOOLS:
                    sheet_read_calls += 1
                    if pending_sheet_writes > 0:
                        verified_sheet_writes += pending_sheet_writes
                        pending_sheet_writes = 0

                if (
                    tool_succeeded
                    and tool_name == "gcloud_pagespeed_compare_mobile_desktop"
                ):
                    analyzed_url = self._extract_pagespeed_url(args)
                    if analyzed_url:
                        analyzed_pagespeed_urls.add(analyzed_url)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": outcome["tool_call_id"],
                        "content": outcome["result_content"][
                            :10000
                        ],  # Truncate large results
                    }
                )
                slice_tool_calls += 1
        else:
            # Exhausted max_iterations — yielded (not finished)
            return {
                "finished": False,
                "content": content,
                "messages": messages,
                "tool_calls": slice_tool_calls,
                "iterations": slice_iterations,
                "total_tool_calls": state["total_tool_calls"] + slice_tool_calls,
                "total_iterations": state["total_iterations"] + slice_iterations,
                "sheet_write_verification": {
                    "pending_writes": pending_sheet_writes,
                    "verified_writes": verified_sheet_writes,
                    "total_writes": total_sheet_writes,
                    "read_calls": sheet_read_calls,
                    "rows_written": total_sheet_rows_written,
                    "analyzed_pagespeed_urls": sorted(analyzed_pagespeed_urls),
                    "analyzed_url_count": len(analyzed_pagespeed_urls),
                },
            }

        return {
            "finished": True,
            "content": content,
            "messages": messages,
            "tool_calls": slice_tool_calls,
            "iterations": slice_iterations,
            "total_tool_calls": state["total_tool_calls"] + slice_tool_calls,
            "total_iterations": state["total_iterations"] + slice_iterations,
            "sheet_write_verification": {
                "pending_writes": pending_sheet_writes,
                "verified_writes": verified_sheet_writes,
                "total_writes": total_sheet_writes,
                "read_calls": sheet_read_calls,
                "rows_written": total_sheet_rows_written,
                "analyzed_pagespeed_urls": sorted(analyzed_pagespeed_urls),
                "analyzed_url_count": len(analyzed_pagespeed_urls),
            },
        }

    # ── State persistence ──

    async def _save_execution_state(self, execution_id, task_id, user_id, state: dict):
        """Prune messages then UPSERT into task_execution_state."""
        pruned_messages = self._prune_state_messages(state["messages"])

        async with get_db_session() as db:
            await db.execute(
                text("""
                    INSERT INTO task_execution_state
                        (execution_id, task_id, user_id, messages, next_iteration,
                         total_tool_calls, total_iterations, total_runtime_ms, checkpoint, updated_at)
                    VALUES
                        (:eid, :tid, :uid, CAST(:messages AS jsonb), :next_iter,
                         :ttc, :ti, :trm, CAST(:checkpoint AS jsonb), NOW())
                    ON CONFLICT (execution_id) DO UPDATE SET
                        messages = CAST(:messages AS jsonb),
                        next_iteration = :next_iter,
                        total_tool_calls = :ttc,
                        total_iterations = :ti,
                        total_runtime_ms = :trm,
                        checkpoint = CAST(:checkpoint AS jsonb),
                        updated_at = NOW()
                """),
                {
                    "eid": execution_id,
                    "tid": task_id,
                    "uid": user_id,
                    "messages": json.dumps(pruned_messages),
                    "next_iter": state.get("next_iteration", 0),
                    "ttc": state["total_tool_calls"],
                    "ti": state["total_iterations"],
                    "trm": state["total_runtime_ms"],
                    "checkpoint": json.dumps(state.get("checkpoint", {})),
                },
            )

    async def _load_execution_state(self, execution_id) -> Optional[dict]:
        """Load state from task_execution_state, or None if not found."""
        async with get_db_session() as db:
            result = await db.execute(
                text("SELECT * FROM task_execution_state WHERE execution_id = :eid"),
                {"eid": execution_id},
            )
            row = result.mappings().first()
            if not row:
                return None

            return {
                "messages": row["messages"] or [],
                "next_iteration": row["next_iteration"],
                "total_tool_calls": row["total_tool_calls"],
                "total_iterations": row["total_iterations"],
                "total_runtime_ms": row["total_runtime_ms"],
                "checkpoint": row.get("checkpoint", {}),
            }

    async def _clear_execution_state(self, execution_id):
        """Delete state for completed execution."""
        try:
            async with get_db_session() as db:
                await db.execute(
                    text("DELETE FROM task_execution_state WHERE execution_id = :eid"),
                    {"eid": execution_id},
                )
        except Exception:
            logger.warning(
                f"[TASK_EXEC] Failed to clear execution state for {execution_id}"
            )

    async def _record_slice(
        self,
        execution_id,
        task_id,
        user_id,
        slice_index: int,
        status: str,
        summary: Optional[str] = None,
        error: Optional[str] = None,
        tool_calls: int = 0,
        iterations: int = 0,
        duration_ms: int = 0,
    ):
        """Insert a slice record."""
        async with get_db_session() as db:
            await db.execute(
                text("""
                    INSERT INTO task_execution_slices
                        (execution_id, task_id, user_id, slice_index, status,
                         summary, error, tool_calls, iterations, duration_ms, completed_at)
                    VALUES
                        (:eid, :tid, :uid, :si, :status,
                         :summary, :error, :tc, :iters, :dur, NOW())
                """),
                {
                    "eid": execution_id,
                    "tid": task_id,
                    "uid": user_id,
                    "si": slice_index,
                    "status": status,
                    "summary": summary[:500] if summary else None,
                    "error": error[:2000] if error else None,
                    "tc": tool_calls,
                    "iters": iterations,
                    "dur": duration_ms,
                },
            )

    def _prune_state_messages(
        self,
        messages: list,
        max_messages: int = 100,
        max_bytes: int = 2_000_000,
    ) -> list:
        """Trim oldest non-system messages and truncate tool results to keep state bounded."""
        if not messages:
            return messages

        # Preserve system prompt (first message if system)
        system_msgs = []
        other_msgs = []
        for msg in messages:
            if msg.get("role") == "system" and not system_msgs:
                system_msgs.append(msg)
            else:
                other_msgs.append(msg)

        # Keep last max_messages non-system messages
        if len(other_msgs) > max_messages:
            other_msgs = other_msgs[-max_messages:]

        result = system_msgs + other_msgs

        # Check serialized size and progressively truncate tool results
        for attempt in range(5):
            serialized = json.dumps(result)
            if len(serialized.encode("utf-8")) <= max_bytes:
                break

            # Find longest tool result and halve it
            max_len = 0
            max_idx = -1
            for i, msg in enumerate(result):
                if msg.get("role") == "tool":
                    content_len = len(msg.get("content", ""))
                    if content_len > max_len:
                        max_len = content_len
                        max_idx = i

            if max_idx >= 0 and max_len > 100:
                result[max_idx]["content"] = result[max_idx]["content"][: max_len // 2]
            else:
                break

        return result

    # ── Helpers (mostly unchanged from V1) ──

    def _extract_summary(self, result: dict) -> str:
        """Extract a brief summary from the coordinator result."""
        content = result.get("content", "")
        if not content:
            return "Task completed (no output)"
        return content[:500]

    def _append_verification_note(
        self,
        summary: Optional[str],
        total_writes: int,
        verified_writes: int,
        pending_writes: int,
        read_calls: int = 0,
        claimed_row_changes: int = 0,
        rows_written: int = 0,
        analyzed_url_count: int = 0,
        expected_url_count: int = 0,
        failed: bool = False,
    ) -> str:
        """Append deterministic spreadsheet verification evidence to summary."""
        base = (summary or "Task completed (no output)").strip()
        note = (
            "Verification: "
            f"spreadsheet writes={total_writes}, "
            f"verified={verified_writes}, "
            f"pending={pending_writes}, "
            f"reads={read_calls}, "
            f"claimed_changes={claimed_row_changes}"
        )
        if rows_written > 0:
            note += f", rows_written={rows_written}"
        if expected_url_count > 0 or analyzed_url_count > 0:
            note += (
                f", url_expected={expected_url_count}, "
                f"url_analyzed={analyzed_url_count}"
            )
        if failed:
            note += " (FAILED)"

        if note in base:
            return base

        return f"{base}\n\n{note}"

    def _extract_claimed_sheet_row_changes(self, summary: Optional[str]) -> int:
        """Best-effort parse of claimed row additions/updates from summary text."""
        if not summary:
            return 0

        total = 0
        for line in summary.splitlines():
            lower = line.lower()
            if "high" not in lower and "medium" not in lower and "low" not in lower:
                continue

            match = re.search(r"\((\d+)\)", line)
            if not match:
                match = re.search(r":\s*(\d+)\b", line)
            if match:
                total += int(match.group(1))

        return total

    def _extract_nested_success_flag(self, content) -> Optional[bool]:
        """Parse embedded JSON content and return nested success when present."""
        parsed = self._extract_embedded_json(content)
        if isinstance(parsed, dict) and isinstance(parsed.get("success"), bool):
            return parsed["success"]
        return None

    def _extract_embedded_json(self, content) -> Optional[dict]:
        """Best-effort parse for JSON wrapped in markdown/result envelopes."""
        if not isinstance(content, str):
            return None

        text_content = content.strip()
        if not text_content:
            return None

        candidates: list[str] = [text_content]

        fenced_matches = re.findall(
            r"```(?:json)?\s*(.*?)```", text_content, flags=re.IGNORECASE | re.DOTALL
        )
        candidates.extend(match.strip() for match in fenced_matches if match.strip())

        first_brace = text_content.find("{")
        last_brace = text_content.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            candidates.append(text_content[first_brace : last_brace + 1])

        for candidate in candidates:
            try:
                parsed = json.loads(candidate)
            except (json.JSONDecodeError, TypeError):
                continue
            if isinstance(parsed, dict):
                return parsed

        return None

    def _task_requires_sheet_writes(self, prompt: Optional[str]) -> bool:
        """Heuristic for tasks that explicitly require spreadsheet mutations."""
        if not prompt:
            return False

        prompt_lower = prompt.lower()
        keywords = (
            "upsert",
            "append a new row",
            "append a row",
            "populate columns",
            "update metrics",
            "write to sheet",
            "insert row",
        )
        return any(keyword in prompt_lower for keyword in keywords)

    def _should_run_tool_calls_in_parallel(self, tool_names: list[str]) -> bool:
        """Allow parallel execution only for explicitly safe read-only tools."""
        if len(tool_names) < 2:
            return False
        return all(name in PARALLEL_SAFE_TOOLS for name in tool_names)

    def _extract_sheet_rows_written(
        self, result: Optional[dict], arguments: dict
    ) -> int:
        """Infer how many spreadsheet rows were mutated by a write tool call."""
        if isinstance(result, dict):
            updated_rows = result.get("updated_rows")
            if isinstance(updated_rows, int) and updated_rows > 0:
                return updated_rows

            nested = self._extract_embedded_json(result.get("content"))
            if isinstance(nested, dict):
                nested_rows = nested.get("updated_rows")
                if isinstance(nested_rows, int) and nested_rows > 0:
                    return nested_rows

        values = arguments.get("values") if isinstance(arguments, dict) else None
        if isinstance(values, list) and values:
            return len(values)

        return 1

    def _extract_pagespeed_url(self, arguments: dict) -> Optional[str]:
        """Extract URL from PageSpeed tool args."""
        if not isinstance(arguments, dict):
            return None

        url = arguments.get("url")
        if not isinstance(url, str):
            return None

        normalized = url.strip().rstrip(",.")
        if normalized.startswith("http://") or normalized.startswith("https://"):
            return normalized
        return None

    def _extract_expected_url_count(self, prompt: Optional[str]) -> int:
        """Infer expected URL count for PageSpeed workflows from prompt text."""
        if not prompt:
            return 0

        prompt_lower = prompt.lower()
        if "pagespeed" not in prompt_lower and "once per url" not in prompt_lower:
            return 0

        urls = re.findall(r"https?://[^\s)\]]+", prompt)
        deduped_urls = []
        seen = set()
        for url in urls:
            normalized = url.strip().rstrip(".,")
            if not normalized or normalized in seen:
                continue
            deduped_urls.append(normalized)
            seen.add(normalized)

        return len(deduped_urls)

    def _is_verification_error_retryable(self, error_msg: str) -> bool:
        """Return True for verification-guard failures that can be auto-corrected."""
        lowered = (error_msg or "").lower()
        return "spreadsheet" in lowered

    def _build_verification_retry_instruction(
        self,
        total_writes: int,
        verified_writes: int,
        pending_writes: int,
        rows_written: int,
        analyzed_url_count: int,
        expected_url_count: int,
    ) -> str:
        """Construct a targeted correction message for continuation retries."""
        return (
            "Verification guard failed on your previous completion. Continue the SAME task "
            "and fix spreadsheet execution before giving a final summary.\n\n"
            "Observed state:\n"
            f"- spreadsheet writes: {total_writes}\n"
            f"- verified writes: {verified_writes}\n"
            f"- pending writes: {pending_writes}\n"
            f"- rows written: {rows_written}\n"
            f"- URLs analyzed: {analyzed_url_count}/{expected_url_count}\n\n"
            "Required now:\n"
            "1) Execute missing Sheets write/upsert tool calls for every analyzed URL.\n"
            "2) Execute read-back verification for the written ranges.\n"
            "3) Only after successful verification, produce the final response."
        )

    def _task_looks_like_pagespeed_sheet_workflow(self, prompt: Optional[str]) -> bool:
        """Detect PageSpeed->Sheets workflows eligible for deterministic fallback."""
        if not prompt:
            return False

        lowered = prompt.lower()
        has_pagespeed = "pagespeed" in lowered
        has_api = "google api" in lowered or "apis only" in lowered
        has_sheet_target = "sheet" in lowered or "spreadsheet" in lowered
        return has_pagespeed and has_api and has_sheet_target

    async def _run_pagespeed_sheet_fallback(
        self,
        prompt: str,
        user_id: str,
        connection_id: Optional[str] = None,
    ) -> dict:
        """Run deterministic PageSpeed->Sheets fallback after repeated AI failures."""
        try:
            from app.mcp.tools.browser_control import (
                run_pagespeed_sheets_backend_workflow,
            )

            return await run_pagespeed_sheets_backend_workflow(
                task=prompt,
                user_id=user_id,
                connection_id=connection_id,
            )
        except Exception as exc:
            logger.exception("[TASK_EXEC] PageSpeed fallback failed")
            return {
                "success": False,
                "content": f"Fallback failed: {type(exc).__name__}: {exc}",
            }

    async def _complete_execution(
        self,
        execution_id,
        status: str,
        summary: Optional[str] = None,
        error: Optional[str] = None,
        duration_ms: Optional[int] = None,
        tool_calls: int = 0,
        iterations: int = 0,
    ):
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE task_executions
                    SET status = :status,
                        summary = :summary,
                        error = :error,
                        duration_ms = :duration_ms,
                        tool_calls = :tool_calls,
                        iterations = :iterations,
                        completed_at = NOW()
                    WHERE id = :id
                """),
                {
                    "id": execution_id,
                    "status": status,
                    "summary": summary,
                    "error": error,
                    "duration_ms": duration_ms,
                    "tool_calls": tool_calls,
                    "iterations": iterations,
                },
            )

    async def _update_task_success(self, task: dict, summary: str):
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE scheduled_tasks
                    SET last_run_at = NOW(),
                        last_run_status = 'ok',
                        last_run_summary = :summary,
                        last_error = NULL,
                        consecutive_errors = 0,
                        updated_at = NOW()
                    WHERE id = :id
                """),
                {"id": task["id"], "summary": summary[:1000] if summary else None},
            )

    async def _update_task_failure(self, task: dict, error_msg: str):
        consecutive = (task.get("consecutive_errors") or 0) + 1
        new_status = "failed" if consecutive >= 3 else task.get("status", "active")

        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE scheduled_tasks
                    SET last_run_at = NOW(),
                        last_run_status = 'error',
                        last_error = :error,
                        error_count = error_count + 1,
                        consecutive_errors = :consecutive,
                        status = :new_status,
                        updated_at = NOW()
                    WHERE id = :id
                """),
                {
                    "id": task["id"],
                    "error": error_msg[:2000],
                    "consecutive": consecutive,
                    "new_status": new_status,
                },
            )

        if consecutive >= 3:
            logger.warning(
                f"[TASK_EXEC] Task {task['id']} auto-disabled after {consecutive} consecutive failures"
            )

    async def _update_task_cancelled(self, task: dict):
        """Update task after user cancellation. Does NOT increment errors."""
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE scheduled_tasks
                    SET last_run_at = NOW(),
                        last_run_status = 'cancelled',
                        last_run_summary = 'Stopped by user',
                        cancellation_requested_at = NULL,
                        updated_at = NOW()
                    WHERE id = :id
                """),
                {"id": task["id"]},
            )

    async def _release_task(
        self, task: dict, manual: bool = False, continuation: bool = False
    ):
        """Release the is_running lock and schedule next run.

        When continuation=True:
        - Clear running state but set next_run_at=NOW() for immediate re-queue
        - Do NOT increment run_count (reserved for final completion)
        - Do NOT call compute_next_run

        IMPORTANT: reads current DB state to avoid overwriting status changes
        made by _update_task_failure (e.g. auto-disable after 3 failures).
        """
        from app.routers.scheduled_tasks import compute_next_run

        if continuation:
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE scheduled_tasks
                        SET is_running = FALSE,
                            running_worker_id = NULL,
                            lease_expires_at = NULL,
                            next_run_at = NOW(),
                            updated_at = NOW()
                        WHERE id = :id
                    """),
                    {"id": task["id"]},
                )
            return

        # Terminal release: clear running state + current_execution_id
        if manual:
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE scheduled_tasks
                        SET is_running = FALSE,
                            current_execution_id = NULL,
                            running_worker_id = NULL,
                            lease_expires_at = NULL,
                            cancellation_requested_at = NULL,
                            run_count = run_count + 1,
                            updated_at = NOW()
                        WHERE id = :id
                    """),
                    {"id": task["id"]},
                )
            return

        # Read current DB state (not the stale task snapshot) to respect
        # status changes made by _update_task_failure / _update_task_success
        async with get_db_session() as db:
            result = await db.execute(
                text("SELECT * FROM scheduled_tasks WHERE id = :id"),
                {"id": task["id"]},
            )
            current_row = result.mappings().first()
            if not current_row:
                return

            current = dict(current_row)
            current_status = current["status"]
            mode = current.get("schedule_mode", "once")

            # If already auto-disabled (failed) or completed, don't override
            if current_status in ("failed", "completed"):
                await db.execute(
                    text("""
                        UPDATE scheduled_tasks
                        SET is_running = FALSE,
                            current_execution_id = NULL,
                            running_worker_id = NULL,
                            lease_expires_at = NULL,
                            cancellation_requested_at = NULL,
                            run_count = run_count + 1,
                            updated_at = NOW()
                        WHERE id = :id
                    """),
                    {"id": task["id"]},
                )
                return

            # Compute next run from current DB state
            next_run = compute_next_run(current)
            new_status = current_status

            # Mark completed for terminal one-off tasks
            if mode == "once" and current.get("last_run_status") in ("ok", "cancelled"):
                new_status = "completed"
                next_run = None

            await db.execute(
                text("""
                    UPDATE scheduled_tasks
                    SET is_running = FALSE,
                        current_execution_id = NULL,
                        running_worker_id = NULL,
                        lease_expires_at = NULL,
                        cancellation_requested_at = NULL,
                        next_run_at = :next_run,
                        status = :status,
                        run_count = run_count + 1,
                        updated_at = NOW()
                    WHERE id = :id
                """),
                {
                    "id": task["id"],
                    "next_run": next_run,
                    "status": new_status,
                },
            )

    async def _notify_success(self, task: dict, summary: str, execution_id):
        try:
            if not settings.notification_orchestrator_enabled:
                return

            from app.services.notification_orchestrator import NotificationOrchestrator

            orchestrator = NotificationOrchestrator.get_instance()
            await orchestrator.dispatch(
                user_id=task["user_id"],
                title=task["name"],
                body=(summary or "Task completed successfully")[:200],
                event_type="task_success",
                priority="normal",
                payload={
                    "extra_payload": {
                        "notification_type": "task_success",
                        "task_id": str(task["id"]),
                        "task_name": task["name"],
                    }
                },
            )

            # Mark notification sent
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE task_executions
                        SET notification_sent = TRUE, notification_type = 'success'
                        WHERE id = :id
                    """),
                    {"id": execution_id},
                )
        except Exception:
            logger.exception(
                f"[TASK_EXEC] Failed to send success notification for task {task['id']}"
            )

    async def _notify_failure(self, task: dict, error_msg: str, execution_id):
        try:
            if not settings.notification_orchestrator_enabled:
                return

            consecutive = (task.get("consecutive_errors") or 0) + 1
            if consecutive >= 3:
                title = f"Task Disabled: {task['name']}"
                body = "Failed 3 times in a row. Paused automatically."
                priority = "high"
            else:
                title = f"Task Failed: {task['name']}"
                body = (error_msg or "Unknown error")[:200]
                priority = "normal"

            from app.services.notification_orchestrator import NotificationOrchestrator

            orchestrator = NotificationOrchestrator.get_instance()
            await orchestrator.dispatch(
                user_id=task["user_id"],
                title=title,
                body=body,
                event_type="task_failure",
                priority=priority,
                payload={
                    "extra_payload": {
                        "notification_type": "task_failure",
                        "task_id": str(task["id"]),
                        "task_name": task["name"],
                    }
                },
            )

            # Mark notification sent
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE task_executions
                        SET notification_sent = TRUE, notification_type = 'failure'
                        WHERE id = :id
                    """),
                    {"id": execution_id},
                )
        except Exception:
            logger.exception(
                f"[TASK_EXEC] Failed to send failure notification for task {task['id']}"
            )

    async def _maybe_run_maintenance(self):
        """Prune old executions, slices, and orphaned state."""
        now = time.time()
        if (now - self._last_maintenance) < self.MAINTENANCE_INTERVAL:
            return

        self._last_maintenance = now
        try:
            async with get_db_session() as db:
                # Prune task_executions older than 90 days
                result = await db.execute(
                    text("""
                        DELETE FROM task_executions
                        WHERE created_at < NOW() - INTERVAL '90 days'
                    """)
                )
                if result.rowcount and result.rowcount > 0:
                    logger.info(
                        f"[TASK_EXEC] Maintenance: pruned {result.rowcount} executions older than 90 days"
                    )

                # Prune task_execution_slices older than 90 days
                result = await db.execute(
                    text("""
                        DELETE FROM task_execution_slices
                        WHERE created_at < NOW() - INTERVAL '90 days'
                    """)
                )
                if result.rowcount and result.rowcount > 0:
                    logger.info(
                        f"[TASK_EXEC] Maintenance: pruned {result.rowcount} slices older than 90 days"
                    )

                # Prune task_execution_state older than 7 days
                result = await db.execute(
                    text("""
                        DELETE FROM task_execution_state
                        WHERE updated_at < NOW() - INTERVAL '7 days'
                    """)
                )
                if result.rowcount and result.rowcount > 0:
                    logger.info(
                        f"[TASK_EXEC] Maintenance: pruned {result.rowcount} orphaned state rows"
                    )

                # Clean orphaned state (execution already completed)
                result = await db.execute(
                    text("""
                        DELETE FROM task_execution_state
                        WHERE execution_id IN (
                            SELECT tes.execution_id
                            FROM task_execution_state tes
                            JOIN task_executions te ON te.id = tes.execution_id
                            WHERE te.status != 'running'
                        )
                    """)
                )
                if result.rowcount and result.rowcount > 0:
                    logger.info(
                        f"[TASK_EXEC] Maintenance: cleaned {result.rowcount} orphaned state rows"
                    )
        except Exception:
            logger.exception("[TASK_EXEC] Maintenance task failed")


async def main():
    """Standalone entry point for dedicated-process mode."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    executor = TaskExecutor()
    logger.info("[TASK_EXEC] Starting in dedicated-process mode")
    executor._running = True
    try:
        await executor._poll_loop()
    except KeyboardInterrupt:
        logger.info("[TASK_EXEC] Shutting down (keyboard interrupt)")
    finally:
        executor._running = False


if __name__ == "__main__":
    asyncio.run(main())
