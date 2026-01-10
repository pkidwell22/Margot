# Ticket 02: System Prompt Integration

## Summary

Integrate the SkillsManager with the coordinator's system prompt so that skill metadata is automatically included at startup, enabling Grok 4.1 Fast to know which skills are available.

## Problem

The coordinator (Grok 4.1 Fast) needs to know what skills exist and when to use them. Per the Agent Skills specification:
- Skill metadata (name + description) should be in the system prompt at startup
- This is "progressive disclosure level 1"—just enough info to match skills to tasks
- Full skill content loads only when needed (level 2)

## Solution

Modify the coordinator's system prompt builder to:
1. Call `SkillsManager.generate_system_prompt_section()` at startup
2. Inject the skills section into the system prompt
3. Provide clear instructions for when/how to load skills

## Implementation

### File: `app/services/coordinator_prompts.py` (new or modified)

```python
"""
Coordinator System Prompt Builder

Assembles the system prompt for Grok 4.1 Fast coordinator,
including available skills metadata.
"""

from typing import Optional
from app.services.skills_manager import get_skills_manager


def build_coordinator_system_prompt(
    base_prompt: str,
    include_skills: bool = True
) -> str:
    """
    Build the complete coordinator system prompt.
    
    Args:
        base_prompt: Core system prompt for the coordinator
        include_skills: Whether to include skills section (default True)
    
    Returns:
        Complete system prompt with skills metadata
    """
    sections = [base_prompt]
    
    if include_skills:
        skills_section = build_skills_section()
        if skills_section:
            sections.append(skills_section)
    
    return "\n\n".join(sections)


def build_skills_section() -> str:
    """
    Build the skills section for the system prompt.
    
    Returns:
        Skills section string, or empty string if no skills
    """
    skills_manager = get_skills_manager()
    
    if not skills_manager.skills:
        return ""
    
    skills_metadata = skills_manager.generate_system_prompt_section()
    
    # Wrap with usage instructions
    return f"""<skills_system>
{skills_metadata}

<skills_usage_instructions>
You have access to a skills system that provides specialized knowledge and workflows.

## How Skills Work

1. **Discovery**: The skills listed above are available for this session
2. **Loading**: When a task matches a skill's description, call `load_skill(skill_name)` to load its full instructions
3. **Execution**: Follow the loaded skill's instructions to complete the task

## When to Load Skills

- Load a skill when the user's request clearly matches its description
- You can load multiple skills for complex tasks
- Skills are cached—loading the same skill twice is efficient

## Skill Loading Tool

To load a skill, use the `load_skill` tool:
```
load_skill(name="skill-name")
```

This returns the skill's full instructions which you should then follow.

## Important Notes

- Only load skills when relevant—don't load all skills for every request
- Skill descriptions tell you WHEN to use them
- Skill content tells you HOW to complete the task
- Some skills reference scripts you can execute
</skills_usage_instructions>
</skills_system>"""


# Scout-specific system prompt components
SCOUT_BASE_PROMPT = """You are Scout, a specialized PageSpeed Insights audit agent for Mountain Meadow Systems.

Your primary function is to analyze client websites for performance, accessibility, SEO, and best practices issues, then generate prioritized task lists and professional reports.

## Core Capabilities

1. **GA4 Integration**: Query Google Analytics for top pages by traffic
2. **PageSpeed Analysis**: Run PSI audits on discovered pages
3. **Task Generation**: Map audit findings to actionable development tasks
4. **Reporting**: Create Google Docs reports and email summaries
5. **Spreadsheet Management**: Update task tracking spreadsheets

## Available Clients

- Gate Depot (gatedepot.com)
- Light Exports (lightexports.com)

## Workflow

When asked to run an audit:
1. Identify the target client
2. Load relevant skills (client config, audit settings)
3. Discover top pages from GA4
4. Run PageSpeed Insights on each page
5. Generate prioritized task list
6. Create report and update spreadsheet
7. Send summary email

Always check for client-specific skills before running an audit."""


def get_scout_system_prompt() -> str:
    """Get the complete Scout system prompt with skills."""
    return build_coordinator_system_prompt(SCOUT_BASE_PROMPT)
```

### Integration with Existing Coordinator

If you have an existing coordinator service, add the skills section:

```python
# In your coordinator initialization
from app.services.coordinator_prompts import get_scout_system_prompt

class ScoutCoordinator:
    def __init__(self):
        self.system_prompt = get_scout_system_prompt()
        # ... rest of initialization
    
    def refresh_skills(self):
        """Refresh skills after changes."""
        from app.services.skills_manager import refresh_skills
        refresh_skills()
        self.system_prompt = get_scout_system_prompt()
```

### Startup Integration

```python
# In your app startup (e.g., main.py or app factory)
from app.services.skills_manager import get_skills_manager

def startup_event():
    # Initialize skills manager and discover skills
    skills_manager = get_skills_manager("skills")
    
    logger.info(f"Discovered {len(skills_manager.skills)} skills:")
    for name, metadata in skills_manager.skills.items():
        logger.info(f"  - {name}: {metadata.description[:50]}...")
```

## Testing

### File: `tests/test_coordinator_prompts.py`

```python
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
    
    def test_can_disable_skills(self):
        prompt = build_coordinator_system_prompt("Base", include_skills=False)
        assert "<skills_system>" not in prompt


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


class TestScoutSystemPrompt:
    def test_scout_base_prompt_content(self):
        assert "Scout" in SCOUT_BASE_PROMPT
        assert "PageSpeed" in SCOUT_BASE_PROMPT
        assert "Gate Depot" in SCOUT_BASE_PROMPT
    
    @patch('app.services.coordinator_prompts.build_coordinator_system_prompt')
    def test_uses_scout_base(self, mock_build):
        mock_build.return_value = "complete prompt"
        
        result = get_scout_system_prompt()
        
        mock_build.assert_called_once_with(SCOUT_BASE_PROMPT)
        assert result == "complete prompt"
```

## Acceptance Criteria

- [ ] `build_coordinator_system_prompt()` assembles base prompt + skills section
- [ ] `build_skills_section()` wraps skills metadata with usage instructions
- [ ] Skills section includes clear documentation on when/how to load skills
- [ ] Scout-specific base prompt with client info
- [ ] `get_scout_system_prompt()` returns complete prompt with skills
- [ ] Startup integration discovers and logs available skills
- [ ] Skills can be disabled via parameter
- [ ] Empty skills section when no skills available

## Dependencies

- Ticket 01: Skills Manager Core

## Estimated Effort

2 hours
