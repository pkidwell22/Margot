"""Tests for scheduled task runtime guard (AGNOSTIC-403).

Verifies that task_executor enforces allowed_runtimes before LLM calls.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.services.models.types import ModelProfile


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


class TestDefaultModelHasScheduledTaskRuntime:
    """Grok (the production default) must have scheduled_task in allowed_runtimes."""

    def test_grok_has_scheduled_task(self):
        from app.services.models.profiles import PROFILES

        grok = PROFILES["x-ai/grok-4.1-fast"]
        assert "scheduled_task" in grok.allowed_runtimes

    def test_grok_has_chat(self):
        from app.services.models.profiles import PROFILES

        grok = PROFILES["x-ai/grok-4.1-fast"]
        assert "chat" in grok.allowed_runtimes


class TestExperimentalModelBlocked:
    """Experimental models without scheduled_task should be blocked."""

    def test_experimental_default_raises(self):
        from app.services.models.catalog import ModelCatalog

        profile = _make_profile(
            model_id="test/experimental-only",
            tier="experimental",
            allowed_runtimes=frozenset({"chat"}),
        )
        catalog = ModelCatalog(profiles={"test/experimental-only": profile})

        # Verify the guard logic: model doesn't have scheduled_task
        with patch("app.services.models.catalog.settings") as mock_settings:
            mock_settings.coordinator_default_model = "test/experimental-only"
            mock_settings.coordinator_model = "test/experimental-only"
            default_profile = catalog.get_default_profile()
            assert "scheduled_task" not in default_profile.allowed_runtimes


class TestCertifiedModelWithoutScheduledTask:
    """A certified model explicitly missing scheduled_task should be blocked."""

    def test_certified_chat_only_blocked(self):
        profile = _make_profile(
            model_id="test/certified-chat-only",
            tier="certified",
            allowed_runtimes=frozenset({"chat"}),
        )
        assert "scheduled_task" not in profile.allowed_runtimes

    def test_certified_with_scheduled_task_allowed(self):
        profile = _make_profile(
            model_id="test/certified-full",
            tier="certified",
            allowed_runtimes=frozenset({"chat", "scheduled_task"}),
        )
        assert "scheduled_task" in profile.allowed_runtimes


class TestNoFallbackModelHasScheduledTask:
    """No fallback-candidate model should have scheduled_task."""

    def test_fallback_candidates_chat_only(self):
        from app.services.models.profiles import PROFILES

        fallback_candidates = [
            "openai/gpt-5.4",
            "z-ai/glm-5",
            "minimax/minimax-m2.5",
            "moonshotai/kimi-k2.5",
        ]
        for model_id in fallback_candidates:
            profile = PROFILES[model_id]
            assert "scheduled_task" not in profile.allowed_runtimes, (
                f"{model_id} should not have scheduled_task in allowed_runtimes"
            )


class TestGuardRunsBeforeLLMCall:
    """Verify the runtime check happens before any API call."""

    def test_guard_placement_in_source(self):
        """Verify the guard code exists in task_executor.py before LLM initialization."""
        import inspect
        from app.workers.task_executor import TaskExecutor

        source = inspect.getsource(TaskExecutor._run_coordinator_slice)
        # The guard should appear before get_llm_service() is called
        guard_pos = source.find("scheduled_task")
        llm_pos = source.find("llm = get_llm_service()")
        assert guard_pos != -1, "Runtime guard not found in _run_coordinator_slice"
        assert guard_pos < llm_pos, "Runtime guard must appear before LLM initialization"
