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
