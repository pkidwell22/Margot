"""
Skills Framework Types — Core types and constants for unified skill selection.

Implements weighted scoring for skill selection based on triggers, domains,
URL patterns, and tags with token budget management.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional, Literal, Dict, Any


# ─────────────────────────────────────────────────────────────────────────────
# Scoring Weights
# ─────────────────────────────────────────────────────────────────────────────

SCORING_WEIGHTS: Dict[str, int] = {
    "trigger_exact": 100,  # Full phrase match in task
    "trigger_partial": 40,  # 60%+ words match
    "domain_match": 80,  # URL domain matches skill domain
    "url_pattern": 60,  # URL matches glob pattern
    "tag_match": 20,  # Tag word appears in task
}

# ─────────────────────────────────────────────────────────────────────────────
# Token Budget Defaults
# ─────────────────────────────────────────────────────────────────────────────

DEFAULT_SKILL_TOKEN_BUDGET = 2000  # Total tokens for selected skills
DEFAULT_SKILL_MAX_CONTEXT = 1500  # Max tokens per individual skill


# ─────────────────────────────────────────────────────────────────────────────
# Agent Types
# ─────────────────────────────────────────────────────────────────────────────


class AgentType(str, Enum):
    """Types of agents that can use skills."""

    BROWSER = "browser"
    COORDINATOR = "coordinator"
    DESKTOP = "desktop"
    RESEARCH = "research"

    @classmethod
    def from_string(cls, value: str) -> Optional["AgentType"]:
        """Convert string to AgentType, case-insensitive."""
        try:
            return cls(value.lower())
        except ValueError:
            return None


# ─────────────────────────────────────────────────────────────────────────────
# Match Reason Types
# ─────────────────────────────────────────────────────────────────────────────

ReasonKind = Literal[
    "trigger_exact",
    "trigger_partial",
    "domain_match",
    "url_pattern",
    "tag_match",
    "force_phrase",
    "slash_alias",
    "manual_ui_injection",
    "agent_type_mismatch",
]


@dataclass
class SkillMatchReason:
    """A single reason contributing to a skill's match score."""

    kind: ReasonKind
    weight: int
    detail: str  # e.g., "Matched trigger: 'search for jobs'"


# ─────────────────────────────────────────────────────────────────────────────
# Skill Match Result
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class SkillMatch:
    """Result of scoring a skill against a task/URL."""

    name: str
    score: int
    reasons: List[SkillMatchReason] = field(default_factory=list)
    token_estimate: int = 0
    max_context_tokens: int = DEFAULT_SKILL_MAX_CONTEXT
    allowed_tools: Optional[List[str]] = None
    truncated: bool = False

    def add_reason(self, kind: ReasonKind, weight: int, detail: str) -> None:
        """Add a match reason and update score."""
        self.reasons.append(SkillMatchReason(kind=kind, weight=weight, detail=detail))
        self.score += weight


@dataclass
class SelectedSkill(SkillMatch):
    """A skill that has been selected, including its content."""

    content: str = ""
    description: str = ""
    force_inject: bool = False
    available_only: bool = False


# ─────────────────────────────────────────────────────────────────────────────
# Skill Selection Result
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class SkillSelectionResult:
    """Complete result of skill selection for a task."""

    task: str
    url: Optional[str]
    agent_type: AgentType
    budget_tokens: int
    remaining_budget: int
    selected: List[SelectedSkill] = field(default_factory=list)
    candidates: List[SkillMatch] = field(default_factory=list)

    @property
    def has_skills(self) -> bool:
        """Whether any skills were selected."""
        return len(self.selected) > 0

    @property
    def total_tokens_used(self) -> int:
        """Total tokens used by selected skills."""
        return self.budget_tokens - self.remaining_budget

    @property
    def skill_names(self) -> List[str]:
        """Names of selected skills."""
        return [s.name for s in self.selected]


# ─────────────────────────────────────────────────────────────────────────────
# Skill Re-evaluation Policy
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class SkillReevalPolicy:
    """Policy for when to re-evaluate skill selection during execution."""

    on_domain_change: bool = True  # Re-eval when URL domain changes
    on_consecutive_failures: int = 3  # Re-eval after N consecutive failures (0 = never)
    on_tool_not_found: bool = True  # Re-eval when a tool call isn't in allowed_tools


# ─────────────────────────────────────────────────────────────────────────────
# Per-Agent Threshold Configuration
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class AgentThresholds:
    """Thresholds for skill partitioning by agent type."""

    high: int  # Score >= high → inject tier
    low: int  # Score >= low (but < high) → available tier; < low → ignored


AGENT_THRESHOLDS: Dict[AgentType, AgentThresholds] = {
    AgentType.BROWSER: AgentThresholds(high=150, low=80),
    AgentType.COORDINATOR: AgentThresholds(high=120, low=60),
    AgentType.DESKTOP: AgentThresholds(high=120, low=60),
    AgentType.RESEARCH: AgentThresholds(high=100, low=50),
}


def get_thresholds(agent_type: AgentType) -> AgentThresholds:
    """Get thresholds for an agent type, with fallback to COORDINATOR defaults."""
    return AGENT_THRESHOLDS.get(agent_type, AGENT_THRESHOLDS[AgentType.COORDINATOR])


# ─────────────────────────────────────────────────────────────────────────────
# Partitioned Skills Result
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class PartitionedSkills:
    """
    Skills partitioned into inject/available/ignored tiers.

    - inject: High-confidence skills with full content loaded, auto-injected into context
    - available: Medium-confidence skills (name + description only), loadable via read_skill
    - ignored: Low-confidence skills that are discarded
    """

    inject: List[SelectedSkill] = field(default_factory=list)
    available: List[SkillMatch] = field(default_factory=list)
    ignored: List[SkillMatch] = field(default_factory=list)
    high_threshold: int = 0
    low_threshold: int = 0
    agent_type: AgentType = AgentType.COORDINATOR
    inject_token_total: int = 0

    @property
    def has_inject_skills(self) -> bool:
        """Whether any skills were auto-injected."""
        return len(self.inject) > 0

    @property
    def has_available_skills(self) -> bool:
        """Whether any skills are available for loading."""
        return len(self.available) > 0

    @property
    def inject_names(self) -> List[str]:
        """Names of injected skills."""
        return [s.name for s in self.inject]

    @property
    def available_names(self) -> List[str]:
        """Names of available skills."""
        return [s.name for s in self.available]
