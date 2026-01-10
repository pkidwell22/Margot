"""
Context Window Manager for intelligent conversation history management.

Implements sliding window strategy to keep context within token and message limits.
"""
from typing import List, Dict, Optional, Any
import tiktoken
import logging

logger = logging.getLogger(__name__)


class ContextWindowManager:
    """
    Intelligent context window management with sliding window and token counting.

    Features:
    - Sliding window: Keep last N messages or T tokens
    - System prompt preservation (always included)
    - Recent message prioritization
    - Token counting and enforcement
    """

    def __init__(
        self,
        max_tokens: int = 50000,  # Target: 50K tokens max
        max_messages: int = 30,   # Keep last 30 messages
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

        try:
            self.encoder = tiktoken.get_encoding(encoding_name)
        except Exception as e:
            logger.warning(f"Failed to load tiktoken encoding {encoding_name}: {e}. Using fallback.")
            # Fallback: rough estimate (1 token ≈ 4 characters)
            self.encoder = None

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

    def count_message_tokens(self, messages: List[Dict]) -> int:
        """
        Count total tokens in message list.

        Args:
            messages: List of message dicts

        Returns:
            Total token count
        """
        total = 0
        for msg in messages:
            # Count role overhead
            total += 4  # Overhead per message (role + metadata)

            # Count content
            if "content" in msg:
                if isinstance(msg["content"], str):
                    total += self.count_tokens(msg["content"])
                elif isinstance(msg["content"], list):
                    # Multipart content (images, etc)
                    for part in msg["content"]:
                        if isinstance(part, dict) and part.get("type") == "text":
                            total += self.count_tokens(part.get("text", ""))

            # Count tool calls
            if "tool_calls" in msg:
                for call in msg["tool_calls"]:
                    if "function" in call:
                        total += self.count_tokens(
                            call["function"].get("name", "") +
                            call["function"].get("arguments", "")
                        )

        return total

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

        # Extract system message (always keep)
        system_msg = None
        conversation_msgs = messages

        if messages and messages[0].get("role") == "system":
            system_msg = messages[0]
            conversation_msgs = messages[1:]

        # Apply message count limit first
        if len(conversation_msgs) > self.max_messages:
            conversation_msgs = conversation_msgs[-self.max_messages:]
            logger.info(f"Pruned to last {self.max_messages} messages")

        # Build final message list
        result = []
        if system_msg:
            result.append(system_msg)

        # Calculate system message tokens
        current_tokens = self.count_message_tokens(result)

        # Add messages from newest to oldest until token limit
        for msg in reversed(conversation_msgs):
            msg_tokens = self.count_message_tokens([msg])

            if current_tokens + msg_tokens <= self.max_tokens:
                # Insert after system message (if exists) or at start
                insert_pos = 1 if system_msg else 0
                result.insert(insert_pos, msg)
                current_tokens += msg_tokens
            else:
                # Token limit reached - stop adding older messages
                logger.info(f"Reached token limit at {current_tokens} tokens")
                break

        # Messages were added in reverse, so reverse conversation part back
        if system_msg:
            result = [system_msg] + list(reversed(result[1:]))
        else:
            result = list(reversed(result))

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

    def should_prune(self, messages: List[Dict]) -> bool:
        """
        Check if context needs pruning.

        Args:
            messages: Message list to check

        Returns:
            True if pruning needed, False otherwise
        """
        return (
            len(messages) > self.max_messages or
            self.count_message_tokens(messages) > self.max_tokens
        )


# Singleton instance for use across the application
_context_manager: Optional[ContextWindowManager] = None


def get_context_manager() -> ContextWindowManager:
    """Get or create singleton context manager instance."""
    global _context_manager

    if _context_manager is None:
        _context_manager = ContextWindowManager(
            max_tokens=50000,  # 50K token limit
            max_messages=30,   # Last 30 messages
        )
        logger.info(f"Context manager initialized: max_tokens={_context_manager.max_tokens}, max_messages={_context_manager.max_messages}")

    return _context_manager
