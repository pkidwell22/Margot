"""
Context Window Manager for intelligent conversation history management.

Implements sliding window strategy to keep context within token and message limits.
"""

from collections import OrderedDict
from typing import List, Dict, Optional, Any, Tuple
import tiktoken
import logging

from app.config import settings

logger = logging.getLogger(__name__)


class _BoundedTokenCache:
    """LRU cache for message token counts with fixed max size."""

    def __init__(self, maxsize: int):
        self._data: OrderedDict[int, int] = OrderedDict()
        self._maxsize = max(1, maxsize)
        self.hits = 0
        self.misses = 0

    def get(self, key: int) -> Optional[int]:
        if key in self._data:
            self._data.move_to_end(key)
            self.hits += 1
            return self._data[key]
        self.misses += 1
        return None

    def put(self, key: int, value: int):
        if key in self._data:
            self._data.move_to_end(key)
            self._data[key] = value
        else:
            if len(self._data) >= self._maxsize:
                self._data.popitem(last=False)  # Evict LRU
            self._data[key] = value

    def __len__(self):
        return len(self._data)

    def __contains__(self, key: int) -> bool:
        return key in self._data

    def clear(self):
        self._data.clear()


class ContextWindowManager:
    """
    Intelligent context window management with sliding window and token counting.

    Features:
    - Sliding window: Keep last N messages or T tokens
    - System prompt preservation (always included)
    - Recent message prioritization
    - Token counting with bounded LRU caching for performance
    """

    def __init__(
        self,
        max_tokens: int = 50000,  # Target: 50K tokens max
        max_messages: int = 30,  # Keep last 30 messages
        encoding_name: str = "cl100k_base",  # GPT-4 tokenizer
    ):
        """
        Initialize context window manager.

        Args:
            max_tokens: Maximum tokens to keep in context
            max_messages: Maximum number of messages to keep
            encoding_name: Tiktoken encoding to use for token counting
        """
        self.max_tokens = max_tokens
        self.max_messages = max_messages

        # Bounded LRU token counting cache: message content hash -> token count
        self._cache = _BoundedTokenCache(settings.context_token_cache_maxsize)
        # Total tokens cache: (list_id, len, last_content_hash) -> total tokens
        self._total_cache: Optional[Tuple[int, int, int, int]] = (
            None  # (list_id, len, hash, total)
        )

        try:
            self.encoder = tiktoken.get_encoding(encoding_name)
        except Exception as e:
            logger.warning(
                f"Failed to load tiktoken encoding {encoding_name}: {e}. Using fallback."
            )
            # Fallback: rough estimate (1 token ≈ 4 characters)
            self.encoder = None

    def _get_message_hash(self, msg: Dict) -> int:
        """Get a hash for a single message for cache lookup."""
        content = msg.get("content", "")
        if isinstance(content, str):
            content_key = content[:200]  # Use first 200 chars for hash
        else:
            content_key = str(content)[:200]
        tool_calls = msg.get("tool_calls", [])
        return hash((msg.get("role", ""), content_key, len(tool_calls)))

    def _get_list_hash(self, messages: List[Dict]) -> Tuple[int, int, int]:
        """Get a hash tuple for a message list (id, len, last_content_hash)."""
        if not messages:
            return (0, 0, 0)
        last_hash = self._get_message_hash(messages[-1]) if messages else 0
        return (id(messages), len(messages), last_hash)

    def invalidate_cache(self):
        """Clear the total tokens cache (call after modifying message list)."""
        self._total_cache = None

    def count_tokens(self, text: str) -> int:
        """
        Count tokens in text using tiktoken.

        Args:
            text: Text to count tokens for

        Returns:
            Number of tokens
        """
        if not text:
            return 0

        if self.encoder:
            try:
                return len(self.encoder.encode(text))
            except Exception as e:
                logger.warning(f"Tiktoken encoding failed: {e}. Using fallback.")

        # Fallback: rough estimate
        return len(text) // 4

    def _count_single_message_tokens(self, msg: Dict) -> int:
        """Count tokens for a single message (internal, uncached)."""
        tokens = 4  # Overhead per message (role + metadata)

        # Count content
        if "content" in msg:
            if isinstance(msg["content"], str):
                tokens += self.count_tokens(msg["content"])
            elif isinstance(msg["content"], list):
                # Multipart content (images, etc)
                for part in msg["content"]:
                    if isinstance(part, dict) and part.get("type") == "text":
                        tokens += self.count_tokens(part.get("text", ""))

        # Count tool calls
        if "tool_calls" in msg:
            for call in msg["tool_calls"]:
                if "function" in call:
                    tokens += self.count_tokens(
                        call["function"].get("name", "")
                        + call["function"].get("arguments", "")
                    )

        return tokens

    def count_message_tokens(self, messages: List[Dict]) -> int:
        """
        Count total tokens in message list with caching.

        Uses two levels of caching:
        1. Per-message LRU cache: avoids re-tokenizing the same message content
        2. Total cache: avoids iterating when message list hasn't changed

        Args:
            messages: List of message dicts

        Returns:
            Total token count
        """
        if not messages:
            return 0

        # Check total cache first (fastest path)
        list_hash = self._get_list_hash(messages)
        if self._total_cache is not None:
            cached_id, cached_len, cached_hash, cached_total = self._total_cache
            if (cached_id, cached_len, cached_hash) == list_hash:
                return cached_total

        # Count each message, using per-message cache
        total = 0
        for msg in messages:
            msg_hash = self._get_message_hash(msg)
            cached = self._cache.get(msg_hash)
            if cached is not None:
                total += cached
            else:
                msg_tokens = self._count_single_message_tokens(msg)
                self._cache.put(msg_hash, msg_tokens)
                total += msg_tokens

        # Cache the total
        self._total_cache = (*list_hash, total)

        return total

    def _split_leading_system_messages(
        self, messages: List[Dict]
    ) -> Tuple[List[Dict], List[Dict]]:
        """Split contiguous leading system messages from conversation turns."""
        if not messages:
            return [], []

        idx = 0
        total = len(messages)
        while idx < total and messages[idx].get("role") == "system":
            idx += 1

        return messages[:idx], messages[idx:]

    def apply_sliding_window(
        self,
        messages: List[Dict],
    ) -> List[Dict]:
        """
        Apply sliding window to keep context within limits.

        Strategy:
        1. Always keep system message (index 0)
        2. Keep as many recent messages as possible
        3. Enforce both token and message count limits

        Args:
            messages: Full message history

        Returns:
            Pruned message list within limits
        """
        if not messages:
            return []

        # Extract contiguous leading system messages (always keep)
        system_msgs, conversation_msgs = self._split_leading_system_messages(messages)

        # Apply message count limit first
        if len(conversation_msgs) > self.max_messages:
            conversation_msgs = conversation_msgs[-self.max_messages :]
            logger.info(f"Pruned to last {self.max_messages} messages")

        # Calculate system message tokens (use cached single message counts)
        current_tokens = 0
        for system_msg in system_msgs:
            msg_hash = self._get_message_hash(system_msg)
            cached = self._cache.get(msg_hash)
            if cached is not None:
                current_tokens += cached
            else:
                msg_tokens = self._count_single_message_tokens(system_msg)
                self._cache.put(msg_hash, msg_tokens)
                current_tokens += msg_tokens

        # Add messages from newest to oldest until token limit
        selected_reversed: List[Dict] = []
        for msg in reversed(conversation_msgs):
            # Use cached per-message token count
            msg_hash = self._get_message_hash(msg)
            cached = self._cache.get(msg_hash)
            if cached is not None:
                msg_tokens = cached
            else:
                msg_tokens = self._count_single_message_tokens(msg)
                self._cache.put(msg_hash, msg_tokens)

            if current_tokens + msg_tokens <= self.max_tokens:
                selected_reversed.append(msg)
                current_tokens += msg_tokens
            else:
                # Token limit reached - stop adding older messages
                logger.info(f"Reached token limit at {current_tokens} tokens")
                break

        # Restore chronological order for selected conversation turns
        result = list(system_msgs) + list(reversed(selected_reversed))

        # Invalidate total cache since we're returning a new/modified list
        self._total_cache = None

        return result

    def get_context_stats(self, messages: List[Dict]) -> Dict[str, Any]:
        """
        Get statistics about current context.

        Args:
            messages: Message list to analyze

        Returns:
            Statistics dict with counts and utilization
        """
        total_tokens = self.count_message_tokens(messages)

        return {
            "message_count": len(messages),
            "total_tokens": total_tokens,
            "max_tokens": self.max_tokens,
            "max_messages": self.max_messages,
            "utilization_pct": round((total_tokens / max(self.max_tokens, 1)) * 100, 2),
            "tokens_available": max(0, self.max_tokens - total_tokens),
            "messages_available": max(0, self.max_messages - len(messages)),
        }

    def get_cache_stats(self) -> dict:
        """Get token cache statistics for observability."""
        return {
            "token_cache_size": len(self._cache),
            "token_cache_maxsize": self._cache._maxsize,
            "token_cache_hits": self._cache.hits,
            "token_cache_misses": self._cache.misses,
        }

    def should_prune(self, messages: List[Dict]) -> bool:
        """
        Check if context needs pruning.

        Args:
            messages: Message list to check

        Returns:
            True if pruning needed, False otherwise
        """
        _, conversation_msgs = self._split_leading_system_messages(messages)
        return (
            len(conversation_msgs) > self.max_messages
            or self.count_message_tokens(messages) > self.max_tokens
        )


# Singleton instance for use across the application
_context_manager: Optional[ContextWindowManager] = None


def get_context_manager() -> ContextWindowManager:
    """Get or create singleton context manager instance."""
    global _context_manager

    if _context_manager is None:
        _context_manager = ContextWindowManager(
            max_tokens=50000,  # 50K token limit
            max_messages=30,  # Last 30 messages
        )
        logger.info(
            f"Context manager initialized: max_tokens={_context_manager.max_tokens}, max_messages={_context_manager.max_messages}"
        )

    return _context_manager
