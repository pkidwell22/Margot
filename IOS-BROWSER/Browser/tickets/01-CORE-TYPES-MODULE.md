# Ticket 01: Core Types Module

## Summary
Create the foundational types module for the unified skills framework.

## Priority
**P0 - Foundation** (blocks all other tickets)

## Effort
~1 hour

## Files to Create

### `margot-backend/app/services/skills/types.py`

```python
"""
Core types and constants for the unified skills framework.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, List, Literal, Mapping

# =============================================================================
# SCORING CONFIGURATION
# =============================================================================

SCORING_WEIGHTS: dict[str, int] = {
    "trigger_exact": 100,     # Full trigger phrase matches task
    "trigger_partial": 40,    # Trigger word appears in task
    "domain_match": 80,       # URL domain matches skill domain
    "url_pattern": 60,        # URL path matches skill pattern
    "tag_match": 20,          # Tag word appears in task (per tag)
}

DEFAULT_SKILL_TOKEN_BUDGET = 2000  # Total tokens for all selected skills
DEFAULT_SKILL_MAX_CONTEXT = 1500   # Max tokens per individual skill

# =============================================================================
# ENUMS
# =============================================================================

class AgentType(str, Enum):
    """Agents that can consume skills."""
    BROWSER = "browser"
    COORDINATOR = "coordinator"
    DESKTOP = "desktop"        # Future: AppleScript, file ops
    RESEARCH = "research"      # Future: Deep Research skills


ReasonKind = Literal[
    "trigger_exact",
    "trigger_partial",
    "domain_match",
    "url_pattern",
    "tag_match",
    "filtered_by_agent_type",
    "filtered_by_budget",
]

# =============================================================================
# MATCHING DATACLASSES
# =============================================================================

@dataclass
class SkillMatchReason:
    """Single reason why a skill matched (or was filtered)."""
    kind: ReasonKind
    weight: int
    detail: str  # Human-readable explanation

    def __str__(self) -> str:
        return f"{self.kind}: {self.detail}"


@dataclass
class SkillMatch:
    """A skill that matched selection criteria (may or may not be selected)."""
    name: str
    score: int
    reasons: List[SkillMatchReason] = field(default_factory=list)
    token_estimate: int = 0
    max_context_tokens: Optional[int] = None
    allowed_tools: Optional[List[str]] = None
    truncated: bool = False  # True if content was cut to fit budget


@dataclass
class SelectedSkill(SkillMatch):
    """A skill that was selected and has content loaded."""
    content: str = ""


@dataclass
class SkillSelectionResult:
    """Complete result of skill selection process."""
    task: str
    url: Optional[str]
    agent_type: AgentType
    budget_tokens: int
    remaining_budget: int
    selected: List[SelectedSkill]       # Skills that fit in budget
    candidates: List[SkillMatch]        # All scored skills (for debugging)

    @property
    def has_skills(self) -> bool:
        return len(self.selected) > 0

    @property
    def skill_names(self) -> List[str]:
        return [s.name for s in self.selected]


# =============================================================================
# RE-EVALUATION POLICY
# =============================================================================

@dataclass
class SkillReevalPolicy:
    """Policy for when to re-evaluate skill selection during execution."""
    on_domain_change: bool = True
    on_consecutive_failures: int = 3  # Re-eval after N failures
    on_tool_not_found: bool = True    # Skill expects tool that doesn't exist
```

### `margot-backend/app/services/skills/__init__.py`

```python
"""
Unified skills framework.
"""

from .types import (
    SCORING_WEIGHTS,
    DEFAULT_SKILL_TOKEN_BUDGET,
    DEFAULT_SKILL_MAX_CONTEXT,
    AgentType,
    ReasonKind,
    SkillMatchReason,
    SkillMatch,
    SelectedSkill,
    SkillSelectionResult,
    SkillReevalPolicy,
)

__all__ = [
    "SCORING_WEIGHTS",
    "DEFAULT_SKILL_TOKEN_BUDGET",
    "DEFAULT_SKILL_MAX_CONTEXT",
    "AgentType",
    "ReasonKind",
    "SkillMatchReason",
    "SkillMatch",
    "SelectedSkill",
    "SkillSelectionResult",
    "SkillReevalPolicy",
]
```

## Acceptance Criteria

- [ ] `types.py` created with all dataclasses
- [ ] `__init__.py` exports all public types
- [ ] Imports work: `from app.services.skills import AgentType, SkillSelectionResult`
- [ ] No circular import issues with existing code

## Testing

```python
# Quick smoke test
from app.services.skills import (
    AgentType,
    SkillMatchReason,
    SkillSelectionResult,
    SCORING_WEIGHTS,
)

assert AgentType.BROWSER.value == "browser"
assert SCORING_WEIGHTS["trigger_exact"] == 100

reason = SkillMatchReason(kind="trigger_exact", weight=100, detail="apply")
assert str(reason) == "trigger_exact: apply"
```

## Dependencies
None - this is the foundation.

## Blocked By
Nothing

## Blocks
- Ticket 02 (SkillsManager updates)
- Ticket 03 (Skill Selector)
- Ticket 05 (Browser Agent Integration)
