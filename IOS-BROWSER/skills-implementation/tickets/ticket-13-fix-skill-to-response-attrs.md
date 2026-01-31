# Ticket 13: Fix skill_to_response Attribute Names

**Status:** Ready  
**Priority:** P2 (Medium) - Debug endpoint shows incorrect data  
**Effort:** 10 minutes  

## Problem

The `skill_to_response()` helper in the debug partition endpoint uses underscore-prefixed attribute names (`_force_inject`, `_available_only`) but `SelectedSkill` dataclass now has proper fields without underscores.

**Result:** Injected skills always show `force_inject: false` in debug output even when they were force-injected.

## Root Cause

Lines 765-766 in `skills.py`:
```python
force_inject=getattr(skill, '_force_inject', False),      # ❌ Wrong
available_only=getattr(skill, '_available_only', False),  # ❌ Wrong
```

The function handles three tiers:
- **inject tier:** `SelectedSkill` objects with `force_inject` field (no underscore)
- **available tier:** `SkillMatch` objects with `_force_inject` attribute (underscore)
- **ignored tier:** `SkillMatch` objects with `_force_inject` attribute (underscore)

## Code Anchor

**File:** `margot-backend/app/routers/skills.py`  
**Function:** `skill_to_response()` (inner function around line 756)  
**Lines:** 765-766

## Fix

Update to check for both attribute styles:

```python
def skill_to_response(skill, tier: str) -> PartitionedSkillResponse:
    return PartitionedSkillResponse(
        name=skill.name,
        score=skill.score,
        tier=tier,
        reasons=[
            MatchReasonResponse(kind=r.kind, weight=r.weight, detail=r.detail)
            for r in skill.reasons
        ],
        # Check proper field first (SelectedSkill), fall back to underscore attr (SkillMatch)
        force_inject=getattr(skill, 'force_inject', False) or getattr(skill, '_force_inject', False),
        available_only=getattr(skill, 'available_only', False) or getattr(skill, '_available_only', False),
    )
```

## Test

```bash
# Create a skill with force_inject: true in frontmatter, then:
curl -X POST "http://localhost:8000/api/skills/debug-partition?task=test%20task" | jq '.inject_skills[] | {name, force_inject}'

# Should show force_inject: true for force-injected skills
```

## Verification Checklist

- [ ] Force-injected skills show `force_inject: true` in debug output
- [ ] Available-only skills show `available_only: true` in debug output
- [ ] Normal skills show both as `false`
- [ ] No regression in partition logic
