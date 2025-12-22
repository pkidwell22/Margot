# Ticket 03: Skill Loading Tool

## Summary

Create the `load_skill` tool that the coordinator (Grok 4.1 Fast) can invoke to load full skill content into context when a skill is relevant to the current task.

## Problem

The coordinator needs a way to load skill content on demand. Per Agent Skills progressive disclosure:
- Level 1: Metadata in system prompt (always loaded)
- Level 2: Full SKILL.md content (loaded via this tool)
- Level 3+: Referenced files (scripts, references)

The tool should:
1. Accept a skill name
2. Return the full markdown content
3. Optionally return referenced resources
4. Handle errors gracefully

## Solution

Create `load_skill` as a callable tool following your existing MCP tool patterns. The tool should integrate with the ReAct loop and be available alongside other tools like GA4 queries and PageSpeed analysis.

## Implementation

### File: `app/mcp/tools/skill_tools.py`

```python
"""
Skill Tools — Load skills on demand

Provides the load_skill tool for the coordinator to load
full skill content when relevant to the current task.
"""

import logging
from typing import Any, Dict, Optional, List
from pydantic import BaseModel, Field

from app.services.skills_manager import get_skills_manager, SkillsManager

logger = logging.getLogger(__name__)


class LoadSkillInput(BaseModel):
    """Input schema for load_skill tool."""
    name: str = Field(
        description="Name of the skill to load (e.g., 'scout-audit', 'gate-depot-config')"
    )
    include_scripts: bool = Field(
        default=False,
        description="Whether to include script file contents"
    )
    include_references: bool = Field(
        default=False,
        description="Whether to include reference file contents"
    )


class LoadSkillOutput(BaseModel):
    """Output schema for load_skill tool."""
    success: bool
    skill_name: str
    content: str = ""
    scripts: Dict[str, str] = Field(default_factory=dict)
    references: Dict[str, str] = Field(default_factory=dict)
    error: Optional[str] = None


class ListSkillsOutput(BaseModel):
    """Output schema for list_skills tool."""
    skills: List[Dict[str, Any]]
    count: int


async def load_skill(
    name: str,
    include_scripts: bool = False,
    include_references: bool = False
) -> Dict[str, Any]:
    """
    Load a skill's full content into context.
    
    This tool is called by the coordinator when a task matches
    a skill's description. Returns the full markdown instructions
    that the coordinator should follow.
    
    Args:
        name: Skill name (must match a discovered skill)
        include_scripts: Include contents of scripts/ directory
        include_references: Include contents of references/ directory
    
    Returns:
        Dict with skill content and optional resources
    
    Example:
        >>> result = await load_skill("scout-audit")
        >>> print(result["content"])
        # Scout Audit Skill
        ...
    """
    logger.info(f"[SKILL_TOOL] Loading skill: {name}")
    
    try:
        skills_manager = get_skills_manager()
        
        # Check if skill exists
        if name not in skills_manager.skills:
            available = list(skills_manager.skills.keys())
            return {
                "success": False,
                "skill_name": name,
                "content": "",
                "error": f"Skill '{name}' not found. Available skills: {available}"
            }
        
        # Load the skill
        include_resources = include_scripts or include_references
        loaded = skills_manager.load_skill(name, include_resources=include_resources)
        
        result = {
            "success": True,
            "skill_name": name,
            "content": loaded.content,
            "scripts": {},
            "references": {}
        }
        
        if include_scripts:
            result["scripts"] = loaded.scripts
        
        if include_references:
            result["references"] = loaded.references
        
        logger.info(f"[SKILL_TOOL] Loaded skill '{name}' ({len(loaded.content)} chars)")
        return result
        
    except Exception as e:
        logger.error(f"[SKILL_TOOL] Error loading skill '{name}': {e}")
        return {
            "success": False,
            "skill_name": name,
            "content": "",
            "error": str(e)
        }


async def list_skills() -> Dict[str, Any]:
    """
    List all available skills.
    
    Returns metadata for all discovered skills, useful for
    understanding what capabilities are available.
    
    Returns:
        Dict with skills list and count
    """
    logger.info("[SKILL_TOOL] Listing available skills")
    
    skills_manager = get_skills_manager()
    skills_list = skills_manager.list_skills()
    
    return {
        "skills": skills_list,
        "count": len(skills_list)
    }


async def refresh_skills() -> Dict[str, Any]:
    """
    Refresh skill discovery.
    
    Call this after adding, modifying, or removing skills
    to update the available skills list.
    
    Returns:
        Dict with refresh status and updated skills count
    """
    logger.info("[SKILL_TOOL] Refreshing skills")
    
    from app.services.skills_manager import refresh_skills as do_refresh
    
    try:
        skills = do_refresh()
        return {
            "success": True,
            "skills_count": len(skills),
            "skill_names": list(skills.keys())
        }
    except Exception as e:
        logger.error(f"[SKILL_TOOL] Error refreshing skills: {e}")
        return {
            "success": False,
            "error": str(e)
        }


# Tool definitions for MCP registration
SKILL_TOOLS = {
    "load_skill": {
        "name": "load_skill",
        "description": (
            "Load a skill's full instructions into context. "
            "Use this when a task matches a skill's description from the available_skills list. "
            "Returns markdown instructions to follow for completing the task."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Name of the skill to load"
                },
                "include_scripts": {
                    "type": "boolean",
                    "description": "Include script file contents",
                    "default": False
                },
                "include_references": {
                    "type": "boolean",
                    "description": "Include reference file contents",
                    "default": False
                }
            },
            "required": ["name"]
        },
        "handler": load_skill
    },
    "list_skills": {
        "name": "list_skills",
        "description": "List all available skills with their descriptions",
        "input_schema": {
            "type": "object",
            "properties": {}
        },
        "handler": list_skills
    },
    "refresh_skills": {
        "name": "refresh_skills",
        "description": "Refresh skill discovery after adding or modifying skills",
        "input_schema": {
            "type": "object",
            "properties": {}
        },
        "handler": refresh_skills
    }
}


def register_skill_tools(tool_registry: Any) -> None:
    """
    Register skill tools with the MCP tool registry.
    
    Args:
        tool_registry: Your tool registry/router
    """
    for tool_name, tool_def in SKILL_TOOLS.items():
        tool_registry.register(
            name=tool_def["name"],
            description=tool_def["description"],
            input_schema=tool_def["input_schema"],
            handler=tool_def["handler"]
        )
    
    logger.info(f"[SKILL_TOOL] Registered {len(SKILL_TOOLS)} skill tools")
```

### Integration with Tool Router

```python
# In your tool router/registry initialization
from app.mcp.tools.skill_tools import register_skill_tools, SKILL_TOOLS

# Option 1: Direct registration
register_skill_tools(tool_registry)

# Option 2: Manual registration matching your patterns
for tool_name, tool_def in SKILL_TOOLS.items():
    @tool_registry.tool(
        name=tool_def["name"],
        description=tool_def["description"]
    )
    async def handler(**kwargs):
        return await tool_def["handler"](**kwargs)
```

## Testing

### File: `tests/test_skill_tools.py`

```python
import pytest
from unittest.mock import patch, MagicMock, AsyncMock
from app.mcp.tools.skill_tools import load_skill, list_skills, refresh_skills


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
    async def test_handles_exceptions(self, mock_get_manager):
        mock_manager = MagicMock()
        mock_manager.skills = {"error-skill": MagicMock()}
        mock_manager.load_skill.side_effect = Exception("File not found")
        mock_get_manager.return_value = mock_manager
        
        result = await load_skill("error-skill")
        
        assert result["success"] is False
        assert "File not found" in result["error"]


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


class TestRefreshSkills:
    @pytest.mark.asyncio
    @patch('app.mcp.tools.skill_tools.refresh_skills', new_callable=AsyncMock)
    async def test_refresh_returns_updated_count(self, mock_refresh):
        # This tests the actual refresh_skills function
        pass  # Implementation depends on your setup
```

## Acceptance Criteria

- [ ] `load_skill` tool accepts skill name and returns full content
- [ ] `load_skill` optionally includes scripts and references
- [ ] `load_skill` returns clear error message for unknown skills
- [ ] `list_skills` tool returns all available skills with metadata
- [ ] `refresh_skills` tool updates skill discovery
- [ ] Tools integrate with existing MCP tool registry
- [ ] Proper logging for debugging
- [ ] All tests pass

## Dependencies

- Ticket 01: Skills Manager Core

## Estimated Effort

2 hours
