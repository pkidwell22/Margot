"""
Skill registry — tool definitions and summaries for generated skills.

LOBSTER-05: Provides OpenAI function format tool definitions and
coordinator prompt summaries for hot-registration.
"""

import json
import logging
from pathlib import Path
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

GENERATED_SKILLS_DIR = Path(__file__).parent.parent.parent / "generated_skills"
REGISTRY_FILE = GENERATED_SKILLS_DIR / "registry.json"


def _load_registry() -> dict:
    """Load the registry from disk."""
    if REGISTRY_FILE.exists():
        try:
            return json.loads(REGISTRY_FILE.read_text())
        except (json.JSONDecodeError, IOError):
            logger.warning("[SKILL-REG] Failed to load registry, returning empty")
    return {"skills": {}, "version": 1}


def get_tool_definitions() -> List[dict]:
    """
    Return generated skills as OpenAI function-calling tool definitions.

    Each tool is prefixed with 'skill_' to distinguish from built-in tools.
    """
    registry = _load_registry()
    tools = []

    for name, meta in registry.get("skills", {}).items():
        tool_def = {
            "type": "function",
            "function": {
                "name": f"skill_{name}",
                "description": meta.get("description", f"Generated skill: {name}"),
                "parameters": meta.get(
                    "parameters", {"type": "object", "properties": {}}
                ),
            },
        }
        tools.append(tool_def)

    return tools


def get_skill_summary() -> str:
    """
    Return a human-readable summary of generated skills for the coordinator prompt.

    Returns "No generated skills yet." if empty.
    """
    registry = _load_registry()
    skills = registry.get("skills", {})

    if not skills:
        return "No generated skills yet."

    lines = [f"**{len(skills)} generated skill(s) available:**"]
    for name, meta in skills.items():
        desc = meta.get("description", "No description")
        usage = meta.get("usage_count", 0)
        lines.append(f"- `skill_{name}`: {desc} (used {usage}x)")

    return "\n".join(lines)


def list_all() -> List[dict]:
    """Return all skills with metadata."""
    registry = _load_registry()
    return [{"name": name, **meta} for name, meta in registry.get("skills", {}).items()]


def get_skill(skill_name: str) -> Optional[dict]:
    """Get a single skill's metadata."""
    registry = _load_registry()
    meta = registry.get("skills", {}).get(skill_name)
    if meta:
        return {"name": skill_name, **meta}
    return None


def list_generated_canonical_skills() -> List[dict]:
    """
    Return generated skills in canonical inventory format.

    Each entry matches the canonical schema used by skill_inventory.py.
    """
    registry = _load_registry()
    canonical = []

    def _list(val) -> list:
        if isinstance(val, list):
            return val
        return []

    def _string(val) -> str:
        if isinstance(val, str):
            return val
        return ""

    def _int(val) -> int:
        try:
            return int(val)
        except (TypeError, ValueError):
            return 0

    for name, meta in registry.get("skills", {}).items():
        # Coerce to canonical types — registry metadata may contain
        # explicit nulls or wrong types from hand-edited JSON.
        description = meta.get("description")
        if not isinstance(description, str) or not description:
            description = f"Generated skill: {name}"

        canonical.append(
            {
                "name": name,
                "description": description,
                "source": "generated_skill",
                "source_type": "generated",
                "source_path": _string(meta.get("source_path")),
                "resolved_via": "skill_registry",
                "agent_types": _list(meta.get("agent_types")),
                "allowed_tools": _list(meta.get("allowed_tools")),
                "tags": _list(meta.get("tags")),
                "domains": _list(meta.get("domains")),
                "url_patterns": _list(meta.get("url_patterns")),
                "max_context_tokens": _int(meta.get("max_context_tokens")),
            }
        )

    return canonical


def register_prompt_section():
    """Register the generated-skills summary as a coordinator prompt section."""
    from app.services.coordinator_prompts import register_section

    def _build_skills_section() -> str:
        summary = get_skill_summary()
        return f"## Generated Skills Inventory\n\n{summary}"

    register_section("generated_skills", priority=25, builder=_build_skills_section)
    logger.info("[SKILL-REG] Registered generated-skills prompt section")


def invalidate(skill_name: str):
    """Remove from module cache after deletion/update."""
    from app.services.skill_executor import invalidate as executor_invalidate

    executor_invalidate(skill_name)
