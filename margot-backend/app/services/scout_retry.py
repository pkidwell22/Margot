"""
Scout Retry Logic — Exponential backoff and partial results handling.

Provides resilient API calling with automatic retries and graceful degradation.
"""

import asyncio
import logging
import random
from dataclasses import dataclass, field
from typing import Callable, Any, Dict, List, Optional, TypeVar, Awaitable

logger = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass
class RetryConfig:
    """Configuration for retry behavior."""
    max_attempts: int = 3
    base_delay: float = 1.0  # seconds
    max_delay: float = 60.0  # seconds
    exponential_base: float = 2.0
    jitter: bool = True  # Add randomness to prevent thundering herd

    # Specific to PSI API
    psi_rate_limit_delay: float = 100.0  # PSI allows 25 requests per 100 seconds


@dataclass
class RetryResult:
    """Result of a retried operation."""
    success: bool
    result: Any = None
    attempts: int = 0
    errors: List[str] = field(default_factory=list)
    final_error: Optional[str] = None


def is_retryable_error(error: Exception) -> bool:
    """
    Determine if an error is transient and should be retried.

    Args:
        error: The exception that occurred

    Returns:
        True if the error is likely transient
    """
    error_str = str(error).lower()

    # Rate limit errors
    if any(phrase in error_str for phrase in [
        "rate limit",
        "quota exceeded",
        "429",
        "too many requests"
    ]):
        return True

    # Timeout errors
    if any(phrase in error_str for phrase in [
        "timeout",
        "timed out",
        "deadline exceeded"
    ]):
        return True

    # Temporary server errors
    if any(code in error_str for code in ["500", "502", "503", "504"]):
        return True

    # Connection errors
    if any(phrase in error_str for phrase in [
        "connection reset",
        "connection refused",
        "connection error",
        "network error"
    ]):
        return True

    return False


def is_rate_limit_error(error: Exception) -> bool:
    """Check if error is specifically a rate limit error."""
    error_str = str(error).lower()
    return any(phrase in error_str for phrase in [
        "rate limit",
        "quota exceeded",
        "429",
        "too many requests"
    ])


class RetryHandler:
    """
    Handles retries with exponential backoff.

    Usage:
        handler = RetryHandler()
        result = await handler.execute(my_async_function, arg1, arg2)
    """

    def __init__(self, config: RetryConfig = None):
        """
        Initialize retry handler.

        Args:
            config: Retry configuration
        """
        self.config = config or RetryConfig()

    def calculate_delay(self, attempt: int, is_rate_limit: bool = False) -> float:
        """
        Calculate delay before next retry.

        Args:
            attempt: Current attempt number (1-indexed)
            is_rate_limit: If True, use PSI rate limit delay

        Returns:
            Delay in seconds
        """
        if is_rate_limit:
            # For PSI rate limits, wait the full rate limit window
            delay = self.config.psi_rate_limit_delay
        else:
            # Exponential backoff: base * (exponential_base ^ (attempt - 1))
            delay = self.config.base_delay * (
                self.config.exponential_base ** (attempt - 1)
            )
            delay = min(delay, self.config.max_delay)

        # Add jitter to prevent thundering herd
        if self.config.jitter:
            delay = delay * (0.5 + random.random())

        return delay

    async def execute(
        self,
        func: Callable[..., Awaitable[T]],
        *args,
        **kwargs
    ) -> RetryResult:
        """
        Execute function with retry logic.

        Args:
            func: Async function to execute
            *args: Positional arguments for func
            **kwargs: Keyword arguments for func

        Returns:
            RetryResult with success status and result/errors
        """
        errors = []

        for attempt in range(1, self.config.max_attempts + 1):
            try:
                result = await func(*args, **kwargs)
                return RetryResult(
                    success=True,
                    result=result,
                    attempts=attempt,
                    errors=errors
                )

            except Exception as e:
                error_msg = f"Attempt {attempt}: {str(e)}"
                errors.append(error_msg)
                logger.warning(f"[SCOUT] {error_msg}")

                # Check if we should retry
                if not is_retryable_error(e):
                    logger.error(f"[SCOUT] Non-retryable error: {e}")
                    return RetryResult(
                        success=False,
                        attempts=attempt,
                        errors=errors,
                        final_error=str(e)
                    )

                # Check if we have attempts left
                if attempt >= self.config.max_attempts:
                    logger.error(f"[SCOUT] Max retries exceeded")
                    return RetryResult(
                        success=False,
                        attempts=attempt,
                        errors=errors,
                        final_error=str(e)
                    )

                # Calculate and apply delay
                delay = self.calculate_delay(
                    attempt,
                    is_rate_limit=is_rate_limit_error(e)
                )
                logger.info(f"[SCOUT] Retrying in {delay:.1f}s...")
                await asyncio.sleep(delay)

        # Should not reach here, but just in case
        return RetryResult(
            success=False,
            attempts=self.config.max_attempts,
            errors=errors,
            final_error="Max retries exceeded"
        )


@dataclass
class PartialResult:
    """Result of a batch operation with partial success."""
    successful: List[Any] = field(default_factory=list)
    failed: List[Dict[str, Any]] = field(default_factory=list)
    total: int = 0

    @property
    def success_rate(self) -> float:
        """Calculate success rate as percentage."""
        if self.total == 0:
            return 0.0
        return len(self.successful) / self.total * 100

    @property
    def has_failures(self) -> bool:
        """Check if any operations failed."""
        return len(self.failed) > 0

    def summary(self) -> str:
        """Generate human-readable summary."""
        return (
            f"{len(self.successful)}/{self.total} succeeded "
            f"({self.success_rate:.0f}%), "
            f"{len(self.failed)} failed"
        )


class BatchProcessor:
    """
    Processes multiple items with retry logic and partial results.

    Continues processing even if some items fail.
    """

    def __init__(
        self,
        retry_config: RetryConfig = None,
        rate_limit_delay: float = 4.0  # Default PSI: 25 req/100s ~ 4s between
    ):
        """
        Initialize batch processor.

        Args:
            retry_config: Retry configuration
            rate_limit_delay: Delay between items to avoid rate limits
        """
        self.retry_handler = RetryHandler(retry_config)
        self.rate_limit_delay = rate_limit_delay

    async def process_batch(
        self,
        items: List[Any],
        processor: Callable[[Any], Awaitable[Any]],
        item_name: Callable[[Any], str] = str
    ) -> PartialResult:
        """
        Process a batch of items with retry and partial results.

        Args:
            items: Items to process
            processor: Async function to process each item
            item_name: Function to get display name for logging

        Returns:
            PartialResult with successful and failed items
        """
        result = PartialResult(total=len(items))

        for i, item in enumerate(items):
            name = item_name(item)
            logger.info(f"[SCOUT] Processing {i + 1}/{len(items)}: {name}")

            # Process with retry
            retry_result = await self.retry_handler.execute(processor, item)

            if retry_result.success:
                result.successful.append({
                    "item": item,
                    "result": retry_result.result,
                    "attempts": retry_result.attempts
                })
            else:
                result.failed.append({
                    "item": item,
                    "error": retry_result.final_error,
                    "attempts": retry_result.attempts,
                    "errors": retry_result.errors
                })
                logger.error(f"[SCOUT] Failed to process {name}: {retry_result.final_error}")

            # Rate limit delay between items (except last)
            if i < len(items) - 1:
                await asyncio.sleep(self.rate_limit_delay)

        logger.info(f"[SCOUT] Batch complete: {result.summary()}")
        return result
