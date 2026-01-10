"""
Deep Research V2 - Prompt Manager

Handles loading and switching between different prompts for orchestration,
research agents, and synthesis.
"""

import os
from pathlib import Path
from typing import Optional
import logging

logger = logging.getLogger(__name__)

# =============================================================================
# PROMPT FILE PATHS
# =============================================================================

# Base directory for prompts
PROMPTS_DIR = Path(__file__).parent.parent.parent.parent / "prompts"

# Prompt file names
PROMPTS = {
    "coordinator": "coordinator.txt",  # Normal Margot prompt
    "orchestrator": "deep_research_orchestrator.txt",  # Deep Research orchestrator
    "researcher": "deep_research_agent.txt",  # Individual researcher agent (DRP3-002)
    "synthesis": "deep_research_synthesis.txt",  # Final synthesis (DRP3-007)
}


# =============================================================================
# PROMPT LOADING
# =============================================================================

def load_prompt(prompt_name: str) -> str:
    """
    Load a prompt file by name.

    Args:
        prompt_name: Key from PROMPTS dict or full filename

    Returns:
        Prompt content as string

    Raises:
        FileNotFoundError: If prompt file doesn't exist
    """
    # Handle both key lookup and direct filename
    filename = PROMPTS.get(prompt_name, prompt_name)
    prompt_path = PROMPTS_DIR / filename

    if not prompt_path.exists():
        logger.error(f"Prompt file not found: {prompt_path}")
        raise FileNotFoundError(f"Prompt file not found: {prompt_path}")

    with open(prompt_path, "r", encoding="utf-8") as f:
        content = f.read()

    logger.debug(f"Loaded prompt '{prompt_name}' ({len(content)} chars)")
    return content


def prompt_exists(prompt_name: str) -> bool:
    """Check if a prompt file exists."""
    filename = PROMPTS.get(prompt_name, prompt_name)
    return (PROMPTS_DIR / filename).exists()


# =============================================================================
# PROMPT MANAGER CLASS
# =============================================================================

class PromptManager:
    """
    Manages prompt loading and caching for Deep Research V2.
    """

    _cache: dict = {}

    @classmethod
    def get_orchestrator_prompt(cls) -> str:
        """Get the orchestrator system prompt for angle generation."""
        if "orchestrator" not in cls._cache:
            cls._cache["orchestrator"] = load_prompt("orchestrator")
        return cls._cache["orchestrator"]

    @classmethod
    def get_coordinator_prompt(cls) -> str:
        """Get the normal coordinator prompt (for non-research mode)."""
        if "coordinator" not in cls._cache:
            cls._cache["coordinator"] = load_prompt("coordinator")
        return cls._cache["coordinator"]

    @classmethod
    def get_researcher_prompt(cls) -> Optional[str]:
        """Get the researcher agent prompt (created in DRP3-002)."""
        if not prompt_exists("researcher"):
            return None
        if "researcher" not in cls._cache:
            cls._cache["researcher"] = load_prompt("researcher")
        return cls._cache["researcher"]

    @classmethod
    def get_synthesis_prompt(cls) -> Optional[str]:
        """Get the synthesis prompt (created in DRP3-007)."""
        if not prompt_exists("synthesis"):
            return None
        if "synthesis" not in cls._cache:
            cls._cache["synthesis"] = load_prompt("synthesis")
        return cls._cache["synthesis"]

    @classmethod
    def clear_cache(cls) -> None:
        """Clear the prompt cache (useful for development)."""
        cls._cache.clear()
        logger.info("Prompt cache cleared")

    @classmethod
    def get_prompt_for_mode(cls, mode: str) -> str:
        """
        Get the appropriate prompt based on mode.

        Args:
            mode: "normal", "deep_research_orchestrator", "deep_research_agent", "deep_research_synthesis"

        Returns:
            The system prompt string
        """
        mode_map = {
            "normal": cls.get_coordinator_prompt,
            "deep_research_orchestrator": cls.get_orchestrator_prompt,
            "deep_research_agent": cls.get_researcher_prompt,
            "deep_research_synthesis": cls.get_synthesis_prompt,
        }

        getter = mode_map.get(mode)
        if not getter:
            logger.warning(f"Unknown prompt mode '{mode}', defaulting to coordinator")
            return cls.get_coordinator_prompt()

        prompt = getter()
        if prompt is None:
            logger.warning(f"Prompt for mode '{mode}' not available, defaulting to coordinator")
            return cls.get_coordinator_prompt()

        return prompt


# =============================================================================
# PROMPT BUILDING UTILITIES
# =============================================================================

def build_orchestrator_message(
    query: str,
    clarifications: Optional[dict] = None,
    user_context: Optional[str] = None
) -> str:
    """
    Build the user message for the orchestrator to process.

    Args:
        query: The user's research query
        clarifications: Optional dict of clarification question -> answer
        user_context: Optional additional context from the user

    Returns:
        Formatted message string
    """
    parts = []

    # Main query
    parts.append(f"## Research Query\n\n{query}")

    # User context if provided
    if user_context:
        parts.append(f"\n\n## User Context\n\n{user_context}")

    # Clarification responses if this is a continuation
    if clarifications:
        parts.append("\n\n## Clarifications Provided\n")
        for question, answer in clarifications.items():
            parts.append(f"\n**Q:** {question}\n**A:** {answer}")

    # Instructions
    parts.append(
        "\n\n## Instructions\n\n"
        "Analyze this query and either:\n"
        "1. Ask 2-3 clarifying questions if the query is ambiguous\n"
        "2. Generate 4 distinct research angles if the query is clear\n\n"
        "Respond with valid JSON as specified in your system prompt."
    )

    return "\n".join(parts)


def build_angle_briefing(
    angle: "AngleAssignment",  # Forward reference
    original_query: str,
    clarifications: Optional[dict] = None
) -> str:
    """
    Build the briefing message for a research agent about their assigned angle.

    Args:
        angle: The AngleAssignment for this agent
        original_query: The original user query
        clarifications: Any clarification responses

    Returns:
        Formatted briefing string
    """
    parts = [
        f"# Research Assignment: {angle.title}",
        f"\n## Original Query\n{original_query}",
        f"\n## Your Angle\n**{angle.title}**\n{angle.description}",
        "\n## Key Questions to Answer",
    ]

    for i, q in enumerate(angle.key_questions, 1):
        parts.append(f"{i}. {q}")

    parts.append(f"\n## Suggested Source Types\n{', '.join(angle.suggested_search_types)}")

    if clarifications:
        parts.append("\n## User Clarifications")
        for q, a in clarifications.items():
            parts.append(f"- {q}: {a}")

    parts.append(
        "\n## Research Requirements\n"
        "- Perform 5-12 searches\n"
        "- Include at least 1 criticism/counterargument search\n"
        "- Assess source credibility (4-tier system)\n"
        "- Write 500-1500 word report\n"
        "- Focus ONLY on your assigned angle\n"
        "- Be thorough but stay on topic"
    )

    return "\n".join(parts)
