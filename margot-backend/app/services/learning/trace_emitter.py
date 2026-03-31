"""Universal trace emitter for tool execution telemetry (LOBSTER3-001).

Every call to execute_tool_call() produces a TaskTrace row capturing what was
attempted, what happened, how long it took, and whether the result was later
summarised.  Traces are buffered in-memory and batch-flushed to PostgreSQL.

Public API
----------
emit_trace          – classify + buffer a trace (called from execute_tool_call)
flush_traces        – batch-insert buffered traces, return flushed conv ids
persist_trace       – low-level buffer append (used by emit_trace)
classify_outcome    – pure function: result dict → outcome string
register_trace_id   – store tool_call_id → trace_id mapping
get_trace_id        – look up trace_id by tool_call_id
clear_correlation   – remove correlation entries for a conversation
update_trace_summarizer_fields – mark a trace as summarised (post-hoc)
start_periodic_flush   – start the 60 s background flush loop
stop_periodic_flush    – cancel the background flush loop and drain buffer
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import uuid as _uuid
from datetime import datetime
from typing import Optional, cast
from uuid import UUID

from app.database import get_db_session
from app.models.task_trace import TaskTrace

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
_TRACE_BUFFER_MAX = 50  # auto-flush threshold
_CORRELATION_TTL_SECONDS = 3600  # 1 h safety sweep for stale entries

# ---------------------------------------------------------------------------
# Module-level state
# ---------------------------------------------------------------------------
_buffer_lock = asyncio.Lock()
_trace_buffer: list[TaskTrace] = []

# Forward map: tool_call_id → (trace_id, timestamp)
_trace_correlation: dict[str, tuple[UUID, float]] = {}
# Reverse map: conversation_id → {tool_call_ids}
_conversation_tool_calls: dict[UUID | None, set[str]] = {}

# Background periodic flush task handle
_periodic_flush_task: Optional[asyncio.Task] = None


# ---------------------------------------------------------------------------
# Outcome classification
# ---------------------------------------------------------------------------

_ERROR_PATTERNS = (
    "rate limit",
    "quota exceeded",
    "permission denied",
    "unauthorized",
    "not found",
    "403",
    "429",
)

_EMPTY_COLLECTION_PATTERNS = (
    '"results": []',
    '"messages": []',
    '"rows": []',
    '"items": []',
    '"data": []',
)

_DATA_TOOL_PREFIXES = ("gcloud_", "github_", "search_")


def classify_outcome(tool_name: str, result: dict | None) -> str:
    """Classify a tool execution result as success|error|empty|partial."""
    if result is None:
        return "empty"

    success = result.get("success", True)
    content = str(result.get("content", ""))

    # Some tool routers wrap provider payload as string content.
    # If embedded JSON includes success=false, treat as error.
    nested_success = _extract_nested_success_flag(result.get("content"))

    if not success:
        return "error"
    if nested_success is False:
        return "error"

    # Check for error patterns in nominally-successful responses
    content_lower = content.lower()
    if any(p in content_lower for p in _ERROR_PATTERNS):
        return "error"

    # Check for empty collection results
    if any(p in content for p in _EMPTY_COLLECTION_PATTERNS):
        return "empty"

    if not content or content.strip() in ("", "{}", "[]", "null", "None"):
        return "empty"

    # Suspiciously small results for data-fetch tools
    if len(content) < 50 and tool_name.startswith(_DATA_TOOL_PREFIXES):
        return "partial"

    return "success"


def _extract_nested_success_flag(content: object) -> Optional[bool]:
    """Parse nested JSON success in wrapped tool content payloads."""
    parsed = _extract_embedded_json(content)
    if isinstance(parsed, dict) and isinstance(parsed.get("success"), bool):
        return parsed["success"]
    return None


def _extract_embedded_json(content: object) -> dict | None:
    """Best-effort JSON parsing for markdown/result-wrapped payloads."""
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


# ---------------------------------------------------------------------------
# Result summary extraction
# ---------------------------------------------------------------------------


def _extract_result_summary(result: dict | None, outcome: str) -> str | None:
    """Extract a short summary from the tool result for quick inspection."""
    if result is None:
        return None
    content = str(result.get("content", ""))
    if not content:
        return None
    # Truncate to a reasonable length for storage
    return content[:500] if len(content) > 500 else content


def _extract_error_info(
    result: dict | None, outcome: str
) -> tuple[str | None, str | None]:
    """Extract error_message and error_type from a failed result."""
    if outcome != "error" or result is None:
        return None, None
    content = str(result.get("content", ""))
    # Try to infer error type from content
    error_type = None
    content_lower = content.lower()
    if "rate limit" in content_lower or "429" in content_lower:
        error_type = "RateLimitError"
    elif "permission denied" in content_lower or "403" in content_lower:
        error_type = "PermissionError"
    elif "unauthorized" in content_lower:
        error_type = "AuthorizationError"
    elif "not found" in content_lower:
        error_type = "NotFoundError"
    elif "quota exceeded" in content_lower:
        error_type = "QuotaExceededError"
    elif "timeout" in content_lower:
        error_type = "TimeoutError"
    return content[:1000] if len(content) > 1000 else content, error_type


# ---------------------------------------------------------------------------
# Core emitter
# ---------------------------------------------------------------------------


async def emit_trace(
    tool_name: str,
    tool_arguments: dict,
    result: dict,
    duration_ms: int,
    *,
    conversation_id: UUID | None = None,
    user_id: str | None = None,
    iteration: int | None = None,
    source: str = "coordinator",
    tool_call_id: str | None = None,
    user_intent: str | None = None,
    user_message_id: UUID | str | None = None,
) -> None:
    """Classify outcome, create TaskTrace, buffer for batch persist.

    Never raises — all exceptions are caught and logged.
    """
    try:
        # Normalize user_id: DB default="system" only applies when ORM doesn't
        # set the column at all. Since we always set it, normalize here.
        user_id = user_id or "system"

        # Normalize user_message_id to UUID if passed as string
        _user_msg_id: UUID | None = None
        if user_message_id is not None:
            _user_msg_id = (
                user_message_id
                if isinstance(user_message_id, UUID)
                else UUID(str(user_message_id))
            )

        outcome = classify_outcome(tool_name, result)
        result_summary = _extract_result_summary(result, outcome)
        error_message, error_type = _extract_error_info(result, outcome)
        content = str(result.get("content", "")) if result else ""

        trace_id = _uuid.uuid4()
        trace = TaskTrace(
            id=trace_id,
            conversation_id=conversation_id,
            user_message_id=_user_msg_id,
            user_id=user_id,
            iteration=iteration,
            source=source,
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            tool_arguments=tool_arguments,
            user_intent=user_intent,
            outcome=outcome,
            result_summary=result_summary,
            error_message=error_message,
            error_type=error_type,
            duration_ms=duration_ms,
            result_size_chars=len(content),
            was_summarized=False,
            diagnosed=False,
            created_at=datetime.utcnow(),
        )

        # Register correlation if tool_call_id is present
        if tool_call_id:
            register_trace_id(tool_call_id, trace_id, conversation_id)

        await persist_trace(trace)

    except Exception:
        logger.exception("[TRACE] Failed to emit trace for %s", tool_name)


# ---------------------------------------------------------------------------
# Buffer management
# ---------------------------------------------------------------------------


async def persist_trace(trace: TaskTrace) -> None:
    """Append trace to buffer, auto-flush at threshold. Never raises."""
    try:
        async with _buffer_lock:
            _trace_buffer.append(trace)
            if len(_trace_buffer) >= _TRACE_BUFFER_MAX:
                await _flush_locked()
    except Exception:
        logger.exception("[TRACE] persist_trace failed")


async def flush_traces() -> set[UUID | None]:
    """Batch-insert all buffered traces. Returns set of flushed conversation_ids."""
    try:
        async with _buffer_lock:
            return await _flush_locked()
    except Exception:
        logger.exception("[TRACE] flush_traces failed")
        return set()


async def _flush_locked() -> set[UUID | None]:
    """Internal: batch insert. Caller must hold _buffer_lock."""
    global _trace_buffer

    if not _trace_buffer:
        return set()

    to_flush = _trace_buffer
    _trace_buffer = []

    # Collect conversation_ids before flushing
    conv_ids: set[UUID | None] = {
        cast(UUID | None, getattr(t, "conversation_id", None)) for t in to_flush
    }

    try:
        async with get_db_session() as db:
            db.add_all(to_flush)
        logger.info(
            "[TRACE] Flushed %d traces (conversations: %s)",
            len(to_flush),
            len(conv_ids),
        )
    except Exception:
        logger.exception("[TRACE] DB flush failed for %d traces", len(to_flush))
        # Put traces back so they aren't lost
        _trace_buffer = to_flush + _trace_buffer
        return set()

    # Sweep stale correlation entries on every successful flush
    _sweep_stale_correlations()

    return conv_ids


# ---------------------------------------------------------------------------
# Correlation map
# ---------------------------------------------------------------------------


def register_trace_id(
    tool_call_id: str, trace_id: UUID, conversation_id: UUID | None = None
) -> None:
    """Register tool_call_id -> trace_id mapping for summarizer correlation."""
    _trace_correlation[tool_call_id] = (trace_id, time.monotonic())
    _conversation_tool_calls.setdefault(conversation_id, set()).add(tool_call_id)


def get_trace_id(tool_call_id: str) -> UUID | None:
    """Look up trace_id by tool_call_id after summarization."""
    entry = _trace_correlation.get(tool_call_id)
    return entry[0] if entry else None


def clear_correlation(conversation_id: UUID | None) -> None:
    """Remove only this conversation's correlation entries."""
    tool_call_ids = _conversation_tool_calls.pop(conversation_id, set())
    for tcid in tool_call_ids:
        _trace_correlation.pop(tcid, None)


def _sweep_stale_correlations() -> None:
    """Remove correlation entries older than TTL to prevent memory leaks."""
    cutoff = time.monotonic() - _CORRELATION_TTL_SECONDS
    stale_keys = [k for k, (_, ts) in _trace_correlation.items() if ts < cutoff]
    for k in stale_keys:
        _trace_correlation.pop(k, None)
    # Also clean reverse map entries that reference removed keys
    for conv_id in list(_conversation_tool_calls):
        _conversation_tool_calls[conv_id] -= set(stale_keys)
        if not _conversation_tool_calls[conv_id]:
            del _conversation_tool_calls[conv_id]
    if stale_keys:
        logger.info("[TRACE] Swept %d stale correlation entries", len(stale_keys))


# ---------------------------------------------------------------------------
# Post-hoc summarizer update
# ---------------------------------------------------------------------------


async def update_trace_summarizer_fields(
    trace_id: UUID,
    was_summarized: bool,
    preserved_fields: dict | None = None,
    processing_mode: str | None = None,
    processing_strategy: str | None = None,
    original_chars: int | None = None,
    laundered_chars: int | None = None,
) -> None:
    """Update summarizer fields for buffered or already-flushed traces.

    In normal chat flow, tool results can be summarized before buffered traces are
    flushed to DB. Handle that by updating the in-memory trace first when present,
    then fall back to a DB update for already-flushed rows.

    Optional kwargs (processing_mode, original_chars, laundered_chars) are stored
    in summarizer_preserved_fields for richer observability. Existing callers that
    only pass was_summarized continue to work unchanged.
    """
    # Merge new CL metadata into preserved_fields if provided
    if (
        processing_mode is not None
        or processing_strategy is not None
        or original_chars is not None
        or laundered_chars is not None
    ):
        preserved_fields = preserved_fields or {}
        if processing_mode is not None:
            preserved_fields["processing_mode"] = processing_mode
        if processing_strategy is not None:
            preserved_fields["processing_strategy"] = processing_strategy
        if original_chars is not None:
            preserved_fields["original_chars"] = original_chars
        if laundered_chars is not None:
            preserved_fields["laundered_chars"] = laundered_chars

    try:
        # First: update in-memory buffered trace (common case before flush).
        async with _buffer_lock:
            for trace_obj in _trace_buffer:
                buffered_trace_id = getattr(trace_obj, "id", None)
                if str(buffered_trace_id) == str(trace_id):
                    setattr(trace_obj, "was_summarized", was_summarized)
                    setattr(
                        trace_obj,
                        "summarizer_preserved_fields",
                        preserved_fields,
                    )
                    return

        # Fallback: update persisted trace row in DB.
        from sqlalchemy import update

        async with get_db_session() as db:
            stmt = (
                update(TaskTrace)
                .where(TaskTrace.id == trace_id)
                .values(
                    was_summarized=was_summarized,
                    summarizer_preserved_fields=preserved_fields,
                )
            )
            await db.execute(stmt)
    except Exception:
        logger.exception(
            "[TRACE] Failed to update summarizer fields for trace %s", trace_id
        )


# ---------------------------------------------------------------------------
# Periodic flush background task
# ---------------------------------------------------------------------------


async def _periodic_flush_loop() -> None:
    """Background task: flush buffer every 60s to prevent stale traces."""
    while True:
        await asyncio.sleep(60)
        try:
            await flush_traces()
        except Exception:
            logger.exception("[TRACE] Periodic flush error")


async def start_periodic_flush() -> None:
    """Start the periodic flush background task. Idempotent."""
    global _periodic_flush_task
    if _periodic_flush_task is None or _periodic_flush_task.done():
        _periodic_flush_task = asyncio.create_task(_periodic_flush_loop())
        logger.info("[TRACE] Periodic flush task started (60s interval)")


async def stop_periodic_flush() -> None:
    """Cancel the periodic flush task and drain the buffer."""
    global _periodic_flush_task
    if _periodic_flush_task and not _periodic_flush_task.done():
        _periodic_flush_task.cancel()
        try:
            await _periodic_flush_task
        except asyncio.CancelledError:
            pass
        _periodic_flush_task = None
        logger.info("[TRACE] Periodic flush task stopped")
    # Final drain
    await flush_traces()
    logger.info("[TRACE] Final buffer drain complete")
