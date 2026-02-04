# Ticket 07: Coordinator Prompt Filtering

## Summary
Update the coordinator prompt builder to filter skills by agent type and optionally use the new skill selector.

## Priority
**P2 - System Alignment**

## Effort
~2 hours

## Files to Modify

### `margot-backend/app/services/coordinator_prompts.py`

#### Add Imports

```python
from typing import Optional, List
from app.core.config import settings
from app.services.skills.types import AgentType
from app.services.skills_manager import SkillsManager
```

#### Update Prompt Builder

```python
def build_coordinator_system_prompt(
    base_prompt: str,
    include_skills: bool = True,
    agent_type: Optional[AgentType] = None,
    user_context: Optional[str] = None,
) -> str:
    """
    Build the coordinator system prompt with optional skill filtering.
    
    Args:
        base_prompt: The base system prompt
        include_skills: Whether to include skills section
        agent_type: Filter skills to this agent type (None = coordinator skills)
        user_context: Additional user context to include
    
    Returns:
        Complete system prompt string
    """
    parts = [base_prompt]
    
    if include_skills:
        skills_section = build_skills_section(agent_type=agent_type)
        if skills_section:
            parts.append("\n\n## Available Skills\n")
            parts.append(skills_section)
    
    if user_context:
        parts.append("\n\n## User Context\n")
        parts.append(user_context)
    
    return "\n".join(parts)


def build_skills_section(
    agent_type: Optional[AgentType] = None,
    max_skills: int = 10,
) -> str:
    """
    Build the skills section for coordinator prompts.
    
    Args:
        agent_type: Filter to specific agent type, or None for coordinator skills
        max_skills: Maximum number of skills to include in listing
    
    Returns:
        Formatted skills section string
    """
    if not settings.ENABLE_SKILLS_V2:
        return _legacy_build_skills_section()
    
    skills_manager = SkillsManager()
    
    # Default to coordinator agent type if not specified
    filter_type = agent_type.value if agent_type else AgentType.COORDINATOR.value
    
    skills = skills_manager.list_skills_for_agent(
        filter_type,
        include_unspecified=True,  # Include skills without agent_types
    )
    
    if not skills:
        return ""
    
    # Sort by name for consistent ordering
    skills = sorted(skills, key=lambda s: s.name)[:max_skills]
    
    lines = []
    for skill in skills:
        # Format: name - description (triggers if available)
        line = f"- **{skill.name}**: {skill.description}"
        if skill.triggers:
            trigger_preview = ", ".join(skill.triggers[:3])
            if len(skill.triggers) > 3:
                trigger_preview += "..."
            line += f" (triggers: {trigger_preview})"
        lines.append(line)
    
    return "\n".join(lines)


def _legacy_build_skills_section() -> str:
    """Legacy skill section builder for backward compatibility."""
    # Existing implementation
    skills_manager = SkillsManager()
    skills = skills_manager.list_skills()
    
    if not skills:
        return ""
    
    lines = []
    for skill in skills:
        lines.append(f"- **{skill.name}**: {skill.description}")
    
    return "\n".join(lines)
```

#### Add Task-Based Skill Recommendation

```python
def get_skill_recommendations(
    task: str,
    agent_type: AgentType = AgentType.COORDINATOR,
    max_recommendations: int = 3,
) -> List[dict]:
    """
    Get skill recommendations for a task.
    
    Used by coordinator to suggest skills to delegate to agents.
    
    Args:
        task: The task description
        agent_type: Target agent type
        max_recommendations: Maximum recommendations
    
    Returns:
        List of {name, description, score} dicts
    """
    if not settings.ENABLE_SKILLS_V2:
        return []
    
    from app.services.skills_selector import select_skills
    
    skills_manager = SkillsManager()
    result = select_skills(
        task=task,
        url=None,
        agent_type=agent_type,
        skills_manager=skills_manager,
        include_content=False,  # Just need metadata
    )
    
    recommendations = []
    for match in result.candidates[:max_recommendations]:
        recommendations.append({
            "name": match.name,
            "description": skills_manager.get_skill(match.name).get("description", ""),
            "score": match.score,
            "reasons": [str(r) for r in match.reasons],
        })
    
    return recommendations
```

### `margot-backend/app/mcp/tools/skill_tools.py`

#### Update load_skill Tool

```python
from typing import Optional, Dict, Any, List
from app.core.config import settings
from app.services.skills.types import AgentType


async def load_skill(
    name: str,
    include_scripts: bool = False,
    include_references: bool = False,
    agent_type: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Load a skill by name.
    
    Args:
        name: Skill name
        include_scripts: Include executable scripts
        include_references: Include reference documents
        agent_type: Optional agent type for validation
    
    Returns:
        Skill data dict
    
    Raises:
        ValueError: If skill not found or not compatible with agent type
    """
    from app.services.skills_manager import SkillsManager
    
    skills_manager = SkillsManager()
    skill = skills_manager.get_skill(
        name,
        include_scripts=include_scripts,
        include_references=include_references,
    )
    
    if not skill:
        raise ValueError(f"Skill '{name}' not found")
    
    # Validate agent type compatibility if specified
    if agent_type and settings.ENABLE_SKILLS_V2:
        skill_agent_types = skill.get("agent_types", [])
        if skill_agent_types and agent_type not in skill_agent_types:
            raise ValueError(
                f"Skill '{name}' not compatible with agent type '{agent_type}'. "
                f"Supported: {skill_agent_types}"
            )
    
    return skill


async def list_skills(
    agent_type: Optional[str] = None,
    tag: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    List available skills with optional filtering.
    
    Args:
        agent_type: Filter to skills for this agent type
        tag: Filter to skills with this tag
    
    Returns:
        List of skill summaries
    """
    from app.services.skills_manager import SkillsManager
    
    skills_manager = SkillsManager()
    
    if agent_type:
        skills = skills_manager.list_skills_for_agent(agent_type)
    else:
        skills = skills_manager.list_skills()
    
    # Filter by tag if specified
    if tag:
        skills = [s for s in skills if s.tags and tag in s.tags]
    
    return [
        {
            "name": s.name,
            "description": s.description,
            "agent_types": s.agent_types,
            "triggers": s.triggers,
            "tags": s.tags,
        }
        for s in skills
    ]
```

## Acceptance Criteria

- [ ] Coordinator prompt builder filters skills by agent type
- [ ] Legacy path works when flag is off
- [ ] Skills section shows trigger preview
- [ ] get_skill_recommendations returns scored suggestions
- [ ] load_skill validates agent type compatibility
- [ ] list_skills supports agent_type and tag filtering

## Testing

```python
from app.services.coordinator_prompts import (
    build_skills_section,
    get_skill_recommendations,
)
from app.services.skills.types import AgentType

def test_build_skills_section_filtered():
    with patch('app.core.config.settings.ENABLE_SKILLS_V2', True):
        section = build_skills_section(agent_type=AgentType.BROWSER)
        assert "linkedin" in section.lower()  # Browser skills should appear

def test_build_skills_section_coordinator():
    with patch('app.core.config.settings.ENABLE_SKILLS_V2', True):
        section = build_skills_section(agent_type=AgentType.COORDINATOR)
        # Should show coordinator-compatible skills

def test_get_skill_recommendations():
    with patch('app.core.config.settings.ENABLE_SKILLS_V2', True):
        recs = get_skill_recommendations(
            "apply to software jobs on linkedin",
            agent_type=AgentType.BROWSER,
        )
        assert len(recs) > 0
        assert recs[0]["score"] > 0
        assert "reasons" in recs[0]

def test_load_skill_agent_validation():
    with patch('app.core.config.settings.ENABLE_SKILLS_V2', True):
        # Should work for browser
        skill = await load_skill("linkedin-apply", agent_type="browser")
        assert skill is not None
        
        # Should fail for incompatible agent
        with pytest.raises(ValueError, match="not compatible"):
            await load_skill("linkedin-apply", agent_type="research")
```

## Dependencies
- Ticket 01 (Core Types)
- Ticket 02 (SkillsManager updates)

## Blocked By
- Ticket 01, 02

## Blocks
Nothing (optional enhancement)
