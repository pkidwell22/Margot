# Ticket 10: Fix Debug Endpoint force_inject Reporting

**Status**: 🟡 Not Started  
**Priority**: P3 - Low  
**Effort**: 15-20 minutes  
**Dependencies**: Ticket 01 complete  
**Created**: 2025-01-30

---

## Problem

The `debug-partition` endpoint always shows `force_inject: false` for injected skills, even when they were injected due to the `force_inject` frontmatter flag.

**Root cause:** `partition_skills()` creates new `SelectedSkill` objects without preserving the `_force_inject` metadata attribute from the scoring phase.

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| partition_skills() | `app/services/skills_selector.py` | ~500-560 |
| score_all_candidates() | `app/services/skills_selector.py` | ~420-450 |
| debug_partition_skills() | `app/routers/skills.py` | ~140-180 |
| SelectedSkill type | `app/services/skills/types.py` | ~100-115 |

---

## Current Behavior

```python
# In score_all_candidates() - metadata is attached
match._force_inject = getattr(skill_meta, 'force_inject', False)

# In partition_skills() - new SelectedSkill created WITHOUT _force_inject
selected = SelectedSkill(
    name=match.name,
    score=match.score,
    # ... fields copied
    # ❌ _force_inject NOT preserved
)
```

The debug endpoint then shows `force_inject: false` for all skills.

---

## Implementation Options

### Option A: Add force_inject to SelectedSkill Dataclass (Recommended)

**File**: `margot-backend/app/services/skills/types.py`  
**Location**: `SelectedSkill` class

```python
@dataclass
class SelectedSkill(SkillMatch):
    content: str = ""
    description: str = ""
    force_inject: bool = False  # ADD: Track if this was force-injected
    available_only: bool = False  # ADD: Track if this was available-only
```

Then in `partition_skills()`:

```python
selected = SelectedSkill(
    name=match.name,
    score=match.score,
    reasons=match.reasons,
    token_estimate=match.token_estimate,
    max_context_tokens=match.max_context_tokens,
    allowed_tools=match.allowed_tools,
    truncated=match.truncated,
    content=content,
    description=skill_meta.description,
    force_inject=getattr(skill_meta, 'force_inject', False),  # ADD
    available_only=False  # If it's being injected, it's not available_only
)
```

### Option B: Preserve _force_inject Attribute

Keep using underscore attributes but explicitly copy them:

```python
# In partition_skills()
selected = SelectedSkill(...)
selected._force_inject = getattr(match, '_force_inject', False)
selected._available_only = getattr(match, '_available_only', False)
```

**Recommendation:** Option A is cleaner - proper dataclass fields instead of dynamic attributes.

---

## Update Debug Response

**File**: `margot-backend/app/routers/skills.py`  
**Location**: `debug_partition_skills()` or `PartitionedSkills.to_debug_dict()`

```python
def to_debug_dict(self) -> dict:
    return {
        "inject": [
            {
                "name": s.name,
                "score": s.score,
                "tokens": s.token_estimate,
                "force_inject": s.force_inject,  # Now available as field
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
                "available_only": getattr(s, 'available_only', False),  # If tracking
                "reasons": [
                    {"type": r.type, "detail": r.detail, "score": r.score}
                    for r in s.reasons
                ]
            }
            for s in self.available
        ],
        # ... rest unchanged
    }
```

---

## Testing

### Unit Test

**File**: `margot-backend/tests/test_skills_partition.py`

```python
def test_force_inject_preserved_in_selected_skill(self, mock_skills_manager):
    """force_inject flag should be preserved in SelectedSkill"""
    
    def get_forced_skill(name):
        meta = Mock()
        meta.description = f"Description for {name}"
        meta.force_inject = True
        meta.available_only = False
        return meta
    
    mock_skills_manager.get_skill = Mock(side_effect=get_forced_skill)
    
    candidates = [make_match("ga4-reporting", score=50, tokens=500)]
    
    result = partition_skills(
        candidates=candidates,
        agent_type=AgentType.COORDINATOR,
        skills_manager=mock_skills_manager,
        high_threshold=120,
        low_threshold=60
    )
    
    assert len(result.inject) == 1
    assert result.inject[0].force_inject == True  # Should be preserved


def test_debug_dict_shows_force_inject(self, mock_skills_manager):
    """to_debug_dict() should include force_inject status"""
    
    def get_forced_skill(name):
        meta = Mock()
        meta.description = f"Description for {name}"
        meta.force_inject = True
        meta.available_only = False
        return meta
    
    mock_skills_manager.get_skill = Mock(side_effect=get_forced_skill)
    
    candidates = [make_match("ga4-reporting", score=50, tokens=500)]
    
    result = partition_skills(
        candidates=candidates,
        agent_type=AgentType.COORDINATOR,
        skills_manager=mock_skills_manager,
        high_threshold=120,
        low_threshold=60
    )
    
    debug = result.to_debug_dict()
    assert debug["inject"][0]["force_inject"] == True
```

### API Test

```python
def test_debug_endpoint_shows_force_inject():
    """Debug endpoint should correctly report force_inject status"""
    
    response = client.post(
        "/api/skills/debug-partition",
        json={
            "task": "show me GA4 traffic",
            "agent_type": "coordinator"
        }
    )
    
    assert response.status_code == 200
    data = response.json()
    
    # ga4-reporting has force_inject: true in frontmatter
    ga4_skill = next(
        (s for s in data["inject"] if s["name"] == "ga4-reporting"),
        None
    )
    
    if ga4_skill:
        assert ga4_skill["force_inject"] == True
```

---

## Verification Checklist

- [ ] `force_inject` added as field to `SelectedSkill` dataclass
- [ ] `partition_skills()` populates `force_inject` from skill metadata
- [ ] `to_debug_dict()` includes `force_inject` in output
- [ ] Debug endpoint correctly shows `force_inject: true` for forced skills
- [ ] Unit tests pass

---

## Rollback Plan

No functional impact - this only affects debug output. Safe to revert if needed.

---

## Notes

- This is a debugging/observability fix, not functional
- Helps verify that `force_inject` frontmatter flag is working as expected
- Low priority but easy fix
