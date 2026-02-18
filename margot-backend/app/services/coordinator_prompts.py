"""
Coordinator System Prompt Builder

Section-registry architecture for composing the coordinator system prompt.
The base prompt is loaded from prompts/coordinator.txt, and additional sections
can be registered by other modules (e.g., LOBSTER tickets) via register_section().
"""

import logging
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

logger = logging.getLogger(__name__)

_prompt_file: Path = Path(__file__).parent.parent.parent / "prompts" / "coordinator.txt"
_base_prompt: Optional[str] = None  # lazy-loaded cache
_section_registry: Dict[str, Tuple[int, Callable[[], str]]] = {}


def _load_base_prompt() -> str:
    """Load and cache the base coordinator prompt from disk."""
    global _base_prompt
    if _base_prompt is not None:
        return _base_prompt
    try:
        text = _prompt_file.read_text(encoding="utf-8").strip()
        _base_prompt = text
        logger.info(f"Loaded base prompt from {_prompt_file.name} ({len(text)} chars)")
        return text
    except FileNotFoundError:
        logger.error(f"Base prompt file not found: {_prompt_file}")
        return "You are Margot, an intelligent AI assistant."
    except Exception as e:
        logger.error(f"Error loading base prompt: {e}")
        return "You are Margot, an intelligent AI assistant."


def register_section(name: str, priority: int, builder: Callable[[], str]) -> None:
    """Register a named prompt section with a priority and builder function.

    Priority bands: 10-19 core, 20-29 tools/skills, 30-39 runtime context.
    """
    if name in _section_registry:
        logger.warning(f"Overwriting prompt section: {name}")
    _section_registry[name] = (priority, builder)


def build_system_prompt() -> str:
    """Build the complete coordinator system prompt from base + registered sections."""
    parts = [_load_base_prompt()]

    sorted_sections = sorted(_section_registry.items(), key=lambda item: item[1][0])
    section_count = 0
    for name, (priority, builder) in sorted_sections:
        try:
            content = builder()
            if content:
                parts.append(content)
                section_count += 1
        except Exception as e:
            logger.warning(f"Prompt section '{name}' failed: {e}")

    result = "\n\n".join(parts)
    logger.info(f"Built coordinator prompt: {len(result)} chars ({section_count} sections)")
    return result


def reload_base_prompt() -> str:
    """Clear the cached base prompt and rebuild everything."""
    global _base_prompt
    _base_prompt = None
    return build_system_prompt()


def get_registered_sections() -> Dict[str, int]:
    """Return registered section names and their priorities."""
    return {name: priority for name, (priority, _) in _section_registry.items()}
