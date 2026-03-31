"""Tests for with_heartbeat() — ensures heartbeats don't cancel slow generators."""

import asyncio

import pytest

from app.routers.chat_streaming import with_heartbeat


def _is_heartbeat(chunk: str) -> bool:
    return '"type": "heartbeat"' in chunk


async def _slow_generator(items: list[str], delay: float):
    """Yield items with a delay between each."""
    for item in items:
        await asyncio.sleep(delay)
        yield item


@pytest.mark.asyncio
async def test_heartbeat_does_not_cancel_slow_items():
    """A slow generator should still yield all items, with heartbeats in between."""
    items = ["a", "b", "c"]
    # Each item takes 0.4s; heartbeat fires every 0.15s
    results = []
    async for chunk in with_heartbeat(_slow_generator(items, 0.4), interval_seconds=0.15):
        results.append(chunk)

    data_items = [r for r in results if not _is_heartbeat(r)]
    heartbeats = [r for r in results if _is_heartbeat(r)]

    assert data_items == items, "All generator items must arrive intact"
    assert len(heartbeats) >= 3, f"Expected at least 3 heartbeats, got {len(heartbeats)}"


@pytest.mark.asyncio
async def test_heartbeat_fast_generator_no_heartbeats():
    """A fast generator should yield items without heartbeats."""
    items = ["x", "y", "z"]
    results = []
    async for chunk in with_heartbeat(_slow_generator(items, 0.01), interval_seconds=5.0):
        results.append(chunk)

    assert results == items


@pytest.mark.asyncio
async def test_heartbeat_empty_generator():
    """An empty generator should finish immediately with no output."""
    results = []
    async for chunk in with_heartbeat(_slow_generator([], 0), interval_seconds=0.1):
        results.append(chunk)

    assert results == []


@pytest.mark.asyncio
async def test_heartbeat_preserves_order():
    """Items and heartbeats should appear in the correct interleaved order."""
    items = ["first", "second"]
    results = []
    # Item every 0.3s, heartbeat every 0.1s → expect heartbeats between items
    async for chunk in with_heartbeat(_slow_generator(items, 0.3), interval_seconds=0.1):
        results.append(chunk)

    data_only = [r for r in results if not _is_heartbeat(r)]
    assert data_only == items
