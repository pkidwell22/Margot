"""SSE streaming utilities extracted from chat.py (IDES-002B)."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, AsyncGenerator, Optional

from app.services.llm_service import get_llm_service

logger = logging.getLogger(__name__)

llm_service = get_llm_service()


def emit_status(status: str, detail: str = "") -> str:
    """
    Create a status event SSE message for the frontend.

    Status types:
    - analyzing: Understanding the query
    - tool_call: Executing a tool
    - processing: Analyzing results
    - thinking: Deciding next steps
    - generating: Writing final response

    Args:
        status: The status type
        detail: Optional detail message

    Returns:
        SSE-formatted status event string
    """
    event_data = {
        "type": "status",
        "status": status,
        "detail": detail,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return f"data: {json.dumps(event_data)}\n\n"


def emit_done(reason: str = "completed", **extra: Any) -> str:
    event_data = {
        "type": "done",
        "reason": reason,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    event_data.update(extra)
    return f"data: {json.dumps(event_data)}\n\n"


def emit_heartbeat() -> str:
    event_data = {
        "type": "heartbeat",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return f"data: {json.dumps(event_data)}\n\n"


async def with_heartbeat(
    stream: AsyncGenerator[str, None], interval_seconds: float = 15.0
) -> AsyncGenerator[str, None]:
    iterator = stream.__aiter__()
    next_task: asyncio.Task | None = None

    try:
        while True:
            if next_task is None:
                next_task = asyncio.create_task(iterator.__anext__())

            done, _ = await asyncio.wait({next_task}, timeout=interval_seconds)

            if done:
                try:
                    yield next_task.result()
                except StopAsyncIteration:
                    break
                next_task = None
            else:
                # Timeout — emit heartbeat but keep the same task alive
                yield emit_heartbeat()
    finally:
        if next_task is not None and not next_task.done():
            next_task.cancel()
            try:
                await next_task
            except (asyncio.CancelledError, StopAsyncIteration):
                pass


async def stream_sse_response(
    messages: list[dict],
    model: Optional[str],
    temperature: float,
    max_tokens: int,
):
    """Convert LLM stream to SSE format (legacy, without tool calling)."""
    try:
        async for chunk in llm_service.stream_completion(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        ):
            # SSE format with JSON payload
            data = json.dumps({"content": chunk})
            yield f"data: {data}\n\n"

        # Send completion signal
        yield "data: [DONE]\n\n"

    except Exception as e:
        # Send error in SSE format
        error_data = json.dumps({"error": str(e)})
        yield f"data: {error_data}\n\n"


def build_sse_headers(conv_id: Optional[str] = None) -> dict:
    """Build standard SSE response headers.

    Args:
        conv_id: Optional conversation ID to include in X-Conversation-ID header.

    Returns:
        Dict of HTTP headers suitable for SSE StreamingResponse.
    """
    headers = {
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }
    if conv_id:
        headers["X-Conversation-ID"] = str(conv_id)
    return headers
