"""
Skill executor — dynamic import and execution of generated skills.

LOBSTER-05: Runtime executor with module caching and timeout.
"""

import asyncio
import importlib.util
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

GENERATED_SKILLS_DIR = Path(__file__).parent.parent.parent / "generated_skills"
TIMEOUT = 30  # seconds

# Module cache keyed by (skill_name, file_mtime) to detect changes
_module_cache: Dict[tuple, Any] = {}


async def run(skill_name: str, arguments: dict) -> dict:
    """
    Execute a generated skill by name.

    Dynamically imports the skill module, calls execute(**arguments),
    and returns the result dict.
    """
    # Defense-in-depth: reject names that could traverse into .candidates/ or elsewhere
    if any(c in skill_name for c in ('/', '\\', '..')) or skill_name.startswith('.'):
        return {"success": False, "error": f"Invalid skill name: {skill_name}"}

    skill_dir = GENERATED_SKILLS_DIR / skill_name
    skill_file = skill_dir / "skill.py"

    if not skill_file.exists():
        return {
            "success": False,
            "error": f"Skill '{skill_name}' not found at {skill_file}",
        }

    try:
        # Load module (cached by mtime)
        module = _load_module(skill_name, skill_file)

        # Get execute function
        execute_fn = getattr(module, "execute", None)
        if execute_fn is None:
            return {
                "success": False,
                "error": f"Skill '{skill_name}' has no execute() function",
            }

        # Execute with timeout
        if asyncio.iscoroutinefunction(execute_fn):
            result = await asyncio.wait_for(
                execute_fn(**arguments), timeout=TIMEOUT
            )
        else:
            # Sync function — run in executor to avoid blocking
            loop = asyncio.get_event_loop()
            result = await asyncio.wait_for(
                loop.run_in_executor(None, lambda: execute_fn(**arguments)),
                timeout=TIMEOUT,
            )

        # Update usage stats
        _update_usage_stats(skill_name)

        return result

    except asyncio.TimeoutError:
        return {
            "success": False,
            "error": f"Skill '{skill_name}' timed out after {TIMEOUT}s",
        }
    except Exception as e:
        logger.error(f"[SKILL-EXEC] Error running '{skill_name}': {e}")
        return {
            "success": False,
            "error": f"Skill execution error: {str(e)}",
        }


def _load_module(skill_name: str, skill_file: Path):
    """Load a skill module, using cache if file hasn't changed."""
    mtime = os.path.getmtime(skill_file)
    cache_key = (skill_name, mtime)

    if cache_key in _module_cache:
        return _module_cache[cache_key]

    # Evict old versions of same skill
    _module_cache.pop(
        next((k for k in _module_cache if k[0] == skill_name), None),
        None,
    )

    spec = importlib.util.spec_from_file_location(
        f"generated_skill_{skill_name}", str(skill_file)
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    _module_cache[cache_key] = module
    return module


def invalidate(skill_name: str):
    """Remove a skill from the module cache."""
    keys_to_remove = [k for k in _module_cache if k[0] == skill_name]
    for k in keys_to_remove:
        del _module_cache[k]


def _update_usage_stats(skill_name: str):
    """Update usage count and last_used in registry."""
    try:
        import json

        registry_file = GENERATED_SKILLS_DIR / "registry.json"
        if not registry_file.exists():
            return

        registry = json.loads(registry_file.read_text())
        if skill_name in registry.get("skills", {}):
            registry["skills"][skill_name]["usage_count"] = (
                registry["skills"][skill_name].get("usage_count", 0) + 1
            )
            registry["skills"][skill_name]["last_used"] = (
                datetime.now(timezone.utc).isoformat()
            )
            registry_file.write_text(json.dumps(registry, indent=2, default=str))
    except Exception as e:
        logger.warning(f"[SKILL-EXEC] Failed to update usage stats: {e}")
