"""Tests for model-agnostic coordinator types (AGNOSTIC-101)."""

import dataclasses

import pytest

from app.services.models.types import (
    CoordinatorRuntimeConfig,
    ModelProfile,
    NormalizedLLMChunk,
    NormalizedLLMResult,
)


# --- Fixtures ---


def _make_profile(**overrides) -> ModelProfile:
    """Create a ModelProfile with sensible defaults for testing."""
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


# --- ModelProfile Tests ---


class TestModelProfile:
    def test_is_dataclass(self):
        profile = _make_profile()
        assert dataclasses.is_dataclass(profile)

    def test_is_frozen(self):
        profile = _make_profile()
        with pytest.raises(dataclasses.FrozenInstanceError):
            profile.model_id = "modified"  # type: ignore[misc]

    def test_frozen_nested_attribute(self):
        profile = _make_profile()
        with pytest.raises(dataclasses.FrozenInstanceError):
            profile.tier = "certified"  # type: ignore[misc]

    def test_equality(self):
        p1 = _make_profile(model_id="a/b")
        p2 = _make_profile(model_id="a/b")
        assert p1 == p2

    def test_inequality(self):
        p1 = _make_profile(model_id="a/b")
        p2 = _make_profile(model_id="a/c")
        assert p1 != p2

    def test_hashable(self):
        p1 = _make_profile(model_id="a/b")
        p2 = _make_profile(model_id="a/b")
        assert hash(p1) == hash(p2)
        # Can be used in sets/dicts
        s = {p1, p2}
        assert len(s) == 1

    def test_default_allowed_runtimes(self):
        profile = _make_profile()
        assert profile.allowed_runtimes == frozenset({"chat"})
        assert isinstance(profile.allowed_runtimes, frozenset)

    def test_custom_allowed_runtimes(self):
        profile = _make_profile(
            allowed_runtimes=frozenset({"chat", "scheduled_task"})
        )
        assert "scheduled_task" in profile.allowed_runtimes

    def test_all_fields_present(self):
        """Verify all expected fields exist on the dataclass."""
        expected = {
            "model_id",
            "display_name",
            "provider",
            "family",
            "tier",
            "supports_streaming",
            "supports_tool_calls",
            "supports_parallel_tool_calls",
            "supports_structured_output",
            "supports_reasoning_toggle",
            "supports_stream_usage",
            "supports_prompt_caching",
            "reasoning_mode",
            "tool_call_reliability",
            "json_reliability",
            "latency_class",
            "cost_class",
            "allowed_runtimes",
        }
        actual = {f.name for f in dataclasses.fields(ModelProfile)}
        assert expected.issubset(actual)


# --- CoordinatorRuntimeConfig Tests ---


class TestCoordinatorRuntimeConfig:
    def test_construction(self):
        profile = _make_profile()
        config = CoordinatorRuntimeConfig(
            requested_model="test/model-1",
            selected_profile=profile,
            effective_chat_model="test/model-1",
            effective_memory_extraction_model="test/model-1",
            reasoning_enabled=False,
            allow_fallbacks=False,
        )
        assert config.requested_model == "test/model-1"
        assert config.selected_profile is profile
        assert config.fallback_mode == "off"
        assert config.scheduled_task_policy == "default_certified"
        assert config.runtime_flags == {}

    def test_is_mutable(self):
        profile = _make_profile()
        config = CoordinatorRuntimeConfig(
            requested_model="test/model-1",
            selected_profile=profile,
            effective_chat_model="test/model-1",
            effective_memory_extraction_model="test/model-1",
            reasoning_enabled=False,
            allow_fallbacks=False,
        )
        config.reasoning_enabled = True
        assert config.reasoning_enabled is True

    def test_defaults(self):
        profile = _make_profile()
        config = CoordinatorRuntimeConfig(
            requested_model="x",
            selected_profile=profile,
            effective_chat_model="x",
            effective_memory_extraction_model="x",
            reasoning_enabled=False,
            allow_fallbacks=False,
        )
        assert config.fallback_mode == "off"
        assert config.scheduled_task_policy == "default_certified"
        assert config.runtime_flags == {}


# --- NormalizedLLMChunk Tests ---


class TestNormalizedLLMChunk:
    def test_empty_defaults(self):
        chunk = NormalizedLLMChunk()
        assert chunk.content_delta is None
        assert chunk.tool_call_deltas == []
        assert chunk.finish_reason is None
        assert chunk.usage is None
        assert chunk.provider_metadata is None

    def test_content_chunk(self):
        chunk = NormalizedLLMChunk(content_delta="Hello")
        assert chunk.content_delta == "Hello"

    def test_tool_call_chunk(self):
        chunk = NormalizedLLMChunk(
            tool_call_deltas=[
                {"index": 0, "id": "tc_1", "function": {"name": "search"}}
            ]
        )
        assert len(chunk.tool_call_deltas) == 1
        assert chunk.tool_call_deltas[0]["function"]["name"] == "search"

    def test_finish_reason_chunk(self):
        chunk = NormalizedLLMChunk(finish_reason="tool_calls")
        assert chunk.finish_reason == "tool_calls"

    def test_usage_chunk(self):
        chunk = NormalizedLLMChunk(
            usage={"prompt_tokens": 100, "completion_tokens": 50}
        )
        assert chunk.usage["prompt_tokens"] == 100

    def test_independent_default_lists(self):
        """Ensure default factory creates independent lists."""
        c1 = NormalizedLLMChunk()
        c2 = NormalizedLLMChunk()
        c1.tool_call_deltas.append({"test": True})
        assert len(c2.tool_call_deltas) == 0


# --- NormalizedLLMResult Tests ---


class TestNormalizedLLMResult:
    def test_empty_defaults(self):
        result = NormalizedLLMResult()
        assert result.content is None
        assert result.tool_calls == []
        assert result.finish_reason is None
        assert result.usage == {}
        assert result.provider_metadata == {}

    def test_with_content(self):
        result = NormalizedLLMResult(
            content="Hello",
            finish_reason="stop",
            usage={"prompt_tokens": 10, "completion_tokens": 5},
        )
        assert result.content == "Hello"
        assert result.finish_reason == "stop"

    def test_with_tool_calls(self):
        result = NormalizedLLMResult(
            tool_calls=[
                {
                    "id": "tc_1",
                    "type": "function",
                    "function": {"name": "search", "arguments": "{}"},
                }
            ],
            finish_reason="tool_calls",
        )
        assert len(result.tool_calls) == 1

    def test_independent_default_dicts(self):
        """Ensure default factory creates independent dicts."""
        r1 = NormalizedLLMResult()
        r2 = NormalizedLLMResult()
        r1.usage["test"] = True
        assert "test" not in r2.usage
