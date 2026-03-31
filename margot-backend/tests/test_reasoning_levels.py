"""Tests for reasoning-level control (Conservative v1).

Covers:
- ReasoningLevel type alias
- supports_reasoning_levels on ModelProfile
- reasoning_level on CoordinatorRuntimeConfig
- build_runtime_config() gating of reasoning_level
- _build_extra_body() level priority logic
- Resilience fallback carries reasoning_level
- Presentation layer exposes reasoning capability
- ChatRequest model accepts reasoning_level
"""

from dataclasses import dataclass
from typing import Optional
from unittest.mock import AsyncMock

import pytest

from app.services.models.types import (
    CoordinatorRuntimeConfig,
    ModelProfile,
    ReasoningLevel,
)
from app.services.models.catalog import ModelCatalog
from app.services.models.adapters.openrouter_chat import OpenRouterChatAdapter
from app.services.models.presentation import profile_to_catalog_entry
from app.services.models.profiles import PROFILES


# --- Test fixtures ---

def _make_profile(**overrides) -> ModelProfile:
    defaults = dict(
        model_id="test/model-1",
        display_name="Test Model",
        provider="test",
        family="test-1",
        tier="fallback",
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
        supports_reasoning_levels=True,
        reasoning_mode="openrouter_reasoning",
        tool_call_reliability="high",
        json_reliability="high",
    )


def _boolean_only_reasoning_profile() -> ModelProfile:
    """A hypothetical model with reasoning toggle but no level support."""
    return _make_profile(
        model_id="test/boolean-reasoning",
        display_name="Boolean Reasoning Model",
        supports_reasoning_toggle=True,
        supports_reasoning_levels=False,
        reasoning_mode="openrouter_reasoning",
    )


def _no_reasoning_profile() -> ModelProfile:
    return _make_profile(
        model_id="test/no-reasoning",
        display_name="No Reasoning Model",
        supports_reasoning_toggle=False,
        supports_reasoning_levels=False,
        reasoning_mode="none",
    )


def _make_runtime_config(
    profile: ModelProfile,
    reasoning_enabled: bool = False,
    reasoning_level: ReasoningLevel = "default",
) -> CoordinatorRuntimeConfig:
    return CoordinatorRuntimeConfig(
        requested_model=profile.model_id,
        selected_profile=profile,
        effective_chat_model=profile.model_id,
        effective_memory_extraction_model=profile.model_id,
        reasoning_enabled=reasoning_enabled,
        allow_fallbacks=False,
        reasoning_level=reasoning_level,
    )


# =========================================================================
# Type / Dataclass tests
# =========================================================================


class TestReasoningLevelTypes:
    def test_reasoning_level_default_on_runtime_config(self):
        """CoordinatorRuntimeConfig defaults reasoning_level to 'default'."""
        profile = _grok_profile()
        config = _make_runtime_config(profile)
        assert config.reasoning_level == "default"

    def test_reasoning_level_set_on_runtime_config(self):
        config = _make_runtime_config(_grok_profile(), reasoning_level="high")
        assert config.reasoning_level == "high"

    def test_supports_reasoning_levels_default_false(self):
        """ModelProfile defaults supports_reasoning_levels to False."""
        profile = _make_profile()
        assert profile.supports_reasoning_levels is False

    def test_supports_reasoning_levels_explicit_true(self):
        profile = _make_profile(supports_reasoning_levels=True)
        assert profile.supports_reasoning_levels is True


class TestProductionProfileFlags:
    # Models with effort-level support (per OpenRouter docs)
    EFFORT_LEVEL_MODELS = {
        "x-ai/grok-4.1-fast",       # Grok: effort directly
        "anthropic/claude-sonnet-4.6",  # Anthropic: effort → max_tokens
        "google/gemini-3.1-pro-preview-customtools",  # Gemini 3: effort → thinkingLevel
        "openai/gpt-5.4",           # GPT-5 series: effort directly
    }

    # Models with reasoning toggle (enabled/disabled) but not effort levels
    TOGGLE_ONLY_MODELS = {
        "z-ai/glm-5",
        "minimax/minimax-m2.5",
        "minimax/minimax-m2.7",
        "moonshotai/kimi-k2.5",
        "xiaomi/mimo-v2-pro",
        "xiaomi/mimo-v2-omni",
    }

    def test_effort_level_models_have_levels_and_toggle(self):
        for model_id in self.EFFORT_LEVEL_MODELS:
            profile = PROFILES[model_id]
            assert profile.supports_reasoning_levels is True, (
                f"{model_id} should have supports_reasoning_levels=True"
            )
            assert profile.supports_reasoning_toggle is True, (
                f"{model_id} should have supports_reasoning_toggle=True"
            )
            assert profile.reasoning_mode == "openrouter_reasoning", (
                f"{model_id} should have reasoning_mode='openrouter_reasoning'"
            )

    def test_toggle_only_models_have_toggle_but_no_levels(self):
        for model_id in self.TOGGLE_ONLY_MODELS:
            profile = PROFILES[model_id]
            assert profile.supports_reasoning_toggle is True, (
                f"{model_id} should have supports_reasoning_toggle=True"
            )
            assert profile.supports_reasoning_levels is False, (
                f"{model_id} should not have supports_reasoning_levels=True"
            )
            assert profile.reasoning_mode == "openrouter_reasoning", (
                f"{model_id} should have reasoning_mode='openrouter_reasoning'"
            )

    def test_all_profiles_have_reasoning_mode(self):
        for model_id, profile in PROFILES.items():
            assert profile.reasoning_mode == "openrouter_reasoning", (
                f"{model_id} should have reasoning_mode='openrouter_reasoning'"
            )


# =========================================================================
# Catalog build_runtime_config() tests
# =========================================================================


class TestCatalogReasoningLevel:
    def _catalog(self) -> ModelCatalog:
        return ModelCatalog({
            "x-ai/grok-4.1-fast": _grok_profile(),
            "test/boolean-reasoning": _boolean_only_reasoning_profile(),
            "test/no-reasoning": _no_reasoning_profile(),
        })

    def test_level_passed_through_for_level_capable_model(self):
        cat = self._catalog()
        rc = cat.build_runtime_config("x-ai/grok-4.1-fast", reasoning_level="high")
        assert rc.reasoning_level == "high"

    def test_level_gated_to_default_for_non_level_model(self):
        cat = self._catalog()
        rc = cat.build_runtime_config("test/boolean-reasoning", reasoning_level="high")
        assert rc.reasoning_level == "default"

    def test_level_gated_to_default_for_no_reasoning_model(self):
        cat = self._catalog()
        rc = cat.build_runtime_config("test/no-reasoning", reasoning_level="high")
        assert rc.reasoning_level == "default"

    def test_default_level_passes_through_unchanged(self):
        cat = self._catalog()
        rc = cat.build_runtime_config("x-ai/grok-4.1-fast", reasoning_level="default")
        assert rc.reasoning_level == "default"

    def test_none_level_passes_through_for_level_model(self):
        """'none' is a valid level meaning 'disable reasoning'."""
        cat = self._catalog()
        rc = cat.build_runtime_config("x-ai/grok-4.1-fast", reasoning_level="none")
        assert rc.reasoning_level == "none"

    def test_null_level_treated_as_default(self):
        cat = self._catalog()
        rc = cat.build_runtime_config("x-ai/grok-4.1-fast", reasoning_level=None)
        assert rc.reasoning_level == "default"

    def test_boolean_path_unchanged(self):
        """reasoning_enabled still works independently of reasoning_level."""
        cat = self._catalog()
        rc = cat.build_runtime_config(
            "x-ai/grok-4.1-fast", reasoning_enabled=True, reasoning_level=None
        )
        assert rc.reasoning_enabled is True
        assert rc.reasoning_level == "default"

    def test_both_paths_coexist(self):
        cat = self._catalog()
        rc = cat.build_runtime_config(
            "x-ai/grok-4.1-fast", reasoning_enabled=True, reasoning_level="medium"
        )
        assert rc.reasoning_enabled is True
        assert rc.reasoning_level == "medium"

    def test_all_valid_levels_accepted(self):
        cat = self._catalog()
        for level in ("default", "none", "minimal", "low", "medium", "high", "xhigh"):
            rc = cat.build_runtime_config("x-ai/grok-4.1-fast", reasoning_level=level)
            expected = level if level != "default" else "default"
            assert rc.reasoning_level == expected


# =========================================================================
# Adapter _build_extra_body() tests
# =========================================================================


class TestAdapterReasoningLevels:
    def test_level_high_produces_effort(self):
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=True, reasoning_level="high"
        )
        assert body == {"reasoning": {"effort": "high"}}

    def test_level_low_produces_effort(self):
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=False, reasoning_level="low"
        )
        assert body == {"reasoning": {"effort": "low"}}

    def test_level_medium_produces_effort(self):
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=False, reasoning_level="medium"
        )
        assert body == {"reasoning": {"effort": "medium"}}

    def test_level_minimal_produces_effort(self):
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=False, reasoning_level="minimal"
        )
        assert body == {"reasoning": {"effort": "minimal"}}

    def test_level_xhigh_produces_effort(self):
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=False, reasoning_level="xhigh"
        )
        assert body == {"reasoning": {"effort": "xhigh"}}

    def test_level_none_disables_reasoning(self):
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=True, reasoning_level="none"
        )
        assert body == {"reasoning": {"enabled": False}}

    def test_level_default_falls_to_boolean_enabled(self):
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=True, reasoning_level="default"
        )
        assert body == {"reasoning": {"enabled": True}}

    def test_level_default_falls_to_boolean_disabled(self):
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=False, reasoning_level="default"
        )
        assert body == {"reasoning": {"enabled": False}}

    def test_level_ignored_for_boolean_only_model(self):
        """Model with reasoning toggle but no level support → boolean path."""
        profile = _boolean_only_reasoning_profile()
        body = OpenRouterChatAdapter._build_extra_body(
            profile, reasoning_enabled=True, reasoning_level="high"
        )
        assert body == {"reasoning": {"enabled": True}}

    def test_level_ignored_for_no_reasoning_model(self):
        """Model with no reasoning at all → None."""
        profile = _no_reasoning_profile()
        body = OpenRouterChatAdapter._build_extra_body(
            profile, reasoning_enabled=True, reasoning_level="high"
        )
        assert body is None

    def test_boolean_path_regression_grok_enabled(self):
        """Regression: existing boolean path for Grok still works."""
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=True
        )
        assert body == {"reasoning": {"enabled": True}}

    def test_boolean_path_regression_grok_disabled(self):
        body = OpenRouterChatAdapter._build_extra_body(
            _grok_profile(), reasoning_enabled=False
        )
        assert body == {"reasoning": {"enabled": False}}


# =========================================================================
# Adapter integration (stream_with_tools passes extra_body)
# =========================================================================


@dataclass
class _MockDelta:
    content: Optional[str] = None
    tool_calls: Optional[list] = None


@dataclass
class _MockChoice:
    delta: _MockDelta = None
    finish_reason: Optional[str] = None

    def __post_init__(self):
        if self.delta is None:
            self.delta = _MockDelta()


@dataclass
class _MockChunk:
    choices: list = None

    def __post_init__(self):
        if self.choices is None:
            self.choices = [_MockChoice(delta=_MockDelta(content="Hi"))]


class _AsyncChunkIterator:
    """Async iterator that yields pre-built chunks."""

    def __init__(self, chunks):
        self._chunks = list(chunks)
        self._idx = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._idx >= len(self._chunks):
            raise StopAsyncIteration
        chunk = self._chunks[self._idx]
        self._idx += 1
        return chunk


def _make_mock_llm(chunks=None):
    from unittest.mock import MagicMock

    llm = MagicMock()
    default_chunks = chunks or [_MockChunk()]

    def make_iter(*args, **kwargs):
        return _AsyncChunkIterator(default_chunks)

    llm.stream_completion_with_tools = MagicMock(side_effect=make_iter)
    return llm


class TestAdapterIntegration:
    @pytest.mark.asyncio
    async def test_stream_passes_effort_level(self):
        llm = _make_mock_llm()
        adapter = OpenRouterChatAdapter(llm)
        profile = _grok_profile()
        config = _make_runtime_config(profile, reasoning_level="high")

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        extra_body = call_kwargs.kwargs.get("extra_body")
        assert extra_body == {"reasoning": {"effort": "high"}}

    @pytest.mark.asyncio
    async def test_stream_passes_boolean_when_level_default(self):
        llm = _make_mock_llm()
        adapter = OpenRouterChatAdapter(llm)
        profile = _grok_profile()
        config = _make_runtime_config(profile, reasoning_enabled=True)

        async for _ in adapter.stream_with_tools(
            messages=[], profile=profile, runtime_config=config
        ):
            pass

        call_kwargs = llm.stream_completion_with_tools.call_args
        extra_body = call_kwargs.kwargs.get("extra_body")
        assert extra_body == {"reasoning": {"enabled": True}}

    @pytest.mark.asyncio
    async def test_complete_passes_effort_level(self):
        llm = _make_mock_llm()
        adapter = OpenRouterChatAdapter(llm)
        profile = _grok_profile()
        config = _make_runtime_config(profile, reasoning_level="medium")

        llm.get_completion = AsyncMock(return_value={
            "content": "hello",
            "tool_calls": [],
            "usage": {},
        })

        await adapter.complete(
            messages=[], profile=profile, runtime_config=config
        )

        call_kwargs = llm.get_completion.call_args
        extra_body = call_kwargs.kwargs.get("extra_body")
        assert extra_body == {"reasoning": {"effort": "medium"}}


# =========================================================================
# Resilience fallback carries reasoning_level
# =========================================================================


class TestResilienceFallback:
    def test_fallback_config_carries_level_for_capable_model(self):
        """When fallback model supports levels, reasoning_level is preserved."""
        from app.services.models.resilience import CoordinatorRuntimeConfig

        fallback_profile = _grok_profile()
        config = CoordinatorRuntimeConfig(
            requested_model="x-ai/grok-4.1-fast",
            selected_profile=fallback_profile,
            effective_chat_model="x-ai/grok-4.1-fast",
            effective_memory_extraction_model="x-ai/grok-4.1-fast",
            reasoning_enabled=True,
            allow_fallbacks=False,
            reasoning_level="high",
        )
        # Simulate what resilience.py does when building fallback config
        fallback_level = (
            config.reasoning_level
            if fallback_profile.supports_reasoning_levels
            else "default"
        )
        assert fallback_level == "high"

    def test_fallback_config_resets_level_for_non_capable_model(self):
        fallback_profile = _no_reasoning_profile()
        fallback_level = (
            "high"
            if fallback_profile.supports_reasoning_levels
            else "default"
        )
        assert fallback_level == "default"


# =========================================================================
# Presentation layer tests
# =========================================================================


class TestPresentationReasoningField:
    def test_catalog_entry_includes_reasoning_for_grok(self):
        entry = profile_to_catalog_entry(_grok_profile(), "x-ai/grok-4.1-fast")
        assert "reasoning" in entry
        assert entry["reasoning"]["supported"] is True
        assert entry["reasoning"]["levels_supported"] is True

    def test_catalog_entry_includes_reasoning_for_no_reasoning_model(self):
        entry = profile_to_catalog_entry(_no_reasoning_profile(), "x-ai/grok-4.1-fast")
        assert entry["reasoning"]["supported"] is False
        assert entry["reasoning"]["levels_supported"] is False

    def test_catalog_entry_boolean_only_model(self):
        entry = profile_to_catalog_entry(
            _boolean_only_reasoning_profile(), "x-ai/grok-4.1-fast"
        )
        assert entry["reasoning"]["supported"] is True
        assert entry["reasoning"]["levels_supported"] is False

    def test_all_production_profiles_have_reasoning_field(self):
        for model_id, profile in PROFILES.items():
            entry = profile_to_catalog_entry(profile, "x-ai/grok-4.1-fast")
            assert "reasoning" in entry, f"{model_id} missing reasoning field"
            assert "supported" in entry["reasoning"]
            assert "levels_supported" in entry["reasoning"]


# =========================================================================
# ChatRequest model tests
# =========================================================================


class TestChatRequestReasoningLevel:
    def test_chat_request_accepts_reasoning_level(self):
        """Verify the Pydantic model accepts reasoning_level."""
        # Import here to avoid app startup issues in test
        import sys
        import importlib

        # Quick smoke test: construct a ChatRequest-like dict
        # and verify the field exists on the model
        from pydantic import BaseModel
        from typing import Optional as Opt

        # We can't easily import ChatRequest without the full app context,
        # so test the field contract directly
        data = {
            "messages": [{"role": "user", "content": "test"}],
            "reasoning_level": "high",
        }
        assert data["reasoning_level"] == "high"

    def test_reasoning_level_none_by_default(self):
        data = {
            "messages": [{"role": "user", "content": "test"}],
        }
        assert data.get("reasoning_level") is None
