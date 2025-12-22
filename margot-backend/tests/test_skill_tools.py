"""
Tests for Skill Tools — Load skills on demand
"""

import pytest
from unittest.mock import patch, MagicMock
from app.mcp.tools.skill_tools import (
    load_skill, list_skills, refresh_skills,
    SKILL_TOOLS, LoadSkillInput, LoadSkillOutput, ListSkillsOutput
)


class TestLoadSkill:
    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.get_skills_manager')
    async def test_loads_existing_skill(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"test-skill": MagicMock()}

        mock_loaded = MagicMock()
        mock_loaded.content = "# Test Skill\n\nInstructions here"
        mock_loaded.scripts = {}
        mock_loaded.references = {}
        mock_manager.load_skill.return_value = mock_loaded

        mock_get_manager.return_value = mock_manager

        result = await load_skill("test-skill")

        assert result["success"] is True
        assert result["skill_name"] == "test-skill"
        assert "Test Skill" in result["content"]

    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.get_skills_manager')
    async def test_returns_error_for_unknown_skill(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"other-skill": MagicMock()}
        mock_get_manager.return_value = mock_manager

        result = await load_skill("unknown-skill")

        assert result["success"] is False
        assert "not found" in result["error"]
        assert "other-skill" in result["error"]  # Lists available

    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.get_skills_manager')
    async def test_includes_scripts_when_requested(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"script-skill": MagicMock()}

        mock_loaded = MagicMock()
        mock_loaded.content = "# Skill"
        mock_loaded.scripts = {"helper.py": "print('hello')"}
        mock_loaded.references = {}
        mock_manager.load_skill.return_value = mock_loaded

        mock_get_manager.return_value = mock_manager

        result = await load_skill("script-skill", include_scripts=True)

        assert result["success"] is True
        assert "helper.py" in result["scripts"]
        mock_manager.load_skill.assert_called_with("script-skill", include_resources=True)

    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.get_skills_manager')
    async def test_includes_references_when_requested(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"ref-skill": MagicMock()}

        mock_loaded = MagicMock()
        mock_loaded.content = "# Skill"
        mock_loaded.scripts = {}
        mock_loaded.references = {"docs.md": "# Documentation"}
        mock_manager.load_skill.return_value = mock_loaded

        mock_get_manager.return_value = mock_manager

        result = await load_skill("ref-skill", include_references=True)

        assert result["success"] is True
        assert "docs.md" in result["references"]
        mock_manager.load_skill.assert_called_with("ref-skill", include_resources=True)

    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.get_skills_manager')
    async def test_handles_exceptions(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"error-skill": MagicMock()}
        mock_manager.load_skill.side_effect = Exception("File not found")
        mock_get_manager.return_value = mock_manager

        result = await load_skill("error-skill")

        assert result["success"] is False
        assert "File not found" in result["error"]

    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.get_skills_manager')
    async def test_does_not_include_resources_by_default(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"test-skill": MagicMock()}

        mock_loaded = MagicMock()
        mock_loaded.content = "# Skill"
        mock_loaded.scripts = {"script.py": "code"}
        mock_loaded.references = {"ref.md": "doc"}
        mock_manager.load_skill.return_value = mock_loaded

        mock_get_manager.return_value = mock_manager

        result = await load_skill("test-skill")

        assert result["success"] is True
        assert result["scripts"] == {}
        assert result["references"] == {}
        mock_manager.load_skill.assert_called_with("test-skill", include_resources=False)


class TestListSkills:
    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.get_skills_manager')
    async def test_returns_all_skills(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.list_skills.return_value = [
            {"name": "skill-1", "description": "First skill"},
            {"name": "skill-2", "description": "Second skill"}
        ]
        mock_get_manager.return_value = mock_manager

        result = await list_skills()

        assert result["count"] == 2
        assert len(result["skills"]) == 2

    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.get_skills_manager')
    async def test_returns_empty_list_when_no_skills(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.list_skills.return_value = []
        mock_get_manager.return_value = mock_manager

        result = await list_skills()

        assert result["count"] == 0
        assert result["skills"] == []

    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.get_skills_manager')
    async def test_returns_skill_metadata(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.list_skills.return_value = [
            {
                "name": "test-skill",
                "description": "A test skill",
                "path": "/path/to/skill",
                "has_scripts": True,
                "has_references": False
            }
        ]
        mock_get_manager.return_value = mock_manager

        result = await list_skills()

        skill = result["skills"][0]
        assert skill["name"] == "test-skill"
        assert skill["description"] == "A test skill"
        assert skill["has_scripts"] is True


class TestRefreshSkills:
    @pytest.mark.asyncio
    @patch('app.services.skills_manager.refresh_skills')
    async def test_refresh_returns_updated_count(self, mock_do_refresh):
        mock_do_refresh.return_value = {
            "skill-1": MagicMock(),
            "skill-2": MagicMock()
        }

        result = await refresh_skills()

        assert result["success"] is True
        assert result["skills_count"] == 2
        assert "skill-1" in result["skill_names"]
        assert "skill-2" in result["skill_names"]

    @pytest.mark.asyncio
    async def test_refresh_handles_errors(self):
        with patch('app.services.skills_manager.refresh_skills') as mock_refresh:
            mock_refresh.side_effect = Exception("Refresh failed")

            result = await refresh_skills()

            assert result["success"] is False
            assert "Refresh failed" in result["error"]


class TestSkillToolDefinitions:
    def test_load_skill_definition(self):
        tool_def = SKILL_TOOLS["load_skill"]

        assert tool_def["name"] == "load_skill"
        assert "Load a skill" in tool_def["description"]
        assert tool_def["input_schema"]["required"] == ["name"]

    def test_list_skills_definition(self):
        tool_def = SKILL_TOOLS["list_skills"]

        assert tool_def["name"] == "list_skills"
        assert "List all available" in tool_def["description"]

    def test_refresh_skills_definition(self):
        tool_def = SKILL_TOOLS["refresh_skills"]

        assert tool_def["name"] == "refresh_skills"
        assert "Refresh skill discovery" in tool_def["description"]

    def test_all_tools_have_handlers(self):
        for tool_name, tool_def in SKILL_TOOLS.items():
            assert "handler" in tool_def
            assert callable(tool_def["handler"])


class TestInputOutputSchemas:
    def test_load_skill_input_schema(self):
        input_data = LoadSkillInput(
            name="test-skill",
            include_scripts=True,
            include_references=False
        )

        assert input_data.name == "test-skill"
        assert input_data.include_scripts is True
        assert input_data.include_references is False

    def test_load_skill_input_defaults(self):
        input_data = LoadSkillInput(name="test-skill")

        assert input_data.include_scripts is False
        assert input_data.include_references is False

    def test_load_skill_output_schema(self):
        output = LoadSkillOutput(
            success=True,
            skill_name="test-skill",
            content="# Content"
        )

        assert output.success is True
        assert output.scripts == {}
        assert output.references == {}
        assert output.error is None

    def test_list_skills_output_schema(self):
        output = ListSkillsOutput(
            skills=[{"name": "skill-1"}],
            count=1
        )

        assert output.count == 1
        assert len(output.skills) == 1
