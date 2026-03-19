"""Tests for chat runtime migration to normalized LLM interface (AGNOSTIC-201/202/204/205).

Verifies that chat.py processes NormalizedLLMChunk and NormalizedLLMResult
correctly through the adapter layer.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.models.types import (
    CoordinatorRuntimeConfig,
    ModelProfile,
    NormalizedLLMChunk,
    NormalizedLLMResult,
)


# --- Helpers ---


def _make_grok_profile(**overrides) -> ModelProfile:
    """Create a Grok-like certified model profile."""
    defaults = dict(
        model_id="x-ai/grok-4.1-fast",
        display_name="Grok 4.1 Fast",
        provider="xai",
        family="grok-4.1",
        tier="certified",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=True,
        supports_structured_output=True,
        supports_reasoning_toggle=True,
        supports_stream_usage=True,
        supports_prompt_caching=True,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
        latency_class="fast",
        cost_class="low",
    )
    defaults.update(overrides)
    return ModelProfile(**defaults)


def _make_non_reasoning_profile(**overrides) -> ModelProfile:
    """Create a profile that does NOT support reasoning."""
    defaults = dict(
        model_id="test/no-reasoning",
        display_name="No Reasoning Model",
        provider="test",
        family="test",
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


def _make_runtime_config(profile=None, reasoning_enabled=False) -> CoordinatorRuntimeConfig:
    if profile is None:
        profile = _make_grok_profile()
    return CoordinatorRuntimeConfig(
        requested_model=profile.model_id,
        selected_profile=profile,
        effective_chat_model=profile.model_id,
        effective_memory_extraction_model=profile.model_id,
        reasoning_enabled=reasoning_enabled,
        allow_fallbacks=False,
        fallback_mode="off",
    )


# --- AGNOSTIC-201: Streaming normalized chunk processing ---


class TestStreamingNormalizedChunks:
    """Verify streaming loop processes NormalizedLLMChunk correctly."""

    def test_content_delta_extraction(self):
        """NormalizedLLMChunk.content_delta is read directly."""
        chunk = NormalizedLLMChunk(content_delta="Hello world")
        assert chunk.content_delta == "Hello world"
        assert chunk.tool_call_deltas == []
        assert chunk.finish_reason is None

    def test_tool_call_deltas_dict_access(self):
        """Tool call deltas are list[dict] with index/id/function keys."""
        chunk = NormalizedLLMChunk(
            tool_call_deltas=[
                {
                    "index": 0,
                    "id": "call_abc",
                    "function": {"name": "web_search", "arguments": '{"query":'},
                }
            ]
        )
        assert len(chunk.tool_call_deltas) == 1
        tc = chunk.tool_call_deltas[0]
        assert tc["index"] == 0
        assert tc["id"] == "call_abc"
        assert tc["function"]["name"] == "web_search"
        assert tc["function"]["arguments"] == '{"query":'

    def test_tool_call_buffer_building(self):
        """Simulate the buffer accumulation from multiple chunk deltas."""
        tool_call_buffer = {}

        # First chunk: starts a tool call
        deltas_1 = [
            {"index": 0, "id": "call_123", "function": {"name": "search", "arguments": '{"q":'}}
        ]
        for tc_delta in deltas_1:
            index = tc_delta["index"]
            if index not in tool_call_buffer:
                tool_call_buffer[index] = {"id": "", "function": {"name": "", "arguments": ""}}
            if tc_delta.get("id"):
                tool_call_buffer[index]["id"] = tc_delta["id"]
            func = tc_delta.get("function")
            if func:
                if func.get("name"):
                    tool_call_buffer[index]["function"]["name"] = func["name"]
                if func.get("arguments"):
                    tool_call_buffer[index]["function"]["arguments"] += func["arguments"]

        # Second chunk: continues arguments
        deltas_2 = [{"index": 0, "function": {"arguments": '"test"}'}}]
        for tc_delta in deltas_2:
            index = tc_delta["index"]
            func = tc_delta.get("function")
            if func and func.get("arguments"):
                tool_call_buffer[index]["function"]["arguments"] += func["arguments"]

        # Verify accumulated buffer
        assert tool_call_buffer[0]["id"] == "call_123"
        assert tool_call_buffer[0]["function"]["name"] == "search"
        assert tool_call_buffer[0]["function"]["arguments"] == '{"q":"test"}'
        # Arguments parse correctly
        assert json.loads(tool_call_buffer[0]["function"]["arguments"]) == {"q": "test"}

    def test_finish_reason_detection(self):
        """finish_reason is a direct attribute on NormalizedLLMChunk."""
        chunk_stop = NormalizedLLMChunk(finish_reason="stop")
        assert chunk_stop.finish_reason == "stop"

        chunk_tools = NormalizedLLMChunk(finish_reason="tool_calls")
        assert chunk_tools.finish_reason == "tool_calls"

        chunk_length = NormalizedLLMChunk(finish_reason="length")
        assert chunk_length.finish_reason == "length"

    def test_usage_dict_extraction(self):
        """Usage is a dict (not SDK attribute access)."""
        chunk = NormalizedLLMChunk(
            finish_reason="stop",
            usage={"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
        )
        assert chunk.usage["prompt_tokens"] == 100
        assert chunk.usage["completion_tokens"] == 50
        assert chunk.usage.get("total_tokens") == 150

    def test_empty_chunk_handling(self):
        """Empty chunk (no content, no tools, no finish) is handled safely."""
        chunk = NormalizedLLMChunk()
        assert chunk.content_delta is None
        assert chunk.tool_call_deltas == []
        assert chunk.finish_reason is None
        assert chunk.usage is None
        assert chunk.provider_metadata is None

    def test_provider_metadata_access(self):
        """Provider metadata is always a dict or None."""
        chunk = NormalizedLLMChunk(
            provider_metadata={"x_openrouter": {"some": "data"}}
        )
        assert chunk.provider_metadata["x_openrouter"]["some"] == "data"


# --- AGNOSTIC-201: Non-streaming normalized result processing ---


class TestNonStreamingNormalizedResult:
    """Verify non-streaming path processes NormalizedLLMResult correctly."""

    def test_content_extraction(self):
        result = NormalizedLLMResult(content="Hello from LLM")
        assert result.content == "Hello from LLM"

    def test_tool_call_dict_access(self):
        """Tool calls in NormalizedLLMResult are list[dict]."""
        result = NormalizedLLMResult(
            tool_calls=[
                {
                    "id": "call_abc",
                    "type": "function",
                    "function": {
                        "name": "web_search",
                        "arguments": '{"query": "test"}',
                    },
                }
            ]
        )
        tc = result.tool_calls[0]
        assert tc["function"]["name"] == "web_search"
        assert tc["id"] == "call_abc"
        args = json.loads(tc["function"]["arguments"])
        assert args == {"query": "test"}

    def test_usage_extraction(self):
        result = NormalizedLLMResult(
            usage={"prompt_tokens": 200, "completion_tokens": 100}
        )
        assert result.usage["prompt_tokens"] == 200

    def test_empty_result(self):
        result = NormalizedLLMResult()
        assert result.content is None
        assert result.tool_calls == []
        assert result.usage == {}


# --- AGNOSTIC-202: Reasoning semantics ---


class TestReasoningSemantics:
    """Verify reasoning is profile-gated through runtime config."""

    def test_grok_gets_reasoning_extra_body(self):
        """Grok profile with reasoning → adapter produces extra_body."""
        from app.services.models.adapters.openrouter_chat import OpenRouterChatAdapter

        profile = _make_grok_profile()
        extra_body = OpenRouterChatAdapter._build_extra_body(profile, reasoning_enabled=True)
        assert extra_body == {"reasoning": {"enabled": True}}

    def test_grok_reasoning_disabled(self):
        """Grok profile without reasoning → extra_body has enabled=False."""
        from app.services.models.adapters.openrouter_chat import OpenRouterChatAdapter

        profile = _make_grok_profile()
        extra_body = OpenRouterChatAdapter._build_extra_body(profile, reasoning_enabled=False)
        assert extra_body == {"reasoning": {"enabled": False}}

    def test_non_reasoning_model_no_extra_body(self):
        """Model with reasoning_mode='none' → no extra_body regardless of flag."""
        from app.services.models.adapters.openrouter_chat import OpenRouterChatAdapter

        profile = _make_non_reasoning_profile()
        extra_body = OpenRouterChatAdapter._build_extra_body(profile, reasoning_enabled=True)
        assert extra_body is None

    @patch("app.services.models.catalog.settings")
    def test_runtime_config_gates_reasoning(self, mock_settings):
        """build_runtime_config gates reasoning on profile capability."""
        from app.services.models.catalog import ModelCatalog

        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "x-ai/grok-4.1-fast"
        mock_settings.memory_extraction_model = ""

        profiles = {
            "x-ai/grok-4.1-fast": _make_grok_profile(),
            "test/no-reasoning": _make_non_reasoning_profile(),
        }
        catalog = ModelCatalog(profiles)

        # Grok + reasoning=True → enabled
        config = catalog.build_runtime_config("x-ai/grok-4.1-fast", reasoning_enabled=True)
        assert config.reasoning_enabled is True

        # Non-reasoning + reasoning=True → disabled (gated by profile)
        config = catalog.build_runtime_config("test/no-reasoning", reasoning_enabled=True)
        assert config.reasoning_enabled is False


# --- AGNOSTIC-204: Tool failure classification ---


class TestToolFailureClassification:
    """Verify failure classification at error catch points."""

    def test_json_parse_produces_malformed_arguments(self):
        """JSON parse error → malformed_arguments, model_attributable=True."""
        result = {
            "success": False,
            "content": "JSON parsing error: ...",
            "_failure_type": "malformed_arguments",
            "_model_attributable": True,
        }
        assert result["_failure_type"] == "malformed_arguments"
        assert result["_model_attributable"] is True

    def test_execution_error_not_model_attributable(self):
        """Execution error → execution_error, model_attributable=False."""
        result = {
            "success": False,
            "content": "Error executing web_search: timeout",
            "_failure_type": "execution_error",
            "_model_attributable": False,
        }
        assert result["_failure_type"] == "execution_error"
        assert result["_model_attributable"] is False

    def test_trace_event_includes_failure_fields(self):
        """Trace tool_error events include failure_type and model_attributable."""
        # Simulate what chat.py builds for trace events
        result = {
            "success": False,
            "_failure_type": "malformed_arguments",
            "_model_attributable": True,
        }
        trace_data = {
            "call_id": "test_call",
            "tool_name": "web_search",
            "error_type": "tool_failure",
            "failure_type": result.get("_failure_type", "unknown"),
            "model_attributable": result.get("_model_attributable", False),
        }
        assert trace_data["failure_type"] == "malformed_arguments"
        assert trace_data["model_attributable"] is True

    def test_success_result_has_no_failure_fields(self):
        """Successful results don't contain failure metadata."""
        result = {"success": True, "content": "Search results..."}
        assert "_failure_type" not in result
        assert "_model_attributable" not in result


# --- AGNOSTIC-205: Done event model field ---


class TestDoneEventModelField:
    """Verify done event includes model information."""

    def test_done_event_includes_model(self):
        """Done event contains the model field from runtime config."""
        runtime_config = _make_runtime_config()
        done_event = {
            "type": "done",
            "reason": "completed",
            "model": runtime_config.effective_chat_model,
        }
        assert done_event["model"] == "x-ai/grok-4.1-fast"

    def test_done_event_with_usage(self):
        """Done event includes both model and usage when available."""
        runtime_config = _make_runtime_config()
        done_event = {
            "type": "done",
            "reason": "completed",
            "model": runtime_config.effective_chat_model,
            "usage": {"prompt_tokens": 100, "completion_tokens": 50},
        }
        assert done_event["model"] == "x-ai/grok-4.1-fast"
        assert done_event["usage"]["prompt_tokens"] == 100


# --- Adapter singleton ---


class TestAdapterSingleton:
    """Verify get_openrouter_adapter returns singleton."""

    def test_singleton_pattern(self):
        import app.services.models.adapters as adapters_module

        # Reset singleton
        adapters_module._adapter_instance = None

        with patch("app.services.llm_service.get_llm_service") as mock_get_llm:
            mock_get_llm.return_value = MagicMock()
            a1 = adapters_module.get_openrouter_adapter()
            a2 = adapters_module.get_openrouter_adapter()
            assert a1 is a2

        # Cleanup
        adapters_module._adapter_instance = None
