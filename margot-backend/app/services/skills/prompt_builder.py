"""
Skills Prompt Builder — Generate XML context for skill injection.

Builds the skill context sections that get injected into the coordinator's
dynamic context (alongside session info and memory), NOT the static system prompt.
Includes both auto-injected skills (full content) and advertised available
skills (name + description only).
"""

from typing import List, Optional
from app.services.skills import PartitionedSkills, SelectedSkill, SkillMatch


def build_skill_context(partitioned: PartitionedSkills) -> str:
    """
    Build complete skill context for dynamic injection.

    Generates XML-formatted sections for:
    - active_skills: Full content of auto-injected skills
    - available_skills: One-line descriptions of loadable skills

    Args:
        partitioned: PartitionedSkills with inject and available lists

    Returns:
        Formatted string ready for injection into context
    """
    sections = []

    # Build active skills section (full content)
    if partitioned.inject:
        active_section = _build_active_skills_section(partitioned.inject)
        sections.append(active_section)

    # Build available skills section (names + descriptions only)
    if partitioned.available:
        available_section = _build_available_skills_section(partitioned.available)
        sections.append(available_section)

    if not sections:
        return ""

    # Join sections with header
    return "## Skills\n\n" + "\n\n".join(sections)


def _build_active_skills_section(skills: List[SelectedSkill]) -> str:
    """
    Build the active skills section with full content.

    Args:
        skills: List of SelectedSkill objects with loaded content

    Returns:
        XML-formatted string with full skill content
    """
    if not skills:
        return ""

    lines = ["<active_skills>"]

    for skill in skills:
        lines.append(f'<skill name="{skill.name}">')
        lines.append(skill.content.strip())
        lines.append("</skill>")

    lines.append("</active_skills>")

    return "\n".join(lines)


def _build_available_skills_section(skills: List[SkillMatch]) -> str:
    """
    Build the available skills section with one-line descriptions.

    Args:
        skills: List of SkillMatch objects from available tier

    Returns:
        XML-formatted string with skill summaries
    """
    if not skills:
        return ""

    lines = [
        "<available_skills>",
        "The following skills can be loaded using the read_skill tool when needed:",
    ]

    for skill in skills:
        # Get description from attached metadata (added by score_all_candidates)
        description = getattr(skill, '_description', 'No description available')
        lines.append(f'<skill name="{skill.name}">{description}</skill>')

    lines.append("</available_skills>")

    return "\n".join(lines)


def format_loaded_skill_for_injection(
    skill_name: str,
    content: str,
    description: str,
) -> str:
    """
    Format a dynamically loaded skill (via read_skill) for injection.

    When the coordinator calls read_skill, this formats the skill content
    for inclusion in the tool result or subsequent context.

    Args:
        skill_name: Name of the loaded skill
        content: Full markdown content of the skill
        description: One-line skill description

    Returns:
        Formatted string ready for injection
    """
    return f"""<loaded_skill name="{skill_name}">
<description>{description}</description>
<instructions>
{content.strip()}
</instructions>
</loaded_skill>"""


def build_skill_summary(partitioned: PartitionedSkills) -> str:
    """
    Build a brief summary of skill selection for logging/debugging.

    Args:
        partitioned: PartitionedSkills result

    Returns:
        Human-readable summary string
    """
    inject_names = [s.name for s in partitioned.inject]
    available_names = [s.name for s in partitioned.available]

    parts = []

    if inject_names:
        parts.append(f"Injected: {', '.join(inject_names)}")

    if available_names:
        parts.append(f"Available: {', '.join(available_names)}")

    if not parts:
        return "No skills selected"

    return " | ".join(parts)
