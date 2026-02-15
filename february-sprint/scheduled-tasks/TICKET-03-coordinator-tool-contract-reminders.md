# TICKET-03: Coordinator Tool Contract for Delayed Reminders

**Priority**: High  
**Effort**: 45 minutes  
**Risk**: Low-Medium (tool behavior changes)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-01

---

## Overview

Add explicit delayed-reminder tool contract to coordinator and preserve existing immediate notification behavior.

---

## Contract Changes

### New tool: `create_reminder`

Parameters:
- `title` (string, required)
- `body` (string, required)
- `due_at` (ISO timestamp UTC, optional)
- `delay_minutes` (int, optional if `due_at` absent)
- `conversation_id` (string, optional)
- `priority` (`low|normal|high|critical`, optional)
- `idempotency_key` (string, optional but recommended)

Validation:
- Require one of `due_at` or `delay_minutes`.
- Reject due times in the past.

Response shape:
- `success`
- `reminder_id`
- `status` (`scheduled`)
- `due_at`
- `idempotency_key`

### Existing tool: `send_notification`

Keep for immediate delivery path:
- unchanged API for current callers
- internally routed through notification event orchestrator (from TICKET-04)

---

## Tool Schema (Reference)

`create_reminder` tool definition shape:

```json
{
  "type": "function",
  "function": {
    "name": "create_reminder",
    "description": "Create a delayed reminder that will be sent at due time even if user is offline.",
    "parameters": {
      "type": "object",
      "properties": {
        "title": { "type": "string" },
        "body": { "type": "string" },
        "due_at": { "type": "string", "description": "ISO8601 UTC timestamp" },
        "delay_minutes": { "type": "integer", "minimum": 1 },
        "conversation_id": { "type": "string" },
        "priority": { "type": "string", "enum": ["low", "normal", "high", "critical"] },
        "idempotency_key": { "type": "string" }
      },
      "required": ["title", "body"]
    }
  }
}
```

---

## API Examples

Tool call input example (delay):

```json
{
  "title": "Audit Reminder",
  "body": "Gate Depot audit starts in 20 minutes.",
  "delay_minutes": 20,
  "priority": "normal",
  "conversation_id": "d6f3f2d2-7f6b-4afe-b85d-a3bbf306f4f6",
  "idempotency_key": "gate-audit-2026-02-12T17:00Z"
}
```

Tool call input example (absolute due time):

```json
{
  "title": "Follow Up",
  "body": "Check campaign performance.",
  "due_at": "2026-02-12T22:30:00Z",
  "priority": "high"
}
```

Success response:

```json
{
  "success": true,
  "content": "{\"success\":true,\"reminder_id\":\"f8593f95-f1dc-4c34-8d45-f97a2494d719\",\"status\":\"scheduled\",\"due_at\":\"2026-02-12T22:30:00Z\"}"
}
```

Validation error response:

```json
{
  "success": false,
  "content": "{\"success\":false,\"error\":\"Provide exactly one of due_at or delay_minutes\"}"
}
```

---

## Edge Cases to Handle

- both `due_at` and `delay_minutes` provided -> reject.
- neither provided -> reject.
- `due_at` parse failure -> reject with clear message.
- `delay_minutes <= 0` -> reject.
- due time in past -> reject.
- duplicate idempotency key -> return existing reminder (do not create duplicate).

---

## Claude Code Pitfalls / Clarifications

- In this repo, the active tool list is built in `margot-backend/app/routers/chat.py` (`initialize_tools_cache()`), not only in a shared definitions file.
- Tool handler must return dict with `success` + string `content`, matching `execute_tool_call` conventions.
- Do not break existing `send_notification` callsites while adding `create_reminder`.
- Keep prompt instructions and tool schema aligned (mismatch causes wrong tool usage).

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/pytest tests/test_chat_integration.py -q
```

Manual smoke prompt examples:
1. "Remind me in 20 minutes to check Gate Depot analytics." -> should call `create_reminder`.
2. "Send me a notification now saying report is done." -> should call `send_notification`.

---

## Files

Update:
- `margot-backend/app/routers/chat.py`
- `margot-backend/prompts/coordinator.txt`

Current implementation reference points in `chat.py`:
- tool cache assembly in `initialize_tools_cache()` (currently includes `send_notification`)
- tool execution routing in `execute_tool_call(...)` under `elif function_name == "send_notification"`

---

## Coordinator Prompt Rules

Add rules:
- Use `create_reminder` for delayed intents: "in X minutes", "later", "tomorrow at".
- Use `send_notification` only for immediate proactive message.
- Always provide concise `title` and `body`.
- Prefer setting `conversation_id` for thread continuity.

---

## Success Criteria

- [ ] Coordinator exposes `create_reminder` in tool list.
- [ ] Delayed natural-language requests map to `create_reminder`.
- [ ] Immediate cases still use `send_notification`.
- [ ] Tool result payloads are short, JSON-serializable, and stable.
