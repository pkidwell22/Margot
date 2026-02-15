# TICKET-03: Coordinator Tool Integration — `send_notification`

**Priority**: High
**Effort**: 20 minutes
**Risk**: Low (additive — new tool definition + handler)
**Status**: Ready for Implementation
**Depends on**: TICKET-01

---

## Overview

Give the Coordinator (Grok 4.1 Fast) a new tool: `send_notification`. This allows Margot to proactively send push notifications to Patrick's iPhone. The coordinator decides WHEN to notify based on context — this is LLM-driven, not rule-based.

---

## Tool Definition

**File**: `margot-backend/app/routers/chat.py` (where coordinator tool schemas are assembled in `initialize_tools_cache()`)

> Optional refactor: define the schema in `app/mcp/tool_definitions.py` and import it into `chat.py`. But in the current codebase, the active coordinator tool list is built in `chat.py`.

Add to the tool schemas list:

```python
SEND_NOTIFICATION_TOOL = {
    "type": "function",
    "function": {
        "name": "send_notification",
        "description": (
            "Send a push notification to Patrick's iPhone. Use this when you need to "
            "proactively reach out — for example: task reminders, completed background "
            "work results, important alerts, or follow-ups from previous conversations. "
            "The notification will appear on Patrick's phone as a banner with sound. "
            "He can reply directly from the notification. "
            "Do NOT use this during an active conversation — only for proactive outreach "
            "when Patrick is not currently chatting with you."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Short notification title (1-5 words). Examples: 'Research Complete', 'Reminder', 'Gate Depot Alert'"
                },
                "body": {
                    "type": "string",
                    "description": "Notification body text (1-3 sentences). Be concise — this appears in the notification banner."
                },
                "priority": {
                    "type": "string",
                    "enum": ["low", "normal", "high", "critical"],
                    "description": "Notification priority. 'low' = silent/minimal interruption, 'normal' = default, 'high' = urgent, 'critical' = highest urgency label. In v1 local notifications, critical does not bypass Do Not Disturb without Apple Critical Alerts entitlement."
                },
                "conversation_id": {
                    "type": "string",
                    "description": "Optional: Link to an existing conversation ID so the reply continues that thread."
                }
            },
            "required": ["title", "body"]
        }
    }
}
```

---

## Tool Handler

**File**: `margot-backend/app/routers/chat.py`

Add the handler in `execute_tool_call(...)` (this function routes all coordinator tool calls):

```python
# Inside async def execute_tool_call(function_name, arguments, user_query="", user_id=None, connection_id=None)
elif function_name == "send_notification":
    if not user_id:
        return {
            "success": False,
            "content": "send_notification requires user_id on ChatRequest.",
        }

    try:
        from app.services.notification_service import get_notification_service

        notification_service = get_notification_service()
        notification_id = await notification_service.queue_notification(
            user_id=user_id,
            title=arguments.get("title", "Margot"),
            body=arguments.get("body", ""),
            priority=arguments.get("priority", "normal"),
            conversation_id=arguments.get("conversation_id"),
            metadata={"source": "coordinator"},
        )

        return {
            "success": True,
            "content": json.dumps(
                {
                    "success": True,
                    "notification_id": notification_id,
                    "message": f"Notification queued successfully. Title: '{arguments.get('title')}'",
                }
            ),
        }

    except Exception as e:
        logger.error(f"[TOOLS] send_notification failed: {e}")
        return {
            "success": False,
            "content": json.dumps({"success": False, "error": str(e)}),
        }
```

Notes:
- `execute_tool_call` receives `function_name` (not `tool_name`) and must return a dict with `success` + `content`.
- `tool_call_id` is not in scope inside `execute_tool_call`; do not reference it unless you extend the function signature.

---

## Coordinator Prompt Update

**File**: `margot-backend/prompts/coordinator.txt`

Add to the tool descriptions section:

```
## Push Notifications (send_notification)

You have the ability to send push notifications to Patrick's iPhone. Use this for:
- **Task reminders**: "Don't forget the Gate Depot audit is due tomorrow"
- **Background work complete**: When a long research task or analysis finishes
- **Proactive insights**: "I noticed GA4 traffic dropped 30% today"  
- **Follow-ups**: "Earlier you mentioned wanting to review the resume — ready when you are"
- **Time-sensitive alerts**: Important emails, calendar conflicts, etc.

Rules:
- Do NOT send notifications during an active conversation (you're already talking to Patrick)
- Keep titles short (1-5 words) and bodies concise (1-3 sentences)
- Use priority levels appropriately:
  - low: FYI, non-urgent background info (silent in iOS local notification mapping)
  - normal: Standard reminders and updates (DEFAULT)
  - high: Needs attention soon
  - critical: Highest urgency label (does **not** bypass Do Not Disturb in v1 without Apple entitlement)
- You can link a notification to an existing conversation_id so Patrick's reply continues that thread
- If you're unsure whether to notify, err on the side of NOT notifying (avoid notification fatigue)
```

### Supplementary Clarifications (Common Misreads)

- Do not add `send_notification` only in `app/mcp/tool_definitions.py` and assume it is active; coordinator tool exposure is currently assembled in `app/routers/chat.py`.
- Do not hard-block tool calls based on "active conversation" in backend code for this ticket; the expected behavior is prompt/tool-description guidance first.
- Keep the tool response short and JSON-serializable in `content` so the coordinator can reason about success/failure cleanly.

---

## Tool Registration

Ensure the tool is included in the tools list passed to the LLM. In this repo, that list is built in `initialize_tools_cache()` in `chat.py`:

```python
# app/routers/chat.py -> initialize_tools_cache()
tools.append(SEARCH_TOOL)
tools.append(SEND_NOTIFICATION_TOOL)
```

If you keep definitions in `tool_definitions.py`, import and append it inside `initialize_tools_cache()` so the coordinator actually sees it.

---

## Testing

```bash
# Test via direct chat — ask Margot to send you a notification
# In the Margot desktop app or iOS app:
"Hey Margot, send me a test push notification to my phone"

# Expected: Margot calls send_notification tool, returns success
# If WebSocket is connected (TICKET-02), notification arrives immediately
# If not, it queues in the DB

# Verify in DB:
psql -U margot -d margot_db -c "SELECT id, title, body, status FROM notification_queue ORDER BY created_at DESC LIMIT 5;"
```

---

## Use Case Examples

| Scenario | Title | Body | Priority |
|----------|-------|------|----------|
| Research complete | "Research Done" | "Your deep research on semiconductor stocks is ready. 4 reports generated." | normal |
| Traffic alert | "Traffic Drop Alert" | "Gate Depot organic traffic dropped 28% today vs yesterday. Check GSC for details." | high |
| Calendar reminder | "Meeting in 15min" | "You have 'Client Call - Light Exports' starting at 2:00 PM." | high |
| Background task | "Export Ready" | "The conversation export you requested is ready for download." | low |
| Proactive follow-up | "Quick Reminder" | "You mentioned wanting to update the LinkedIn profile this week. Want me to draft something?" | low |

---

## Success Criteria

- [ ] `send_notification` tool appears in Grok's available tools
- [ ] Coordinator correctly calls the tool when asked to notify
- [ ] Tool handler queues notification via NotificationService
- [ ] Notification appears in DB with correct fields
- [ ] If WebSocket connected, notification delivers immediately
- [ ] Coordinator uses appropriate priority levels
- [ ] Coordinator does NOT spam notifications during active conversations

---

## Rollback

- Remove tool definition from tool_definitions.py
- Remove handler from chat.py
- Remove prompt section from coordinator.txt
- No database changes needed
