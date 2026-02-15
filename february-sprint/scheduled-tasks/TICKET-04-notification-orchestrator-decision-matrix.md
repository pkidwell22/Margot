# TICKET-04: Notification Orchestrator + Delivery Decision Matrix

**Priority**: High  
**Effort**: 90 minutes  
**Risk**: Medium (cross-channel orchestration)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-01, TICKET-02

---

## Overview

Unify reminder sends behind a single orchestrator that creates a logical `notification_event` and evaluates delivery channels (WS/APNs) using deterministic policy.

---

## Files

Update:
- `margot-backend/app/services/notification_service.py`
- `margot-backend/app/routers/notifications_ws.py`

Create:
- `margot-backend/app/services/notification_orchestrator.py`

---

## Decision Matrix

Inputs:
- active WS connection for user
- WS health/heartbeat freshness
- ack timeout outcome
- reminder priority

Policy (v1):
1. WS healthy + ack within grace (10s) -> mark WS accepted, no APNs.
2. WS healthy but no ack in grace -> enqueue APNs fallback attempt.
3. WS unavailable/stale -> APNs immediately.
4. Optional flag: `dual_send_critical` for critical reminders.

Decision matrix table:

| WS connected | WS heartbeat fresh | Ack within grace | Priority | Channel action |
|--------------|--------------------|------------------|----------|----------------|
| yes | yes | yes | any | WS only |
| yes | yes | no | any | WS then APNs fallback |
| yes | no | n/a | any | APNs immediate |
| no | n/a | n/a | any | APNs immediate |
| yes | yes | yes/no | critical + dual-send flag | WS + APNs |

---

## Idempotency

- `notification_events.dedupe_key` prevents duplicate logical events.
- `notification_delivery_attempts` uniqueness prevents duplicate channel attempts on retry/restart.

---

## Payload Requirements

Both WS and APNs payloads must carry:
- `event_id`
- `reminder_id` (if applicable)
- `conversation_id` (if applicable)
- `title`, `body`, `priority`
- `created_at`, `due_at` (if reminder)

WS payload example:

```json
{
  "type": "notification",
  "id": "legacy-notification-id",
  "event_id": "ccce90c6-bf95-43a1-a019-c65304e9fb58",
  "reminder_id": "70ac75ef-9d8b-4e0b-8ee7-56f2ca1580a7",
  "conversation_id": "d6f3f2d2-7f6b-4afe-b85d-a3bbf306f4f6",
  "title": "Reminder",
  "body": "Meeting in 15 minutes.",
  "priority": "high",
  "created_at": "2026-02-12T17:45:00Z",
  "due_at": "2026-02-12T17:45:00Z"
}
```

APNs custom payload example:

```json
{
  "aps": {
    "alert": {
      "title": "Reminder",
      "body": "Meeting in 15 minutes."
    },
    "sound": "default"
  },
  "event_id": "ccce90c6-bf95-43a1-a019-c65304e9fb58",
  "reminder_id": "70ac75ef-9d8b-4e0b-8ee7-56f2ca1580a7",
  "conversation_id": "d6f3f2d2-7f6b-4afe-b85d-a3bbf306f4f6",
  "priority": "high"
}
```

---

## ACK Grace Flow

1. Orchestrator emits WS attempt (`status=sending`).
2. Starts ack timer (10s configurable).
3. If ack event arrives (`event_id`), mark WS attempt `accepted`, stop timer.
4. If timer expires and policy allows fallback, enqueue APNs attempt.

---

## API/WS Message Contract Updates

Client -> WS ack/read messages should support additive format:

```json
{"type":"ack","event_id":"ccce90c6-bf95-43a1-a019-c65304e9fb58","notification_id":"legacy-id"}
```

```json
{"type":"read","event_id":"ccce90c6-bf95-43a1-a019-c65304e9fb58","notification_id":"legacy-id"}
```

Server should accept old payloads with `notification_id` only during migration.

---

## Claude Code Pitfalls / Clarifications

- Do not remove legacy `id` / `notification_id` fields in first rollout.
- `broadcast_to_user(...)` currently returns send-count, not user-read/ack; ack must be explicit.
- Keep routing deterministic; avoid probabilistic channel selection logic.
- Ensure one logical event can have multiple attempt rows; do not overwrite prior attempts.

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/pytest tests/test_chat_integration.py -q
```

---

## Success Criteria

- [ ] Orchestrator writes a single logical event per reminder dispatch.
- [ ] Delivery attempts recorded per channel with statuses.
- [ ] WS->APNs fallback triggers only on policy condition.
- [ ] Existing WS clients remain compatible with additive payload fields.
