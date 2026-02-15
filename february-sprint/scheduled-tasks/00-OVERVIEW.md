# Scheduled Reminders + APNs — Implementation Overview

**Sprint**: February 2026  
**Project**: Margot (private)  
**Goal**: Reliable delayed reminders plus true iOS delivery when app is backgrounded/suspended/terminated.

---

## Why This Sprint

Current notifications use backend WebSocket + iOS local notifications, which works while the app process is alive but can miss reminders when the app is exited. This sprint adds:

1. Durable due-time scheduling and background execution on backend.
2. APNs delivery while preserving WS + local path for active sessions.

---

## Architecture Summary

- **Scheduler**: Postgres-backed reminder queue with worker leasing and `FOR UPDATE SKIP LOCKED`.
- **Delivery orchestration**: Single logical notification event fan-out to per-channel attempts (`ws`, `apns`).
- **Channel policy**:
  - WS active + timely ack -> WS only.
  - WS inactive/stale -> APNs.
  - WS send without ack within grace -> APNs fallback.
- **Client dedupe**: iOS dedupes WS/APNs/local by `event_id`.

---

## Ticket Sequence

| # | Ticket | Effort | Dependencies |
|---|--------|--------|--------------|
| 01 | Reminder Data Model + Migrations | 60m | None |
| 02 | Reminder Worker Claim/Retry/Recovery | 90m | 01 |
| 03 | Coordinator Tool Contract for Delayed Reminders | 45m | 01 |
| 04 | Notification Orchestrator + Delivery Decision Matrix | 90m | 01, 02 |
| 05 | APNs Provider Service + Secrets | 75m | 01 |
| 06 | Device Token API + Lifecycle | 60m | 01, 05 |
| 07 | iOS APNs Registration + Token Sync | 60m | 06 |
| 08 | iOS Notification Routing, Dedupe, Reply, Read/Ack | 90m | 04, 07 |
| 09 | Reconnect Flush + Backfill Semantics | 60m | 04, 08 |
| 10 | Reliability, Observability, Security Hardening | 75m | 04, 05, 06 |
| 11 | Test Matrix (Unit/Integration/E2E) | 120m | 01-10 |
| 12 | Rollout, Backward Compatibility, Migration | 60m | 01-11 |

---

## Existing Files in Scope

Backend:
- `margot-backend/app/services/notification_service.py`
- `margot-backend/app/routers/notifications_ws.py`
- `margot-backend/app/routers/chat.py`

iOS:
- `IOS-BROWSER/Margot/Margot/Services/WebSocketManager.swift`
- `IOS-BROWSER/Margot/Margot/Services/NotificationManager.swift`
- `IOS-BROWSER/Margot/Margot/Services/NotificationDelegate.swift`

---

## Guardrails

- Additive changes only; keep WS path backward compatible.
- At-least-once delivery with strong idempotency at event/channel layers.
- Treat APNs 200 as provider acceptance, not user read/open.
- No assumption that APNs replaces WS; WS remains fast path when active.
- All times stored as UTC in DB.

---

## Quick Start Commands

Backend setup/checks:

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
alembic upgrade head
./venv/bin/pytest tests -q
```

Run backend locally:

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
source venv/bin/activate
uvicorn app.main:app --reload --port 8000
```

iOS build sanity check:

```bash
cd /Users/user/Projects/Margot/margot/IOS-BROWSER/Margot
xcodebuild -scheme Margot -sdk iphonesimulator -destination 'platform=iOS Simulator,name=iPhone 17 Pro' build
```

---

## Claude Code Pitfalls (Read First)

- Tool registration in this repo is assembled in `margot-backend/app/routers/chat.py` inside `initialize_tools_cache()`; adding only to a definitions file is not sufficient.
- WebSocket route in `margot-backend/app/routers/notifications_ws.py` is absolute (`/api/ws/notifications`); avoid double-prefix bugs.
- Current WS payload uses `id` for notification identifier. New payload fields must be additive during rollout (`event_id` added, do not remove `id` yet).
- iOS currently creates local notifications from WS messages. APNs integration must dedupe by `event_id` to prevent double banners.
- Do not treat APNs `200` as user delivery/open; it is provider acceptance only.
- Concurrency assumptions should be explicit: use DB lock + lease recovery, not in-memory locks.

---

## Definition of Done (Sprint-Level)

- Reminder scheduled in chat fires at due time even when app is not active.
- WS fast path remains working for active sessions.
- APNs delivers when app is backgrounded/suspended/terminated.
- No duplicate user-facing notification for same logical event.
- Retry/dead-letter and observability are production-usable.

Reference note:
- `february-sprint/scheduled-tasks/99-CLAUDE-CODE-IMPLEMENTATION-NOTES.md` contains cross-ticket ambiguity resolution and defaults.
