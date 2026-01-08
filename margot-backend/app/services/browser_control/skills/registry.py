"""
Skill Registry for Browser Agent.

Discovers available skills and provides a directory for the agent.
The agent decides when to load skills - no programmatic keyword matching.
"""

import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).parent


class SkillRegistry:
    """
    Registry of available browser skills.

    Skills are markdown files with site-specific knowledge.
    The agent decides when to load them - no programmatic matching.
    """

    def __init__(self):
        self.skills_dir = SKILLS_DIR
        self.skills = self._discover_skills()
        self._cache: dict[str, str] = {}

    def _discover_skills(self) -> dict[str, dict]:
        """
        Discover all available skill files.

        Returns:
            {
                "linkedin_jobs": {
                    "path": Path,
                    "description": "LinkedIn job search, Easy Apply, cover letters"
                },
                ...
            }
        """
        skills = {}

        for file in self.skills_dir.glob("*.md"):
            if file.name in ("README.md",):
                continue

            skill_name = file.stem
            description = self._extract_description(file)

            skills[skill_name] = {
                "path": file,
                "description": description
            }
            logger.debug(f"[SKILLS] Discovered: {skill_name}")

        logger.info(f"[SKILLS] Discovered {len(skills)} browser skills: {list(skills.keys())}")
        return skills

    def _extract_description(self, file: Path) -> str:
        """Extract first line of ## Overview section as description."""
        try:
            content = file.read_text()
            lines = content.split('\n')

            for i, line in enumerate(lines):
                if line.startswith('## Overview'):
                    # Return next non-empty line
                    for next_line in lines[i+1:i+5]:
                        if next_line.strip() and not next_line.startswith('#'):
                            return next_line.strip()[:200]

            return f"Skill for {file.stem.replace('_', ' ')}"

        except Exception as e:
            logger.warning(f"[SKILLS] Could not extract description from {file}: {e}")
            return f"Skill: {file.stem}"

    def get_skill_directory(self) -> str:
        """
        Get formatted skill directory for system prompt.

        Returns markdown table of available skills.
        """
        if not self.skills:
            return "No skills available."

        lines = [
            "| Skill Name | Description |",
            "|------------|-------------|"
        ]

        for name, info in sorted(self.skills.items()):
            desc = info["description"][:100]
            if len(info["description"]) > 100:
                desc += "..."
            lines.append(f"| `{name}` | {desc} |")

        return "\n".join(lines)

    def list_skills(self) -> list[dict]:
        """Get list of available skills with metadata."""
        return [
            {"name": name, "description": info["description"]}
            for name, info in self.skills.items()
        ]

    def load_skill(self, skill_name: str) -> Optional[str]:
        """
        Load skill content by name.

        Args:
            skill_name: Name of skill (without .md extension)

        Returns:
            Skill content as string, or None if not found
        """
        if skill_name in self._cache:
            logger.debug(f"[SKILLS] Cache hit: {skill_name}")
            return self._cache[skill_name]

        if skill_name not in self.skills:
            logger.warning(f"[SKILLS] Not found: {skill_name}")
            return None

        skill_path = self.skills[skill_name]["path"]

        try:
            content = skill_path.read_text()
            self._cache[skill_name] = content
            logger.info(f"[SKILLS] Loaded: {skill_name} ({len(content)} chars)")
            return content

        except Exception as e:
            logger.error(f"[SKILLS] Failed to load {skill_name}: {e}")
            return None

    def skill_exists(self, skill_name: str) -> bool:
        """Check if a skill exists."""
        return skill_name in self.skills

    def reload(self) -> None:
        """Reload skills from disk (for development)."""
        self._cache.clear()
        self.skills = self._discover_skills()


# Singleton
_registry: Optional[SkillRegistry] = None


def get_skill_registry() -> SkillRegistry:
    """Get the skill registry singleton."""
    global _registry
    if _registry is None:
        _registry = SkillRegistry()
    return _registry
