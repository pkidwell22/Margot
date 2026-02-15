"""Tests for SSE queue backpressure and event coalescing (Ticket 03)."""

import asyncio
import unittest.mock
import pytest

from app.utils.sse_helpers import (
    safe_queue_put,
    get_dropped_events_count,
    reset_dropped_events_count,
    reset_coalesced_events_count,
    reset_queue_high_water_mark,
)


@pytest.fixture(autouse=True)
def reset_counter():
    """Reset queue counters before each test."""
    reset_dropped_events_count()
    reset_coalesced_events_count()
    reset_queue_high_water_mark()
    yield


class TestBoundedQueueDropsProgress:
    """Test that bounded queue drops progress events when full."""

    @pytest.mark.asyncio
    async def test_bounded_queue_drops_progress_when_full(self):
        queue = asyncio.Queue(maxsize=5)

        # Fill the queue
        for i in range(5):
            await safe_queue_put(queue, {"type": "progress", "i": i})

        # Try to add 5 more progress events — they should be dropped
        for i in range(5, 10):
            result = await safe_queue_put(queue, {"type": "progress", "i": i})
            assert result is False

        assert queue.qsize() == 5
        assert get_dropped_events_count() == 5


class TestTerminalEventsNeverDropped:
    """Test that terminal events are never dropped."""

    @pytest.mark.asyncio
    async def test_terminal_events_never_dropped(self):
        queue = asyncio.Queue(maxsize=5)

        # Fill with progress events
        for i in range(5):
            await safe_queue_put(queue, {"type": "progress", "i": i})

        assert queue.qsize() == 5

        # Put terminal event — should evict a progress event and succeed
        result = await safe_queue_put(queue, {"type": "complete", "data": "final"})
        assert result is True
        assert queue.qsize() == 5  # Still at max, but terminal is in there

        # Drain and verify terminal event is present
        events = []
        while not queue.empty():
            events.append(queue.get_nowait())

        terminal_events = [e for e in events if e["type"] == "complete"]
        assert len(terminal_events) == 1
        assert terminal_events[0]["data"] == "final"


class TestDroppedCounterIncrements:
    """Test that the dropped counter increments correctly."""

    @pytest.mark.asyncio
    async def test_dropped_counter_increments(self):
        queue = asyncio.Queue(maxsize=2)

        # Fill
        await safe_queue_put(queue, {"type": "progress", "i": 0})
        await safe_queue_put(queue, {"type": "progress", "i": 1})

        # Drop 3
        for i in range(3):
            await safe_queue_put(queue, {"type": "progress", "i": i + 2})

        assert get_dropped_events_count() == 3


class TestMixedEventsTerminalPreserved:
    """Test that terminal events are always preserved in mixed scenarios."""

    @pytest.mark.asyncio
    async def test_mixed_events_terminal_preserved(self):
        queue = asyncio.Queue(maxsize=3)

        # Fill with progress
        await safe_queue_put(queue, {"type": "progress", "i": 0})
        await safe_queue_put(queue, {"type": "progress", "i": 1})
        await safe_queue_put(queue, {"type": "progress", "i": 2})

        # Add deep_v2_complete (terminal) — should evict one progress
        result = await safe_queue_put(queue, {"type": "deep_v2_complete"})
        assert result is True

        # Add deep_v2_error (terminal) — should evict another progress
        result = await safe_queue_put(queue, {"type": "deep_v2_error"})
        assert result is True

        # Drain and check both terminal events present
        events = []
        while not queue.empty():
            events.append(queue.get_nowait())

        types = [e["type"] for e in events]
        assert "deep_v2_complete" in types
        assert "deep_v2_error" in types


class TestEmptyQueuePut:
    """Test that putting on an empty bounded queue works normally."""

    @pytest.mark.asyncio
    async def test_empty_queue_put(self):
        queue = asyncio.Queue(maxsize=10)

        result = await safe_queue_put(queue, {"type": "progress"})
        assert result is True
        assert queue.qsize() == 1
        assert get_dropped_events_count() == 0


class TestCancelUnderFullQueue:
    """Test cancel behavior when SSE queue is full."""

    @pytest.mark.asyncio
    async def test_cancel_delivers_error_even_when_queue_full(self):
        """Terminal error event lands via eviction; None sentinel may be dropped."""
        queue = asyncio.Queue(maxsize=3)

        # Fill with progress events
        for i in range(3):
            await safe_queue_put(queue, {"type": "progress", "i": i})

        # Simulate cancel: send terminal error event
        result = await safe_queue_put(
            queue,
            {
                "type": "error",
                "data": {"code": "cancelled", "message": "Cancelled by user"},
            },
            "cancel",
        )
        assert result is True  # Terminal events guaranteed

        # None sentinel should fail on full queue
        sentinel_delivered = True
        try:
            queue.put_nowait(None)
        except asyncio.QueueFull:
            sentinel_delivered = False
        assert sentinel_delivered is False

        # Drain and verify error event present (stream breaks on it)
        events = []
        while not queue.empty():
            events.append(queue.get_nowait())
        types = [e.get("type") if isinstance(e, dict) else "sentinel" for e in events]
        assert "error" in types

    @pytest.mark.asyncio
    async def test_terminal_timeout_returns_false(self):
        """If terminal event can't be delivered within timeout, return False."""
        queue = asyncio.Queue(maxsize=1)

        # Fill with a terminal event (can't be evicted)
        await safe_queue_put(queue, {"type": "complete", "data": "first"})

        # Second terminal can't evict the first, falls to wait_for timeout
        with unittest.mock.patch(
            "app.utils.sse_helpers.asyncio.wait_for", side_effect=asyncio.TimeoutError
        ):
            result = await safe_queue_put(
                queue, {"type": "error", "data": "second"}, "test"
            )
        assert result is False

    @pytest.mark.asyncio
    async def test_terminal_with_none_sentinel_does_not_crash(self):
        """A queued None sentinel should not crash terminal enqueue logic."""
        queue = asyncio.Queue(maxsize=1)
        queue.put_nowait(None)

        with unittest.mock.patch(
            "app.utils.sse_helpers.asyncio.wait_for",
            side_effect=asyncio.TimeoutError,
        ):
            result = await safe_queue_put(
                queue,
                {"type": "error", "data": "sentinel collision"},
                "none_sentinel",
            )

        assert result is False
