"""Tests for OpenRouter chat adapter and normalization (AGNOSTIC-103)."""

import time
from dataclasses import dataclass, field
from typing import Any, Optional
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.models.types import (
    CoordinatorRuntimeConfig,
    ModelProfile,
    NormalizedLLMChunk,
    NormalizedLLMResult,
)
from app.services.models.adapters.openrouter_chat import OpenRouterChatAdapter


# --- Mock helpers ---


def _make_profile(**overrides) -> ModelProfile:
    defaults = dict(
        model_id="test/model-1",
        display_name="Test Model",
        provider="test",
        family="test-1",
        tier="experimental",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=True,
        supports_reasoning_toggle=False,
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="none",
        tool_call_reliability="untested",
        json_reliability="untested",
        latency_class="balanced",
        cost_class="low",
    )
    defaults.update(overrides)
    return ModelProfile(**defaults)


def _grok_profile() -> ModelProfile:
    return _make_profile(
        model_id="x-ai/grok-4.1-fast",
        display_name="Grok 4.1 Fast",
        provider="xai",
        tier="certified",
        supports_reasoning_toggle=True,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
    )


def _make_runtime_config(
    profile: ModelProfile, reasoning_enabled: bool = False
) -> CoordinatorRuntimeConfig:
    return CoordinatorRuntimeConfig(
        requested_model=profile.model_id,
        selected_profile=profile,
        effective_chat_model=profile.model_id,
        effective_memory_extraction_model=profile.model_id,
        reasoning_enabled=reasoning_enabled,
        allow_fallbacks=False,
    )


@dataclass
class MockFunction:
    name: Optional[str] = None
    arguments: Optional[str] = None


@dataclass
class MockToolCall:
    index: int = 0
    id: Optional[str] = None
    function: Optional[MockFunction] = None


@dataclass
class MockDelta:
    content: Optional[str] = None
    tool_calls: Optional[list] = None


@dataclass
class MockChoice:
    delta: MockDelta = field(default_factory=MockDelta)
    finish_reason: Optional[str] = None


@dataclass
class MockUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


@dataclass
class MockChunk:
    choices: list[MockChoice] = field(default_factory=lambda: [MockChoice()])
    usage: Optional[MockUsage] = None
    x_openrouter: Optional[Any] = None


def _content_chunk(text: str) -> MockChunk:
    return MockChunk(
        choices=[MockChoice(delta=MockDelta(content=text))]
    )


def _tool_call_chunk(
    index: int = 0,
    tc_id: str | None = None,
    name: str | None = None,
    arguments: str | None = None,
) -> MockChunk:
    tc = MockToolCall(
        index=index,
        id=tc_id,
        function=MockFunction(name=name, arguments=arguments),
    )
    return MockChunk(
        choices=[MockChoice(delta=MockDelta(tool_calls=[tc]))]
    )


def _finish_chunk(reason: str, usage: MockUsage | None = None) -> MockChunk:
    chunk = MockChunk(
        choices=[MockChoice(finish_reason=reason)],
        usage=usage,
    )
    return chunk


def _empty_chunk() -> MockChunk:
    return MockChunk(choices=[MockChoice(delta=MockDelta())])


async def _mock_stream(*chunks):
    """Create an async generator from mock chunks."""
    for chunk in chunks:
        yield chunk


def _make_mock_llm(stream_chunks=None, completion_result=None):
    """Create a mock LLMService."""
    mock = MagicMock()
    if stream_chunks is not None:

        async def stream_gen(**kwargs):
            for chunk in stream_chunks:
                yield chunk

        mock.stream_completion_with_tools = MagicMock(side_effect=stream_gen)
    if completion_result is not None:
        mock.get_completion = AsyncMock(return_value=completion_result)
    return mock


# --- Stream Normalization Tests ---


class TestStreamNormalization:
    @pytest.mark.asyncio
    async def test_content_chunks(self):
        chunks = [_content_chunk("Hello"), _content_chunk(" world")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        results = []
        async for normalized in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            results.append(normalized)

        assert len(results) == 2
        assert results[0].content_delta == "Hello"
        assert results[1].content_delta == " world"
        assert all(isinstance(r, NormalizedLLMChunk) for r in results)

    @pytest.mark.asyncio
    async def test_tool_call_deltas(self):
        chunks = [
            _tool_call_chunk(index=0, tc_id="tc_1", name="search_web"),
            _tool_call_chunk(index=0, arguments='{"query":'),
            _tool_call_chunk(index=0, arguments='"test"}'),
        ]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        results = []
        async for normalized in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            results.append(normalized)

        assert len(results) == 3
        # First chunk has id and name
        assert results[0].tool_call_deltas[0]["id"] == "tc_1"
        assert results[0].tool_call_deltas[0]["function"]["name"] == "search_web"
        # Subsequent chunks have arguments
        assert results[1].tool_call_deltas[0]["function"]["arguments"] == '{"query":'
        assert results[2].tool_call_deltas[0]["function"]["arguments"] == '"test"}'

    @pytest.mark.asyncio
    async def test_finish_reason(self):
        chunks = [
            _content_chunk("Hi"),
            _finish_chunk("stop"),
        ]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        results = []
        async for normalized in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            results.append(normalized)

        assert results[-1].finish_reason == "stop"

    @pytest.mark.asyncio
    async def test_tool_calls_finish_reason(self):
        chunks = [
            _tool_call_chunk(index=0, tc_id="tc_1", name="search"),
            _finish_chunk("tool_calls"),
        ]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        results = []
        async for normalized in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            results.append(normalized)

        assert results[-1].finish_reason == "tool_calls"

    @pytest.mark.asyncio
    async def test_usage_in_final_chunk(self):
        usage = MockUsage(prompt_tokens=100, completion_tokens=50, total_tokens=150)
        chunks = [
            _content_chunk("Hi"),
            _finish_chunk("stop", usage=usage),
        ]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        results = []
        async for normalized in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            results.append(normalized)

        final = results[-1]
        assert final.usage is not None
        assert final.usage["prompt_tokens"] == 100
        assert final.usage["completion_tokens"] == 50
        assert final.usage["total_tokens"] == 150

    @pytest.mark.asyncio
    async def test_provider_metadata(self):
        chunk = _content_chunk("Hi")
        chunk.x_openrouter = {"generation_id": "gen_123"}
        llm = _make_mock_llm(stream_chunks=[chunk])
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        results = []
        async for normalized in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            results.append(normalized)

        assert results[0].provider_metadata is not None
        assert results[0].provider_metadata["x_openrouter"]["generation_id"] == "gen_123"

    @pytest.mark.asyncio
    async def test_empty_chunks_handled(self):
        chunks = [_empty_chunk(), _content_chunk("Hi"), _empty_chunk()]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        results = []
        async for normalized in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            results.append(normalized)

        assert len(results) == 3
        assert results[0].content_delta is None
        assert results[1].content_delta == "Hi"
        assert results[2].content_delta is None

    @pytest.mark.asyncio
    async def test_no_choices_handled(self):
        """Handle edge case where chunk has empty choices list."""
        chunk = MockChunk(choices=[])
        llm = _make_mock_llm(stream_chunks=[chunk])
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        results = []
        async for normalized in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            results.append(normalized)

        assert len(results) == 1
        assert results[0].content_delta is None


# --- Complete Normalization Tests ---


class TestCompleteNormalization:
    @pytest.mark.asyncio
    async def test_content_result(self):
        result = {
            "content": "Hello world",
            "model": "test/model-1",
            "finish_reason": "stop",
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }
        llm = _make_mock_llm(completion_result=result)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        normalized = await adapter.complete(
            messages=[], profile=profile, runtime_config=config
        )

        assert isinstance(normalized, NormalizedLLMResult)
        assert normalized.content == "Hello world"
        assert normalized.finish_reason == "stop"
        assert normalized.usage["prompt_tokens"] == 10

    @pytest.mark.asyncio
    async def test_tool_calls_result(self):
        mock_tc = MagicMock()
        mock_tc.id = "tc_1"
        mock_tc.type = "function"
        mock_tc.function.name = "search_web"
        mock_tc.function.arguments = '{"query": "test"}'

        result = {
            "content": None,
            "model": "test/model-1",
            "finish_reason": "tool_calls",
            "usage": {},
            "tool_calls": [mock_tc],
        }
        llm = _make_mock_llm(completion_result=result)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        normalized = await adapter.complete(
            messages=[], profile=profile, runtime_config=config
        )

        assert normalized.finish_reason == "tool_calls"
        assert len(normalized.tool_calls) == 1
        assert normalized.tool_calls[0]["function"]["name"] == "search_web"

    @pytest.mark.asyncio
    async def test_no_tool_calls(self):
        result = {
            "content": "Just text",
            "model": "test/model-1",
            "usage": {},
        }
        llm = _make_mock_llm(completion_result=result)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        normalized = await adapter.complete(
            messages=[], profile=profile, runtime_config=config
        )

        assert normalized.tool_calls == []
        assert normalized.finish_reason is None  # No finish_reason in dict

    @pytest.mark.asyncio
    async def test_finish_reason_none_when_missing(self):
        """When finish_reason is not in the result dict, it should be None."""
        result = {
            "content": "Text",
            "model": "test/model-1",
            "usage": {},
        }
        llm = _make_mock_llm(completion_result=result)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        normalized = await adapter.complete(
            messages=[], profile=profile, runtime_config=config
        )
        assert normalized.finish_reason is None

    @pytest.mark.asyncio
    async def test_finish_reason_passed_through(self):
        """When finish_reason is in the result dict, it should be passed through."""
        result = {
            "content": "Text",
            "model": "test/model-1",
            "finish_reason": "length",
            "usage": {},
        }
        llm = _make_mock_llm(completion_result=result)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        normalized = await adapter.complete(
            messages=[], profile=profile, runtime_config=config
        )
        assert normalized.finish_reason == "length"


# --- Reasoning Translation Tests ---


class TestReasoningTranslation:
    @pytest.mark.asyncio
    async def test_grok_reasoning_enabled(self):
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _grok_profile()
        config = _make_runtime_config(profile, reasoning_enabled=True)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        assert call_kwargs is not None
        # Should pass extra_body with reasoning enabled
        extra_body = call_kwargs.kwargs.get("extra_body") or call_kwargs[1].get("extra_body")
        assert extra_body == {"reasoning": {"enabled": True}}

    @pytest.mark.asyncio
    async def test_grok_reasoning_disabled(self):
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _grok_profile()
        config = _make_runtime_config(profile, reasoning_enabled=False)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        extra_body = call_kwargs.kwargs.get("extra_body") or call_kwargs[1].get("extra_body")
        assert extra_body == {"reasoning": {"enabled": False}}

    @pytest.mark.asyncio
    async def test_no_reasoning_mode_produces_no_extra_body(self):
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile(reasoning_mode="none")
        config = _make_runtime_config(profile, reasoning_enabled=True)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        extra_body = call_kwargs.kwargs.get("extra_body") or call_kwargs[1].get("extra_body")
        assert extra_body is None

    @pytest.mark.asyncio
    async def test_reasoning_disabled_despite_request(self):
        """Model with supports_reasoning_toggle=False should not get reasoning."""
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile(
            supports_reasoning_toggle=False,
            reasoning_mode="none",
        )
        # reasoning_enabled=True on config, but profile doesn't support it
        config = _make_runtime_config(profile, reasoning_enabled=True)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        extra_body = call_kwargs.kwargs.get("extra_body") or call_kwargs[1].get("extra_body")
        assert extra_body is None


# --- Capability Gating Tests ---


class TestCapabilityGating:
    @pytest.mark.asyncio
    async def test_tools_omitted_for_non_tool_model(self):
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile(supports_tool_calls=False)
        config = _make_runtime_config(profile)

        tools = [{"type": "function", "function": {"name": "test"}}]
        async for _ in adapter.stream_with_tools(
            messages=[],
            profile=profile,
            runtime_config=config,
            tools=tools,
            tool_choice="auto",
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        assert call_kwargs.kwargs.get("tools") is None
        assert call_kwargs.kwargs.get("tool_choice") is None

    @pytest.mark.asyncio
    async def test_tools_passed_for_tool_model(self):
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile(supports_tool_calls=True)
        config = _make_runtime_config(profile)

        tools = [{"type": "function", "function": {"name": "test"}}]
        async for _ in adapter.stream_with_tools(
            messages=[],
            profile=profile,
            runtime_config=config,
            tools=tools,
            tool_choice="auto",
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        assert call_kwargs.kwargs.get("tools") is not None
        assert call_kwargs.kwargs.get("tool_choice") == "auto"

    @pytest.mark.asyncio
    async def test_response_format_omitted_for_non_structured_model(self):
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile(supports_structured_output=False)
        config = _make_runtime_config(profile)

        async for _ in adapter.stream_with_tools(
            messages=[],
            profile=profile,
            runtime_config=config,
            response_format={"type": "json_object"},
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        assert call_kwargs.kwargs.get("response_format") is None

    @pytest.mark.asyncio
    async def test_reasoning_always_false_to_underlying_service(self):
        """Adapter always passes reasoning_enabled=False to LLMService
        (it handles reasoning via extra_body instead)."""
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _grok_profile()
        config = _make_runtime_config(profile, reasoning_enabled=True)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        assert call_kwargs.kwargs.get("reasoning_enabled") is False

    @pytest.mark.asyncio
    async def test_stream_usage_disabled_for_non_stream_usage_model(self):
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile(supports_stream_usage=False)
        config = _make_runtime_config(profile)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        assert call_kwargs.kwargs.get("include_stream_usage") is False

    @pytest.mark.asyncio
    async def test_stream_usage_enabled_for_stream_usage_model(self):
        chunks = [_content_chunk("Hi")]
        llm = _make_mock_llm(stream_chunks=chunks)
        adapter = OpenRouterChatAdapter(llm)
        profile = _make_profile(supports_stream_usage=True)
        config = _make_runtime_config(profile)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        assert call_kwargs.kwargs.get("include_stream_usage") is True


# --- Debug Mode Tests ---


class TestDebugMode:
    @pytest.mark.asyncio
    async def test_debug_stores_last_raw_event(self):
        chunk = _content_chunk("Hi")
        llm = _make_mock_llm(stream_chunks=[chunk])
        adapter = OpenRouterChatAdapter(llm, debug=True)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        assert adapter._debug_last_raw_event is chunk

    @pytest.mark.asyncio
    async def test_non_debug_does_not_store_raw_event(self):
        chunk = _content_chunk("Hi")
        llm = _make_mock_llm(stream_chunks=[chunk])
        adapter = OpenRouterChatAdapter(llm, debug=False)
        profile = _make_profile()
        config = _make_runtime_config(profile)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        assert adapter._debug_last_raw_event is None


# --- Latency Sanity Check (advisory) ---


class TestLatencySanity:
    def test_chunk_normalization_performance(self):
        """Advisory benchmark: normalize 1000 chunks and log timing.

        This is not a CI gate -- it logs p50/p95 for human review.
        If timing exceeds 5ms per chunk, investigate.
        """
        chunks = [_content_chunk(f"word_{i}") for i in range(1000)]
        adapter = OpenRouterChatAdapter(MagicMock())

        timings = []
        for chunk in chunks:
            start = time.perf_counter_ns()
            adapter._normalize_chunk(chunk)
            elapsed_ns = time.perf_counter_ns() - start
            timings.append(elapsed_ns / 1_000_000)  # convert to ms

        timings.sort()
        p50 = timings[499]
        p95 = timings[949]
        print(f"\n[LATENCY] Chunk normalization: p50={p50:.4f}ms, p95={p95:.4f}ms")

        # Advisory: flag if unexpectedly slow, but don't fail CI
        if p95 > 5.0:
            print(f"[WARNING] p95 ({p95:.4f}ms) exceeds 5ms advisory threshold")
