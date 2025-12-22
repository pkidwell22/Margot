# Ticket 04: Retry Logic & Partial Results

## Summary

Implement exponential backoff retry logic for API calls and handle partial results gracefully when some pages fail.

## Problem

Current workflow fails completely if:
- PSI API rate limit hit (25 requests per 100 seconds)
- Single API call times out
- One page returns a 404

This is fragile — 9 successful pages shouldn't be thrown away because 1 failed.

## Solution

1. **Retry with backoff** — Automatically retry transient failures with exponential delay
2. **Partial results** — Continue processing even if some pages fail
3. **Error tracking** — Record which pages failed and why

## Implementation

### New File: `app/services/scout_retry.py`

```python
"""
Scout Retry Logic — Exponential backoff and partial results handling.

Provides resilient API calling with automatic retries and graceful degradation.
"""

import asyncio
import logging
import random
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Any, Dict, List, Optional, TypeVar, Awaitable
from functools import wraps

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
        rate_limit_delay: float = 4.0  # Default PSI: 25 req/100s ≈ 4s between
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
```

### Update: `app/services/scout_service.py`

```python
from app.services.scout_retry import (
    RetryHandler, RetryConfig, BatchProcessor, PartialResult
)


class ScoutService:
    """PageSpeed Insights audit service with retry and partial results."""
    
    def __init__(self, config: ScoutConfig, mcp_client: Any):
        self.config = config
        self.mcp_client = mcp_client
        
        # Configure retry behavior
        self.retry_config = RetryConfig(
            max_attempts=3,
            base_delay=2.0,
            max_delay=60.0,
            psi_rate_limit_delay=100.0
        )
        
        # PSI rate limiting: 25 requests per 100 seconds
        # With 2 strategies per page, we need 4 seconds between pages
        self.batch_processor = BatchProcessor(
            retry_config=self.retry_config,
            rate_limit_delay=4.0
        )
        
        # Track failures for reporting
        self.failed_pages: List[Dict] = []
    
    async def analyze_pages(self, pages: List[str]) -> PartialResult:
        """
        Run PageSpeed Insights on each page with retry and partial results.
        
        Args:
            pages: List of page paths to analyze
        
        Returns:
            PartialResult with successful and failed analyses
        """
        logger.info(f"[SCOUT] Analyzing {len(pages)} pages with PageSpeed Insights")
        
        async def analyze_single_page(page_path: str) -> Dict:
            """Analyze a single page (both strategies)."""
            full_url = f"{self.config.base_url.rstrip('/')}{page_path}"
            results = {}
            
            for strategy in self.config.strategies:
                result = await self.mcp_client.call_tool(
                    "pagespeed_analyze",
                    url=full_url,
                    strategy=strategy,
                    categories=self.config.categories
                )
                
                # Extract scores and audits
                lighthouse = result.get("lighthouseResult", {})
                categories = lighthouse.get("categories", {})
                audits = lighthouse.get("audits", {})
                
                results[strategy] = {
                    "scores": {
                        cat_id.upper(): int(cat_data.get("score", 0) * 100)
                        for cat_id, cat_data in categories.items()
                    },
                    "audits": {
                        audit_id: {
                            "score": audit_data.get("score"),
                            "title": audit_data.get("title"),
                            "displayValue": audit_data.get("displayValue"),
                            "details": audit_data.get("details", {})
                        }
                        for audit_id, audit_data in audits.items()
                        if audit_data.get("score") is not None and audit_data.get("score") < 1
                    }
                }
                
                # Small delay between strategies for same page
                await asyncio.sleep(0.5)
            
            return {"page": page_path, "url": full_url, "results": results}
        
        # Process all pages with retry and partial results
        batch_result = await self.batch_processor.process_batch(
            items=pages,
            processor=analyze_single_page,
            item_name=lambda p: p
        )
        
        # Store results
        for item in batch_result.successful:
            page_data = item["result"]
            for strategy, data in page_data["results"].items():
                key = f"{page_data['page']}:{strategy}"
                self.page_scores[key] = {
                    "page": page_data["page"],
                    "url": page_data["url"],
                    "strategy": strategy,
                    "categories": data["scores"],
                    "audits": data["audits"]
                }
                
                # Track audit findings for task generation
                for audit_id, audit_data in data["audits"].items():
                    if audit_id not in self.audit_findings:
                        self.audit_findings[audit_id] = []
                    self.audit_findings[audit_id].append({
                        "page": page_data["page"],
                        "strategy": strategy,
                        "score": audit_data.get("score"),
                        "displayValue": audit_data.get("displayValue"),
                        "details": audit_data.get("details", {})
                    })
        
        # Track failures
        self.failed_pages = batch_result.failed
        
        # Log summary
        if batch_result.has_failures:
            logger.warning(
                f"[SCOUT] Analysis partially complete: {batch_result.summary()}"
            )
            for failure in batch_result.failed:
                logger.warning(f"[SCOUT] Failed: {failure['item']} - {failure['error']}")
        else:
            logger.info(f"[SCOUT] Analysis complete: {batch_result.summary()}")
        
        return batch_result
    
    def get_summary_stats(self) -> Dict:
        """Get summary statistics including failure info."""
        # ... existing code ...
        
        # Add failure info
        stats["failed_pages"] = len(self.failed_pages)
        stats["failed_page_list"] = [f["item"] for f in self.failed_pages]
        
        return stats
```

## Testing

```python
# tests/test_scout_retry.py

import pytest
import asyncio
from unittest.mock import AsyncMock
from app.services.scout_retry import (
    RetryHandler, RetryConfig, BatchProcessor,
    is_retryable_error, is_rate_limit_error
)


class TestIsRetryableError:
    
    def test_rate_limit_is_retryable(self):
        assert is_retryable_error(Exception("Rate limit exceeded")) == True
        assert is_retryable_error(Exception("429 Too Many Requests")) == True
    
    def test_timeout_is_retryable(self):
        assert is_retryable_error(Exception("Request timed out")) == True
        assert is_retryable_error(Exception("deadline exceeded")) == True
    
    def test_server_error_is_retryable(self):
        assert is_retryable_error(Exception("500 Internal Server Error")) == True
        assert is_retryable_error(Exception("503 Service Unavailable")) == True
    
    def test_not_found_is_not_retryable(self):
        assert is_retryable_error(Exception("404 Not Found")) == False
    
    def test_permission_denied_is_not_retryable(self):
        assert is_retryable_error(Exception("403 Permission Denied")) == False


class TestRetryHandler:
    
    @pytest.mark.asyncio
    async def test_succeeds_on_first_try(self):
        handler = RetryHandler()
        
        async def success_func():
            return "result"
        
        result = await handler.execute(success_func)
        
        assert result.success == True
        assert result.result == "result"
        assert result.attempts == 1
    
    @pytest.mark.asyncio
    async def test_retries_on_transient_error(self):
        handler = RetryHandler(RetryConfig(base_delay=0.1))
        
        attempts = 0
        
        async def fail_then_succeed():
            nonlocal attempts
            attempts += 1
            if attempts < 2:
                raise Exception("Connection reset")
            return "result"
        
        result = await handler.execute(fail_then_succeed)
        
        assert result.success == True
        assert result.attempts == 2
        assert len(result.errors) == 1
    
    @pytest.mark.asyncio
    async def test_fails_on_permanent_error(self):
        handler = RetryHandler()
        
        async def permanent_failure():
            raise Exception("404 Not Found")
        
        result = await handler.execute(permanent_failure)
        
        assert result.success == False
        assert result.attempts == 1  # No retries
    
    @pytest.mark.asyncio
    async def test_respects_max_attempts(self):
        handler = RetryHandler(RetryConfig(max_attempts=3, base_delay=0.1))
        
        async def always_fails():
            raise Exception("Timeout")
        
        result = await handler.execute(always_fails)
        
        assert result.success == False
        assert result.attempts == 3
        assert len(result.errors) == 3


class TestBatchProcessor:
    
    @pytest.mark.asyncio
    async def test_processes_all_items(self):
        processor = BatchProcessor(rate_limit_delay=0.01)
        
        async def double(x):
            return x * 2
        
        result = await processor.process_batch(
            items=[1, 2, 3],
            processor=double
        )
        
        assert len(result.successful) == 3
        assert len(result.failed) == 0
        assert result.success_rate == 100.0
    
    @pytest.mark.asyncio
    async def test_continues_on_failure(self):
        processor = BatchProcessor(
            retry_config=RetryConfig(max_attempts=1),
            rate_limit_delay=0.01
        )
        
        async def fail_on_two(x):
            if x == 2:
                raise Exception("404 Not Found")
            return x * 2
        
        result = await processor.process_batch(
            items=[1, 2, 3],
            processor=fail_on_two
        )
        
        assert len(result.successful) == 2
        assert len(result.failed) == 1
        assert result.has_failures == True
        assert result.success_rate == pytest.approx(66.67, rel=0.1)
    
    @pytest.mark.asyncio
    async def test_tracks_failure_details(self):
        processor = BatchProcessor(
            retry_config=RetryConfig(max_attempts=1),
            rate_limit_delay=0.01
        )
        
        async def always_fail(x):
            raise Exception("Test error")
        
        result = await processor.process_batch(
            items=["item1"],
            processor=always_fail
        )
        
        assert len(result.failed) == 1
        assert result.failed[0]["item"] == "item1"
        assert "Test error" in result.failed[0]["error"]
```

## Acceptance Criteria

- [ ] Transient errors (rate limit, timeout, 5xx) retried automatically
- [ ] Permanent errors (404, 403) fail immediately without retry
- [ ] Exponential backoff with jitter between retries
- [ ] PSI rate limit (429) waits 100 seconds before retry
- [ ] Partial results continue on individual failures
- [ ] Failed items tracked with error details
- [ ] Summary stats include failure count
- [ ] 4-second delay between pages to respect PSI rate limit

## Dependencies

- Ticket 02: Checkpoint-Based Execution

## Estimated Effort

2 hours
