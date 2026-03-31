"""Tests for model profile registry and catalog (AGNOSTIC-102)."""

from unittest.mock import patch

import pytest

from app.services.models.types import CoordinatorRuntimeConfig, ModelProfile
from app.services.models.profiles import PROFILES
from app.services.models.catalog import ModelCatalog, get_model_catalog


# --- Fixtures ---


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


def _test_profiles() -> dict[str, ModelProfile]:
    """Create a small test profile set."""
    return {
        "certified/model": _make_profile(
            model_id="certified/model",
            display_name="Certified",
            tier="certified",
            supports_reasoning_toggle=True,
            reasoning_mode="openrouter_reasoning",
            tool_call_reliability="high",
            json_reliability="high",
            allowed_runtimes=frozenset({"chat", "scheduled_task"}),
        ),
        "experimental/model": _make_profile(
            model_id="experimental/model",
            display_name="Experimental",
            tier="experimental",
        ),
        "fallback/model": _make_profile(
            model_id="fallback/model",
            display_name="Fallback",
            tier="fallback",
        ),
        "unsupported/model": _make_profile(
            model_id="unsupported/model",
            display_name="Unsupported",
            tier="unsupported",
        ),
    }


# --- Resolve Tests ---


class TestCatalogResolve:
    def test_resolve_known_model(self):
        catalog = ModelCatalog(_test_profiles())
        profile = catalog.resolve("certified/model")
        assert profile.model_id == "certified/model"
        assert profile.tier == "certified"

    def test_resolve_unknown_raises_key_error(self):
        catalog = ModelCatalog(_test_profiles())
        with pytest.raises(KeyError):
            catalog.resolve("nonexistent/model")

    def test_resolve_returns_frozen_profile(self):
        catalog = ModelCatalog(_test_profiles())
        profile = catalog.resolve("certified/model")
        assert isinstance(profile, ModelProfile)


class TestCatalogResolveOrDefault:
    @patch("app.services.models.catalog.settings")
    def test_resolve_known_model(self, mock_settings):
        catalog = ModelCatalog(_test_profiles())
        profile = catalog.resolve_or_default("experimental/model")
        assert profile.model_id == "experimental/model"

    @patch("app.services.models.catalog.settings")
    def test_resolve_none_returns_default(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        catalog = ModelCatalog(_test_profiles())
        profile = catalog.resolve_or_default(None)
        assert profile.model_id == "certified/model"

    @patch("app.services.models.catalog.settings")
    def test_resolve_unknown_returns_default(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        catalog = ModelCatalog(_test_profiles())
        profile = catalog.resolve_or_default("nonexistent/model")
        assert profile.model_id == "certified/model"

    @patch("app.services.models.catalog.settings")
    def test_resolve_prefers_coordinator_default_model(self, mock_settings):
        mock_settings.coordinator_default_model = "experimental/model"
        mock_settings.coordinator_model = "certified/model"
        catalog = ModelCatalog(_test_profiles())
        profile = catalog.resolve_or_default(None)
        assert profile.model_id == "experimental/model"

    @patch("app.services.models.catalog.settings")
    def test_resolve_falls_back_from_bad_default(self, mock_settings):
        mock_settings.coordinator_default_model = "bad/model"
        mock_settings.coordinator_model = "certified/model"
        catalog = ModelCatalog(_test_profiles())
        profile = catalog.resolve_or_default(None)
        assert profile.model_id == "certified/model"

    @patch("app.services.models.catalog.settings")
    def test_resolve_raises_if_neither_found(self, mock_settings):
        mock_settings.coordinator_default_model = "bad/model"
        mock_settings.coordinator_model = "also-bad/model"
        catalog = ModelCatalog(_test_profiles())
        with pytest.raises(RuntimeError, match="found in model registry"):
            catalog.resolve_or_default(None)


# --- Default Profile Tests ---


class TestGetDefaultProfile:
    @patch("app.services.models.catalog.settings")
    def test_returns_configured_default(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        catalog = ModelCatalog(_test_profiles())
        profile = catalog.get_default_profile()
        assert profile.model_id == "certified/model"


# --- List Tests ---


class TestListCoordinatorModels:
    def test_excludes_unsupported(self):
        catalog = ModelCatalog(_test_profiles())
        models = catalog.list_coordinator_models(include_experimental=True)
        model_ids = [m.model_id for m in models]
        assert "unsupported/model" not in model_ids

    def test_excludes_experimental_by_default(self):
        catalog = ModelCatalog(_test_profiles())
        models = catalog.list_coordinator_models(include_experimental=False)
        model_ids = [m.model_id for m in models]
        assert "experimental/model" not in model_ids
        assert "certified/model" in model_ids
        assert "fallback/model" in model_ids

    def test_includes_experimental_when_requested(self):
        catalog = ModelCatalog(_test_profiles())
        models = catalog.list_coordinator_models(include_experimental=True)
        model_ids = [m.model_id for m in models]
        assert "experimental/model" in model_ids
        assert "certified/model" in model_ids

    @patch("app.services.models.catalog.settings")
    def test_defers_to_config_when_not_specified(self, mock_settings):
        mock_settings.coordinator_allow_experimental = True
        catalog = ModelCatalog(_test_profiles())
        models = catalog.list_coordinator_models()  # No explicit arg
        model_ids = [m.model_id for m in models]
        assert "experimental/model" in model_ids

    @patch("app.services.models.catalog.settings")
    def test_defers_to_config_false(self, mock_settings):
        mock_settings.coordinator_allow_experimental = False
        catalog = ModelCatalog(_test_profiles())
        models = catalog.list_coordinator_models()  # No explicit arg
        model_ids = [m.model_id for m in models]
        assert "experimental/model" not in model_ids


# --- Runtime Config Tests ---


class TestBuildRuntimeConfig:
    @patch("app.services.models.catalog.settings")
    def test_phase1_invariants(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        mock_settings.memory_extraction_model = ""
        catalog = ModelCatalog(_test_profiles())
        config = catalog.build_runtime_config("certified/model")
        assert config.allow_fallbacks is False
        assert config.fallback_mode == "off"
        assert config.scheduled_task_policy == "default_certified"

    @patch("app.services.models.catalog.settings")
    def test_reasoning_enabled_for_capable_model(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        mock_settings.memory_extraction_model = ""
        catalog = ModelCatalog(_test_profiles())
        config = catalog.build_runtime_config(
            "certified/model", reasoning_enabled=True
        )
        assert config.reasoning_enabled is True

    @patch("app.services.models.catalog.settings")
    def test_reasoning_disabled_for_incapable_model(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        mock_settings.memory_extraction_model = ""
        catalog = ModelCatalog(_test_profiles())
        config = catalog.build_runtime_config(
            "experimental/model", reasoning_enabled=True
        )
        # experimental/model has supports_reasoning_toggle=False
        assert config.reasoning_enabled is False

    @patch("app.services.models.catalog.settings")
    def test_effective_chat_model(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        mock_settings.memory_extraction_model = ""
        catalog = ModelCatalog(_test_profiles())
        config = catalog.build_runtime_config("experimental/model")
        assert config.effective_chat_model == "experimental/model"

    @patch("app.services.models.catalog.settings")
    def test_memory_extraction_uses_dedicated_if_configured(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        mock_settings.memory_extraction_model = "openai/gpt-4o-mini"
        catalog = ModelCatalog(_test_profiles())
        config = catalog.build_runtime_config("certified/model")
        assert config.effective_memory_extraction_model == "openai/gpt-4o-mini"

    @patch("app.services.models.catalog.settings")
    def test_memory_extraction_falls_back_to_resolved_default(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        mock_settings.memory_extraction_model = ""
        catalog = ModelCatalog(_test_profiles())
        config = catalog.build_runtime_config("certified/model")
        # Falls back to resolved default, not raw settings.coordinator_model
        assert config.effective_memory_extraction_model == "certified/model"

    @patch("app.services.models.catalog.settings")
    def test_memory_extraction_uses_resolved_default_not_legacy(self, mock_settings):
        """When coordinator_default_model differs from coordinator_model,
        extraction fallback should use the resolved default."""
        mock_settings.coordinator_default_model = "experimental/model"
        mock_settings.coordinator_model = "certified/model"
        mock_settings.memory_extraction_model = ""
        catalog = ModelCatalog(_test_profiles())
        config = catalog.build_runtime_config("fallback/model")
        # Should resolve to coordinator_default_model, not legacy coordinator_model
        assert config.effective_memory_extraction_model == "experimental/model"

    @patch("app.services.models.catalog.settings")
    def test_runtime_config_is_coordinator_runtime_config(self, mock_settings):
        mock_settings.coordinator_default_model = ""
        mock_settings.coordinator_model = "certified/model"
        mock_settings.memory_extraction_model = ""
        catalog = ModelCatalog(_test_profiles())
        config = catalog.build_runtime_config("certified/model")
        assert isinstance(config, CoordinatorRuntimeConfig)


# --- Production Profiles Tests ---


class TestProductionProfiles:
    def test_profile_count(self):
        assert len(PROFILES) == 7

    def test_grok_is_certified(self):
        assert PROFILES["x-ai/grok-4.1-fast"].tier == "certified"

    def test_grok_has_scheduled_task_runtime(self):
        assert "scheduled_task" in PROFILES["x-ai/grok-4.1-fast"].allowed_runtimes

    def test_certified_models(self):
        certified = {
            "x-ai/grok-4.1-fast",
            "anthropic/claude-sonnet-4.6",
            "google/gemini-3.1-pro-preview-customtools",
        }
        for model_id in certified:
            assert PROFILES[model_id].tier == "certified", (
                f"{model_id} should be certified, got {PROFILES[model_id].tier}"
            )

    def test_fallback_models(self):
        fallback = {
            "openai/gpt-5.4",
            "z-ai/glm-5",
            "minimax/minimax-m2.5",
            "moonshotai/kimi-k2.5",
        }
        for model_id in fallback:
            assert PROFILES[model_id].tier == "fallback", (
                f"{model_id} should be fallback, got {PROFILES[model_id].tier}"
            )

    def test_no_untested_reliability(self):
        for model_id, profile in PROFILES.items():
            assert profile.tool_call_reliability != "untested", (
                f"{model_id} tool_call_reliability should not be untested after certification"
            )
            assert profile.json_reliability != "untested", (
                f"{model_id} json_reliability should not be untested after certification"
            )

    def test_scheduled_task_only_for_approved_models(self):
        approved = {"x-ai/grok-4.1-fast", "anthropic/claude-sonnet-4.6"}
        for model_id, profile in PROFILES.items():
            if model_id in approved:
                assert "scheduled_task" in profile.allowed_runtimes, (
                    f"{model_id} should have scheduled_task"
                )
            else:
                assert "scheduled_task" not in profile.allowed_runtimes, (
                    f"{model_id} should NOT have scheduled_task"
                )

    def test_grok_reasoning_mode(self):
        assert PROFILES["x-ai/grok-4.1-fast"].reasoning_mode == "openrouter_reasoning"

    def test_all_profiles_have_unique_model_ids(self):
        model_ids = [p.model_id for p in PROFILES.values()]
        assert len(model_ids) == len(set(model_ids))

    def test_expected_models_present(self):
        expected = {
            "x-ai/grok-4.1-fast",
            "openai/gpt-5.4",
            "anthropic/claude-sonnet-4.6",
            "google/gemini-3.1-pro-preview-customtools",
            "z-ai/glm-5",
            "minimax/minimax-m2.5",
            "moonshotai/kimi-k2.5",
        }
        assert set(PROFILES.keys()) == expected


# --- Singleton Tests ---


class TestSingleton:
    def test_singleton_returns_same_instance(self):
        import app.services.models.catalog as catalog_module

        # Reset singleton
        catalog_module._catalog_instance = None
        c1 = get_model_catalog()
        c2 = get_model_catalog()
        assert c1 is c2
        # Cleanup
        catalog_module._catalog_instance = None
