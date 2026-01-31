# Ticket 12: Fix Misleading Docstring in prompt_builder.py

**Status**: 🟡 Not Started  
**Priority**: P4 - Trivial  
**Effort**: 5 minutes  
**Dependencies**: None  
**Created**: 2025-01-30

---

## Problem

The docstring in `prompt_builder.py` says "system prompt" but the actual injection is into dynamic context, not the system prompt. This is misleading for anyone reading the code.

---

## Code Anchor

| What | File | Lines |
|------|------|-------|
| build_skill_context() | `app/services/skills/prompt_builder.py` | ~10-50 |

---

## Current Documentation

```python
def build_skill_context(partitioned: PartitionedSkills) -> str:
    """
    Build skill context for injection into the system prompt.  # ❌ Misleading
    
    Args:
        partitioned: Skills partitioned by tier
    
    Returns:
        XML-formatted skill context
    """
```

---

## Implementation

**File**: `margot-backend/app/services/skills/prompt_builder.py`  
**Location**: `build_skill_context()` docstring

```python
def build_skill_context(partitioned: PartitionedSkills) -> str:
    """
    Build skill context for injection into dynamic context.
    
    This generates XML-formatted content that is appended to the
    dynamic context block (alongside session info and memory),
    NOT directly into the system prompt.
    
    Args:
        partitioned: Skills partitioned by tier (from partition_skills())
    
    Returns:
        XML-formatted string with <active_skills> (full content) and
        <available_skills> (names only for on-demand loading)
    
    Example output:
        <active_skills>
        <skill name="ga4-reporting">
        # GA4 Reporting Guidelines
        ...
        </skill>
        </active_skills>
        
        <available_skills>
        Use read_skill("tool-routing") to load: Guidelines for delegating tasks
        </available_skills>
    """
```

---

## Also Check

Review other docstrings in the skills module for similar issues:

- `prepare_skills_for_request()` in `chat.py`
- `inject_memory_context()` in `chat.py`
- Any function that mentions "system prompt" when it means "dynamic context"

---

## Verification Checklist

- [ ] Docstring updated to say "dynamic context" not "system prompt"
- [ ] Example output included for clarity
- [ ] No other misleading docstrings in skills module

---

## Notes

- Non-functional fix, documentation only
- Prevents confusion for future maintainers
- Low effort, can be done alongside other changes
