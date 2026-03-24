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
from pathlib import Path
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
    # Semantic selectors (GDU-003)
    "gcloud_sheets_update_cell_by_lookup",
    "gcloud_sheets_update_row_by_lookup",
}

# Read-style verification tools that can confirm write effects.
SHEETS_VERIFY_TOOLS = {
    "gcloud_sheets_get_values",
    "gcloud_sheets_get_multiple_ranges",
    "gcloud_sheets_get_metadata",
}

# Docs mutating tools (GDU-001/002)
DOCS_WRITE_TOOLS = {
    "gcloud_docs_create_document",
    "gcloud_docs_replace_text",
    "gcloud_docs_edit_block",
    "gcloud_docs_insert_section_after_heading",
    "gcloud_docs_replace_section_by_heading",
    "gcloud_docs_format_text",
    "gcloud_docs_format_paragraph",
    "gcloud_docs_apply_list",
    "gcloud_docs_format_markdown",
    "gcloud_docs_insert_image",
    "gcloud_docs_compose_report",
    "gcloud_docs_append_to_section",
    "gcloud_docs_insert_table",
    "gcloud_docs_update_table_cells",
}
DOCS_VERIFY_TOOLS = {
    "gcloud_docs_get_document_structure",
    "gcloud_docs_qa_check",
}

# Slides mutating tools (GDU-001/002)
SLIDES_WRITE_TOOLS = {
    "gcloud_slides_replace_text",
    "gcloud_slides_edit_shape_text",
}
SLIDES_VERIFY_TOOLS = {
    "gcloud_slides_get_presentation_structure",
}

# Safe high-latency tools that can run concurrently within one model turn.
PARALLEL_SAFE_TOOLS = {
    "gcloud_pagespeed_compare_mobile_desktop",
}

EMAIL_ADDRESS_PATTERN = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    flags=re.IGNORECASE,
)

EMAIL_SEND_TOOLS = {
    "gcloud_gmail_send_message",
    "gmail_send_message",
}

EMAIL_DRAFT_TOOLS = {
    "gcloud_gmail_create_draft",
    "gmail_create_draft",
}

EMAIL_CHAT_REFERENCE_PHRASES = (
    "full report above",
    "full briefing above",
    "chat above",
    "above in chat",
    "in the chat above",
    "see above in chat",
)

_NEWSLETTER_SYNONYM_KEYWORDS = re.compile(
    r"\b(?:roundup|round-up|news\s+summary|top\s+stories)\b",
    re.IGNORECASE,
)

_DELIVERY_INTENT_KEYWORDS = re.compile(
    r"\b(?:email|draft|recipient|mailto)\b|\bsend(?:\s+an?\s+)?email\b",
    re.IGNORECASE,
)

# Tool outputs that should be persisted to /tmp when payloads are large.
# Values represent minimum character length before artifact writeback.
LARGE_RESULT_ARTIFACT_THRESHOLDS = {
    # Firecrawl / web search
    "search_web": 8000,
    "web_search": 8000,
    # GA4
    "gcloud_run_ga4_report": 10000,
    "run_ga4_report": 10000,
    # PageSpeed Insights
    "gcloud_pagespeed_compare_mobile_desktop": 7000,
    "pagespeed_compare_mobile_desktop": 7000,
    "gcloud_pagespeed_run_analysis": 7000,
    "pagespeed_run_analysis": 7000,
}

# Local file writes that should be read-back verified before success.
FILE_WRITE_TOOLS = {
    "write_file",
    "create_file",
    "edit_block",
    "file_write",
}

# Local file reads that can confirm file-write effects.
FILE_VERIFY_TOOLS = {
    "read_file",
    "view",
    "file_read",
}

# Write modes that indicate destructive replacement instead of append/upsert.
DESTRUCTIVE_FILE_WRITE_MODES = {
    "rewrite",
    "overwrite",
    "truncate",
    "replace",
    "clobber",
}

# Write modes that mutate incrementally (content length is delta, not full file size).
INCREMENTAL_FILE_WRITE_MODES = {
    "append",
    "upsert",
    "insert",
    "patch",
    "merge",
    "edit",
    "update",
}

SCHEDULED_TASK_RUNTIME_SKILL_FILE = (
    Path(__file__).resolve().parents[2] / "prompts" / "scheduled_task_runtime_skill.md"
)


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
        state: dict = {
            "messages": [],
            "next_iteration": 0,
            "total_tool_calls": 0,
            "total_iterations": 0,
            "total_runtime_ms": 0,
            "checkpoint": {},
        }

        # Determine execution context
        is_continuation = False
        existing_state = None
        stale_execution_id: Optional[_uuid.UUID] = None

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
                stale_execution_id = task["current_execution_id"]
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
                    run_diagnostics=self._build_execution_run_diagnostics(
                        execution_id=execution_id,
                        status="cancelled",
                        duration_ms=0,
                        tool_calls=0,
                        iterations=0,
                        skill_diagnostics=None,
                    ),
                )
                await self._clear_execution_state(execution_id)
            await self._update_task_cancelled(task)
            await self._release_task(task, manual=manual)
            released = True
            return

        try:
            if stale_execution_id is not None:
                await self._mark_execution_abandoned(
                    stale_execution_id,
                    "Execution state missing before continuation; marked abandoned",
                )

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
            state = existing_state or state

            # Run coordinator slice
            slice_started = datetime.now(timezone.utc)
            try:
                slice_result = await asyncio.wait_for(
                    self._run_coordinator_slice(
                        prompt=task["prompt"],
                        tool_allowlist=task.get("tool_allowlist"),
                        max_iterations=preset["attempt_max_iterations"],
                        user_id=user_id,
                        task_metadata=task.get("metadata"),
                        task_name=task.get("name"),
                        task_description=task.get("description"),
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
            if isinstance(slice_result.get("skill_diagnostics"), dict):
                checkpoint["skill_diagnostics"] = slice_result["skill_diagnostics"]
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
            # Docs/Slides verification counters (GDU-005)
            pending_docs_writes = int(verification_state.get("pending_docs_writes", 0))
            total_docs_writes = int(verification_state.get("total_docs_writes", 0))
            verified_docs_writes = int(
                verification_state.get("verified_docs_writes", 0)
            )
            pending_slides_writes = int(
                verification_state.get("pending_slides_writes", 0)
            )
            total_slides_writes = int(verification_state.get("total_slides_writes", 0))
            verified_slides_writes = int(
                verification_state.get("verified_slides_writes", 0)
            )
            analyzed_url_count = int(verification_state.get("analyzed_url_count", 0))
            pending_file_paths = [
                self._normalize_file_path(path)
                for path in verification_state.get("pending_file_paths", [])
                if self._normalize_file_path(path)
            ]
            written_file_paths = {
                self._normalize_file_path(path)
                for path in verification_state.get("written_file_paths", [])
                if self._normalize_file_path(path)
            }
            total_file_writes = int(verification_state.get("total_file_writes", 0))
            verified_file_writes = int(
                verification_state.get("verified_file_writes", 0)
            )
            file_read_calls = int(verification_state.get("file_read_calls", 0))
            successful_tool_calls = int(
                verification_state.get(
                    "successful_tool_calls", slice_result.get("tool_calls", 0)
                )
            )
            file_read_size_by_path = {
                str(path): int(size)
                for path, size in (
                    verification_state.get("file_read_size_by_path") or {}
                ).items()
                if isinstance(path, str)
            }
            file_write_size_by_path = {
                str(path): int(size)
                for path, size in (
                    verification_state.get("file_write_size_by_path") or {}
                ).items()
                if isinstance(path, str)
            }
            file_write_mode_by_path = {
                str(path): str(mode).strip().lower()
                for path, mode in (
                    verification_state.get("file_write_mode_by_path") or {}
                ).items()
                if isinstance(path, str)
            }
            email_send_calls = int(verification_state.get("email_send_calls", 0))
            email_draft_calls = int(verification_state.get("email_draft_calls", 0))
            sent_email_recipients = [
                str(recipient).strip().lower()
                for recipient in verification_state.get("sent_email_recipients", [])
                if isinstance(recipient, str) and str(recipient).strip()
            ]
            draft_email_recipients = [
                str(recipient).strip().lower()
                for recipient in verification_state.get("draft_email_recipients", [])
                if isinstance(recipient, str) and str(recipient).strip()
            ]
            email_body_placeholder_hit = bool(
                verification_state.get("email_body_placeholder_hit", False)
            )
            expected_url_count = self._extract_expected_url_count(task.get("prompt"))
            claimed_row_changes = self._extract_claimed_sheet_row_changes(
                full_content or summary
            )
            expected_sheet_writes = self._task_requires_sheet_writes(task.get("prompt"))
            expected_file_writes = self._task_requires_file_writes(task.get("prompt"))
            expected_email_send = self._task_requires_email_send(task.get("prompt"))
            expected_write_file_paths = self._extract_expected_write_file_paths(
                task.get("prompt")
            )

            auto_verified_temp_paths: list[str] = []
            for path in list(pending_file_paths):
                if (
                    self._is_temp_artifact_path(path)
                    and path not in expected_write_file_paths
                ):
                    pending_file_paths.remove(path)
                    auto_verified_temp_paths.append(path)

            if auto_verified_temp_paths:
                verified_file_writes += len(auto_verified_temp_paths)
                logger.info(
                    "[TASK_EXEC] Auto-verified temporary artifact writes without explicit read-back: %s",
                    sorted(auto_verified_temp_paths),
                )

            preserve_existing_entries = self._task_requires_non_destructive_updates(
                task.get("prompt")
            )
            checkpoint = dict(state.get("checkpoint") or {})
            verification_retry_count = int(
                checkpoint.get("verification_retry_count", 0)
            )
            self_verified_false_seen = bool(
                verification_state.get("self_verified_false_seen", False)
            )

            _any_workspace_writes = (
                total_writes > 0 or total_docs_writes > 0 or total_slides_writes > 0
            )
            if _any_workspace_writes:
                summary = self._append_verification_note(
                    summary,
                    total_writes=total_writes,
                    verified_writes=verified_writes,
                    pending_writes=pending_writes,
                    read_calls=sheet_read_calls,
                    rows_written=rows_written,
                    analyzed_url_count=analyzed_url_count,
                    expected_url_count=expected_url_count,
                    total_file_writes=total_file_writes,
                    verified_file_writes=verified_file_writes,
                    pending_file_writes=len(pending_file_paths),
                    file_read_calls=file_read_calls,
                    successful_tool_calls=successful_tool_calls,
                    total_docs_writes=total_docs_writes,
                    verified_docs_writes=verified_docs_writes,
                    pending_docs_writes=pending_docs_writes,
                    total_slides_writes=total_slides_writes,
                    verified_slides_writes=verified_slides_writes,
                    pending_slides_writes=pending_slides_writes,
                )
            elif total_file_writes > 0 or expected_file_writes:
                summary = self._append_verification_note(
                    summary,
                    total_writes=total_writes,
                    verified_writes=verified_writes,
                    pending_writes=pending_writes,
                    read_calls=sheet_read_calls,
                    rows_written=rows_written,
                    analyzed_url_count=analyzed_url_count,
                    expected_url_count=expected_url_count,
                    total_file_writes=total_file_writes,
                    verified_file_writes=verified_file_writes,
                    pending_file_writes=len(pending_file_paths),
                    file_read_calls=file_read_calls,
                    successful_tool_calls=successful_tool_calls,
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

            if finished and successful_tool_calls == 0:
                final_status = "error"
                verification_error_msg = (
                    "Task completed without any successful tool execution; cannot "
                    "confirm scheduled task work was performed"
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
                    total_file_writes=total_file_writes,
                    verified_file_writes=verified_file_writes,
                    pending_file_writes=len(pending_file_paths),
                    file_read_calls=file_read_calls,
                    successful_tool_calls=successful_tool_calls,
                    failed=True,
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

            # Docs verification enforcement (GDU-005)
            if (
                verification_error_msg is None
                and finished
                and total_docs_writes > 0
                and pending_docs_writes > 0
            ):
                final_status = "error"
                verification_error_msg = (
                    f"Task completed without read-back verification for "
                    f"{pending_docs_writes} Google Docs write action(s). "
                    f"Call docs_get_document_structure after every Docs edit."
                )

            # Slides verification enforcement (GDU-005)
            if (
                verification_error_msg is None
                and finished
                and total_slides_writes > 0
                and pending_slides_writes > 0
            ):
                final_status = "error"
                verification_error_msg = (
                    f"Task completed without read-back verification for "
                    f"{pending_slides_writes} Google Slides write action(s). "
                    f"Call slides_get_presentation_structure after every Slides edit."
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
                    total_file_writes=total_file_writes,
                    verified_file_writes=verified_file_writes,
                    pending_file_writes=len(pending_file_paths),
                    file_read_calls=file_read_calls,
                    successful_tool_calls=successful_tool_calls,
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
                and expected_file_writes
                and total_file_writes == 0
            ):
                final_status = "error"
                verification_error_msg = (
                    "Task prompt requires file write operations, but no successful "
                    "file write tool calls were executed"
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
                    total_file_writes=total_file_writes,
                    verified_file_writes=verified_file_writes,
                    pending_file_writes=len(pending_file_paths),
                    file_read_calls=file_read_calls,
                    successful_tool_calls=successful_tool_calls,
                    failed=True,
                )

            if (
                verification_error_msg is None
                and finished
                and expected_file_writes
                and expected_write_file_paths
                and written_file_paths.isdisjoint(expected_write_file_paths)
            ):
                final_status = "error"
                verification_error_msg = (
                    "Task did not write to expected target file path(s): "
                    + ", ".join(sorted(expected_write_file_paths))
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
                    total_file_writes=total_file_writes,
                    verified_file_writes=verified_file_writes,
                    pending_file_writes=len(pending_file_paths),
                    file_read_calls=file_read_calls,
                    successful_tool_calls=successful_tool_calls,
                    failed=True,
                )

            if (
                verification_error_msg is None
                and finished
                and total_file_writes > 0
                and len(pending_file_paths) > 0
                and (expected_file_writes or bool(expected_write_file_paths))
            ):
                final_status = "error"
                verification_error_msg = (
                    "Task completed without read-back verification for one or more "
                    "file write actions"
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
                    total_file_writes=total_file_writes,
                    verified_file_writes=verified_file_writes,
                    pending_file_writes=len(pending_file_paths),
                    file_read_calls=file_read_calls,
                    successful_tool_calls=successful_tool_calls,
                    failed=True,
                )

            if (
                verification_error_msg is None
                and finished
                and preserve_existing_entries
                and total_file_writes > 0
            ):
                candidate_paths = set(written_file_paths)
                if expected_write_file_paths:
                    candidate_paths = candidate_paths.intersection(
                        expected_write_file_paths
                    )
                candidate_paths = {
                    path
                    for path in candidate_paths
                    if not (
                        self._is_temp_artifact_path(path)
                        and path not in expected_write_file_paths
                    )
                }

                destructive_mode_paths: list[str] = []
                for path in sorted(candidate_paths):
                    mode = str(file_write_mode_by_path.get(path, "")).strip().lower()
                    if mode in DESTRUCTIVE_FILE_WRITE_MODES:
                        destructive_mode_paths.append(f"{path} (mode={mode})")

                if destructive_mode_paths:
                    final_status = "error"
                    verification_error_msg = (
                        "Task used destructive write mode(s) despite "
                        "non-destructive update requirements: "
                        + ", ".join(destructive_mode_paths)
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
                        total_file_writes=total_file_writes,
                        verified_file_writes=verified_file_writes,
                        pending_file_writes=len(pending_file_paths),
                        file_read_calls=file_read_calls,
                        successful_tool_calls=successful_tool_calls,
                        failed=True,
                    )

            if (
                verification_error_msg is None
                and finished
                and preserve_existing_entries
                and total_file_writes > 0
            ):
                candidate_paths = set(written_file_paths)
                if expected_write_file_paths:
                    candidate_paths = candidate_paths.intersection(
                        expected_write_file_paths
                    )
                candidate_paths = {
                    path
                    for path in candidate_paths
                    if not (
                        self._is_temp_artifact_path(path)
                        and path not in expected_write_file_paths
                    )
                }

                suspicious_paths: list[str] = []
                for path in sorted(candidate_paths):
                    mode = str(file_write_mode_by_path.get(path, "")).strip().lower()
                    if mode in INCREMENTAL_FILE_WRITE_MODES:
                        # For append/upsert-style writes, the captured write size is only
                        # the delta payload, not resulting file size.
                        continue

                    pre_write_size = int(file_read_size_by_path.get(path, 0))
                    post_write_size = int(file_write_size_by_path.get(path, 0))
                    if pre_write_size >= 1000 and 0 < post_write_size < int(
                        pre_write_size * 0.65
                    ):
                        suspicious_paths.append(path)

                if suspicious_paths:
                    final_status = "error"
                    verification_error_msg = (
                        "Task appears to have overwritten/truncated existing entries "
                        "despite non-destructive update requirements: "
                        + ", ".join(suspicious_paths)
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
                        total_file_writes=total_file_writes,
                        verified_file_writes=verified_file_writes,
                        pending_file_writes=len(pending_file_paths),
                        file_read_calls=file_read_calls,
                        successful_tool_calls=successful_tool_calls,
                        failed=True,
                    )

            if (
                verification_error_msg is None
                and finished
                and expected_email_send
                and email_send_calls == 0
            ):
                final_status = "error"
                if email_draft_calls > 0:
                    verification_error_msg = (
                        "Task created one or more email drafts, but the prompt "
                        "explicitly requires sending the email"
                    )
                else:
                    verification_error_msg = (
                        "Task prompt requires sending an email, but no successful "
                        "email send tool calls were executed"
                    )
                summary = self._append_email_verification_note(
                    summary=summary,
                    expected_send=expected_email_send,
                    email_send_calls=email_send_calls,
                    email_draft_calls=email_draft_calls,
                    sent_recipients=sent_email_recipients,
                    draft_recipients=draft_email_recipients,
                    placeholder_found=email_body_placeholder_hit,
                    failed=True,
                )

            if (
                verification_error_msg is None
                and finished
                and expected_email_send
                and email_body_placeholder_hit
            ):
                final_status = "error"
                verification_error_msg = (
                    "Scheduled email content referenced chat context (for example, "
                    "'above in chat') instead of a standalone report"
                )
                summary = self._append_email_verification_note(
                    summary=summary,
                    expected_send=expected_email_send,
                    email_send_calls=email_send_calls,
                    email_draft_calls=email_draft_calls,
                    sent_recipients=sent_email_recipients,
                    draft_recipients=draft_email_recipients,
                    placeholder_found=email_body_placeholder_hit,
                    failed=True,
                )

            expects_self_verification = self._task_requests_self_verification_status(
                task.get("prompt")
            )
            self_verified = self._extract_self_reported_verification(
                full_content or summary
            )

            if (
                verification_error_msg is None
                and finished
                and expects_self_verification
                and self_verified is False
            ):
                final_status = "error"
                verification_error_msg = (
                    "Task self-reported verification failure (VERIFIED: false)"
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
                    total_file_writes=total_file_writes,
                    verified_file_writes=verified_file_writes,
                    pending_file_writes=len(pending_file_paths),
                    file_read_calls=file_read_calls,
                    successful_tool_calls=successful_tool_calls,
                    failed=True,
                )

            if (
                verification_error_msg is None
                and finished
                and expects_self_verification
                and self_verified is True
                and self_verified_false_seen
                and verification_retry_count == 0
            ):
                final_status = "error"
                verification_error_msg = (
                    "Task run contained an earlier self-reported verification "
                    "failure (VERIFIED: false) before final success"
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
                    total_file_writes=total_file_writes,
                    verified_file_writes=verified_file_writes,
                    pending_file_writes=len(pending_file_paths),
                    file_read_calls=file_read_calls,
                    successful_tool_calls=successful_tool_calls,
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
            max_verification_retries = (
                2
                if preset["continuation_enabled"]
                else (1 if expects_self_verification else 0)
            )
            should_retry_for_verification = (
                finished
                and final_status == "error"
                and verification_error_msg is not None
                and self._is_verification_error_retryable(verification_error_msg)
                and not is_pagespeed_sheet_workflow
                and state["total_runtime_ms"]
                < preset["max_total_runtime_seconds"] * 1000
                and verification_retry_count < max_verification_retries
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
                            total_file_writes=total_file_writes,
                            verified_file_writes=verified_file_writes,
                            pending_file_writes=len(pending_file_paths),
                            file_read_calls=file_read_calls,
                            successful_tool_calls=successful_tool_calls,
                            expected_email_send=expected_email_send,
                            email_send_calls=email_send_calls,
                            email_draft_calls=email_draft_calls,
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
                    "queued continuation retry %s/%s",
                    task_id,
                    checkpoint["verification_retry_count"],
                    max_verification_retries,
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

            recurring_completion_requested = (
                finished
                and final_status == "ok"
                and task.get("schedule_mode") != "once"
                and self._summary_marks_recurring_task_complete(
                    f"{full_content or ''}\n{summary or ''}"
                )
            )

            skill_diagnostics = slice_result.get("skill_diagnostics")
            if not isinstance(skill_diagnostics, dict):
                skill_diagnostics = (state.get("checkpoint") or {}).get(
                    "skill_diagnostics"
                )

            run_diagnostics = self._build_execution_run_diagnostics(
                execution_id=execution_id,
                status=final_status,
                duration_ms=total_duration_ms,
                tool_calls=state["total_tool_calls"],
                iterations=state["total_iterations"],
                skill_diagnostics=skill_diagnostics,
                verification_state=verification_state,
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
                error=verification_error_msg,
                duration_ms=total_duration_ms,
                tool_calls=state["total_tool_calls"],
                iterations=state["total_iterations"],
                run_diagnostics=run_diagnostics,
            )

            # Clear continuation state
            await self._clear_execution_state(execution_id)

            if finished and final_status == "ok":
                await self._update_task_success(
                    task,
                    summary or "Task completed",
                    mark_completed=recurring_completion_requested,
                )
                if task.get("notify_on_success") or recurring_completion_requested:
                    await self._notify_success(
                        task,
                        summary or "Task completed",
                        execution_id,
                        completion=recurring_completion_requested,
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
                cancellation_skill_diagnostics = (state.get("checkpoint") or {}).get(
                    "skill_diagnostics"
                )
                await self._complete_execution(
                    execution_id,
                    "cancelled",
                    summary="Execution stopped by user",
                    duration_ms=duration_ms,
                    run_diagnostics=self._build_execution_run_diagnostics(
                        execution_id=execution_id,
                        status="cancelled",
                        duration_ms=duration_ms,
                        tool_calls=state.get("total_tool_calls", 0),
                        iterations=state.get("total_iterations", 0),
                        skill_diagnostics=cancellation_skill_diagnostics,
                    ),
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
                failure_skill_diagnostics = (state.get("checkpoint") or {}).get(
                    "skill_diagnostics"
                )
                await self._complete_execution(
                    execution_id,
                    "error",
                    error=error_msg,
                    duration_ms=duration_ms,
                    run_diagnostics=self._build_execution_run_diagnostics(
                        execution_id=execution_id,
                        status="error",
                        duration_ms=duration_ms,
                        tool_calls=state.get("total_tool_calls", 0),
                        iterations=state.get("total_iterations", 0),
                        skill_diagnostics=failure_skill_diagnostics,
                    ),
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
        task_metadata: Optional[dict] = None,
        task_name: Optional[str] = None,
        task_description: Optional[str] = None,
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
        from app.services.models.catalog import get_model_catalog
        from app.routers.chat import (
            initialize_tools_cache,
            execute_tool_call,
            prepare_skills_for_request,
            handle_read_skill,
        )

        # Enforce allowed_runtimes policy — only models explicitly approved
        # for scheduled tasks can execute them (AGNOSTIC-403).
        catalog = get_model_catalog()
        default_profile = catalog.get_default_profile()
        if "scheduled_task" not in default_profile.allowed_runtimes:
            raise RuntimeError(
                f"Model '{default_profile.model_id}' (tier={default_profile.tier}) "
                f"is not permitted for scheduled tasks. "
                f"allowed_runtimes={default_profile.allowed_runtimes}"
            )

        llm = get_llm_service()

        # Load tools (filtered by allowlist if set)
        all_tools = await initialize_tools_cache() or []
        if tool_allowlist:
            tools = [t for t in all_tools if t["function"]["name"] in tool_allowlist]
        else:
            tools = list(all_tools)

        skill_context = ""
        request_context = None
        task_tags = self._extract_task_tags(task_metadata)
        auto_tags = self._derive_automatic_task_tags(
            prompt=prompt,
            task_name=task_name,
            task_description=task_description,
        )
        for tag in auto_tags:
            if tag not in task_tags:
                task_tags.append(tag)
        if auto_tags:
            logger.warning(
                "[TASK_EXEC][SKILLS] Auto-derived tags from scheduled-task text: %s",
                auto_tags,
            )
        skill_selection_parts = [prompt]
        if isinstance(task_name, str) and task_name.strip():
            skill_selection_parts.append(f"Scheduled task name: {task_name.strip()}")
        if isinstance(task_description, str) and task_description.strip():
            skill_selection_parts.append(
                f"Scheduled task description: {task_description.strip()}"
            )
        skill_selection_task = "\n\n".join(skill_selection_parts)
        if task_tags:
            logger.warning(
                "[TASK_EXEC][SKILLS] Task tags for skill selection: %s", task_tags
            )
        try:
            skill_context, request_context = await prepare_skills_for_request(
                task=skill_selection_task,
                user_id=user_id,
                task_tags=task_tags,
            )
        except Exception:
            logger.exception("[TASK_EXEC] Failed to prepare skills for scheduled task")
            skill_context = ""
            request_context = None

        available_skill_names: list[str] = []
        injected_skill_names: list[str] = []
        if request_context:
            available_skill_names = list(
                getattr(request_context, "available_skills", []) or []
            )
            partitioned = getattr(request_context, "partitioned_skills", None)
            if partitioned is not None:
                for skill in getattr(partitioned, "inject", []) or []:
                    name = getattr(skill, "name", None)
                    if isinstance(name, str) and name.strip():
                        injected_skill_names.append(name.strip())

        logger.warning(
            "[TASK_EXEC][SKILLS] Prepared scheduled-task skills | enabled=%s | tags=%s | available=%s | inject=%s | context_chars=%d",
            settings.enable_skills_v2,
            task_tags,
            available_skill_names[:8],
            injected_skill_names[:8],
            len(skill_context or ""),
        )

        skill_diagnostics = {
            "task_tags": task_tags,
            "auto_derived_tags": auto_tags,
            "available_skills": available_skill_names[:20],
            "injected_skills": injected_skill_names[:20],
            "skill_context_chars": len(skill_context or ""),
        }

        if settings.enable_skills_v2 and not skill_context:
            logger.warning(
                "[TASK_EXEC][SKILLS] No skill context injected for scheduled task | tags=%s | prompt_preview=%r",
                task_tags,
                (skill_selection_task[:160] + "...")
                if len(skill_selection_task) > 160
                else skill_selection_task,
            )

        # Initialize or resume messages
        messages = state["messages"]
        if not messages:
            system_prompt = build_system_prompt()
            runtime_skill_prompt = self._build_scheduled_task_runtime_skill(prompt)
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "system", "content": runtime_skill_prompt},
            ]
            if skill_context:
                messages.append({"role": "system", "content": skill_context})
            messages.append({"role": "user", "content": prompt})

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
        # Docs/Slides verification counters (GDU-005)
        pending_docs_writes = int(verification_checkpoint.get("pending_docs_writes", 0))
        verified_docs_writes = int(
            verification_checkpoint.get("verified_docs_writes", 0)
        )
        total_docs_writes = int(verification_checkpoint.get("total_docs_writes", 0))
        pending_slides_writes = int(
            verification_checkpoint.get("pending_slides_writes", 0)
        )
        verified_slides_writes = int(
            verification_checkpoint.get("verified_slides_writes", 0)
        )
        total_slides_writes = int(verification_checkpoint.get("total_slides_writes", 0))
        analyzed_pagespeed_urls = set(
            verification_checkpoint.get("analyzed_pagespeed_urls", [])
        )
        pending_file_paths: set[str] = set()
        for path in verification_checkpoint.get("pending_file_paths", []):
            normalized_path = self._normalize_file_path(path)
            if normalized_path:
                pending_file_paths.add(normalized_path)

        written_file_paths: set[str] = set()
        for path in verification_checkpoint.get("written_file_paths", []):
            normalized_path = self._normalize_file_path(path)
            if normalized_path:
                written_file_paths.add(normalized_path)
        verified_file_writes = int(
            verification_checkpoint.get("verified_file_writes", 0)
        )
        total_file_writes = int(verification_checkpoint.get("total_file_writes", 0))
        file_read_calls = int(verification_checkpoint.get("file_read_calls", 0))
        successful_tool_calls = int(
            verification_checkpoint.get("successful_tool_calls", 0)
        )
        file_read_size_by_path = {
            str(path): int(size)
            for path, size in (
                verification_checkpoint.get("file_read_size_by_path") or {}
            ).items()
            if isinstance(path, str)
        }
        file_write_size_by_path = {
            str(path): int(size)
            for path, size in (
                verification_checkpoint.get("file_write_size_by_path") or {}
            ).items()
            if isinstance(path, str)
        }
        file_write_mode_by_path = {
            str(path): str(mode).strip().lower()
            for path, mode in (
                verification_checkpoint.get("file_write_mode_by_path") or {}
            ).items()
            if isinstance(path, str)
        }
        email_send_calls = int(verification_checkpoint.get("email_send_calls", 0))
        email_draft_calls = int(verification_checkpoint.get("email_draft_calls", 0))
        sent_email_recipients: set[str] = set()
        for recipient in verification_checkpoint.get("sent_email_recipients", []):
            if isinstance(recipient, str) and recipient.strip():
                sent_email_recipients.add(recipient.strip().lower())
        draft_email_recipients: set[str] = set()
        for recipient in verification_checkpoint.get("draft_email_recipients", []):
            if isinstance(recipient, str) and recipient.strip():
                draft_email_recipients.add(recipient.strip().lower())
        email_body_placeholder_hit = bool(
            verification_checkpoint.get("email_body_placeholder_hit", False)
        )
        self_verified_false_seen = bool(
            verification_checkpoint.get("self_verified_false_seen", False)
        )
        large_result_artifacts: list[dict] = []
        for artifact in verification_checkpoint.get("large_result_artifacts", []):
            if not isinstance(artifact, dict):
                continue
            path = artifact.get("path")
            tool_name = artifact.get("tool_name")
            if not isinstance(path, str) or not isinstance(tool_name, str):
                continue
            large_result_artifacts.append(
                {
                    "path": path,
                    "tool_name": tool_name,
                    "chars": int(artifact.get("chars") or 0),
                    "captured_at": str(artifact.get("captured_at") or ""),
                }
            )
        preserve_existing_entries = self._task_requires_non_destructive_updates(prompt)
        expected_email_send = self._task_requires_email_send(prompt)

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
            self_verified = self._extract_self_reported_verification(content)
            if self_verified is False:
                self_verified_false_seen = True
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
                normalized_tool_args = self._normalize_email_tool_arguments(
                    tool_name=tool_name,
                    arguments=tool_args,
                )

                if expected_email_send and tool_name in EMAIL_DRAFT_TOOLS:
                    result = {
                        "success": False,
                        "error": (
                            "Draft creation blocked because this scheduled task "
                            "requires sending email"
                        ),
                    }
                    result_content = (
                        "Tool error: Draft creation blocked for send-required task. "
                        "Use an email send tool instead."
                    )
                    return {
                        "tool_call_id": tool_call.id,
                        "tool_name": tool_name,
                        "args": normalized_tool_args,
                        "result": result,
                        "result_content": result_content,
                        "tool_succeeded": False,
                    }

                if (
                    expected_email_send
                    and tool_name in EMAIL_SEND_TOOLS
                    and self._email_body_references_chat_context(
                        normalized_tool_args.get("body")
                    )
                ):
                    result = {
                        "success": False,
                        "error": (
                            "Email send blocked because body references chat context "
                            "instead of a standalone report"
                        ),
                    }
                    result_content = (
                        "Tool error: Email send blocked because body references chat "
                        "context (for example, 'above in chat'). Send a standalone "
                        "report body instead."
                    )
                    return {
                        "tool_call_id": tool_call.id,
                        "tool_name": tool_name,
                        "args": normalized_tool_args,
                        "result": result,
                        "result_content": result_content,
                        "tool_succeeded": False,
                    }

                result = None
                try:
                    if (
                        preserve_existing_entries
                        and tool_name in FILE_WRITE_TOOLS
                        and self._extract_file_write_mode(normalized_tool_args)
                        in DESTRUCTIVE_FILE_WRITE_MODES
                    ):
                        blocked_mode = self._extract_file_write_mode(
                            normalized_tool_args
                        )
                        result = {
                            "success": False,
                            "error": (
                                "Destructive file write mode blocked for "
                                "non-destructive task: "
                                f"mode={blocked_mode}"
                            ),
                        }
                        result_content = (
                            "Tool error: Destructive file write mode blocked for "
                            f"non-destructive task (mode={blocked_mode})"
                        )
                        return {
                            "tool_call_id": tool_call.id,
                            "tool_name": tool_name,
                            "args": normalized_tool_args,
                            "result": result,
                            "result_content": result_content,
                            "tool_succeeded": False,
                        }

                    if tool_name == "read_skill" and request_context:
                        skill_name = str(normalized_tool_args.get("skill_name") or "")
                        result = await handle_read_skill(skill_name, request_context)
                    else:
                        result = await execute_tool_call(
                            function_name=tool_name,
                            arguments=normalized_tool_args,
                            user_query=prompt,
                            user_id=user_id,
                            request_context=request_context,
                            source="task_executor",
                        )
                    result_content = (
                        result.get("content", str(result))
                        if isinstance(result, dict)
                        else str(result)
                    )
                except Exception as e:
                    result_content = f"Tool error: {type(e).__name__}: {e}"

                tool_succeeded = not self._result_content_indicates_tool_failure(
                    result_content
                )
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
                    "args": normalized_tool_args,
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
                result_content_for_context = outcome["result_content"]

                artifact_record = self._persist_large_tool_artifact_if_needed(
                    tool_name=tool_name,
                    tool_succeeded=tool_succeeded,
                    result_content=outcome["result_content"],
                )
                if artifact_record:
                    large_result_artifacts.append(artifact_record)
                    preview = outcome["result_content"][:1800]
                    if len(outcome["result_content"]) > 1800:
                        preview = f"{preview}\n... (preview truncated)"
                    result_content_for_context = (
                        "[ARTIFACT_SAVED] Large tool output persisted to "
                        f"`{artifact_record['path']}` (tool={tool_name}, chars={artifact_record['chars']}). "
                        "Use `read_file` with this path for full payload.\n\n"
                        f"[ARTIFACT_PREVIEW]\n{preview}"
                    )

                if tool_succeeded:
                    successful_tool_calls += 1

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

                # Docs write/verify tracking (GDU-005)
                if tool_succeeded and tool_name in DOCS_WRITE_TOOLS:
                    total_docs_writes += 1
                    pending_docs_writes += 1
                elif tool_succeeded and tool_name in DOCS_VERIFY_TOOLS:
                    if pending_docs_writes > 0:
                        verified_docs_writes += pending_docs_writes
                        pending_docs_writes = 0

                # Slides write/verify tracking (GDU-005)
                if tool_succeeded and tool_name in SLIDES_WRITE_TOOLS:
                    total_slides_writes += 1
                    pending_slides_writes += 1
                elif tool_succeeded and tool_name in SLIDES_VERIFY_TOOLS:
                    if pending_slides_writes > 0:
                        verified_slides_writes += pending_slides_writes
                        pending_slides_writes = 0

                if (
                    tool_succeeded
                    and tool_name == "gcloud_pagespeed_compare_mobile_desktop"
                ):
                    analyzed_url = self._extract_pagespeed_url(args)
                    if analyzed_url:
                        analyzed_pagespeed_urls.add(analyzed_url)

                if tool_succeeded and tool_name in EMAIL_SEND_TOOLS:
                    email_send_calls += 1
                    sent_email_recipients.update(self._extract_email_recipients(args))
                    email_body_placeholder_hit = email_body_placeholder_hit or (
                        self._email_body_references_chat_context(args.get("body"))
                    )
                elif tool_succeeded and tool_name in EMAIL_DRAFT_TOOLS:
                    email_draft_calls += 1
                    draft_email_recipients.update(self._extract_email_recipients(args))

                file_path = self._extract_file_path_from_arguments(args)
                if tool_succeeded and tool_name in FILE_WRITE_TOOLS:
                    total_file_writes += 1
                    if file_path:
                        normalized_path = self._normalize_file_path(file_path)
                        if normalized_path:
                            written_file_paths.add(normalized_path)
                            pending_file_paths.add(normalized_path)
                            write_content = args.get("content")
                            if isinstance(write_content, str):
                                file_write_size_by_path[normalized_path] = len(
                                    write_content
                                )
                            write_mode = self._extract_file_write_mode(args)
                            if write_mode:
                                file_write_mode_by_path[normalized_path] = write_mode
                elif tool_succeeded and tool_name in FILE_VERIFY_TOOLS:
                    file_read_calls += 1
                    if file_path:
                        normalized_path = self._normalize_file_path(file_path)
                        if normalized_path:
                            observed_size = len(outcome["result_content"] or "")
                            prior_size = file_read_size_by_path.get(normalized_path, 0)
                            file_read_size_by_path[normalized_path] = max(
                                prior_size,
                                observed_size,
                            )
                        if normalized_path and normalized_path in pending_file_paths:
                            pending_file_paths.remove(normalized_path)
                            verified_file_writes += 1

                # Process through context launderer (replaces hard [:10000] truncation)
                from app.services.context_launderer import get_context_launderer

                _te_cl = get_context_launderer()
                _te_launderer_input = (
                    outcome["result"]
                    if outcome["result"] is not None
                    else result_content_for_context
                )
                _te_laundered = await _te_cl.process_for_llm(
                    tool_name=tool_name,
                    raw_result=_te_launderer_input,
                    source_context="task_executor",
                    max_output_chars=10000,
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": outcome["tool_call_id"],
                        "content": _te_laundered.content,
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
                "skill_diagnostics": skill_diagnostics,
                "sheet_write_verification": {
                    "pending_writes": pending_sheet_writes,
                    "verified_writes": verified_sheet_writes,
                    "total_writes": total_sheet_writes,
                    "read_calls": sheet_read_calls,
                    "rows_written": total_sheet_rows_written,
                    "pending_docs_writes": pending_docs_writes,
                    "verified_docs_writes": verified_docs_writes,
                    "total_docs_writes": total_docs_writes,
                    "pending_slides_writes": pending_slides_writes,
                    "verified_slides_writes": verified_slides_writes,
                    "total_slides_writes": total_slides_writes,
                    "analyzed_pagespeed_urls": sorted(analyzed_pagespeed_urls),
                    "analyzed_url_count": len(analyzed_pagespeed_urls),
                    "pending_file_paths": sorted(pending_file_paths),
                    "written_file_paths": sorted(written_file_paths),
                    "verified_file_writes": verified_file_writes,
                    "total_file_writes": total_file_writes,
                    "file_read_calls": file_read_calls,
                    "successful_tool_calls": successful_tool_calls,
                    "file_read_size_by_path": file_read_size_by_path,
                    "file_write_size_by_path": file_write_size_by_path,
                    "file_write_mode_by_path": file_write_mode_by_path,
                    "email_send_calls": email_send_calls,
                    "email_draft_calls": email_draft_calls,
                    "sent_email_recipients": sorted(sent_email_recipients),
                    "draft_email_recipients": sorted(draft_email_recipients),
                    "email_body_placeholder_hit": email_body_placeholder_hit,
                    "self_verified_false_seen": self_verified_false_seen,
                    "large_result_artifacts": large_result_artifacts[-20:],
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
            "skill_diagnostics": skill_diagnostics,
            "sheet_write_verification": {
                "pending_writes": pending_sheet_writes,
                "verified_writes": verified_sheet_writes,
                "total_writes": total_sheet_writes,
                "read_calls": sheet_read_calls,
                "rows_written": total_sheet_rows_written,
                "pending_docs_writes": pending_docs_writes,
                "verified_docs_writes": verified_docs_writes,
                "total_docs_writes": total_docs_writes,
                "pending_slides_writes": pending_slides_writes,
                "verified_slides_writes": verified_slides_writes,
                "total_slides_writes": total_slides_writes,
                "analyzed_pagespeed_urls": sorted(analyzed_pagespeed_urls),
                "analyzed_url_count": len(analyzed_pagespeed_urls),
                "pending_file_paths": sorted(pending_file_paths),
                "written_file_paths": sorted(written_file_paths),
                "verified_file_writes": verified_file_writes,
                "total_file_writes": total_file_writes,
                "file_read_calls": file_read_calls,
                "successful_tool_calls": successful_tool_calls,
                "file_read_size_by_path": file_read_size_by_path,
                "file_write_size_by_path": file_write_size_by_path,
                "file_write_mode_by_path": file_write_mode_by_path,
                "email_send_calls": email_send_calls,
                "email_draft_calls": email_draft_calls,
                "sent_email_recipients": sorted(sent_email_recipients),
                "draft_email_recipients": sorted(draft_email_recipients),
                "email_body_placeholder_hit": email_body_placeholder_hit,
                "self_verified_false_seen": self_verified_false_seen,
                "large_result_artifacts": large_result_artifacts[-20:],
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
        total_file_writes: int = 0,
        verified_file_writes: int = 0,
        pending_file_writes: int = 0,
        file_read_calls: int = 0,
        successful_tool_calls: int = 0,
        total_docs_writes: int = 0,
        verified_docs_writes: int = 0,
        pending_docs_writes: int = 0,
        total_slides_writes: int = 0,
        verified_slides_writes: int = 0,
        pending_slides_writes: int = 0,
        failed: bool = False,
    ) -> str:
        """Append deterministic verification evidence to summary."""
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
        note += (
            f", file_writes={total_file_writes}, "
            f"file_verified={verified_file_writes}, "
            f"file_pending={pending_file_writes}, "
            f"file_reads={file_read_calls}, "
            f"successful_tools={successful_tool_calls}"
        )
        if total_docs_writes > 0 or total_slides_writes > 0:
            note += (
                f", docs_writes={total_docs_writes}, "
                f"docs_verified={verified_docs_writes}, "
                f"docs_pending={pending_docs_writes}, "
                f"slides_writes={total_slides_writes}, "
                f"slides_verified={verified_slides_writes}, "
                f"slides_pending={pending_slides_writes}"
            )
        if failed:
            note += " (FAILED)"

        if note in base:
            return base

        return f"{base}\n\n{note}"

    def _append_email_verification_note(
        self,
        summary: Optional[str],
        expected_send: bool,
        email_send_calls: int,
        email_draft_calls: int,
        sent_recipients: list[str],
        draft_recipients: list[str],
        placeholder_found: bool = False,
        failed: bool = False,
    ) -> str:
        """Append deterministic email-delivery evidence to summary."""
        base = (summary or "Task completed (no output)").strip()
        note = (
            "Email verification: "
            f"expected_send={str(expected_send).lower()}, "
            f"sent={email_send_calls}, "
            f"drafts={email_draft_calls}"
        )
        if sent_recipients:
            note += f", sent_recipients={','.join(sorted(set(sent_recipients)))}"
        if draft_recipients:
            note += f", draft_recipients={','.join(sorted(set(draft_recipients)))}"
        if placeholder_found:
            note += ", placeholder_reference=true"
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

    def _result_content_indicates_tool_failure(
        self, result_content: Optional[str]
    ) -> bool:
        """Heuristic detection for tool failures represented as plain text."""
        if not isinstance(result_content, str):
            return False

        parsed_payload = self._extract_embedded_json(result_content)
        if isinstance(parsed_payload, dict):
            success_value = parsed_payload.get("success")
            if success_value is False:
                return True

            status_value = parsed_payload.get("status")
            if isinstance(status_value, str) and status_value.lower() in {
                "error",
                "failed",
                "failure",
            }:
                return True

            if any(key in parsed_payload for key in ("error", "exception")):
                if success_value is not True:
                    return True

        lowered = result_content.strip().lower()
        if not lowered:
            return False

        if lowered.startswith("tool error:"):
            return True

        if re.match(r"^(error|failure)\s*[:\-]\s*", lowered):
            return True

        if re.match(r"^failed\s+(to|with|because|while|due)\b", lowered):
            return True

        if re.match(r'^\{\s*"success"\s*:\s*false\b', lowered):
            return True

        known_failure_markers = (
            "path not allowed",
            "no such file or directory",
            "permission denied",
        )
        return any(marker in lowered for marker in known_failure_markers)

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

    def _task_requires_file_writes(self, prompt: Optional[str]) -> bool:
        """Heuristic for tasks that explicitly require local file mutations."""
        if not prompt:
            return False

        prompt_lower = prompt.lower()
        if "sheet" in prompt_lower or "spreadsheet" in prompt_lower:
            return False

        write_keywords = (
            "write",
            "upsert",
            "append",
            "replace",
            "update frontmatter",
            "reflections_file",
            "output_file",
            "target_file",
        )
        file_indicators = (
            "source_book",
            "reflections_file",
            ".md",
            "/users/",
            "write_file",
            "read_file",
        )

        return any(keyword in prompt_lower for keyword in write_keywords) and any(
            indicator in prompt_lower for indicator in file_indicators
        )

    def _task_requires_email_send(self, prompt: Optional[str]) -> bool:
        """Heuristic for prompts that require sending email (not draft-only)."""
        if not prompt:
            return False

        lowered = prompt.lower()
        if "do not send" in lowered or "don't send" in lowered:
            return False

        if "draft" in lowered and "send" not in lowered:
            return False

        email_matches = list(EMAIL_ADDRESS_PATTERN.finditer(prompt))
        if not email_matches:
            return False

        send_context_patterns = (
            r"\bsend(?:\s+an?\s+)?email\s+to\b",
            r"\bsend\s+(?:it|this|that)\s+to\b",
            r"\bsend(?:\s+(?:an?|the|this|that))?\s+(?:update|report|briefing|summary|digest|newsletter|roundup|news\s+summary|top\s+stories|message|results?)\s+to\b",
            r"\bemail(?:\s+(?:this|that|it|the\s+(?:report|briefing|summary|update|digest|newsletter|roundup|news\s+summary|top\s+stories|message)))?\s+to\b",
            r"\b(?:to|recipient|recipient_email|email_to)\s*[:=]\s*$",
        )

        for match in email_matches:
            context_start = max(0, match.start() - 180)
            before_context = lowered[context_start : match.start()]
            if any(
                re.search(pattern, before_context) for pattern in send_context_patterns
            ):
                return True

        return False

    def _extract_expected_write_file_paths(self, prompt: Optional[str]) -> set[str]:
        """Extract expected output file paths from prompt labels."""
        if not prompt:
            return set()

        matches = re.findall(
            r"(?im)^\s*(?:reflections_file|target_file|output_file|write_file|destination_file)\s*:\s*(.+?)\s*$",
            prompt,
        )
        paths: set[str] = set()
        for match in matches:
            normalized = self._normalize_file_path(match)
            if normalized:
                paths.add(normalized)
        return paths

    def _task_requires_non_destructive_updates(self, prompt: Optional[str]) -> bool:
        """Detect tasks that require preserving existing entries by default."""
        if not prompt:
            return False

        lowered = prompt.lower()
        non_destructive_keywords = (
            "preserve",
            "do not delete",
            "do not replace existing",
            "keep existing",
            "append",
            "upsert",
            "non-destructive",
        )
        return any(keyword in lowered for keyword in non_destructive_keywords)

    def _extract_file_path_from_arguments(
        self, arguments: Optional[dict]
    ) -> Optional[str]:
        """Extract local path argument from file tool calls."""
        if not isinstance(arguments, dict):
            return None

        for key in ("path", "file_path", "filepath"):
            value = arguments.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    def _normalize_email_tool_arguments(
        self,
        tool_name: str,
        arguments: Optional[dict],
    ) -> dict:
        """Normalize email send/draft arguments for deterministic formatting."""
        if not isinstance(arguments, dict):
            return {}

        normalized = dict(arguments)
        if tool_name not in EMAIL_SEND_TOOLS and tool_name not in EMAIL_DRAFT_TOOLS:
            return normalized

        body = normalized.get("body")
        if isinstance(body, str):
            normalized_body = self._normalize_escaped_email_body(body)
            if normalized_body != body:
                normalized["body"] = normalized_body
                body = normalized_body
                logger.warning(
                    "[TASK_EXEC] Normalized email args: decoded escaped control sequences in body (tool=%s)",
                    tool_name,
                )

        is_html = normalized.get("is_html")
        if (
            is_html is True
            and isinstance(body, str)
            and self._looks_like_markdown_content(body)
            and not self._is_fully_rendered_html(body)
        ):
            extracted_markdown = self._extract_markdown_from_html_wrapper(body)
            if extracted_markdown:
                normalized["body"] = extracted_markdown
            normalized["is_html"] = False
            logger.warning(
                "[TASK_EXEC] Normalized email args: forced is_html=false for markdown body (tool=%s)",
                tool_name,
            )

        return normalized

    def _looks_like_markdown_content(self, text: Optional[str]) -> bool:
        """Detect markdown syntax in email body text."""
        if not isinstance(text, str) or not text.strip():
            return False

        markdown_patterns = (
            r"\*\*.+?\*\*",  # bold
            r"^#{1,6}\s",  # headers
            r"^\s*[-*]\s+",  # unordered list
            r"^\s*\d+\.\s+",  # ordered list
            r"\|.+\|",  # table-ish
            r"```",  # code fence
        )
        return any(
            re.search(pattern, text, flags=re.MULTILINE)
            for pattern in markdown_patterns
        )

    def _normalize_escaped_email_body(self, text: Optional[str]) -> str:
        """Best-effort decode for body strings containing literal escaped controls."""
        if not isinstance(text, str) or not text:
            return text or ""

        escaped_crlf = text.count("\\r\\n")
        escaped_newlines = text.replace("\\r\\n", "").count("\\n") + escaped_crlf
        escaped_tabs = text.count("\\t")
        escaped_controls = escaped_newlines + escaped_tabs
        has_real_newlines = "\n" in text or "\r" in text

        if escaped_controls == 0:
            return text

        candidate = (
            text.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\t", "\t")
        )

        if candidate == text:
            return text

        if escaped_controls >= 2:
            return candidate

        if has_real_newlines:
            return text

        if self._looks_like_markdown_content(candidate):
            return candidate

        return text

    def _is_fully_rendered_html(self, text: Optional[str]) -> bool:
        """Return True only for content that is clearly fully-rendered HTML."""
        if not isinstance(text, str) or not text.strip():
            return False

        stripped = text.strip()
        has_html_root = bool(
            re.search(r"<\s*!doctype\s+html|<\s*html(\s|>)", stripped, re.IGNORECASE)
        )

        if has_html_root:
            html_body = self._extract_html_body_fragment(stripped)
            body_for_check = html_body or stripped
            return not self._looks_like_markdown_content(body_for_check)

        structural_tags = re.findall(
            r"<\s*(div|section|article|main|header|footer|table|thead|tbody|tr|th|td|p|ul|ol|li|h[1-6]|blockquote|pre)(\s|>)",
            stripped,
            flags=re.IGNORECASE,
        )
        if len(structural_tags) < 5:
            return False

        return not self._looks_like_markdown_content(stripped)

    def _extract_html_body_fragment(self, text: str) -> str:
        """Extract body payload from HTML wrapper when available."""
        if not text:
            return ""

        body_match = re.search(
            r"<body[^>]*>(?P<body>.*?)</body>",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if not body_match:
            return ""

        return body_match.group("body").strip()

    def _extract_markdown_from_html_wrapper(self, text: Optional[str]) -> str:
        """Extract markdown payload from HTML wrapper templates when present."""
        if not isinstance(text, str):
            return ""

        candidate = text

        body_match = re.search(
            r"<body[^>]*>(?P<body>.*?)</body>",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if body_match:
            candidate = body_match.group("body")

        candidate = re.sub(
            r"<style[^>]*>.*?</style>",
            "",
            candidate,
            flags=re.IGNORECASE | re.DOTALL,
        )
        candidate = re.sub(
            r"</?(?:html|head|body|meta|title|doctype)[^>]*>",
            "",
            candidate,
            flags=re.IGNORECASE,
        )

        return candidate.strip()

    def _extract_email_recipients(self, arguments: Optional[dict]) -> list[str]:
        """Extract and normalize recipient email addresses from tool args."""
        if not isinstance(arguments, dict):
            return []

        candidates: list[str] = []
        for key in ("to", "cc", "bcc", "recipient", "recipients"):
            value = arguments.get(key)
            if isinstance(value, str):
                candidates.append(value)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, str):
                        candidates.append(item)

        recipients: list[str] = []
        seen: set[str] = set()
        for candidate in candidates:
            for match in EMAIL_ADDRESS_PATTERN.findall(candidate):
                normalized = match.strip().lower()
                if normalized and normalized not in seen:
                    seen.add(normalized)
                    recipients.append(normalized)

        return recipients

    def _email_body_references_chat_context(self, body: Optional[str]) -> bool:
        """Detect placeholder language that points to chat context."""
        if not isinstance(body, str) or not body.strip():
            return False

        lowered = body.lower()
        return any(phrase in lowered for phrase in EMAIL_CHAT_REFERENCE_PHRASES)

    def _extract_file_write_mode(self, arguments: Optional[dict]) -> Optional[str]:
        """Extract normalized write mode argument from file tool calls."""
        if not isinstance(arguments, dict):
            return None

        mode = arguments.get("mode")
        if not isinstance(mode, str):
            return None

        normalized = mode.strip().lower()
        return normalized or None

    def _normalize_file_path(self, path_value: Optional[str]) -> Optional[str]:
        """Normalize prompt/tool path strings for comparisons."""
        if not isinstance(path_value, str):
            return None

        candidate = path_value.strip().strip("`\"'")
        if (
            not candidate
            or candidate.startswith("http://")
            or candidate.startswith("https://")
        ):
            return None

        return candidate.rstrip(".,;)")

    def _is_temp_artifact_path(self, path_value: Optional[str]) -> bool:
        """Return True for transient artifact files safe to auto-exempt."""
        normalized_path = self._normalize_file_path(path_value)
        if not normalized_path:
            return False

        is_tmp_path = normalized_path.startswith("/tmp/") or normalized_path.startswith(
            "/private/tmp/"
        )
        if not is_tmp_path:
            return False

        file_name = Path(normalized_path).name.lower()
        if file_name.startswith("margot-task-"):
            return True
        if "newsletter-pass" in file_name:
            return True
        if "newsletter-final-" in file_name:
            return True
        if re.search(r"(?:^|[-_])pass\d*(?:[-_.]|$)", file_name):
            return True
        if re.search(r"(?:^|[-_])final(?:[-_.]|$)", file_name):
            return True
        return False

    def _summary_marks_recurring_task_complete(self, summary: Optional[str]) -> bool:
        """Detect explicit completion sentinels for recurring tasks."""
        if not summary:
            return False

        content = summary.strip()
        if not content:
            return False

        if re.search(r"\[\s*task_complete\s*\]", content, flags=re.IGNORECASE):
            return True

        return bool(
            re.search(
                r"\brun_status\s*[:=]\s*(book_complete|book_complete_already|complete|completed)\b",
                content,
                flags=re.IGNORECASE,
            )
        )

    def _task_requests_self_verification_status(self, prompt: Optional[str]) -> bool:
        """Detect prompts that require explicit VERIFIED true/false status output."""
        if not prompt:
            return False

        lowered = prompt.lower()
        return "run_status" in lowered and "verified" in lowered

    def _extract_task_tags(self, task_metadata: Optional[dict | str]) -> list[str]:
        """Extract normalized task tags from scheduled task metadata."""
        metadata_obj = task_metadata
        if isinstance(metadata_obj, str):
            try:
                metadata_obj = json.loads(metadata_obj)
            except Exception:
                return []
        if not isinstance(metadata_obj, dict):
            return []

        raw_tags = metadata_obj.get("tags")
        if isinstance(raw_tags, str):
            raw_tags = [raw_tags]
        if not isinstance(raw_tags, list):
            return []

        tags: list[str] = []
        seen: set[str] = set()
        for tag in raw_tags:
            if not isinstance(tag, str):
                continue
            normalized = tag.strip().lower()
            if not normalized or normalized in seen:
                continue
            tags.append(normalized)
            seen.add(normalized)

        return tags

    def _derive_automatic_task_tags(
        self,
        prompt: Optional[str],
        task_name: Optional[str] = None,
        task_description: Optional[str] = None,
    ) -> list[str]:
        """Derive implicit skill-selection tags from scheduled-task text."""
        text_parts = []
        for value in (prompt, task_name, task_description):
            if isinstance(value, str) and value.strip():
                text_parts.append(value)

        if not text_parts:
            return []

        combined_text = "\n".join(text_parts)
        tags: list[str] = []

        if EMAIL_ADDRESS_PATTERN.search(combined_text):
            tags.extend(["email", "gmail"])

        # Only auto-tag newsletter synonyms when there's also delivery intent
        # (email/send/draft/recipient context). Without this guard, prompts like
        # "top stories to Sheets" would over-inject newsletter rules.
        has_delivery_intent = bool(
            _DELIVERY_INTENT_KEYWORDS.search(combined_text)
            or self._task_requires_email_send(combined_text)
        )
        if has_delivery_intent and _NEWSLETTER_SYNONYM_KEYWORDS.search(combined_text):
            tags.append("newsletter")

        normalized: list[str] = []
        seen: set[str] = set()
        for tag in tags:
            cleaned = tag.strip().lower()
            if not cleaned or cleaned in seen:
                continue
            normalized.append(cleaned)
            seen.add(cleaned)

        return normalized

    def _build_execution_run_diagnostics(
        self,
        execution_id,
        status: str,
        duration_ms: Optional[int],
        tool_calls: int,
        iterations: int,
        skill_diagnostics: Optional[dict] = None,
        verification_state: Optional[dict] = None,
    ) -> dict:
        """Build persisted per-execution diagnostics payload for frontend display."""
        diagnostics: dict = {
            "execution_id": str(execution_id),
            "status": status,
            "duration_ms": int(duration_ms or 0),
            "tool_calls": int(tool_calls or 0),
            "iterations": int(iterations or 0),
        }

        if isinstance(skill_diagnostics, dict):
            task_tags = skill_diagnostics.get("task_tags")
            if isinstance(task_tags, list):
                diagnostics["task_tags"] = [
                    str(tag).strip().lower()
                    for tag in task_tags
                    if isinstance(tag, str) and str(tag).strip()
                ]

            auto_tags = skill_diagnostics.get("auto_derived_tags")
            if isinstance(auto_tags, list):
                diagnostics["auto_derived_tags"] = [
                    str(tag).strip().lower()
                    for tag in auto_tags
                    if isinstance(tag, str) and str(tag).strip()
                ]

            available_skills = skill_diagnostics.get("available_skills")
            if isinstance(available_skills, list):
                diagnostics["available_skills"] = [
                    str(name).strip()
                    for name in available_skills
                    if isinstance(name, str) and str(name).strip()
                ]

            injected_skills = skill_diagnostics.get("injected_skills")
            if isinstance(injected_skills, list):
                diagnostics["injected_skills"] = [
                    str(name).strip()
                    for name in injected_skills
                    if isinstance(name, str) and str(name).strip()
                ]

            if isinstance(skill_diagnostics.get("skill_context_chars"), int):
                diagnostics["skill_context_chars"] = int(
                    skill_diagnostics["skill_context_chars"]
                )

        if isinstance(verification_state, dict):
            diagnostics["successful_tool_calls"] = int(
                verification_state.get("successful_tool_calls", 0)
            )

            email_send_calls = int(verification_state.get("email_send_calls", 0))
            if email_send_calls > 0:
                diagnostics["email_send_calls"] = email_send_calls

            email_draft_calls = int(verification_state.get("email_draft_calls", 0))
            if email_draft_calls > 0:
                diagnostics["email_draft_calls"] = email_draft_calls

            sent_email_recipients = [
                str(recipient).strip().lower()
                for recipient in verification_state.get("sent_email_recipients", [])
                if isinstance(recipient, str) and str(recipient).strip()
            ]
            if sent_email_recipients:
                diagnostics["sent_email_recipients"] = sent_email_recipients

            draft_email_recipients = [
                str(recipient).strip().lower()
                for recipient in verification_state.get("draft_email_recipients", [])
                if isinstance(recipient, str) and str(recipient).strip()
            ]
            if draft_email_recipients:
                diagnostics["draft_email_recipients"] = draft_email_recipients

            if verification_state.get("email_body_placeholder_hit"):
                diagnostics["email_body_placeholder_hit"] = True

        return diagnostics

    def _persist_large_tool_artifact_if_needed(
        self,
        tool_name: str,
        tool_succeeded: bool,
        result_content: Optional[str],
    ) -> Optional[dict]:
        """Persist large eligible tool outputs to /tmp and return artifact metadata."""
        if not tool_succeeded or not isinstance(result_content, str):
            return None

        threshold = LARGE_RESULT_ARTIFACT_THRESHOLDS.get(tool_name)
        if threshold is None:
            return None

        payload_chars = len(result_content)
        if payload_chars < threshold:
            return None

        captured_at = datetime.now(timezone.utc)
        timestamp = captured_at.strftime("%Y%m%d-%H%M%S")
        tool_slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", tool_name).strip("-")
        tool_slug = tool_slug or "tool"
        artifact_path = (
            Path("/tmp")
            / f"margot-task-{tool_slug}-{timestamp}-{_uuid.uuid4().hex[:8]}.json"
        )

        parsed_payload = self._extract_embedded_json(result_content)
        artifact_payload = {
            "tool_name": tool_name,
            "captured_at": captured_at.isoformat(),
            "chars": payload_chars,
            "result": parsed_payload if parsed_payload is not None else result_content,
        }

        try:
            artifact_path.write_text(
                json.dumps(artifact_payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            logger.info(
                "[TASK_EXEC][ARTIFACT] Saved large tool output | tool=%s chars=%d path=%s",
                tool_name,
                payload_chars,
                artifact_path,
            )
            return {
                "path": str(artifact_path),
                "tool_name": tool_name,
                "chars": payload_chars,
                "captured_at": captured_at.isoformat(),
            }
        except Exception:
            logger.exception(
                "[TASK_EXEC][ARTIFACT] Failed to persist large tool output | tool=%s",
                tool_name,
            )
            return None

    def _load_scheduled_task_runtime_skill_template(self) -> str:
        """Load the scheduled task runtime skill from editable markdown file."""
        try:
            text = SCHEDULED_TASK_RUNTIME_SKILL_FILE.read_text(encoding="utf-8").strip()
            if text:
                return text
        except FileNotFoundError:
            logger.warning(
                "[TASK_EXEC] Runtime skill file missing: %s",
                SCHEDULED_TASK_RUNTIME_SKILL_FILE,
            )
        except Exception:
            logger.exception(
                "[TASK_EXEC] Failed reading runtime skill file: %s",
                SCHEDULED_TASK_RUNTIME_SKILL_FILE,
            )

        return (
            "Scheduled Task Runtime Skill\n\n"
            "- Re-read the full user prompt before acting and again before final output.\n"
            "- Execute the task with tools; do not claim work that tool calls did not perform.\n"
            "- After each write/mutation, read back and verify the exact target state.\n"
            "- If verification fails, run RESET protocol before final answer:\n"
            "  1) Re-read prompt and constraints\n"
            "  2) Re-read current target state\n"
            "  3) Identify mismatch\n"
            "  4) Apply one corrective action\n"
            "  5) Verify again\n"
            "- If still not verified, return explicit failure details instead of success."
        )

    def _extract_self_reported_verification(
        self, content: Optional[str]
    ) -> Optional[bool]:
        """Parse VERIFIED:true/false markers from model output.

        Returns True/False when explicitly present, else None.
        """
        if not content:
            return None

        matches = re.findall(
            r"\bverified\b\s*[:=]\s*[*_`~\-]*\s*(true|false)\b",
            content,
            flags=re.IGNORECASE,
        )
        if not matches:
            return None

        return matches[-1].lower() == "true"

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
        return (
            "spreadsheet" in lowered
            or "file write" in lowered
            or "email" in lowered
            or "placeholder" in lowered
            or "successful tool execution" in lowered
            or "read-back verification" in lowered
            or "self-reported verification failure" in lowered
        )

    def _build_scheduled_task_runtime_skill(self, prompt: Optional[str]) -> str:
        """Universal runtime behavior contract injected for scheduled tasks."""
        base_skill = self._load_scheduled_task_runtime_skill_template()
        output_contract = (
            "When the task prompt asks for status fields (for example RUN_STATUS or "
            "VERIFIED), always output them explicitly and truthfully."
            if self._task_requests_self_verification_status(prompt)
            else ""
        )
        if not output_contract:
            return base_skill
        return f"{base_skill}\n\n- {output_contract}"

    def _build_verification_retry_instruction(
        self,
        total_writes: int,
        verified_writes: int,
        pending_writes: int,
        rows_written: int,
        analyzed_url_count: int,
        expected_url_count: int,
        total_file_writes: int = 0,
        verified_file_writes: int = 0,
        pending_file_writes: int = 0,
        file_read_calls: int = 0,
        successful_tool_calls: int = 0,
        expected_email_send: bool = False,
        email_send_calls: int = 0,
        email_draft_calls: int = 0,
    ) -> str:
        """Construct a targeted correction message for continuation retries."""
        return (
            "Verification guard failed on your previous completion. Continue the SAME task "
            "and fix missing execution/verification before giving a final summary.\n\n"
            "RESET protocol for this retry:\n"
            "1) Re-read the original task prompt and constraints.\n"
            "2) Re-read the current target state from tools/files/sheets.\n"
            "3) Identify the exact mismatch causing verification failure.\n"
            "4) Apply corrective actions only for that mismatch.\n"
            "5) Re-verify and only then finalize.\n\n"
            "Observed state:\n"
            f"- successful tool calls: {successful_tool_calls}\n"
            f"- spreadsheet writes: {total_writes}\n"
            f"- verified writes: {verified_writes}\n"
            f"- pending writes: {pending_writes}\n"
            f"- rows written: {rows_written}\n"
            f"- URLs analyzed: {analyzed_url_count}/{expected_url_count}\n\n"
            f"- file writes: {total_file_writes}\n"
            f"- file verified reads: {verified_file_writes}\n"
            f"- pending file verifications: {pending_file_writes}\n"
            f"- file read calls: {file_read_calls}\n"
            f"- expected email send: {str(expected_email_send).lower()}\n"
            f"- email send calls: {email_send_calls}\n"
            f"- email draft calls: {email_draft_calls}\n\n"
            "Required now:\n"
            "1) Execute missing required tool actions (writes/upserts) for the task.\n"
            "2) Execute read-back verification for every write target before final output.\n"
            "3) If an email must be sent, use a send tool (not draft-only behavior).\n"
            "4) Only after successful verification, produce the final response."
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
        run_diagnostics: Optional[dict] = None,
    ):
        diagnostics_payload = (
            run_diagnostics if isinstance(run_diagnostics, dict) else {}
        )
        async with get_db_session() as db:
            try:
                await db.execute(
                    text("""
                        UPDATE task_executions
                        SET status = :status,
                            summary = :summary,
                            error = :error,
                            duration_ms = :duration_ms,
                            tool_calls = :tool_calls,
                            iterations = :iterations,
                            run_diagnostics = CAST(:run_diagnostics AS jsonb),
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
                        "run_diagnostics": json.dumps(
                            diagnostics_payload, ensure_ascii=False
                        ),
                    },
                )
            except Exception as exc:
                if "run_diagnostics" not in str(exc):
                    raise
                logger.warning(
                    "[TASK_EXEC] run_diagnostics column unavailable; applying legacy task_executions update"
                )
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

    async def _mark_execution_abandoned(self, execution_id, reason: str):
        """Mark a stale running execution as error when continuation state is missing."""
        async with get_db_session() as db:
            await db.execute(
                text(
                    """
                    UPDATE task_executions
                    SET status = 'error',
                        error = :reason,
                        completed_at = NOW()
                    WHERE id = :id AND status = 'running'
                    """
                ),
                {"id": execution_id, "reason": reason[:2000]},
            )

    async def _update_task_success(
        self, task: dict, summary: str, mark_completed: bool = False
    ):
        async with get_db_session() as db:
            if mark_completed:
                await db.execute(
                    text("""
                        UPDATE scheduled_tasks
                        SET last_run_at = NOW(),
                            last_run_status = 'ok',
                            last_run_summary = :summary,
                            last_error = NULL,
                            consecutive_errors = 0,
                            status = 'completed',
                            next_run_at = NULL,
                            updated_at = NOW()
                        WHERE id = :id
                    """),
                    {"id": task["id"], "summary": summary[:1000] if summary else None},
                )
                return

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

    async def _notify_success(
        self,
        task: dict,
        summary: str,
        execution_id,
        completion: bool = False,
    ):
        try:
            if not settings.notification_orchestrator_enabled:
                return

            from app.services.notification_orchestrator import NotificationOrchestrator

            orchestrator = NotificationOrchestrator.get_instance()
            title = task["name"]
            body = (summary or "Task completed successfully")[:200]
            notification_type = "task_success"

            if completion:
                title = f"Task Completed: {task['name']}"
                body = (summary or "Recurring task marked complete")[:200]
                notification_type = "task_completed"

            await orchestrator.dispatch(
                user_id=task["user_id"],
                title=title,
                body=body,
                event_type="task_success",
                priority="normal",
                payload={
                    "extra_payload": {
                        "notification_type": notification_type,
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
