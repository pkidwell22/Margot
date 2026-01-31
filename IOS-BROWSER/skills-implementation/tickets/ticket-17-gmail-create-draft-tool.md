# Ticket 17: Add Gmail Draft Tool (gcloud_gmail_create_draft)

## Priority: HIGH
## Status: READY
## Estimated Effort: 60-90 minutes

---

## Problem Statement

The `email-compose` skill now instructs the coordinator to call `gcloud_gmail_create_draft`, but **no Gmail draft tool exists** in the MCP server. This causes tool calls to fail or fall through.

The tool should exist alongside `gmail_send_message` to support “draft for review” workflows without sending.

---

## Implementation

### 1) Add Draft Support to GmailTools

**File:** `margot-backend/app/mcp/tools/gmail_tools.py`

Add a new method to `GmailTools`:

```python
def create_draft(
    self,
    to: List[str],
    subject: str,
    body: str,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    reply_to: Optional[str] = None,
    is_html: bool = False,
    attachments: Optional[List[Dict]] = None,
) -> Dict[str, Any]:
    """Create a Gmail draft message."""
    # Use same MIME builder as send_message
```

**Notes:**
- Reuse the existing MIME construction helper used by `send_message()` to ensure consistent formatting.
- If attachment support is too heavy for v1, allow `attachments=None` and document that drafts with attachments are not supported yet.

### 2) Expose the Tool in the MCP Server

**File:** `margot-backend/app/mcp/google_cloud_mcp_server.py`

Add wrapper function:

```python
def gmail_create_draft(
    to: List[str],
    subject: str,
    body: str,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    reply_to: Optional[str] = None,
    is_html: bool = False,
    attachments: Optional[List[Dict]] = None
) -> Dict:
    """Create a Gmail draft message"""
```

Register in:
- The tool definitions list (near other Gmail tools in `google_cloud_mcp_server.py`)
- The `TOOL_FUNCTIONS` map

### 3) Map to Productivity Connection

**File:** `margot-backend/app/mcp/google_cloud_client.py`

Add `"gmail_create_draft": "productivity"` to `TOOL_CONNECTION_MAPPING`.

---

## Verification

1) Restart backend, confirm tool exists in tool list:
```
curl http://localhost:8000/api/tools | grep gcloud_gmail_create_draft
```

2) Manual call (with valid OAuth connection):
```
gcloud_gmail_create_draft({"to":["me@example.com"],"subject":"Test","body":"Draft body"})
```

Expected: success response with draft ID (or equivalent).

---

## Rollback

Remove the new tool function and mapping, and revert the skill to avoid drafting calls.

---

## Notes

- LLM sees `gcloud_` prefixed tools; server still uses `gmail_create_draft` internally.
- Keep response format consistent with `gmail_send_message` for predictable tool summaries.
