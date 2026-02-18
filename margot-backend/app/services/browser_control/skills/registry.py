"""
Skill Registry for Browser Agent.

Discovers available skills and provides a directory for the agent.
The agent decides when to load skills - no programmatic keyword matching.

NOTE: This is the legacy registry. When ENABLE_SKILLS_V2 is True, this
delegates to the global SkillsManager for unified skill management.
When ENABLE_UNIFIED_SKILL_RUNTIME is True, it delegates to the canonical
skill inventory (LOBSTER2-001).
"""

import logging
from pathlib import Path
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).parent


def _is_browser_loadable(entry: dict) -> bool:
    """
    Check if a canonical inventory entry is browser-loadable.

    Rules:
    - static: agent_types==[] (unspecified) OR "browser" in agent_types
    - legacy_alias: always loadable
    - generated: "browser" explicitly in agent_types AND source_path non-empty
    """
    source_type = entry.get("source_type", "")
    agent_types = entry.get("agent_types", [])

    if source_type == "static":
        return agent_types == [] or "browser" in agent_types
    elif source_type == "legacy_alias":
        return True
    elif source_type == "generated":
        return "browser" in agent_types and bool(entry.get("source_path", ""))
    return False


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

            skills[skill_name] = {"path": file, "description": description}
            logger.debug(f"[SKILLS] Discovered: {skill_name}")

        logger.info(
            f"[SKILLS] Discovered {len(skills)} browser skills: {list(skills.keys())}"
        )
        return skills

    def _extract_description(self, file: Path) -> str:
        """Extract first line of ## Overview section as description."""
        try:
            content = file.read_text()
            lines = content.split("\n")

            for i, line in enumerate(lines):
                if line.startswith("## Overview"):
                    # Return next non-empty line
                    for next_line in lines[i + 1 : i + 5]:
                        if next_line.strip() and not next_line.startswith("#"):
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
        # Unified runtime delegation
        if getattr(settings, "enable_unified_skill_runtime", False):
            skills_list = self.list_skills()
            if not skills_list:
                return "No skills available."
            lines = ["| Skill Name | Description |", "|------------|-------------|"]
            for s in sorted(skills_list, key=lambda x: x["name"]):
                desc = s["description"][:100]
                if len(s["description"]) > 100:
                    desc += "..."
                lines.append(f"| `{s['name']}` | {desc} |")
            return "\n".join(lines)

        if not self.skills:
            return "No skills available."

        lines = ["| Skill Name | Description |", "|------------|-------------|"]

        for name, info in sorted(self.skills.items()):
            desc = info["description"][:100]
            if len(info["description"]) > 100:
                desc += "..."
            lines.append(f"| `{name}` | {desc} |")

        return "\n".join(lines)

    def list_skills(self) -> list[dict]:
        """Get list of available skills with metadata."""
        # Unified runtime delegation
        if getattr(settings, "enable_unified_skill_runtime", False):
            try:
                from app.services.skill_inventory import list_canonical_skills

                canonical = list_canonical_skills(include_legacy_aliases=True)
                return [
                    {"name": e["name"], "description": e["description"]}
                    for e in canonical
                    if _is_browser_loadable(e)
                ]
            except Exception as e:
                logger.warning(
                    "[SKILLS] Unified inventory list_skills failed, falling back: %s", e
                )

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
        # Unified runtime delegation
        if getattr(settings, "enable_unified_skill_runtime", False):
            try:
                from app.services.skill_inventory import get_canonical_skill
                from app.services.skills_manager import get_skills_manager

                entry = get_canonical_skill(skill_name)
                if entry and not _is_browser_loadable(entry):
                    logger.debug(
                        "[SKILLS] Skill '%s' is not browser-loadable, skipping unified path",
                        skill_name,
                    )
                    return None
                if entry:
                    # Resolve alias
                    resolved_name = entry.get("alias_target", entry["name"])
                    manager = get_skills_manager()

                    # Try both underscore and hyphen variants
                    for variant in [
                        resolved_name,
                        resolved_name.replace("_", "-"),
                        resolved_name.replace("-", "_"),
                    ]:
                        if variant in manager.skills:
                            content = manager.get_skill_content(variant)
                            if content:
                                logger.info(
                                    "[SKILLS] Unified loaded: %s (%d chars)",
                                    variant,
                                    len(content),
                                )
                                return content

                    # Fall through to V2 and legacy paths
                    logger.debug(
                        "[SKILLS] Skill '%s' not in unified manager, trying V2/legacy",
                        skill_name,
                    )
            except Exception as e:
                logger.warning("[SKILLS] Unified load failed, falling back: %s", e)

        # V2 delegation: Try global SkillsManager first if enabled
        if getattr(settings, "enable_skills_v2", False):
            try:
                from app.services.skills_manager import get_skills_manager

                manager = get_skills_manager()

                # Try both underscore and hyphen versions of skill name
                for name_variant in [
                    skill_name,
                    skill_name.replace("_", "-"),
                    skill_name.replace("-", "_"),
                ]:
                    if name_variant in manager.skills:
                        content = manager.get_skill_content(name_variant)
                        if content:
                            logger.info(
                                f"[SKILLS] V2 loaded: {name_variant} ({len(content)} chars)"
                            )
                            return content

                # Fall through to legacy if not found in V2
                logger.debug(f"[SKILLS] Skill '{skill_name}' not in V2, trying legacy")
            except Exception as e:
                logger.warning(f"[SKILLS] V2 load failed, falling back to legacy: {e}")

        # Legacy behavior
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
        # Unified runtime delegation
        if getattr(settings, "enable_unified_skill_runtime", False):
            try:
                from app.services.skill_inventory import get_canonical_skill

                entry = get_canonical_skill(skill_name)
                if entry is not None:
                    return _is_browser_loadable(entry)
            except Exception as e:
                logger.warning(
                    "[SKILLS] Unified skill_exists failed, falling back: %s", e
                )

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
