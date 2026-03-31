"""Tests for coordinator resilience: failure classification and retry/fallback (Phase 2).

WS1: Error classification tests
WS2: Retry/fallback policy tests
"""

import asyncio
from dataclasses import dataclass, field
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.models.resilience import (
    CoordinatorFailure,
    ResilienceOutcome,
    classify_coordinator_error,
    stream_with_resilience,
    ERROR_TYPE_AUTH_ERROR,
    ERROR_TYPE_BILLING_ERROR,
    ERROR_TYPE_CONTENT_FILTER,
    ERROR_TYPE_EMPTY_RESPONSE,
    ERROR_TYPE_MALFORMED_TOOL_CALL,
    ERROR_TYPE_NETWORK,
    ERROR_TYPE_RATE_LIMIT,
    ERROR_TYPE_SERVER_ERROR,
    ERROR_TYPE_TIMEOUT,
    ERROR_TYPE_UNKNOWN,
)
from app.services.models.types import (
    CoordinatorRuntimeConfig,
    ModelProfile,
    NormalizedLLMChunk,
)


# --- Helpers ---


def _make_profile(**overrides) -> ModelProfile:
    defaults = dict(
        model_id="test/model-1",
        display_name="Test Model",
        provider="test",
        family="test-1",
        tier="certified",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=True,
        supports_reasoning_toggle=False,
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="none",
        tool_call_reliability="high",
        json_reliability="high",
        latency_class="fast",
        cost_class="low",
    )
    defaults.update(overrides)
    return ModelProfile(**defaults)


def _make_config(
    profile: ModelProfile,
    allow_fallbacks: bool = False,
    fallback_mode: str = "off",
    fallback_target_model: str | None = None,
) -> CoordinatorRuntimeConfig:
    return CoordinatorRuntimeConfig(
        requested_model=profile.model_id,
        selected_profile=profile,
        effective_chat_model=profile.model_id,
        effective_memory_extraction_model=profile.model_id,
        reasoning_enabled=False,
        allow_fallbacks=allow_fallbacks,
        fallback_mode=fallback_mode,
        fallback_target_model=fallback_target_model,
    )


class MockAPIError(Exception):
    """Simulates an OpenAI APIStatusError with status_code."""

    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


def _chunk(content: str = "Hi") -> NormalizedLLMChunk:
    return NormalizedLLMChunk(content_delta=content)


# ---------------------------------------------------------------------------
# WS1: Failure Classification Tests
# ---------------------------------------------------------------------------


class TestClassifyCoordinatorError:
    """Test that each error type in the taxonomy is classified correctly."""

    def test_rate_limit_from_status_code(self):
        err = MockAPIError("Rate limit exceeded", status_code=429)
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_RATE_LIMIT
        assert failure.retryable is False
        assert failure.fallback_eligible is False
        assert failure.model_attributable is False
        assert failure.http_status == 429

    def test_rate_limit_from_string(self):
        err = Exception("You have exceeded the rate limit for this model")
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_RATE_LIMIT

    def test_timeout_from_string(self):
        err = Exception("Request timed out after 30s")
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_TIMEOUT
        assert failure.retryable is True
        assert failure.fallback_eligible is False

    def test_network_from_string(self):
        err = Exception("Connection refused to openrouter.ai")
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_NETWORK
        assert failure.retryable is True

    def test_server_error_from_status_500(self):
        err = MockAPIError("Internal server error", status_code=500)
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_SERVER_ERROR
        assert failure.retryable is True
        assert failure.fallback_eligible is True

    def test_server_error_from_status_502(self):
        err = MockAPIError("Bad Gateway", status_code=502)
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_SERVER_ERROR

    def test_server_error_from_status_503(self):
        err = MockAPIError("Service Unavailable", status_code=503)
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_SERVER_ERROR

    def test_auth_error_from_status_401(self):
        err = MockAPIError("Unauthorized", status_code=401)
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_AUTH_ERROR
        assert failure.retryable is False
        assert failure.fallback_eligible is False

    def test_auth_error_from_status_403(self):
        err = MockAPIError("Forbidden", status_code=403)
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_AUTH_ERROR

    def test_billing_error_from_status_402(self):
        err = MockAPIError("Payment required", status_code=402)
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_BILLING_ERROR
        assert failure.retryable is False
        assert failure.fallback_eligible is False

    def test_billing_error_from_string(self):
        err = Exception("Insufficient credits in your account")
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_BILLING_ERROR

    def test_content_filter_from_string(self):
        err = Exception("Response blocked: content_filter triggered")
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_CONTENT_FILTER
        assert failure.retryable is False
        assert failure.fallback_eligible is False
        assert failure.model_attributable is True

    def test_malformed_tool_call_json_error(self):
        err = ValueError("Expecting value: json decode error at position 42")
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_MALFORMED_TOOL_CALL
        assert failure.retryable is False
        assert failure.fallback_eligible is True
        assert failure.model_attributable is True

    def test_unknown_error(self):
        err = Exception("Something completely unexpected happened")
        failure = classify_coordinator_error(err)
        assert failure.error_type == ERROR_TYPE_UNKNOWN
        assert failure.retryable is False
        assert failure.fallback_eligible is False
        assert failure.model_attributable is False

    def test_http_status_extracted_from_response_attr(self):
        """Error with .response.status_code attribute."""
        err = Exception("API error")
        err.response = MagicMock()
        err.response.status_code = 429
        failure = classify_coordinator_error(err)
        assert failure.http_status == 429
        assert failure.error_type == ERROR_TYPE_RATE_LIMIT

    def test_http_status_parsed_from_string(self):
        """Error string containing 'status: 503'."""
        err = Exception("OpenRouter returned status: 503")
        failure = classify_coordinator_error(err)
        assert failure.http_status == 503
        assert failure.error_type == ERROR_TYPE_SERVER_ERROR

    def test_detail_truncated(self):
        long_msg = "x" * 1000
        err = Exception(long_msg)
        failure = classify_coordinator_error(err)
        assert len(failure.detail) <= 500

    def test_original_error_preserved(self):
        err = RuntimeError("boom")
        failure = classify_coordinator_error(err)
        assert failure.original_error is err


# ---------------------------------------------------------------------------
# WS2: Retry/Fallback Policy Tests
# ---------------------------------------------------------------------------


class TestStreamWithResilience:
    """Test retry and fallback behavior of stream_with_resilience."""

    @pytest.mark.asyncio
    async def test_happy_path_no_retry_no_fallback(self):
        """Normal stream: no retry, no fallback."""
        profile = _make_profile()
        config = _make_config(profile, allow_fallbacks=True, fallback_mode="safe")

        adapter = MagicMock()

        async def mock_stream(**kwargs):
            yield _chunk("Hello")
            yield _chunk(" world")

        adapter.stream_with_tools = mock_stream

        catalog = MagicMock()
        stream, outcome = await stream_with_resilience(
            adapter=adapter,
            messages=[],
            runtime_config=config,
            catalog=catalog,
        )

        chunks = [c async for c in stream]
        assert len(chunks) == 2
        assert outcome.was_fallback is False
        assert outcome.was_retry is False
        assert outcome.total_attempts == 1
        assert len(outcome.failures) == 0

    @pytest.mark.asyncio
    async def test_retry_on_timeout_succeeds(self):
        """Timeout on first attempt, success on retry."""
        profile = _make_profile()
        config = _make_config(profile, allow_fallbacks=True, fallback_mode="safe",
                              fallback_target_model="default/model")

        call_count = 0

        async def mock_stream(**kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("Request timed out after 30s")
            yield _chunk("Recovered")

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream

        catalog = MagicMock()
        stream, outcome = await stream_with_resilience(
            adapter=adapter,
            messages=[],
            runtime_config=config,
            catalog=catalog,
        )

        chunks = [c async for c in stream]
        assert len(chunks) == 1
        assert chunks[0].content_delta == "Recovered"
        assert outcome.was_retry is True
        assert outcome.retry_count == 1
        assert outcome.was_fallback is False
        assert outcome.total_attempts == 2

    @pytest.mark.asyncio
    async def test_fallback_on_server_error_after_retry_fails(self):
        """Server error persists through retry → fallback to default model."""
        primary_profile = _make_profile(model_id="test/model-1")
        default_profile = _make_profile(model_id="default/model")
        config = _make_config(
            primary_profile,
            allow_fallbacks=True,
            fallback_mode="safe",
            fallback_target_model="default/model",
        )

        call_count = 0

        async def mock_stream(**kwargs):
            nonlocal call_count
            call_count += 1
            if call_count <= 2:
                raise MockAPIError("Internal server error", status_code=500)
            yield _chunk("Fallback response")

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream

        catalog = MagicMock()
        catalog.resolve.return_value = default_profile

        stream, outcome = await stream_with_resilience(
            adapter=adapter,
            messages=[],
            runtime_config=config,
            catalog=catalog,
        )

        chunks = [c async for c in stream]
        assert len(chunks) == 1
        assert chunks[0].content_delta == "Fallback response"
        assert outcome.was_retry is True
        assert outcome.was_fallback is True
        assert outcome.fallback_model == "default/model"
        assert outcome.fallback_reason == "server_error"
        assert outcome.total_attempts == 3

    @pytest.mark.asyncio
    async def test_no_fallback_when_primary_is_default(self):
        """Self-fallback guard: if primary IS default, don't fallback."""
        profile = _make_profile(model_id="default/model")
        config = _make_config(
            profile,
            allow_fallbacks=True,
            fallback_mode="safe",
            fallback_target_model="default/model",  # same as primary
        )

        async def mock_stream(**kwargs):
            raise MockAPIError("Internal server error", status_code=500)
            yield  # unreachable — makes this an async generator

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        with pytest.raises(MockAPIError):
            await stream_with_resilience(
                adapter=adapter,
                messages=[],
                runtime_config=config,
                catalog=catalog,
            )

    @pytest.mark.asyncio
    async def test_no_fallback_when_allow_fallbacks_false(self):
        """allow_fallbacks=False → no fallback even on eligible errors."""
        profile = _make_profile()
        config = _make_config(
            profile,
            allow_fallbacks=False,
            fallback_mode="off",
            fallback_target_model="default/model",
        )

        async def mock_stream(**kwargs):
            raise MockAPIError("Internal server error", status_code=500)
            yield  # unreachable — makes this an async generator

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        with pytest.raises(MockAPIError):
            await stream_with_resilience(
                adapter=adapter,
                messages=[],
                runtime_config=config,
                catalog=catalog,
            )

    @pytest.mark.asyncio
    async def test_auth_error_no_retry_no_fallback(self):
        """Auth error: no retry, no fallback."""
        profile = _make_profile()
        config = _make_config(
            profile,
            allow_fallbacks=True,
            fallback_mode="safe",
            fallback_target_model="default/model",
        )

        async def mock_stream(**kwargs):
            raise MockAPIError("Unauthorized", status_code=401)
            yield  # unreachable — makes this an async generator

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        with pytest.raises(MockAPIError):
            await stream_with_resilience(
                adapter=adapter,
                messages=[],
                runtime_config=config,
                catalog=catalog,
            )

    @pytest.mark.asyncio
    async def test_rate_limit_no_retry_no_fallback(self):
        """Rate limit: no retry, no fallback."""
        profile = _make_profile()
        config = _make_config(
            profile,
            allow_fallbacks=True,
            fallback_mode="safe",
            fallback_target_model="default/model",
        )

        async def mock_stream(**kwargs):
            raise MockAPIError("Rate limit exceeded", status_code=429)
            yield  # unreachable — makes this an async generator

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        with pytest.raises(MockAPIError):
            await stream_with_resilience(
                adapter=adapter,
                messages=[],
                runtime_config=config,
                catalog=catalog,
            )

    @pytest.mark.asyncio
    async def test_content_filter_no_fallback(self):
        """Content filter: not fallback-eligible (safety boundary)."""
        profile = _make_profile()
        config = _make_config(
            profile,
            allow_fallbacks=True,
            fallback_mode="safe",
            fallback_target_model="default/model",
        )

        async def mock_stream(**kwargs):
            raise Exception("Response blocked: content_filter triggered")
            yield  # unreachable — makes this an async generator

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        with pytest.raises(Exception, match="content_filter"):
            await stream_with_resilience(
                adapter=adapter,
                messages=[],
                runtime_config=config,
                catalog=catalog,
            )

    @pytest.mark.asyncio
    async def test_fallback_model_also_fails_raises_original(self):
        """If fallback model also fails, raise the original error."""
        primary_profile = _make_profile(model_id="test/model-1")
        default_profile = _make_profile(model_id="default/model")
        config = _make_config(
            primary_profile,
            allow_fallbacks=True,
            fallback_mode="safe",
            fallback_target_model="default/model",
        )

        original_error = MockAPIError("Internal server error", status_code=500)

        async def mock_stream(**kwargs):
            # All attempts fail
            raise original_error
            yield  # unreachable — makes this an async generator

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream

        catalog = MagicMock()
        catalog.resolve.return_value = default_profile

        with pytest.raises(MockAPIError) as exc_info:
            await stream_with_resilience(
                adapter=adapter,
                messages=[],
                runtime_config=config,
                catalog=catalog,
            )
        assert exc_info.value is original_error

    @pytest.mark.asyncio
    async def test_coordinator_fallback_disabled_via_config(self):
        """When coordinator_fallback_enabled=False, no fallback even with eligible error."""
        # This is tested by setting allow_fallbacks=False on the config,
        # which is what chat.py does when coordinator_fallback_enabled=False
        profile = _make_profile()
        config = _make_config(
            profile,
            allow_fallbacks=False,
            fallback_mode="off",
        )

        async def mock_stream(**kwargs):
            raise MockAPIError("Internal server error", status_code=500)
            yield  # unreachable — makes this an async generator

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        with pytest.raises(MockAPIError):
            await stream_with_resilience(
                adapter=adapter,
                messages=[],
                runtime_config=config,
                catalog=catalog,
            )

    @pytest.mark.asyncio
    async def test_network_error_retries_then_succeeds(self):
        """Network error retries once, succeeds on second attempt."""
        profile = _make_profile()
        config = _make_config(profile)

        call_count = 0

        async def mock_stream(**kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("DNS resolution failed: unreachable")
            yield _chunk("OK")

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        stream, outcome = await stream_with_resilience(
            adapter=adapter,
            messages=[],
            runtime_config=config,
            catalog=catalog,
        )

        chunks = [c async for c in stream]
        assert len(chunks) == 1
        assert outcome.was_retry is True
        assert outcome.retry_count == 1

    @pytest.mark.asyncio
    async def test_malformed_tool_call_triggers_fallback(self):
        """JSONDecodeError on tool args → fallback to default."""
        primary_profile = _make_profile(model_id="test/model-1")
        default_profile = _make_profile(model_id="default/model")
        config = _make_config(
            primary_profile,
            allow_fallbacks=True,
            fallback_mode="safe",
            fallback_target_model="default/model",
        )

        call_count = 0

        async def mock_stream(**kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ValueError("Expecting value: json decode error at position 0")
            yield _chunk("Fallback OK")

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream

        catalog = MagicMock()
        catalog.resolve.return_value = default_profile

        stream, outcome = await stream_with_resilience(
            adapter=adapter,
            messages=[],
            runtime_config=config,
            catalog=catalog,
        )

        chunks = [c async for c in stream]
        assert len(chunks) == 1
        assert outcome.was_fallback is True
        assert outcome.fallback_reason == "malformed_tool_call"
        # malformed_tool_call is not retryable, so no retry
        assert outcome.was_retry is False

    @pytest.mark.asyncio
    async def test_empty_noop_chunks_do_not_commit_stream(self):
        """Empty no-op chunks before a real chunk don't commit the stream.

        If a stream yields empty chunks then raises an error before any
        real content, the resilience wrapper should still retry/fallback
        instead of considering the stream established.
        """
        primary_profile = _make_profile(model_id="test/model-1")
        default_profile = _make_profile(model_id="default/model")
        config = _make_config(
            primary_profile,
            allow_fallbacks=True,
            fallback_mode="safe",
            fallback_target_model="default/model",
        )

        call_count = 0

        async def mock_stream(**kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # Yield empty no-op chunks, then error
                yield NormalizedLLMChunk()  # empty: no content, no tool calls, no finish
                yield NormalizedLLMChunk()  # another empty
                raise Exception("Connection reset during stream")
            # Second call (retry) succeeds
            yield _chunk("Recovered after empty chunks")

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        stream, outcome = await stream_with_resilience(
            adapter=adapter,
            messages=[],
            runtime_config=config,
            catalog=catalog,
        )

        chunks = [c async for c in stream]
        # Should have retried and gotten the real content
        assert any(c.content_delta == "Recovered after empty chunks" for c in chunks)
        assert outcome.was_retry is True

    @pytest.mark.asyncio
    async def test_real_content_chunk_commits_stream(self):
        """Once a real content chunk is received, the stream is committed."""
        profile = _make_profile()
        config = _make_config(profile)

        async def mock_stream(**kwargs):
            yield NormalizedLLMChunk()  # empty no-op
            yield _chunk("Real content")  # real chunk — commits
            yield _chunk(" more")

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        stream, outcome = await stream_with_resilience(
            adapter=adapter,
            messages=[],
            runtime_config=config,
            catalog=catalog,
        )

        chunks = [c async for c in stream]
        assert len(chunks) == 3  # empty + real + more
        assert chunks[0].content_delta is None
        assert chunks[1].content_delta == "Real content"
        assert chunks[2].content_delta == " more"
        assert outcome.was_retry is False
        assert outcome.total_attempts == 1

    @pytest.mark.asyncio
    async def test_finish_reason_chunk_commits_stream(self):
        """A chunk with finish_reason but no content is still 'real'."""
        profile = _make_profile()
        config = _make_config(profile)

        async def mock_stream(**kwargs):
            yield NormalizedLLMChunk(finish_reason="stop")

        adapter = MagicMock()
        adapter.stream_with_tools = mock_stream
        catalog = MagicMock()

        stream, outcome = await stream_with_resilience(
            adapter=adapter,
            messages=[],
            runtime_config=config,
            catalog=catalog,
        )

        chunks = [c async for c in stream]
        assert len(chunks) == 1
        assert chunks[0].finish_reason == "stop"
        assert outcome.total_attempts == 1


# ---------------------------------------------------------------------------
# Trace persistence for fallback events
# ---------------------------------------------------------------------------


class TestTraceFallbackPersistence:
    """Verify that record_trace_event() persists fallback info."""

    def test_fallback_event_persisted_in_trace(self):
        from app.services.trace import create_execution_trace, record_trace_event

        trace = create_execution_trace("test123")
        assert "fallbackInfo" not in trace

        record_trace_event(trace, "fallback", {
            "step": 1,
            "original_model": "test/model-1",
            "fallback_model": "x-ai/grok-4.1-fast",
            "reason": "server_error",
            "failures": ["server_error", "server_error"],
        })

        assert "fallbackInfo" in trace
        info = trace["fallbackInfo"]
        assert info["originalModel"] == "test/model-1"
        assert info["fallbackModel"] == "x-ai/grok-4.1-fast"
        assert info["reason"] == "server_error"
        assert info["failures"] == ["server_error", "server_error"]
        assert info["step"] == 1
        assert "timestamp" in info

    def test_fallback_event_on_none_trace_is_safe(self):
        from app.services.trace import record_trace_event

        result = record_trace_event(None, "fallback", {
            "original_model": "a",
            "fallback_model": "b",
            "reason": "timeout",
        })
        assert result is None
