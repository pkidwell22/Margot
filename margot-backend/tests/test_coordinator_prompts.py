"""
Tests for Coordinator System Prompt Builder
"""

import pytest
from unittest.mock import patch, MagicMock
from app.services.coordinator_prompts import (
    build_coordinator_system_prompt,
    build_skills_section,
    get_scout_system_prompt,
    SCOUT_BASE_PROMPT
)


class TestBuildCoordinatorSystemPrompt:
    def test_includes_base_prompt(self):
        with patch('app.services.coordinator_prompts.get_skills_manager') as mock_get_manager:
            mock_manager = MagicMock()
            mock_manager.skills = {}
            mock_get_manager.return_value = mock_manager

            prompt = build_coordinator_system_prompt("Base prompt here")
            assert "Base prompt here" in prompt

    @patch('app.services.coordinator_prompts.get_skills_manager')
    def test_includes_skills_when_available(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"test-skill": MagicMock()}
        mock_manager.generate_system_prompt_section.return_value = "<skill>test</skill>"
        mock_get_manager.return_value = mock_manager

        prompt = build_coordinator_system_prompt("Base")

        assert "<skills_system>" in prompt
        assert "<skill>test</skill>" in prompt

    @patch('app.services.coordinator_prompts.get_skills_manager')
    def test_excludes_skills_when_empty(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {}
        mock_get_manager.return_value = mock_manager

        prompt = build_coordinator_system_prompt("Base")

        assert "<skills_system>" not in prompt

    @patch('app.services.coordinator_prompts.get_skills_manager')
    def test_can_disable_skills(self, mock_get_manager):
        prompt = build_coordinator_system_prompt("Base", include_skills=False)
        assert "<skills_system>" not in prompt
        # Should not even call get_skills_manager when disabled
        mock_get_manager.assert_not_called()


class TestBuildSkillsSection:
    @patch('app.services.coordinator_prompts.get_skills_manager')
    def test_includes_usage_instructions(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"skill": MagicMock()}
        mock_manager.generate_system_prompt_section.return_value = "<skill/>"
        mock_get_manager.return_value = mock_manager

        section = build_skills_section()

        assert "<skills_usage_instructions>" in section
        assert "load_skill" in section
        assert "When to Load Skills" in section

    @patch('app.services.coordinator_prompts.get_skills_manager')
    def test_returns_empty_when_no_skills(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {}
        mock_get_manager.return_value = mock_manager

        section = build_skills_section()

        assert section == ""

    @patch('app.services.coordinator_prompts.get_skills_manager')
    def test_wraps_skills_in_system_tags(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"test": MagicMock()}
        mock_manager.generate_system_prompt_section.return_value = "<available_skills></available_skills>"
        mock_get_manager.return_value = mock_manager

        section = build_skills_section()

        assert section.startswith("<skills_system>")
        assert section.endswith("</skills_system>")

    @patch('app.services.coordinator_prompts.get_skills_manager')
    def test_includes_how_skills_work(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"skill": MagicMock()}
        mock_manager.generate_system_prompt_section.return_value = "<skill/>"
        mock_get_manager.return_value = mock_manager

        section = build_skills_section()

        assert "How Skills Work" in section
        assert "Discovery" in section
        assert "Loading" in section
        assert "Execution" in section

    @patch('app.services.coordinator_prompts.get_skills_manager')
    def test_includes_important_notes(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"skill": MagicMock()}
        mock_manager.generate_system_prompt_section.return_value = "<skill/>"
        mock_get_manager.return_value = mock_manager

        section = build_skills_section()

        assert "Important Notes" in section
        assert "Only load skills when relevant" in section


class TestScoutSystemPrompt:
    def test_scout_base_prompt_content(self):
        assert "Scout" in SCOUT_BASE_PROMPT
        assert "PageSpeed" in SCOUT_BASE_PROMPT
        assert "Gate Depot" in SCOUT_BASE_PROMPT

    def test_scout_base_prompt_has_capabilities(self):
        assert "GA4 Integration" in SCOUT_BASE_PROMPT
        assert "PageSpeed Analysis" in SCOUT_BASE_PROMPT
        assert "Task Generation" in SCOUT_BASE_PROMPT
        assert "Reporting" in SCOUT_BASE_PROMPT

    def test_scout_base_prompt_has_clients(self):
        assert "Gate Depot" in SCOUT_BASE_PROMPT
        assert "Light Exports" in SCOUT_BASE_PROMPT

    def test_scout_base_prompt_has_workflow(self):
        assert "Workflow" in SCOUT_BASE_PROMPT
        assert "Identify the target client" in SCOUT_BASE_PROMPT

    @patch('app.services.coordinator_prompts.build_coordinator_system_prompt')
    def test_uses_scout_base(self, mock_build):
        mock_build.return_value = "complete prompt"

        result = get_scout_system_prompt()

        mock_build.assert_called_once_with(SCOUT_BASE_PROMPT)
        assert result == "complete prompt"


class TestIntegration:
    """Integration tests with real SkillsManager."""

    def test_full_prompt_assembly_no_skills(self):
        """Test full prompt when no skills directory exists."""
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            # Patch the skills directory to use temp
            with patch('app.services.coordinator_prompts.get_skills_manager') as mock_get_manager:
                from app.services.skills_manager import SkillsManager
                manager = SkillsManager(Path(tmpdir))
                manager.discover_skills()
                mock_get_manager.return_value = manager

                prompt = build_coordinator_system_prompt("Test base prompt")

                assert "Test base prompt" in prompt
                assert "<skills_system>" not in prompt

    def test_full_prompt_assembly_with_skills(self):
        """Test full prompt when skills exist."""
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmpdir:
            # Create a test skill
            skill_dir = Path(tmpdir) / "test-skill"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text("""---
name: test-skill
description: A test skill for integration testing
---

# Test Skill Content
""")

            with patch('app.services.coordinator_prompts.get_skills_manager') as mock_get_manager:
                from app.services.skills_manager import SkillsManager
                manager = SkillsManager(Path(tmpdir))
                manager.discover_skills()
                mock_get_manager.return_value = manager

                prompt = build_coordinator_system_prompt("Test base prompt")

                assert "Test base prompt" in prompt
                assert "<skills_system>" in prompt
                assert "test-skill" in prompt
                assert "A test skill for integration testing" in prompt
