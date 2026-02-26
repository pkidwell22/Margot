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
            logger.info(f"[TASK_EXEC] Task {task_id} has pending cancellation, skipping")
            # Only write execution terminal status if an execution row exists
            if is_continuation or pre_claimed_execution_id:
                await self._complete_execution(
                    execution_id, "cancelled",
                    summary="Execution stopped by user (detected at start)", duration_ms=0,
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
            heartbeat_task = asyncio.create_task(self._heartbeat_loop(task_id, cancel_event))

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
            summary = (
                self._extract_summary(slice_result)
                if slice_result.get("content")
                else None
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
                duration_ms=total_duration_ms,
                tool_calls=state["total_tool_calls"],
                iterations=state["total_iterations"],
            )

            # Clear continuation state
            await self._clear_execution_state(execution_id)

            if finished:
                await self._update_task_success(task, summary or "Task completed")
                if task.get("notify_on_success"):
                    await self._notify_success(
                        task, summary or "Task completed", execution_id
                    )
            elif final_status == "error":
                error_msg = "Task did not finish and continuation is not enabled"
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
                        logger.info(f"[TASK_EXEC] Cancellation detected via heartbeat for task {task_id}")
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

        for _ in range(max_iterations):
            # Cancellation checkpoint — before each LLM call
            if cancel_event and cancel_event.is_set():
                raise TaskCancelled(f"Cancellation detected before iteration {slice_iterations + 1}")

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

            # Execute each tool call
            for tc in tool_calls:
                # Cancellation checkpoint — before each tool call
                if cancel_event and cancel_event.is_set():
                    raise TaskCancelled(f"Cancellation detected before tool call {tc.function.name}")

                try:
                    args = (
                        json.loads(tc.function.arguments)
                        if isinstance(tc.function.arguments, str)
                        else tc.function.arguments
                    )
                except (json.JSONDecodeError, TypeError):
                    args = {}

                try:
                    result = await execute_tool_call(
                        function_name=tc.function.name,
                        arguments=args,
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

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": result_content[:10000],  # Truncate large results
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
            }

        return {
            "finished": True,
            "content": content,
            "messages": messages,
            "tool_calls": slice_tool_calls,
            "iterations": slice_iterations,
            "total_tool_calls": state["total_tool_calls"] + slice_tool_calls,
            "total_iterations": state["total_iterations"] + slice_iterations,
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
