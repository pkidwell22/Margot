# Ticket 01: Skill Partitioning Function (REVISED v3)

**Status**: 🟡 Not Started  
**Priority**: P0 - Critical (Foundation)  
**Effort**: 1-2 hours  
**Dependencies**: Skills V2 framework (complete)  
**Updated**: 2025-01-30 (v3 - line anchors)

---

## Objective

Add a `partition_skills()` function that scores ALL skill candidates and splits them into three tiers: auto-inject (high), available (medium), and ignored (low). Content is loaded only for inject tier.

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| Types | `app/services/skills/types.py` | 79-144 |
| SkillMatchReason | `types.py` | ~79 |
| SkillMatch | `types.py` | ~85 |
| SelectedSkill | `types.py` | ~100 |
| score_skill() | `app/services/skills_selector.py` | 331-418 |
| select_skills() | `app/services/skills_selector.py` | 425-557 |

**No chat.py touchpoints in this ticket.**

---

## Actual Types (FROM CODEBASE)

```python
# From types.py:79-144 - ACTUAL structure

@dataclass
class SkillMatchReason:
    type: str       # e.g., "trigger", "domain", "semantic"
    detail: str     # e.g., "matched trigger 'GA4'"
    score: int      # Points contributed

@dataclass
class SkillMatch:
    name: str
    score: int
    reasons: List[SkillMatchReason]
    token_estimate: int
    max_context_tokens: Optional[int] = None
    allowed_tools: Optional[List[str]] = None
    truncated: bool = False

@dataclass
class SelectedSkill(SkillMatch):
    content: str = ""
    description: str = ""
```

---

## Implementation

### Step 1: Add PartitionedSkills to types.py

**File**: `margot-backend/app/services/skills/types.py`  
**Location**: After line 144 (after existing types)

```python
@dataclass
class PartitionedSkills:
    """Skills partitioned by confidence tier"""
    inject: List[SelectedSkill]     # Score > high_threshold - full content
    available: List[SkillMatch]     # Score > low_threshold - no content
    ignored: List[SkillMatch]       # Below low_threshold (for debug)
    
    # Configuration used
    high_threshold: int
    low_threshold: int
    agent_type: AgentType
    
    # Computed metadata
    inject_token_total: int = 0
    
    @property
    def inject_names(self) -> List[str]:
        return [s.name for s in self.inject]
    
    @property
    def available_names(self) -> List[str]:
        return [s.name for s in self.available]
    
    @property
    def has_available(self) -> bool:
        return len(self.available) > 0
    
    def to_debug_dict(self) -> dict:
        return {
            "inject": [
                {
                    "name": s.name, 
                    "score": s.score, 
                    "tokens": s.token_estimate,
                    "reasons": [
                        {"type": r.type, "detail": r.detail, "score": r.score} 
                        for r in s.reasons
                    ]
                } 
                for s in self.inject
            ],
            "available": [
                {
                    "name": s.name, 
                    "score": s.score,
                    "reasons": [
                        {"type": r.type, "detail": r.detail, "score": r.score} 
                        for r in s.reasons
                    ]
                } 
                for s in self.available
            ],
            "ignored": [
                {
                    "name": s.name,
                    "score": s.score,
                    "reasons": [
                        {"type": r.type, "detail": r.detail, "score": r.score} 
                        for r in s.reasons
                    ]
                }
                for s in self.ignored
            ],
            "inject_token_total": self.inject_token_total,
            "agent_type": self.agent_type.value,
            "thresholds": {"high": self.high_threshold, "low": self.low_threshold}
        }
```

### Step 2: Add Frontmatter Flags to SkillMetadata

**File**: `margot-backend/app/services/skills/types.py`  
**Location**: Find `SkillMetadata` class, add these fields

```python
@dataclass
class SkillMetadata:
    # ... existing fields ...
    force_inject: bool = False      # Always inject if score > 0
    available_only: bool = False    # Never auto-inject
```

### Step 3: Add Partition Functions to skills_selector.py

**File**: `margot-backend/app/services/skills_selector.py`  
**Location**: Near `select_skills()` at line 425

```python
from .types import PartitionedSkills, SelectedSkill, SkillMatch, AgentType

# Per-agent threshold defaults
AGENT_THRESHOLDS = {
    AgentType.BROWSER: {"high": 150, "low": 80},
    AgentType.COORDINATOR: {"high": 120, "low": 60},
    AgentType.DESKTOP: {"high": 120, "low": 60},
    AgentType.RESEARCH: {"high": 100, "low": 50},
}


def score_all_candidates(
    task: str,
    agent_type: AgentType,
    skills_manager: "SkillsManager",
    url: Optional[str] = None,
    include_zero_scores: bool = False
) -> List[SkillMatch]:
    """
    Score all skills for a task WITHOUT filtering by max_skills.
    
    Args:
        task: User's task/message
        agent_type: Agent type for filtering
        skills_manager: Skills manager instance
        url: Optional URL context
        include_zero_scores: Include skills with score=0 (for debugging)
    
    Returns:
        All scored skill matches, sorted by score descending
    """
    # Use existing list_skills_for_agent()
    all_skills = skills_manager.list_skills_for_agent(agent_type)
    
    matches = []
    for skill_meta in all_skills:
        # Reuse existing score_skill() at line 331
        match = score_skill(skill_meta, task, url)
        
        if match.score > 0 or include_zero_scores:
            matches.append(match)
    
    return sorted(matches, key=lambda m: m.score, reverse=True)


def partition_skills(
    candidates: List[SkillMatch],
    agent_type: AgentType,
    skills_manager: "SkillsManager",
    high_threshold: Optional[int] = None,
    low_threshold: Optional[int] = None,
    inject_budget_tokens: int = 3000
) -> PartitionedSkills:
    """
    Partition skill candidates into inject/available/ignored tiers.
    
    IMPORTANT: Operates on ALL scored candidates, not filtered selection.
    Content loaded only for inject tier.
    
    Args:
        candidates: All scored skill matches (from score_all_candidates())
        agent_type: Agent requesting skills
        skills_manager: Manager to load skill content
        high_threshold: Override high threshold
        low_threshold: Override low threshold
        inject_budget_tokens: Max tokens for injected skills
    
    Returns:
        PartitionedSkills with tiered assignment
    """
    defaults = AGENT_THRESHOLDS.get(agent_type, {"high": 120, "low": 60})
    high = high_threshold if high_threshold is not None else defaults["high"]
    low = low_threshold if low_threshold is not None else defaults["low"]
    
    sorted_candidates = sorted(candidates, key=lambda m: m.score, reverse=True)
    
    inject: List[SelectedSkill] = []
    available: List[SkillMatch] = []
    ignored: List[SkillMatch] = []
    inject_tokens = 0
    
    for match in sorted_candidates:
        # Get metadata for frontmatter flags
        skill_meta = skills_manager.get_skill(match.name)
        
        if not skill_meta:
            ignored.append(match)
            continue
        
        # force_inject only applies if score > 0
        force_inject = getattr(skill_meta, 'force_inject', False) and match.score > 0
        available_only = getattr(skill_meta, 'available_only', False)
        
        # available_only skills NEVER auto-inject
        if available_only:
            if match.score > low:
                available.append(match)
            else:
                ignored.append(match)
            continue
        
        if force_inject or match.score > high:
            # Try to inject
            content = skills_manager.get_skill_content(match.name)
            if content and inject_tokens + match.token_estimate <= inject_budget_tokens:
                # Build SelectedSkill from SkillMatch + content
                selected = SelectedSkill(
                    name=match.name,
                    score=match.score,
                    reasons=match.reasons,
                    token_estimate=match.token_estimate,
                    max_context_tokens=match.max_context_tokens,
                    allowed_tools=match.allowed_tools,
                    truncated=match.truncated,
                    content=content,
                    description=skill_meta.description
                )
                inject.append(selected)
                inject_tokens += match.token_estimate
            elif content:
                # Over budget - demote to available
                available.append(match)
        elif match.score > low:
            # Medium confidence - available (no content load)
            available.append(match)
        else:
            # Low confidence - ignore
            ignored.append(match)
    
    return PartitionedSkills(
        inject=inject,
        available=available,
        ignored=ignored,
        high_threshold=high,
        low_threshold=low,
        agent_type=agent_type,
        inject_token_total=inject_tokens
    )
```

---

## Testing

**File**: `margot-backend/tests/test_skills_partition.py`

```python
import pytest
from unittest.mock import Mock
from app.services.skills.types import (
    SkillMatch,
    SkillMatchReason,
    SelectedSkill,
    PartitionedSkills,
    AgentType,
)
from app.services.skills_selector import partition_skills, AGENT_THRESHOLDS


def make_match(name: str, score: int, tokens: int = 500) -> SkillMatch:
    return SkillMatch(
        name=name,
        score=score,
        reasons=[SkillMatchReason(type="test", detail=f"score={score}", score=score)],
        token_estimate=tokens,
        max_context_tokens=tokens,
        allowed_tools=None,
        truncated=False
    )


@pytest.fixture
def mock_skills_manager():
    manager = Mock()
    manager.get_skill_content = Mock(return_value="Skill content...")
    
    def get_skill_side_effect(name):
        meta = Mock()
        meta.description = f"Description for {name}"
        meta.force_inject = False
        meta.available_only = False
        return meta
    
    manager.get_skill = Mock(side_effect=get_skill_side_effect)
    return manager


class TestPartitionSkills:
    
    def test_high_score_injected(self, mock_skills_manager):
        candidates = [make_match("high-skill", score=150)]
        
        result = partition_skills(
            candidates=candidates,
            agent_type=AgentType.COORDINATOR,
            skills_manager=mock_skills_manager,
            high_threshold=120,
            low_threshold=60
        )
        
        assert len(result.inject) == 1
        assert result.inject[0].name == "high-skill"
        assert result.inject[0].content == "Skill content..."
    
    def test_medium_score_available(self, mock_skills_manager):
        candidates = [make_match("medium-skill", score=80)]
        
        result = partition_skills(
            candidates=candidates,
            agent_type=AgentType.COORDINATOR,
            skills_manager=mock_skills_manager,
            high_threshold=120,
            low_threshold=60
        )
        
        assert len(result.inject) == 0
        assert len(result.available) == 1
        assert result.available[0].name == "medium-skill"
    
    def test_force_inject_requires_positive_score(self, mock_skills_manager):
        def get_forced_skill(name):
            meta = Mock()
            meta.description = f"Description for {name}"
            meta.force_inject = True
            meta.available_only = False
            return meta
        
        mock_skills_manager.get_skill = Mock(side_effect=get_forced_skill)
        
        # score > 0: should inject
        result_positive = partition_skills(
            candidates=[make_match("forced", score=50)],
            agent_type=AgentType.COORDINATOR,
            skills_manager=mock_skills_manager,
            high_threshold=120,
            low_threshold=60
        )
        assert len(result_positive.inject) == 1
        
        # score = 0: should NOT inject
        result_zero = partition_skills(
            candidates=[make_match("forced", score=0)],
            agent_type=AgentType.COORDINATOR,
            skills_manager=mock_skills_manager,
            high_threshold=120,
            low_threshold=60
        )
        assert len(result_zero.inject) == 0
    
    def test_available_only_never_injects(self, mock_skills_manager):
        def get_available_only_skill(name):
            meta = Mock()
            meta.description = f"Description for {name}"
            meta.force_inject = False
            meta.available_only = True
            return meta
        
        mock_skills_manager.get_skill = Mock(side_effect=get_available_only_skill)
        
        candidates = [make_match("routing", score=200)]  # Very high score
        
        result = partition_skills(
            candidates=candidates,
            agent_type=AgentType.COORDINATOR,
            skills_manager=mock_skills_manager,
            high_threshold=120,
            low_threshold=60
        )
        
        assert len(result.inject) == 0
        assert len(result.available) == 1
```

---

## Success Criteria

- [ ] `PartitionedSkills` added to `types.py` after line 144
- [ ] `force_inject`, `available_only` fields added to `SkillMetadata`
- [ ] `score_all_candidates()` added to `skills_selector.py` near line 425
- [ ] `partition_skills()` added to `skills_selector.py`
- [ ] Uses actual `SkillMatch` fields (max_context_tokens, allowed_tools, truncated)
- [ ] All unit tests pass

---

## Next Ticket

**Ticket 02**: Read Skill Tool - Intercept in tool loop at `chat.py:1515-1526`
