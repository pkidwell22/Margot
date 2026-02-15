"""SSE queue backpressure helpers (Ticket 03).

Provides safe_queue_put() that drops stale progress events under pressure
while guaranteeing terminal event delivery.
"""

import asyncio
import logging
from contextlib import suppress

logger = logging.getLogger(__name__)

# Terminal event types that are QUEUED as event dicts.
# Note: "[DONE]" is yielded directly by stream generators, not queued.
_TERMINAL_EVENT_TYPES = frozenset(
    {
        "complete",
        "error",
        "deep_v2_complete",
        "deep_v2_error",
        "research_complete",
        "research_error",
    }
)

_dropped_events_counter: int = 0
_coalesced_events_counter: int = 0
_high_water_mark: int = 0


async def safe_queue_put(queue: asyncio.Queue, event: dict, context: str = "") -> bool:
    """Put event on queue. Drop stale progress events under pressure; never drop terminal events."""
    global _dropped_events_counter, _high_water_mark
    event_type = event.get("type", "")

    # Terminal events: MUST be delivered
    if event_type in _TERMINAL_EVENT_TYPES:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            # Evict oldest non-terminal event to make room
            try:
                _evict_oldest_non_terminal(queue)
                queue.put_nowait(event)
            except (asyncio.QueueEmpty, asyncio.QueueFull):
                # Last resort: blocking put with timeout
                put_task = asyncio.create_task(queue.put(event))
                try:
                    await asyncio.wait_for(put_task, timeout=2.0)
                except asyncio.TimeoutError:
                    if not put_task.done():
                        put_task.cancel()
                        with suppress(asyncio.CancelledError):
                            await put_task
                    logger.error(
                        "[SSE_BACKPRESSURE] Terminal event LOST type=%s context=%s — queue stuck",
                        event_type,
                        context,
                    )
                    return False
        _high_water_mark = max(_high_water_mark, queue.qsize())
        return True

    # Non-terminal: try non-blocking put
    try:
        queue.put_nowait(event)
        _high_water_mark = max(_high_water_mark, queue.qsize())
        return True
    except asyncio.QueueFull:
        _dropped_events_counter += 1
        if _dropped_events_counter % 50 == 1:  # Log every 50th drop
            logger.warning(
                "[SSE_BACKPRESSURE] Dropped progress event type=%s context=%s total_dropped=%d",
                event_type,
                context,
                _dropped_events_counter,
            )
        return False


def _evict_oldest_non_terminal(queue: asyncio.Queue):
    """Remove one non-terminal event from the queue to make room for a terminal event."""
    global _coalesced_events_counter
    evicted = False
    temp = []
    while not queue.empty():
        item = queue.get_nowait()
        if (
            not evicted
            and isinstance(item, dict)
            and item.get("type", "") not in _TERMINAL_EVENT_TYPES
        ):
            evicted = True  # Drop this one
            _coalesced_events_counter += 1
            continue
        temp.append(item)
    for item in temp:
        queue.put_nowait(item)


def get_dropped_events_count() -> int:
    """Return total number of dropped events since process start."""
    return _dropped_events_counter


def reset_dropped_events_count():
    """Reset the dropped events counter (for testing)."""
    global _dropped_events_counter
    _dropped_events_counter = 0


def get_coalesced_events_count() -> int:
    """Return total number of events evicted to make room for terminal events."""
    return _coalesced_events_counter


def reset_coalesced_events_count():
    """Reset the coalesced events counter (for testing)."""
    global _coalesced_events_counter
    _coalesced_events_counter = 0


def get_queue_high_water_mark() -> int:
    """Return peak queue depth since process start."""
    return _high_water_mark


def reset_queue_high_water_mark():
    """Reset the high-water mark counter (for testing)."""
    global _high_water_mark
    _high_water_mark = 0
