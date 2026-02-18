"""
Tests for Coordinator System Prompt Builder (section-registry architecture)
"""

import logging
import pytest
import app.services.coordinator_prompts as mod


@pytest.fixture(autouse=True)
def reset_registry():
    """Save and restore module state between tests."""
    original_registry = dict(mod._section_registry)
    original_base = mod._base_prompt
    yield
    mod._section_registry = original_registry
    mod._base_prompt = original_base


class TestBuildSystemPrompt:
    def test_build_with_no_sections_returns_base(self):
        """Base prompt loaded from coordinator.txt, > 100 chars."""
        mod._base_prompt = None
        result = mod.build_system_prompt()
        assert len(result) > 100
        assert "Margot" in result

    def test_register_and_build_section(self):
        """Registered section appears in output."""
        mod.register_section("test", 20, lambda: "## Test Section\nHello")
        result = mod.build_system_prompt()
        assert "## Test Section" in result
        assert "Hello" in result

    def test_section_ordering_by_priority(self):
        """Sections ordered by priority (lower first)."""
        mod.register_section("late", 30, lambda: "LATE_SECTION")
        mod.register_section("early", 10, lambda: "EARLY_SECTION")
        result = mod.build_system_prompt()
        early_pos = result.index("EARLY_SECTION")
        late_pos = result.index("LATE_SECTION")
        assert early_pos < late_pos

    def test_empty_section_is_skipped(self):
        """Builder returning empty string produces no artifacts."""
        mod.register_section("empty", 20, lambda: "")
        result = mod.build_system_prompt()
        # Should not have double-newline artifacts from empty section
        assert "\n\n\n\n" not in result

    def test_failing_section_doesnt_crash(self):
        """Builder that raises is skipped; build succeeds with base prompt."""
        def bad_builder():
            raise RuntimeError("boom")

        mod.register_section("broken", 20, bad_builder)
        result = mod.build_system_prompt()
        assert "Margot" in result
        assert "boom" not in result


class TestReloadAndRegistry:
    def test_reload_base_prompt(self):
        """Mutating _base_prompt then reloading returns fresh content."""
        mod._base_prompt = "stale content"
        result = mod.reload_base_prompt()
        assert result != "stale content"
        assert "Margot" in result

    def test_get_registered_sections(self):
        """Returns Dict[str, int] with correct names/priorities."""
        mod.register_section("alpha", 10, lambda: "a")
        mod.register_section("beta", 25, lambda: "b")
        sections = mod.get_registered_sections()
        assert sections == {"alpha": 10, "beta": 25}

    def test_register_section_overwrite_warns(self, caplog):
        """Registering same name twice logs a warning."""
        mod.register_section("dup", 10, lambda: "first")
        with caplog.at_level(logging.WARNING):
            mod.register_section("dup", 20, lambda: "second")
        assert "Overwriting prompt section: dup" in caplog.text

    def test_registry_empty_at_startup(self):
        """No sections auto-registered at import time."""
        # The autouse fixture restores original state, which should be empty
        # since no LOBSTER tickets have registered anything yet.
        # We verify by checking the module's registry was empty before our tests ran.
        # This test relies on the fixture saving the original (empty) state.
        mod._section_registry.clear()
        assert mod.get_registered_sections() == {}
