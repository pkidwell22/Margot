# Ticket 15: Fix Skill Content Issues (Tool Names, Truncation, Triggers)

**Status:** Ready  
**Priority:** P1 (High) - Tool name mismatches cause execution failures  
**Effort:** 30 minutes  

## Overview

Code review identified three issues with skill content that affect functionality:

1. **Tool name mismatches** - Skills reference non-existent tool names (P1)
2. **`read_skill` doesn't truncate** - Full content returned ignoring `max_context_tokens` (P2)
3. **Over-broad triggers** - Generic terms cause over-injection (P3)

---

## Issue 1: Tool Name Mismatches (P1 - CRITICAL)

### Problem

Skills reference tool names that don't exist in the system. When the LLM follows skill instructions and calls these tools, execution fails.

### Affected Files

**`margot-backend/skills/email-compose/SKILL.md`**

| Wrong Name | Correct Name |
|------------|--------------|
| `gmail_search` | `gmail_search_messages` |
| `gmail_draft` | `gmail_create_draft` |
| `gmail_send` | `gmail_send_message` |
| `gmail_read` | `gmail_get_message` |

**`margot-backend/skills/research-synthesis/SKILL.md`**

| Wrong Name | Correct Name |
|------------|--------------|
| `web_search` | `search_web` |

### Fix

**email-compose/SKILL.md** - Replace lines 56-59:

```markdown
## Using Gmail Tools

1. Use `gmail_search_messages` to find relevant context from previous conversations
2. Use `gmail_create_draft` to create drafts for review
3. Use `gmail_send_message` only after user confirms the content
4. Use `gmail_get_message` to check previous emails for context or tone
```

**research-synthesis/SKILL.md** - Replace line 30:

```markdown
**For Current Events:**
- `search_news` - Recent developments
- `search_web` - General web results
```

And line 35:

```markdown
**For Technical Implementation:**
- `search_stackexchange` - Practical solutions
- `search_web` - Documentation and tutorials
```

---

## Issue 2: `read_skill` Ignores `max_context_tokens` (P2)

### Problem

When the LLM calls `read_skill`, `handle_read_skill()` returns the full skill content without applying the skill's `max_context_tokens` limit. This is inconsistent with auto-injection behavior.

**File:** `margot-backend/app/routers/chat.py`  
**Function:** `handle_read_skill()` (lines 131-196)

### Current Behavior

```python
skill_data = skills_manager.get_skill_with_content(skill_name)
content = skill_data.get("content", "")  # Full content, no truncation
```

### Decision Required

**Option A: Intentional** - `read_skill` gives full content as a feature (LLM explicitly requested it)

**Option B: Apply truncation** - Respect `max_context_tokens` for consistency

### Recommended Fix (Option B)

Add truncation in `handle_read_skill()`:

```python
from app.services.skills_selector import truncate_to_tokens, estimate_tokens

# Load skill content
skill_data = skills_manager.get_skill_with_content(skill_name)
content = skill_data.get("content", "")

# Apply max_context_tokens limit if set
max_tokens = skill_data.get("max_context_tokens")
if max_tokens and estimate_tokens(content) > max_tokens:
    content, _ = truncate_to_tokens(content, max_tokens)
    logger.info(f"[SKILLS_V2] Truncated skill '{skill_name}' to {max_tokens} tokens")
```

---

## Issue 3: Over-Broad Triggers (P3)

### Problem

Some skills have triggers that are too generic, causing frequent false-positive injections.

### Affected Skills

**`ga4-reporting/SKILL.md`** - Current triggers include:
- "users" - Matches any query about users (not just analytics)
- "sessions" - Matches therapy sessions, meeting sessions, etc.

**`research-synthesis/SKILL.md`** - Current triggers include:
- "analyze" - Matches code analysis, image analysis, etc.
- "investigate" - Very broad

### Recommended Fix

**Option A: Remove generic triggers**

```yaml
# ga4-reporting - Remove "users" and "sessions", keep specific ones
triggers:
  - GA4 report
  - analytics report
  - traffic report
  - show traffic
  - website traffic
  - page views
  - bounce rate
```

**Option B: Set `available_only: true`**

For research-synthesis, make it available but not auto-injected:

```yaml
available_only: true  # LLM can request via read_skill if needed
```

---

## Verification

### Test Tool Names

```bash
# After fixing, test email skill triggers correct tools:
curl -X POST "http://localhost:8000/api/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Draft an email to john@example.com about the project update",
    "user_id": "test",
    "stream": true
  }'

# Check logs for tool calls - should see gmail_create_draft, not gmail_draft
```

### Test Trigger Precision

```bash
# This should NOT inject ga4-reporting skill:
curl -X POST "http://localhost:8000/api/skills/debug-partition?task=help%20me%20manage%20users%20in%20my%20app"

# This SHOULD inject ga4-reporting skill:
curl -X POST "http://localhost:8000/api/skills/debug-partition?task=show%20me%20GA4%20traffic%20report"
```

---

## Checklist

- [ ] Fix tool names in `email-compose/SKILL.md`
- [ ] Fix tool name in `research-synthesis/SKILL.md`
- [ ] Decide on `read_skill` truncation behavior (Option A or B)
- [ ] If Option B, implement truncation in `handle_read_skill()`
- [ ] Review and tighten triggers in `ga4-reporting/SKILL.md`
- [ ] Consider `available_only: true` for `research-synthesis/SKILL.md`
- [ ] Test tool execution with fixed skill content
- [ ] Verify injection frequency with debug endpoint

---

## Notes

- Tool names were verified against `app/services/deep_research_v2/tool_access.py` which has the canonical list
- `search_web` is defined in `chat.py:514` as the Firecrawl wrapper
- Consider auditing all skills for tool name accuracy as new skills are added
