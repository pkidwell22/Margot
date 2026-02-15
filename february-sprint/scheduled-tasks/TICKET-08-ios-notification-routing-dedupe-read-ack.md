# TICKET-08: iOS Notification Routing, Dedupe, Reply, Read/Ack

**Priority**: High  
**Effort**: 90 minutes  
**Risk**: Medium (multi-path dedupe correctness)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-04, TICKET-07

---

## Overview

Update iOS notification handling to support APNs + WS coexistence without duplicate user-facing alerts, while preserving reply/tap conversation continuity.

---

## Files

Update:
- `IOS-BROWSER/Margot/Margot/Services/WebSocketManager.swift`
- `IOS-BROWSER/Margot/Margot/Services/NotificationManager.swift`
- `IOS-BROWSER/Margot/Margot/Services/NotificationDelegate.swift`

---

## Dedupe Strategy

Use `event_id` as canonical dedupe key across channels:
- Keep in-memory LRU + short persistence window (e.g., last 500 ids / 24h).
- If an incoming message already seen by `event_id`, do not render duplicate local notification.

Sources:
- WS event payload
- APNs payload `userInfo`

Implementation recommendation:
- Keep `SeenEventStore` with:
  - in-memory `Set<String>` for fast checks
  - persisted ring buffer in `UserDefaults` for restart dedupe
  - eviction policy: max 500 IDs or 24h TTL

---

## Read/Ack Semantics

- On receive (WS): send ACK with `event_id`.
- On user tap/open or reply action: send READ with `event_id`.
- Keep existing `notification_id` support for backward compatibility during rollout.

Client WS messages example:

```json
{"type":"ack","event_id":"ccce90c6-bf95-43a1-a019-c65304e9fb58","notification_id":"legacy-id"}
```

```json
{"type":"read","event_id":"ccce90c6-bf95-43a1-a019-c65304e9fb58","notification_id":"legacy-id"}
```

---

## Conversation Continuity Fields

Require payload fields:
- `event_id`
- `conversation_id`
- `reminder_id` (optional)
- `deep_link` (optional route hint)

Notification tap/reply should open correct thread when `conversation_id` present.

APNs `userInfo` example:

```json
{
  "event_id": "ccce90c6-bf95-43a1-a019-c65304e9fb58",
  "conversation_id": "d6f3f2d2-7f6b-4afe-b85d-a3bbf306f4f6",
  "reminder_id": "70ac75ef-9d8b-4e0b-8ee7-56f2ca1580a7",
  "deep_link": "margot://conversation/d6f3f2d2-7f6b-4afe-b85d-a3bbf306f4f6"
}
```

---

## Integration Notes (Current File Behavior)

- `WebSocketManager.swift` currently shows local notification on each incoming WS `notification` message. Add dedupe check before `showNotification(...)`.
- `NotificationDelegate.swift` currently posts notification center events on tap/reply; extend payload to include `event_id` and propagate downstream.
- `NotificationManager.swift` currently stores `notification_id` in `userInfo`; preserve this and add `event_id` (additive).

---

## Claude Code Pitfalls / Clarifications

- Do not dedupe by `title+body` (collisions are likely). Use `event_id` only.
- Keep reply/tap behavior working even when `conversation_id` missing (fallback to main chat screen).
- Foreground behavior should avoid double surfacing (in-app update + banner) when not needed.

---

## Manual Test Cases

1. Receive same event through WS and APNs within 5s -> only one visible local notification.
2. Tap notification -> app opens expected conversation and sends read event.
3. Reply from notification action -> server receives reply context with `event_id`.
4. App relaunch after crash -> dedupe persistence still prevents duplicate rendering for same event.

---

## Success Criteria

- [ ] APNs and WS messages dedupe correctly by `event_id`.
- [ ] No double-banner when both channels deliver same event.
- [ ] Reply and tap route to correct conversation.
- [ ] ACK/READ callbacks reach backend with expected identifiers.
