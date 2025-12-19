"""
Tests for Scout Retry Logic (Ticket 04)

Tests the RetryHandler, BatchProcessor, and related utilities for
exponential backoff and partial results handling.
"""

import pytest
import asyncio
from unittest.mock import AsyncMock
from app.services.scout_retry import (
    RetryHandler, RetryConfig, RetryResult,
    BatchProcessor, PartialResult,
    is_retryable_error, is_rate_limit_error
)


class TestIsRetryableError:
    """Tests for is_retryable_error function."""

    def test_rate_limit_is_retryable(self):
        """Test that rate limit errors are retryable."""
        assert is_retryable_error(Exception("Rate limit exceeded")) == True
        assert is_retryable_error(Exception("429 Too Many Requests")) == True
        assert is_retryable_error(Exception("quota exceeded")) == True

    def test_timeout_is_retryable(self):
        """Test that timeout errors are retryable."""
        assert is_retryable_error(Exception("Request timed out")) == True
        assert is_retryable_error(Exception("deadline exceeded")) == True
        assert is_retryable_error(Exception("Connection timeout")) == True

    def test_server_error_is_retryable(self):
        """Test that server errors are retryable."""
        assert is_retryable_error(Exception("500 Internal Server Error")) == True
        assert is_retryable_error(Exception("502 Bad Gateway")) == True
        assert is_retryable_error(Exception("503 Service Unavailable")) == True
        assert is_retryable_error(Exception("504 Gateway Timeout")) == True

    def test_connection_error_is_retryable(self):
        """Test that connection errors are retryable."""
        assert is_retryable_error(Exception("Connection reset by peer")) == True
        assert is_retryable_error(Exception("Connection refused")) == True
        assert is_retryable_error(Exception("Network error")) == True

    def test_not_found_is_not_retryable(self):
        """Test that 404 errors are not retryable."""
        assert is_retryable_error(Exception("404 Not Found")) == False

    def test_permission_denied_is_not_retryable(self):
        """Test that permission errors are not retryable."""
        assert is_retryable_error(Exception("403 Permission Denied")) == False

    def test_bad_request_is_not_retryable(self):
        """Test that 400 errors are not retryable."""
        assert is_retryable_error(Exception("400 Bad Request")) == False

    def test_generic_error_is_not_retryable(self):
        """Test that generic errors are not retryable."""
        assert is_retryable_error(Exception("Something went wrong")) == False
        assert is_retryable_error(ValueError("Invalid value")) == False


class TestIsRateLimitError:
    """Tests for is_rate_limit_error function."""

    def test_identifies_rate_limit_errors(self):
        """Test that rate limit errors are identified."""
        assert is_rate_limit_error(Exception("Rate limit exceeded")) == True
        assert is_rate_limit_error(Exception("429 Too Many Requests")) == True
        assert is_rate_limit_error(Exception("quota exceeded")) == True
        assert is_rate_limit_error(Exception("too many requests")) == True

    def test_non_rate_limit_errors(self):
        """Test that non-rate-limit errors are not flagged."""
        assert is_rate_limit_error(Exception("500 Server Error")) == False
        assert is_rate_limit_error(Exception("Timeout")) == False
        assert is_rate_limit_error(Exception("Connection reset")) == False


class TestRetryConfig:
    """Tests for RetryConfig dataclass."""

    def test_default_values(self):
        """Test default configuration values."""
        config = RetryConfig()
        assert config.max_attempts == 3
        assert config.base_delay == 1.0
        assert config.max_delay == 60.0
        assert config.exponential_base == 2.0
        assert config.jitter == True
        assert config.psi_rate_limit_delay == 100.0

    def test_custom_values(self):
        """Test custom configuration values."""
        config = RetryConfig(
            max_attempts=5,
            base_delay=2.0,
            max_delay=120.0
        )
        assert config.max_attempts == 5
        assert config.base_delay == 2.0
        assert config.max_delay == 120.0


class TestRetryResult:
    """Tests for RetryResult dataclass."""

    def test_success_result(self):
        """Test successful result creation."""
        result = RetryResult(
            success=True,
            result="data",
            attempts=1
        )
        assert result.success == True
        assert result.result == "data"
        assert result.attempts == 1
        assert result.errors == []
        assert result.final_error is None

    def test_failure_result(self):
        """Test failure result creation."""
        result = RetryResult(
            success=False,
            attempts=3,
            errors=["Attempt 1: failed", "Attempt 2: failed"],
            final_error="Max retries exceeded"
        )
        assert result.success == False
        assert result.attempts == 3
        assert len(result.errors) == 2


class TestRetryHandler:
    """Tests for RetryHandler class."""

    @pytest.mark.asyncio
    async def test_succeeds_on_first_try(self):
        """Test immediate success on first attempt."""
        handler = RetryHandler()

        async def success_func():
            return "result"

        result = await handler.execute(success_func)

        assert result.success == True
        assert result.result == "result"
        assert result.attempts == 1
        assert len(result.errors) == 0

    @pytest.mark.asyncio
    async def test_retries_on_transient_error(self):
        """Test retry on transient errors."""
        handler = RetryHandler(RetryConfig(base_delay=0.01, jitter=False))

        attempts = 0

        async def fail_then_succeed():
            nonlocal attempts
            attempts += 1
            if attempts < 2:
                raise Exception("Connection reset")
            return "result"

        result = await handler.execute(fail_then_succeed)

        assert result.success == True
        assert result.result == "result"
        assert result.attempts == 2
        assert len(result.errors) == 1

    @pytest.mark.asyncio
    async def test_fails_on_permanent_error(self):
        """Test immediate failure on permanent errors."""
        handler = RetryHandler()

        async def permanent_failure():
            raise Exception("404 Not Found")

        result = await handler.execute(permanent_failure)

        assert result.success == False
        assert result.attempts == 1  # No retries
        assert "404" in result.final_error

    @pytest.mark.asyncio
    async def test_respects_max_attempts(self):
        """Test that max attempts is respected."""
        handler = RetryHandler(RetryConfig(max_attempts=3, base_delay=0.01, jitter=False))

        async def always_fails():
            raise Exception("Timeout")

        result = await handler.execute(always_fails)

        assert result.success == False
        assert result.attempts == 3
        assert len(result.errors) == 3

    @pytest.mark.asyncio
    async def test_passes_arguments(self):
        """Test that arguments are passed to function."""
        handler = RetryHandler()

        async def add(a, b):
            return a + b

        result = await handler.execute(add, 2, 3)

        assert result.success == True
        assert result.result == 5

    @pytest.mark.asyncio
    async def test_passes_kwargs(self):
        """Test that keyword arguments are passed to function."""
        handler = RetryHandler()

        async def greet(name, greeting="Hello"):
            return f"{greeting}, {name}!"

        result = await handler.execute(greet, "World", greeting="Hi")

        assert result.success == True
        assert result.result == "Hi, World!"

    def test_calculate_delay_exponential(self):
        """Test exponential backoff delay calculation."""
        handler = RetryHandler(RetryConfig(
            base_delay=1.0,
            exponential_base=2.0,
            jitter=False
        ))

        assert handler.calculate_delay(1) == 1.0   # 1 * 2^0 = 1
        assert handler.calculate_delay(2) == 2.0   # 1 * 2^1 = 2
        assert handler.calculate_delay(3) == 4.0   # 1 * 2^2 = 4
        assert handler.calculate_delay(4) == 8.0   # 1 * 2^3 = 8

    def test_calculate_delay_respects_max(self):
        """Test that delay respects max_delay."""
        handler = RetryHandler(RetryConfig(
            base_delay=10.0,
            max_delay=30.0,
            exponential_base=2.0,
            jitter=False
        ))

        # 10 * 2^3 = 80, but capped at 30
        assert handler.calculate_delay(4) == 30.0

    def test_calculate_delay_rate_limit(self):
        """Test rate limit delay."""
        handler = RetryHandler(RetryConfig(
            psi_rate_limit_delay=100.0,
            jitter=False
        ))

        delay = handler.calculate_delay(1, is_rate_limit=True)
        assert delay == 100.0


class TestPartialResult:
    """Tests for PartialResult dataclass."""

    def test_default_values(self):
        """Test default values."""
        result = PartialResult()
        assert result.successful == []
        assert result.failed == []
        assert result.total == 0

    def test_success_rate_all_success(self):
        """Test success rate with all successes."""
        result = PartialResult(
            successful=[{"item": 1}, {"item": 2}, {"item": 3}],
            failed=[],
            total=3
        )
        assert result.success_rate == 100.0

    def test_success_rate_partial(self):
        """Test success rate with partial success."""
        result = PartialResult(
            successful=[{"item": 1}, {"item": 2}],
            failed=[{"item": 3}],
            total=3
        )
        assert result.success_rate == pytest.approx(66.67, rel=0.1)

    def test_success_rate_all_failed(self):
        """Test success rate with all failures."""
        result = PartialResult(
            successful=[],
            failed=[{"item": 1}, {"item": 2}],
            total=2
        )
        assert result.success_rate == 0.0

    def test_success_rate_empty(self):
        """Test success rate with empty total."""
        result = PartialResult(total=0)
        assert result.success_rate == 0.0

    def test_has_failures(self):
        """Test has_failures property."""
        result_no_failures = PartialResult(
            successful=[{"item": 1}],
            failed=[],
            total=1
        )
        assert result_no_failures.has_failures == False

        result_with_failures = PartialResult(
            successful=[{"item": 1}],
            failed=[{"item": 2}],
            total=2
        )
        assert result_with_failures.has_failures == True

    def test_summary(self):
        """Test summary generation."""
        result = PartialResult(
            successful=[{"item": 1}, {"item": 2}],
            failed=[{"item": 3}],
            total=3
        )
        summary = result.summary()
        assert "2/3" in summary
        assert "67%" in summary
        assert "1 failed" in summary


class TestBatchProcessor:
    """Tests for BatchProcessor class."""

    @pytest.mark.asyncio
    async def test_processes_all_items(self):
        """Test that all items are processed."""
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
        assert result.total == 3

    @pytest.mark.asyncio
    async def test_continues_on_failure(self):
        """Test that processing continues after failure."""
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
        """Test that failure details are tracked."""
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
        assert result.failed[0]["attempts"] == 1

    @pytest.mark.asyncio
    async def test_tracks_successful_attempts(self):
        """Test that successful attempts are tracked."""
        processor = BatchProcessor(
            retry_config=RetryConfig(base_delay=0.01, jitter=False),
            rate_limit_delay=0.01
        )

        attempts = {}

        async def fail_once_then_succeed(x):
            if x not in attempts:
                attempts[x] = 0
            attempts[x] += 1
            if attempts[x] < 2:
                raise Exception("Connection reset")
            return x * 2

        result = await processor.process_batch(
            items=[1, 2],
            processor=fail_once_then_succeed
        )

        assert len(result.successful) == 2
        # Each item should have taken 2 attempts
        for item in result.successful:
            assert item["attempts"] == 2

    @pytest.mark.asyncio
    async def test_custom_item_name(self):
        """Test custom item name function for logging."""
        processor = BatchProcessor(rate_limit_delay=0.01)

        async def identity(x):
            return x

        # Custom name function
        result = await processor.process_batch(
            items=[{"path": "/page1"}, {"path": "/page2"}],
            processor=identity,
            item_name=lambda x: x["path"]
        )

        assert len(result.successful) == 2

    @pytest.mark.asyncio
    async def test_empty_batch(self):
        """Test processing empty batch."""
        processor = BatchProcessor(rate_limit_delay=0.01)

        async def identity(x):
            return x

        result = await processor.process_batch(
            items=[],
            processor=identity
        )

        assert len(result.successful) == 0
        assert len(result.failed) == 0
        assert result.total == 0

    @pytest.mark.asyncio
    async def test_all_items_fail(self):
        """Test when all items fail."""
        processor = BatchProcessor(
            retry_config=RetryConfig(max_attempts=1),
            rate_limit_delay=0.01
        )

        async def always_fail(x):
            raise Exception("403 Forbidden")

        result = await processor.process_batch(
            items=[1, 2, 3],
            processor=always_fail
        )

        assert len(result.successful) == 0
        assert len(result.failed) == 3
        assert result.success_rate == 0.0

    @pytest.mark.asyncio
    async def test_retries_transient_errors(self):
        """Test that transient errors are retried in batch processing."""
        processor = BatchProcessor(
            retry_config=RetryConfig(max_attempts=3, base_delay=0.01, jitter=False),
            rate_limit_delay=0.01
        )

        call_count = {}

        async def fail_twice_then_succeed(x):
            if x not in call_count:
                call_count[x] = 0
            call_count[x] += 1
            if call_count[x] <= 2:
                raise Exception("500 Server Error")
            return x * 2

        result = await processor.process_batch(
            items=[1],
            processor=fail_twice_then_succeed
        )

        assert len(result.successful) == 1
        assert result.successful[0]["attempts"] == 3
        assert result.successful[0]["result"] == 2


class TestIntegration:
    """Integration tests for retry system."""

    @pytest.mark.asyncio
    async def test_realistic_psi_scenario(self):
        """Test a realistic PSI analysis scenario with mixed results."""
        processor = BatchProcessor(
            retry_config=RetryConfig(max_attempts=2, base_delay=0.01, jitter=False),
            rate_limit_delay=0.01
        )

        pages = ["/", "/products", "/about", "/contact", "/cart"]
        results_map = {
            "/": {"performance": 85, "seo": 90},
            "/products": {"performance": 70, "seo": 85},
            "/about": {"performance": 95, "seo": 95},
            "/contact": None,  # Will 404
            "/cart": {"performance": 60, "seo": 75}
        }

        async def mock_psi_analyze(page):
            if results_map[page] is None:
                raise Exception("404 Page not found")
            return {"page": page, "scores": results_map[page]}

        result = await processor.process_batch(
            items=pages,
            processor=mock_psi_analyze,
            item_name=lambda p: p
        )

        # 4 should succeed, 1 should fail (404 is not retryable)
        assert len(result.successful) == 4
        assert len(result.failed) == 1
        assert result.failed[0]["item"] == "/contact"
        assert result.success_rate == 80.0
