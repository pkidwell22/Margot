"""
Deep Research V2 Configuration

Premium tier research with independent researchers, qualifying questions,
and cross-pollination. Estimated ~$0.02 per query.
"""

from dataclasses import dataclass
from typing import Optional, List


@dataclass
class ResearcherConfig:
    """Configuration for an independent research agent"""
    model: str
    name: str
    description: str
    min_searches: int = 5
    max_searches: int = 12
    require_criticism_search: bool = True
    require_source_credibility: bool = True
    min_report_words: int = 500
    max_report_words: int = 1500
    timeout_seconds: int = 120
    temperature: float = 0.3


# =============================================================================
# V2 AGENT MODEL ASSIGNMENTS
# =============================================================================

RESEARCHER_CONFIGS = {
    "agent_1": ResearcherConfig(
        model="x-ai/grok-4.1-fast:free",
        name="Researcher Alpha",
        description="Balanced research with strong reasoning",
    ),
    "agent_2": ResearcherConfig(
        model="x-ai/grok-4.1-fast:free",
        name="Researcher Beta",
        description="Fast iteration with broad coverage",
    ),
    "agent_3": ResearcherConfig(
        model="x-ai/grok-4.1-fast:free",
        name="Researcher Gamma",
        description="Efficient analysis with strong reasoning",
    ),
    "agent_4": ResearcherConfig(
        model="x-ai/grok-4.1-fast:free",
        name="Researcher Delta",
        description="Fast comprehensive analysis",
    ),
}

# =============================================================================
# ORCHESTRATOR & SYNTHESIS MODELS
# =============================================================================

ORCHESTRATOR_MODEL = "x-ai/grok-4.1-fast:free"  # FREE, 2M context
SYNTHESIS_MODEL = "x-ai/grok-4.1-fast:free"  # FREE, 2M context

# =============================================================================
# ORCHESTRATOR CONFIGURATION
# =============================================================================

ORCHESTRATOR_CONFIG = {
    "model": ORCHESTRATOR_MODEL,
    "temperature": 0.3,
    "max_tokens": 4096,

    # Clarifying Questions
    "enable_qualifying_questions": True,
    "max_qualifying_questions": 3,

    # Query analysis thresholds
    "ambiguity_keywords": [
        "research", "tell me about", "explain", "investigate",
        "look into", "find out", "learn about", "understand"
    ],
    "clear_query_patterns": [
        r"what (caused|is|are|was|were)",
        r"how (does|do|did|to)",
        r"why (did|does|do|is)",
        r"when (did|was|were)",
        r"who (is|are|was|were)",
    ],

    # Angle generation
    "num_angles": 4,
    "min_questions_per_angle": 3,
    "max_questions_per_angle": 5,

    # Response format
    "response_format": "json",
}

# =============================================================================
# V2 PERFORMANCE SETTINGS
# =============================================================================

DEEP_RESEARCH_V2_CONFIG = {
    "name": "Deep Research V2",
    "description": "Thorough research with independent researchers, qualifying questions, and cross-pollination",

    # Timing
    "max_total_time_seconds": 360,  # 6 minutes max
    "per_agent_timeout_seconds": 180,  # 3 min per agent (DeepSeek is slow)

    # Qualifying Questions
    "enable_qualifying_questions": True,
    "max_qualifying_questions": 3,

    # Research Requirements
    "min_searches": 5,
    "max_searches": 12,
    "require_criticism_search": True,
    "require_source_credibility": True,

    # Report Requirements
    "min_report_words": 500,
    "max_report_words": 1500,

    # Cross-Pollination (Round 2)
    "round_2": {
        "enabled": True,
        "summary_length": 150,
        "max_additional_searches": 3,
        "timeout_seconds": 30,
    },

    # Tool Access
    "tool_access": "READ_ONLY",  # Agents can use tools but not modify anything

    # Cost/Time Estimates
    "estimated_cost": 0.016,
    "estimated_time_seconds": 150,
}

# =============================================================================
# SOURCE CREDIBILITY TIERS
# =============================================================================

SOURCE_CREDIBILITY_TIERS = {
    "tier_1": {
        "name": "Primary/Official",
        "examples": ["official docs", "research papers", "gov sites"],
        "weight": 1.0,
    },
    "tier_2": {
        "name": "Expert/Reputable",
        "examples": ["technical blogs", "industry reports", "reputable news"],
        "weight": 0.8,
    },
    "tier_3": {
        "name": "Community/Secondary",
        "examples": ["forums", "social media", "user content"],
        "weight": 0.5,
    },
    "tier_4": {
        "name": "Unreliable/Unknown",
        "examples": ["unknown sources", "suspected bias", "outdated"],
        "weight": 0.2,
    },
}

# =============================================================================
# WORKER CONFIGURATION
# =============================================================================
# Worker compresses raw web content and agent reports using a cheap, fast LLM.
# This reduces token costs by 70-85% while maintaining research quality.
#
# Note: Full WorkerConfig dataclass is defined in worker_service.py
# These are the key settings that can be modified here.

WORKER_MODEL = "openai/gpt-4o-mini"  # $0.15/M input, $0.60/M output - excellent JSON

WORKER_CONFIG_SETTINGS = {
    "model": WORKER_MODEL,
    "max_tokens": 800,
    "temperature": 0.2,  # Low for deterministic compression
    "enabled": True,  # Set to False to disable worker compression
    "compress_threshold": 2000,  # Only compress content > 2000 chars
    "max_content_chars": 15000,  # Truncate before sending to worker
    "parallel_limit": 5,  # Max concurrent worker calls
}
