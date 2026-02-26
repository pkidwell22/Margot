"""Task Executor Worker — polls scheduled_tasks and runs coordinator for due tasks.

Modeled on the ReminderWorker pattern. Runs as a co-located asyncio task in the
FastAPI lifespan.
"""

import asyncio
import logging
import os
import socket
import time
import uuid as _uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text

from app.database import get_db_session

logger = logging.getLogger(__name__)


class TaskExecutor:
    """Polls scheduled_tasks for due items, claims them with row-level locks,
    executes the coordinator with the task prompt, and records results."""

    POLL_INTERVAL_BUSY = 2.0     # seconds between polls when work was found
    POLL_INTERVAL_IDLE = 15.0    # seconds between polls when no work
    MAINTENANCE_INTERVAL = 86400  # 24 hours — prune old executions

    def __init__(self):
        from app.config import settings
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._last_maintenance: float = 0.0
        self._batch_size = getattr(settings, "task_executor_batch_size", 5)
        self._lease_seconds = getattr(settings, "task_executor_lease_seconds", 300)
        self._max_daily_executions = getattr(settings, "task_executor_max_daily_executions", 200)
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

    async def execute_task(self, task: dict, manual: bool = False):
        """Execute a single task. Called by the poll loop or manual trigger."""
        await self._execute_task(task, manual=manual)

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
        """Atomically claim a batch of due tasks using FOR UPDATE SKIP LOCKED."""
        async with get_db_session() as db:
            result = await db.execute(
                text("""
                    WITH claimable AS (
                        SELECT id
                        FROM scheduled_tasks
                        WHERE status = 'active'
                          AND is_running = FALSE
                          AND next_run_at <= NOW()
                        ORDER BY next_run_at ASC
                        LIMIT :batch_size
                        FOR UPDATE SKIP LOCKED
                    )
                    UPDATE scheduled_tasks st
                    SET is_running = TRUE, updated_at = NOW()
                    FROM claimable
                    WHERE st.id = claimable.id
                    RETURNING st.*
                """),
                {"batch_size": self._batch_size},
            )
            rows = result.mappings().all()
            if rows:
                logger.info(f"[TASK_EXEC] Claimed {len(rows)} tasks")
            return [dict(r) for r in rows]

    async def _execute_task(self, task: dict, manual: bool = False):
        """Run coordinator with task prompt, record execution, handle failures."""
        task_id = task["id"]
        user_id = task["user_id"]
        execution_id = _uuid.uuid4()
        started_at = datetime.now(timezone.utc)

        logger.info(
            f"[TASK_EXEC] Executing task {task_id} ({task['name']}) "
            f"{'[manual]' if manual else '[scheduled]'}"
        )

        try:
            # Check daily execution limit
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
                    logger.warning(f"[TASK_EXEC] Daily limit reached for user {user_id}, skipping task {task_id}")
                    await self._release_task(task, manual=manual)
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

            # Run coordinator
            timeout = task.get("timeout_seconds") or 120
            result = await asyncio.wait_for(
                self._run_coordinator(
                    prompt=task["prompt"],
                    tool_allowlist=task.get("tool_allowlist"),
                    max_iterations=task.get("max_iterations") or 10,
                    user_id=user_id,
                ),
                timeout=timeout,
            )

            # Success
            duration_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
            summary = self._extract_summary(result)
            tool_call_count = result.get("tool_calls", 0)
            iteration_count = result.get("iterations", 0)

            await self._complete_execution(
                execution_id, "ok", summary=summary, duration_ms=duration_ms,
                tool_calls=tool_call_count, iterations=iteration_count,
            )
            await self._update_task_success(task, summary)

            if task.get("notify_on_success"):
                await self._notify_success(task, summary, execution_id)

            logger.info(
                f"[TASK_EXEC] Task {task_id} completed successfully "
                f"(duration={duration_ms}ms, tools={tool_call_count}, iterations={iteration_count})"
            )

        except asyncio.TimeoutError:
            duration_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
            error_msg = f"Execution timed out after {task.get('timeout_seconds', 120)}s"
            await self._complete_execution(
                execution_id, "timeout", error=error_msg, duration_ms=duration_ms,
            )
            await self._update_task_failure(task, error_msg)

            if task.get("notify_on_failure"):
                await self._notify_failure(task, error_msg, execution_id)

            logger.warning(f"[TASK_EXEC] Task {task_id} timed out")

        except Exception as e:
            duration_ms = int((datetime.now(timezone.utc) - started_at).total_seconds() * 1000)
            error_msg = f"{type(e).__name__}: {e}"
            await self._complete_execution(
                execution_id, "error", error=error_msg, duration_ms=duration_ms,
            )
            await self._update_task_failure(task, error_msg)

            if task.get("notify_on_failure"):
                await self._notify_failure(task, error_msg, execution_id)

            logger.error(f"[TASK_EXEC] Task {task_id} failed: {error_msg}")

        finally:
            await self._release_task(task, manual=manual)

    async def _run_coordinator(
        self,
        prompt: str,
        tool_allowlist: Optional[list[str]],
        max_iterations: int,
        user_id: str,
    ) -> dict:
        """Execute a non-streaming ReAct loop with the task's prompt."""
        from app.services.llm_service import get_llm_service
        from app.services.coordinator_prompts import build_system_prompt
        from app.routers.chat import initialize_tools_cache, execute_tool_call

        llm = get_llm_service()
        system_prompt = build_system_prompt()

        # Load tools (filtered by allowlist if set)
        all_tools = await initialize_tools_cache() or []
        if tool_allowlist:
            tools = [t for t in all_tools if t["function"]["name"] in tool_allowlist]
        else:
            tools = list(all_tools)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ]

        total_tool_calls = 0
        iteration = 0

        for iteration in range(max_iterations):
            response = await llm.get_completion(
                messages=messages,
                tools=tools if tools else None,
                tool_choice="auto" if tools else None,
            )

            content = response.get("content")
            tool_calls = response.get("tool_calls")

            if not tool_calls:
                # No more tool calls — we're done
                break

            # Append assistant message with tool calls
            assistant_msg = {"role": "assistant", "content": content or ""}
            tc_list = []
            for tc in tool_calls:
                tc_list.append({
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                })
            assistant_msg["tool_calls"] = tc_list
            messages.append(assistant_msg)

            # Execute each tool call
            for tc in tool_calls:
                import json
                try:
                    args = json.loads(tc.function.arguments) if isinstance(tc.function.arguments, str) else tc.function.arguments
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
                    result_content = result.get("content", str(result)) if isinstance(result, dict) else str(result)
                except Exception as e:
                    result_content = f"Tool error: {type(e).__name__}: {e}"

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": result_content[:10000],  # Truncate large results
                })
                total_tool_calls += 1

        # Final content from last LLM response
        final_content = content or ""

        return {
            "content": final_content,
            "tool_calls": total_tool_calls,
            "iterations": iteration + 1,
        }

    def _extract_summary(self, result: dict) -> str:
        """Extract a brief summary from the coordinator result."""
        content = result.get("content", "")
        if not content:
            return "Task completed (no output)"
        # Truncate to 500 chars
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

    async def _release_task(self, task: dict, manual: bool = False):
        """Release the is_running lock and schedule next run.

        IMPORTANT: reads current DB state to avoid overwriting status changes
        made by _update_task_failure (e.g. auto-disable after 3 failures).
        """
        from app.routers.scheduled_tasks import compute_next_run

        # For manual runs, don't change next_run_at or status
        if manual:
            async with get_db_session() as db:
                await db.execute(
                    text("""
                        UPDATE scheduled_tasks
                        SET is_running = FALSE,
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

            # Mark completed for successful one-off tasks
            if mode == "once" and current.get("last_run_status") == "ok":
                new_status = "completed"
                next_run = None

            await db.execute(
                text("""
                    UPDATE scheduled_tasks
                    SET is_running = FALSE,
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
            from app.config import settings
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
            logger.exception(f"[TASK_EXEC] Failed to send success notification for task {task['id']}")

    async def _notify_failure(self, task: dict, error_msg: str, execution_id):
        try:
            from app.config import settings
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
            logger.exception(f"[TASK_EXEC] Failed to send failure notification for task {task['id']}")

    async def _maybe_run_maintenance(self):
        """Prune task_executions older than 90 days."""
        now = time.time()
        if (now - self._last_maintenance) < self.MAINTENANCE_INTERVAL:
            return

        self._last_maintenance = now
        try:
            async with get_db_session() as db:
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
