# TICKET-09: Reconnect Flush + Backfill Semantics

**Priority**: Medium-High  
**Effort**: 60 minutes  
**Risk**: Medium (state sync on reconnect)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-04, TICKET-08

---

## Overview

Harden reconnect behavior so users recover pending/unacked notifications after app/network interruptions.

---

## Backend Requirements

Update `margot-backend/app/routers/notifications_ws.py`:
- support optional reconnect cursor in connect query (e.g., `last_event_at` or `last_ack_at`)
- flush pending/unacked events in deterministic order
- emit `flush_complete` with count and watermark

Update `margot-backend/app/services/notification_service.py`:
- query pending/unacked events by user and cursor
- avoid re-sending already acked events

Reconnect query shape (reference):

```sql
SELECT ne.id AS event_id,
       ne.title,
       ne.body,
       ne.payload,
       ne.created_at
FROM notification_events ne
LEFT JOIN notification_delivery_attempts nda
  ON nda.event_id = ne.id
 AND nda.channel = 'ws'
WHERE ne.user_id = :user_id
  AND ne.created_at > :last_ack_at
  AND (nda.acked_at IS NULL OR nda.acked_at > :last_ack_at)
ORDER BY ne.created_at ASC
LIMIT :limit;
```

WS reconnect request example:

```text
ws://localhost:8000/api/ws/notifications?user_id=<uuid>&last_ack_at=2026-02-12T18:00:00Z
```

`flush_complete` example:

```json
{
  "type": "flush_complete",
  "count": 4,
  "watermark": "2026-02-12T18:13:21Z"
}
```

---

## iOS Requirements

Update `IOS-BROWSER/Margot/Margot/Services/WebSocketManager.swift`:
- persist latest ack watermark locally
- include watermark on reconnect
- process replay in order
- preserve dedupe protections (TICKET-08)

Persistence recommendation:
- store `last_ack_at` and/or highest acknowledged event timestamp in `UserDefaults`
- update only after successful ACK send, not on message receipt

---

## Test Commands

Backend smoke:

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/pytest tests/test_chat_integration.py -q
```

Manual reconnect simulation:
1. Connect WS and receive event.
2. Disconnect network before ACK.
3. Reconnect with previous `last_ack_at`.
4. Verify replay occurs once and dedupe suppresses duplicates.

---

## Claude Code Pitfalls / Clarifications

- `last_event_at` and `last_ack_at` are not interchangeable; use ack-based cursor for correctness.
- Do not mark replayed events as read automatically; replay indicates delivery attempt, not user interaction.
- Keep replay ordering deterministic (`created_at ASC`) to avoid unstable UI ordering.

---

## Success Criteria

- [ ] App reconnect receives missed notifications from downtime window.
- [ ] Already-acked events are not replayed as new notifications.
- [ ] Replay path does not create duplicates due to dedupe store.
- [ ] `flush_complete` count matches replayed events.
