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
