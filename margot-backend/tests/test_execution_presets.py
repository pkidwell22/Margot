"""Tests for execution_presets module — risk detection and preset resolution."""

import pytest
from app.workers.execution_presets import check_runtime_needs_upgrade, resolve_preset


class TestCheckRuntimeNeedsUpgrade:
    """check_runtime_needs_upgrade only flags legacy custom-preset tasks."""

    def test_custom_low_timeout_no_continuation(self):
        task = {"execution_preset": "custom", "timeout_seconds": 120, "continuation_enabled": False}
        assert check_runtime_needs_upgrade(task) is True

    def test_custom_low_timeout_with_continuation(self):
        task = {"execution_preset": "custom", "timeout_seconds": 120, "continuation_enabled": True}
        assert check_runtime_needs_upgrade(task) is False

    def test_custom_high_timeout_no_continuation(self):
        task = {"execution_preset": "custom", "timeout_seconds": 600, "continuation_enabled": False}
        assert check_runtime_needs_upgrade(task) is False

    def test_short_preset_not_flagged(self):
        """Intentional short preset is a deliberate choice, NOT flagged."""
        task = {"execution_preset": "short", "timeout_seconds": 120, "continuation_enabled": False}
        assert check_runtime_needs_upgrade(task) is False

    def test_standard_preset(self):
        task = {"execution_preset": "standard", "timeout_seconds": 600, "continuation_enabled": True}
        assert check_runtime_needs_upgrade(task) is False

    def test_long_preset(self):
        task = {"execution_preset": "long", "timeout_seconds": 1800, "continuation_enabled": True}
        assert check_runtime_needs_upgrade(task) is False

    def test_missing_preset_defaults_to_short(self):
        task = {"timeout_seconds": 120, "continuation_enabled": False}
        assert check_runtime_needs_upgrade(task) is False

    def test_none_preset_defaults_to_short(self):
        task = {"execution_preset": None, "timeout_seconds": 120, "continuation_enabled": False}
        assert check_runtime_needs_upgrade(task) is False


class TestResolvePreset:
    """resolve_preset returns correct effective parameters."""

    def test_standard_preset(self):
        result = resolve_preset({"execution_preset": "standard"})
        assert result["attempt_timeout_seconds"] == 600
        assert result["continuation_enabled"] is True
        assert result["max_total_runtime_seconds"] == 1800

    def test_short_preset(self):
        result = resolve_preset({"execution_preset": "short"})
        assert result["attempt_timeout_seconds"] == 120
        assert result["continuation_enabled"] is False
        assert result["max_total_runtime_seconds"] == 120

    def test_long_preset(self):
        result = resolve_preset({"execution_preset": "long"})
        assert result["attempt_timeout_seconds"] == 1800
        assert result["continuation_enabled"] is True
        assert result["max_total_runtime_seconds"] == 7200

    def test_custom_preset_uses_task_values(self):
        result = resolve_preset({
            "execution_preset": "custom",
            "timeout_seconds": 300,
            "max_iterations": 5,
            "continuation_enabled": True,
            "max_total_runtime_seconds": 900,
        })
        assert result["attempt_timeout_seconds"] == 300
        assert result["attempt_max_iterations"] == 5
        assert result["continuation_enabled"] is True
        assert result["max_total_runtime_seconds"] == 900


class TestCreateDefaultPreset:
    """Verify that the default preset in CreateTaskRequest is 'standard'."""

    def test_default_is_standard(self):
        from app.routers.scheduled_tasks import CreateTaskRequest
        req = CreateTaskRequest(name="test", prompt="test prompt")
        assert req.execution_preset == "standard"
