"""Tests for context token cache bounds (Ticket 05)."""

import pytest
from unittest.mock import patch

from app.services.context_manager import _BoundedTokenCache, ContextWindowManager


class TestBoundedTokenCache:
    """Test the _BoundedTokenCache LRU implementation."""

    def test_cache_bounded_at_maxsize(self):
        """Insert more than max entries, verify bounded."""
        cache = _BoundedTokenCache(maxsize=10)
        for i in range(20):
            cache.put(i, i * 100)
        assert len(cache) == 10

    def test_lru_eviction_order(self):
        """Verify LRU eviction order is correct."""
        cache = _BoundedTokenCache(maxsize=2)
        cache.put(1, 100)  # [1]
        cache.put(2, 200)  # [1, 2]
        cache.put(3, 300)  # [2, 3] — 1 evicted (LRU)

        assert cache.get(1) is None  # Evicted
        assert cache.get(2) == 200  # Still present
        assert cache.get(3) == 300  # Still present

    def test_lru_access_refreshes(self):
        """Accessing an entry moves it to most-recently-used."""
        cache = _BoundedTokenCache(maxsize=2)
        cache.put(1, 100)  # [1]
        cache.put(2, 200)  # [1, 2]
        cache.get(1)  # Access 1 → [2, 1]
        cache.put(3, 300)  # [1, 3] — 2 evicted (now LRU)

        assert cache.get(2) is None  # Evicted
        assert cache.get(1) == 100  # Still present
        assert cache.get(3) == 300  # Still present

    def test_hit_miss_counters(self):
        """Verify hit/miss counters increment correctly."""
        cache = _BoundedTokenCache(maxsize=10)
        cache.put(1, 100)

        cache.get(1)  # Hit
        cache.get(1)  # Hit
        cache.get(999)  # Miss

        assert cache.hits == 2
        assert cache.misses == 1

    def test_put_updates_existing(self):
        """Putting an existing key updates its value."""
        cache = _BoundedTokenCache(maxsize=10)
        cache.put(1, 100)
        cache.put(1, 200)
        assert cache.get(1) == 200
        assert len(cache) == 1

    def test_clear(self):
        """Clear empties the cache."""
        cache = _BoundedTokenCache(maxsize=10)
        cache.put(1, 100)
        cache.put(2, 200)
        cache.clear()
        assert len(cache) == 0
        assert cache.get(1) is None


class TestContextWindowManagerCacheStats:
    """Test the get_cache_stats() accessor."""

    def test_cache_stats_accessor(self):
        """Verify get_cache_stats() returns correct shape."""
        with patch("app.services.context_manager.settings") as mock_settings:
            mock_settings.context_token_cache_maxsize = 100
            mgr = ContextWindowManager()

        stats = mgr.get_cache_stats()
        assert "token_cache_size" in stats
        assert "token_cache_maxsize" in stats
        assert "token_cache_hits" in stats
        assert "token_cache_misses" in stats
        assert stats["token_cache_maxsize"] == 100
        assert stats["token_cache_size"] == 0


class TestTokenCountingUnchanged:
    """Verify that token counting returns identical values with bounded cache."""

    def test_token_counting_unchanged(self):
        """Count tokens for a message list, verify result is reasonable."""
        with patch("app.services.context_manager.settings") as mock_settings:
            mock_settings.context_token_cache_maxsize = 100
            mgr = ContextWindowManager()

        messages = [
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": "Hello, how are you?"},
            {"role": "assistant", "content": "I'm doing well, thank you for asking!"},
        ]

        # Count tokens twice — should get same result
        count1 = mgr.count_message_tokens(messages)

        # Invalidate the total cache to force per-message cache to be used
        mgr.invalidate_cache()
        count2 = mgr.count_message_tokens(messages)

        assert count1 == count2
        assert count1 > 0  # Should have some tokens

        # Check cache stats show hits on second call (per-message cache used)
        stats = mgr.get_cache_stats()
        assert stats["token_cache_hits"] > 0


class TestSlidingWindowBehavior:
    """Regression tests for context pruning order/system handling."""

    def test_preserves_multiple_leading_system_messages(self):
        mgr = ContextWindowManager(max_tokens=100000, max_messages=10)

        messages = [
            {"role": "system", "content": "static-system"},
            {"role": "system", "content": "dynamic-context"},
            {"role": "user", "content": "u1"},
            {"role": "assistant", "content": "a1"},
            {"role": "user", "content": "u2"},
            {"role": "assistant", "content": "a2"},
        ]

        result = mgr.apply_sliding_window(messages)
        assert [m["content"] for m in result] == [
            "static-system",
            "dynamic-context",
            "u1",
            "a1",
            "u2",
            "a2",
        ]

    def test_message_limit_applies_to_conversation_turns_only(self):
        mgr = ContextWindowManager(max_tokens=100000, max_messages=3)

        messages = [
            {"role": "system", "content": "s1"},
            {"role": "system", "content": "s2"},
            {"role": "user", "content": "u1"},
            {"role": "assistant", "content": "a1"},
            {"role": "user", "content": "u2"},
            {"role": "assistant", "content": "a2"},
        ]

        result = mgr.apply_sliding_window(messages)
        assert [m["content"] for m in result] == ["s1", "s2", "a1", "u2", "a2"]

    def test_token_limit_keeps_newest_turns_in_chronological_order(self):
        mgr = ContextWindowManager(max_tokens=24, max_messages=10)

        # Make token counting deterministic for this regression test.
        token_map = {
            "s1": 2,
            "s2": 2,
            "u1": 10,
            "a1": 10,
            "u2": 10,
            "a2": 10,
        }

        def fake_count(msg):
            return token_map[msg["content"]]

        mgr._count_single_message_tokens = fake_count

        messages = [
            {"role": "system", "content": "s1"},
            {"role": "system", "content": "s2"},
            {"role": "user", "content": "u1"},
            {"role": "assistant", "content": "a1"},
            {"role": "user", "content": "u2"},
            {"role": "assistant", "content": "a2"},
        ]

        result = mgr.apply_sliding_window(messages)
        assert [m["content"] for m in result] == ["s1", "s2", "u2", "a2"]

    def test_should_prune_ignores_extra_leading_system_messages(self):
        mgr = ContextWindowManager(max_tokens=100000, max_messages=3)

        messages = [
            {"role": "system", "content": "s1"},
            {"role": "system", "content": "s2"},
            {"role": "user", "content": "u1"},
            {"role": "assistant", "content": "a1"},
            {"role": "user", "content": "u2"},
        ]

        # 3 non-system messages == max_messages, so no prune needed.
        assert mgr.should_prune(messages) is False
