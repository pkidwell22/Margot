# Ticket 08: Demote Over-Budget Skills to Available Tier

**Status**: 🟡 Not Started  
**Priority**: P1 - High  
**Effort**: 20-30 minutes  
**Dependencies**: Ticket 01 complete  
**Created**: 2025-01-30

---

## Problem

When a high-scoring skill exceeds the injection token budget, it's silently dropped instead of being demoted to the available tier. This causes skills to "disappear" - users can't even request them via `read_skill` because they're not in the available list.

**Current behavior:**
- Skill scores 150 (above high threshold of 120)
- Budget remaining: 200 tokens, skill needs 800
- Result: Skill dropped entirely ❌

**Expected behavior:**
- Same scenario
- Result: Skill demoted to available tier ✓
- User can still load via `read_skill`

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| partition_skills() | `app/services/skills_selector.py` | ~500-560 |
| _load_skill_for_injection() | `app/services/skills_selector.py` | ~450-480 |
| PartitionedSkills type | `app/services/skills/types.py` | ~145-180 |

---

## Root Cause

In `partition_skills()` or `_load_skill_for_injection()`:

```python
# Current logic (simplified)
if match.score > high_threshold:
    content = load_skill_content(match.name)
    if inject_tokens + match.token_estimate <= budget:
        inject.append(SelectedSkill(..., content=content))
        inject_tokens += match.token_estimate
    # ❌ MISSING: else clause to demote to available
```

The `else` branch that would add the skill to `available` is missing, so over-budget skills fall through and are lost.

---

## Implementation

### Step 1: Fix partition_skills() Logic

**File**: `margot-backend/app/services/skills_selector.py`  
**Location**: Inside `partition_skills()`, find the inject block

**Before:**
```python
if force_inject or match.score > high:
    content = skills_manager.get_skill_content(match.name)
    if content and inject_tokens + match.token_estimate <= inject_budget_tokens:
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
    # ❌ Missing else - skill is lost
elif match.score > low:
    available.append(match)
else:
    ignored.append(match)
```

**After:**
```python
if force_inject or match.score > high:
    content = skills_manager.get_skill_content(match.name)
    if content and inject_tokens + match.token_estimate <= inject_budget_tokens:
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
    else:
        # ✓ Demote to available - user can still load via read_skill
        logger.debug(
            f"Skill '{match.name}' over budget ({match.token_estimate} tokens, "
            f"{inject_budget_tokens - inject_tokens} remaining), demoting to available"
        )
        available.append(match)
elif match.score > low:
    available.append(match)
else:
    ignored.append(match)
```

### Step 2: Add Debug Tracking (Optional Enhancement)

**File**: `margot-backend/app/services/skills/types.py`  
**Location**: `PartitionedSkills` class

Add a field to track demoted skills for observability:

```python
@dataclass
class PartitionedSkills:
    inject: List[SelectedSkill]
    available: List[SkillMatch]
    ignored: List[SkillMatch]
    demoted_from_inject: List[str] = field(default_factory=list)  # ADD
    
    # ... rest of class
    
    def to_debug_dict(self) -> dict:
        return {
            # ... existing fields
            "demoted_from_inject": self.demoted_from_inject,  # ADD
        }
```

Then in `partition_skills()`:

```python
else:
    logger.debug(f"Skill '{match.name}' over budget, demoting to available")
    available.append(match)
    demoted.append(match.name)  # Track for debug

# At end:
return PartitionedSkills(
    inject=inject,
    available=available,
    ignored=ignored,
    demoted_from_inject=demoted,  # Pass through
    # ...
)
```

---

## Testing

### Unit Test

**File**: `margot-backend/tests/test_skills_partition.py`  
**Add to existing test class:**

```python
def test_over_budget_skill_demoted_to_available(self, mock_skills_manager):
    """Skills that exceed budget should be demoted, not dropped"""
    
    # Large skill that won't fit in budget
    large_skill = make_match("large-skill", score=150, tokens=2500)
    # Small skill that fits
    small_skill = make_match("small-skill", score=140, tokens=400)
    
    candidates = [large_skill, small_skill]
    
    result = partition_skills(
        candidates=candidates,
        agent_type=AgentType.COORDINATOR,
        skills_manager=mock_skills_manager,
        high_threshold=120,
        low_threshold=60,
        inject_budget_tokens=1000  # Only 1000 tokens budget
    )
    
    # small-skill should be injected (fits in budget)
    assert len(result.inject) == 1
    assert result.inject[0].name == "small-skill"
    
    # large-skill should be demoted to available, NOT dropped
    assert len(result.available) == 1
    assert result.available[0].name == "large-skill"
    
    # Nothing should be ignored (both scored above low threshold)
    assert len(result.ignored) == 0


def test_force_inject_over_budget_also_demoted(self, mock_skills_manager):
    """Even force_inject skills should demote if over budget"""
    
    def get_forced_skill(name):
        meta = Mock()
        meta.description = f"Description for {name}"
        meta.force_inject = True
        meta.available_only = False
        return meta
    
    mock_skills_manager.get_skill = Mock(side_effect=get_forced_skill)
    
    # Force inject skill that's too large
    huge_skill = make_match("huge-forced", score=50, tokens=5000)
    
    result = partition_skills(
        candidates=[huge_skill],
        agent_type=AgentType.COORDINATOR,
        skills_manager=mock_skills_manager,
        high_threshold=120,
        low_threshold=60,
        inject_budget_tokens=1000
    )
    
    # Should be demoted, not injected or dropped
    assert len(result.inject) == 0
    assert len(result.available) == 1
    assert result.available[0].name == "huge-forced"
```

### Integration Test

```python
@pytest.mark.asyncio
async def test_demoted_skill_loadable_via_read_skill():
    """Demoted skills should still be loadable via read_skill"""
    
    # Setup: Create a scenario where a skill is demoted due to budget
    # Then verify it appears in request_context.available_skills
    # Then verify handle_read_skill() can load it
    
    # ... test implementation
```

---

## Verification Checklist

- [ ] Over-budget inject skills appear in `available` tier
- [ ] `read_skill` can load demoted skills
- [ ] Debug endpoint shows demoted skills correctly
- [ ] Logging indicates when skills are demoted
- [ ] Unit tests pass
- [ ] No regression in normal inject/available/ignored flow

---

## Rollback Plan

This is an additive fix - if issues arise, the worst case is skills being dropped (current behavior). No data loss risk.

---

## Notes

- This bug causes silent data loss - skills disappear without explanation
- Users might think skills don't exist when they're just over budget
- The fix aligns with the ticket spec's intent: skills should be accessible if scored above low threshold
