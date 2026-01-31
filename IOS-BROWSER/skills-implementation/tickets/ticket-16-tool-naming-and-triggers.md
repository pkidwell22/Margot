# Ticket 16: Tool Naming Alignment and GA4 Trigger Enhancement

## Priority: HIGH
## Status: COMPLETE ✅
## Estimated Effort: 15 minutes

---

## Problem Statement

### Issue 1: Gmail Tool Naming Mismatch (CRITICAL)
The `email-compose/SKILL.md` uses tool names like `gmail_search_messages`, but the LLM actually sees tools prefixed with `gcloud_` (e.g., `gcloud_gmail_search_messages`).

**Flow:**
1. MCP Server defines: `gmail_search_messages`
2. `GoogleCloudMCPClient.get_tools_for_llm()` adds prefix: `gcloud_gmail_search_messages`
3. LLM sees and calls: `gcloud_gmail_search_messages`
4. Tool Router matches `gcloud_` → routes to google_cloud
5. Client strips prefix → sends `gmail_search_messages` to MCP

**Impact:** If LLM follows skill guidance and calls `gmail_search_messages`, it will NOT match `gcloud_` prefix in router and may fall through to Desktop Commander, causing failure.

### Issue 2: GA4 Triggers Missing Revenue Keywords
The `ga4-reporting/SKILL.md` doesn't include "revenue" or "sales" in triggers. Revenue queries rely on force_inject being present, but explicit triggers would improve matching confidence.

---

## Implementation

### Fix 1: Update email-compose/SKILL.md Tool Names

**File:** `margot-backend/skills/email-compose/SKILL.md`

**Change lines 56-59 from:**
```markdown
1. Use `gmail_search_messages` to find relevant context from previous conversations
2. Use `gmail_create_draft` to create drafts for review
3. Use `gmail_send_message` only after user confirms the content
4. Use `gmail_get_message` to check previous emails for context or tone
```

**To:**
```markdown
1. Use `gcloud_gmail_search_messages` to find relevant context from previous conversations
2. Use `gcloud_gmail_create_draft` to create drafts for review
3. Use `gcloud_gmail_send_message` only after user confirms the content
4. Use `gcloud_gmail_get_message` to check previous emails for context or tone
```

### Fix 2: Add Revenue Triggers to GA4 Skill

**File:** `margot-backend/skills/ga4-reporting/SKILL.md`

**Change triggers from:**
```yaml
triggers:
  - GA4 report
  - analytics report
  - traffic report
  - show traffic
  - website traffic
  - page views
  - bounce rate
```

**To:**
```yaml
triggers:
  - GA4 report
  - analytics report
  - traffic report
  - show traffic
  - website traffic
  - page views
  - bounce rate
  - revenue
  - sales data
  - ecommerce
```

---

## Verification

1. **Gmail Tools:** Search skill file for `gmail_` without `gcloud_` prefix - should find none
2. **GA4 Triggers:** Verify "revenue" query triggers skill injection in logs

---

## Rollback

Revert tool names to previous values if routing issues occur.

---

## Notes

- The `tool_router.py` already routes `gmail_*` to google_cloud, but that's a fallback
- The LLM never sees bare `gmail_*` names - it always sees `gcloud_gmail_*`
- This ensures skill guidance matches actual tool names in LLM's tool list
