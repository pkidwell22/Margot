# Ticket 03: Prompt Builder (Dynamic Context) (REVISED v3)

**Status**: 🟡 Not Started  
**Priority**: P0 - Critical (Foundation)  
**Effort**: 2-3 hours  
**Dependencies**: Ticket 01 (partition_skills)  
**Updated**: 2025-01-30 (v3 - line anchors)

---

## Objective

Create a prompt builder that generates `<active_skills>` and `<available_skills>` XML sections. These integrate with the existing `inject_memory_context()` flow.

**Critical**: Skills go in dynamic context, NOT system prompt. System prompt stays static for cache hits.

---

## Code Anchors

| What | File | Lines |
|------|------|-------|
| inject_memory_context() | `app/routers/chat.py` | 1763-1824 |
| **context_content build** | `app/routers/chat.py` | 1805-1808 |
| **System message insert** | `app/routers/chat.py` | 1810-1813 |
| inject_memory_context() call | `app/routers/chat.py` | 3095-3102 |

---

## Current inject_memory_context() Pattern

**From chat.py:1805-1808:**
```python
context_content = f"## Session Info\n{date_context}\n\n## User Context\n{memory_context}"
```

**From chat.py:1810-1813:**
```python
# Inserts as a separate system message
messages.insert(1, {
    "role": "system",
    "content": context_content
})
```

---

## Implementation

### Step 1: Create Prompt Builder Module

**File**: `margot-backend/app/services/skills/prompt_builder.py` (NEW)

```python
"""
Builds skill sections for dynamic context (NOT system prompt).

Generates:
- <active_skills>: Full content of high-confidence skills
- <available_skills>: One-line summaries of medium-confidence skills
"""
from typing import List, Optional
from .types import PartitionedSkills, SelectedSkill, SkillMatch


def build_skill_context(partitioned: PartitionedSkills) -> str:
    """
    Build skill sections for dynamic context.
    
    Args:
        partitioned: PartitionedSkills from partition_skills()
    
    Returns:
        XML string to append to dynamic context.
        Returns empty string if no skills to include.
    """
    sections = []
    
    # Build active_skills section (full content)
    if partitioned.inject:
        sections.append(_build_active_skills_section(partitioned.inject))
    
    # Build available_skills section (one-line summaries)
    if partitioned.available:
        sections.append(_build_available_skills_section(partitioned.available))
    
    if not sections:
        return ""
    
    return "\n\n".join(sections)


def _build_active_skills_section(skills: List[SelectedSkill]) -> str:
    """Build <active_skills> section with full skill content."""
    lines = [
        "<active_skills>",
        "<!-- These skills are relevant to your current task. Follow their guidelines. -->"
    ]
    
    for skill in skills:
        lines.append("")
        lines.append(f'<skill name="{skill.name}">')
        lines.append(skill.content.strip())
        lines.append("</skill>")
    
    lines.append("")
    lines.append("</active_skills>")
    
    return "\n".join(lines)


def _build_available_skills_section(skills: List[SkillMatch]) -> str:
    """Build <available_skills> section with one-line summaries."""
    lines = [
        "<available_skills>",
        "<!-- Additional skills you can load with read_skill if needed -->"
    ]
    
    for skill in skills:
        # SkillMatch doesn't have description, get from manager or use name
        # Actually SelectedSkill has description, but SkillMatch might not
        # Use name as fallback
        desc = getattr(skill, 'description', '') or f"Guidelines for {skill.name}"
        lines.append(f'<skill name="{skill.name}">{desc}</skill>')
    
    lines.append("</available_skills>")
    
    return "\n".join(lines)


def build_skill_metadata_for_response(
    partitioned: PartitionedSkills,
    skills_read: List[str] = None
) -> dict:
    """Build metadata about skills for logging/response."""
    return {
        "skills_enabled": True,
        "active_skills": partitioned.inject_names,
        "active_token_total": partitioned.inject_token_total,
        "available_skills": partitioned.available_names,
        "skills_read": skills_read or [],
        "agent_type": partitioned.agent_type.value,
        "thresholds": {
            "high": partitioned.high_threshold,
            "low": partitioned.low_threshold
        }
    }
```

### Step 2: Update inject_memory_context()

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Lines 1763-1824, specifically 1805-1808

**Option A: Add parameter and append to context_content**

Update function signature:
```python
async def inject_memory_context(
    messages: List[dict],
    user_id: str,
    conversation_id: str,
    # ... existing params ...
    skill_context: str = "",  # NEW parameter
) -> List[dict]:
```

Update context_content build at line 1805-1808:
```python
# Original:
# context_content = f"## Session Info\n{date_context}\n\n## User Context\n{memory_context}"

# Updated:
context_parts = [
    f"## Session Info\n{date_context}",
    f"## User Context\n{memory_context}"
]

if skill_context:
    context_parts.append(f"## Skills\n{skill_context}")

context_content = "\n\n".join(context_parts)
```

**Option B: Insert separate system message after 1810-1813**

If you prefer skills in their own message:
```python
# After line 1813 (after existing system message insert)
if skill_context:
    messages.insert(2, {  # Insert after memory context
        "role": "system",
        "content": skill_context
    })
```

### Step 3: Update Call Site

**File**: `margot-backend/app/routers/chat.py`  
**Location**: Lines 3095-3102 (where inject_memory_context() is called)

```python
# Build skill context first
skill_context = ""
if settings.enable_skills_v2 and request_context.partitioned_skills:
    from app.services.skills.prompt_builder import build_skill_context
    skill_context = build_skill_context(request_context.partitioned_skills)

# Pass to inject_memory_context
messages = await inject_memory_context(
    messages=messages,
    user_id=user_id,
    conversation_id=conversation_id,
    # ... existing params ...
    skill_context=skill_context,  # NEW
)
```

---

## Output Format

```xml
## Skills
<active_skills>
<!-- These skills are relevant to your current task. Follow their guidelines. -->

<skill name="ga4-reporting">
## GA4 Reporting Guidelines

When querying GA4 data:
- Always use date ranges explicitly
- Pre-calculate totals server-side
...
</skill>

</active_skills>

<available_skills>
<!-- Additional skills you can load with read_skill if needed -->

<skill name="email-compose">Guidelines for drafting professional emails</skill>
<skill name="client-gate-depot">Gate Depot project context and preferences</skill>

</available_skills>
```

---

## Testing

**File**: `margot-backend/tests/test_skills_prompt_builder.py`

```python
import pytest
from app.services.skills.types import (
    SelectedSkill,
    SkillMatch,
    SkillMatchReason,
    PartitionedSkills,
    AgentType,
)
from app.services.skills.prompt_builder import (
    build_skill_context,
    build_skill_metadata_for_response,
)


def make_reason(score: int = 100) -> SkillMatchReason:
    return SkillMatchReason(type="test", detail="test reason", score=score)


def make_selected_skill(name: str, content: str = None) -> SelectedSkill:
    return SelectedSkill(
        name=name,
        score=150,
        reasons=[make_reason(150)],
        token_estimate=500,
        max_context_tokens=500,
        allowed_tools=None,
        truncated=False,
        content=content or f"# {name}\n\nFull content for {name}",
        description=f"Description for {name}"
    )


def make_skill_match(name: str) -> SkillMatch:
    return SkillMatch(
        name=name,
        score=80,
        reasons=[make_reason(80)],
        token_estimate=500,
        max_context_tokens=500,
        allowed_tools=None,
        truncated=False
    )


class TestBuildSkillContext:
    
    def test_active_skills_full_content(self):
        partitioned = PartitionedSkills(
            inject=[make_selected_skill("ga4-reporting", "## GA4 Guidelines\n\nUse date ranges.")],
            available=[],
            ignored=[],
            high_threshold=120,
            low_threshold=60,
            agent_type=AgentType.COORDINATOR,
        )
        
        result = build_skill_context(partitioned)
        
        assert "<active_skills>" in result
        assert 'name="ga4-reporting"' in result
        assert "## GA4 Guidelines" in result
        assert "</active_skills>" in result
    
    def test_available_skills_one_line(self):
        partitioned = PartitionedSkills(
            inject=[],
            available=[make_skill_match("email-compose")],
            ignored=[],
            high_threshold=120,
            low_threshold=60,
            agent_type=AgentType.COORDINATOR,
        )
        
        result = build_skill_context(partitioned)
        
        assert "<available_skills>" in result
        assert 'name="email-compose"' in result
        # Should NOT have full content
        assert "# email-compose" not in result
    
    def test_both_sections(self):
        partitioned = PartitionedSkills(
            inject=[make_selected_skill("active-skill")],
            available=[make_skill_match("available-skill")],
            ignored=[],
            high_threshold=120,
            low_threshold=60,
            agent_type=AgentType.COORDINATOR,
        )
        
        result = build_skill_context(partitioned)
        
        assert "<active_skills>" in result
        assert "<available_skills>" in result
    
    def test_empty_returns_empty_string(self):
        partitioned = PartitionedSkills(
            inject=[],
            available=[],
            ignored=[],
            high_threshold=120,
            low_threshold=60,
            agent_type=AgentType.COORDINATOR,
        )
        
        result = build_skill_context(partitioned)
        
        assert result == ""
```

---

## Success Criteria

- [ ] `prompt_builder.py` created with `build_skill_context()`
- [ ] Active skills include full content in XML
- [ ] Available skills include one-line summaries only
- [ ] Empty partitions return empty string
- [ ] `inject_memory_context()` accepts `skill_context` parameter
- [ ] Skill context appended at `chat.py:1805-1808`
- [ ] Call site at `chat.py:3095-3102` passes skill context
- [ ] All unit tests pass

---

## Next Ticket

**Ticket 04**: Chat Router Integration - Wire up full flow starting at `chat.py:3095`
