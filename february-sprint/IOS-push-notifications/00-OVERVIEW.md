# iOS Push Notifications — Implementation Overview

**Sprint**: February 2026
**Goal**: Give Margot the ability to proactively send messages to Patrick's iPhone, with inline reply capability.
**Prerequisite**: Margot backend server running on Mac Mini, iOS app connected via Tailscale.

---

## Architecture Decision

**Approach**: WebSocket + Local Notifications (not APNs)

### Why NOT Apple Push Notifications (APNs)?

- While Patrick has an Apple Developer Account, APNs still requires provisioning certificates, entitlements configuration, and a separate relay server (or Firebase integration) to broker messages
- Overkill for a single-user personal app on a private Tailscale network
- APNs is designed for App Store-distributed apps reaching millions of devices
- Adds significant infrastructure complexity with no benefit for this use case
- The WebSocket approach achieves identical UX with far less moving parts

### Why WebSocket + Local Notifications?

- Zero external dependencies — everything stays on the Tailscale network
- `UNUserNotificationCenter` local notifications look identical to APNs push notifications
- WebSocket provides sub-second delivery (faster than APNs in practice)
- iOS Background App Refresh + background URLSession keep the connection alive
- Perfect fit for a personal/portfolio project demonstrating real-time AI capabilities
- The existing Tailscale network already provides WireGuard encryption

### Limitations (acceptable for this use case)

- Notifications only deliver when the app process is alive (foreground, background, or suspended)
- If the app is force-killed by the user or iOS memory pressure, notifications queue on the backend and deliver on next app launch
- No notifications when phone has no Tailscale connectivity to the Mac Mini

---

## System Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                     Margot Backend (Mac Mini)                    │
│                                                                  │
│  Coordinator (Grok 4.1 Fast)                                    │
│       │                                                          │
│       ├─ calls `send_notification` tool                         │
│       │                                                          │
│       ▼                                                          │
│  NotificationService                                             │
│       │                                                          │
│       ├─ Persists to notification_queue (PostgreSQL)             │
│       ├─ Pushes via WebSocket if client connected                │
│       └─ Falls back to queue for next poll/reconnect             │
│                                                                  │
│  WebSocket Endpoint: /api/ws/notifications                       │
│       │                                                          │
└───────┼──────────────────────────────────────────────────────────┘
        │ Tailscale (WireGuard encrypted)
        │
┌───────▼──────────────────────────────────────────────────────────┐
│                     iOS App (iPhone)                              │
│                                                                  │
│  WebSocketManager (persistent connection)                        │
│       │                                                          │
│       ├─ Receives notification payload                           │
│       ├─ Triggers UNUserNotificationCenter local notification    │
│       └─ User taps notification → opens app to reply             │
│                                                                  │
│  NotificationHandler                                             │
│       │                                                          │
│       ├─ Inline reply via notification action                    │
│       └─ Sends reply through existing chat SSE flow              │
│                                                                  │
└──────────────────────────────────────────────────────────────────┘
```

---

## Ticket Breakdown

| # | Ticket | Effort | Dependencies |
|---|--------|--------|--------------|
| 01 | Backend Notification Service + DB Queue | 45 min | None |
| 02 | Backend WebSocket Endpoint | 30 min | Ticket 01 |
| 03 | Coordinator Tool Integration | 20 min | Ticket 01 |
| 04 | iOS Local Notification Permissions + Display | 30 min | None |
| 05 | iOS WebSocket Client + Background Handling | 45 min | Ticket 02, 04 |
| 06 | iOS Notification Reply Flow | 30 min | Ticket 05 |

> **Note**: The Heartbeat Service (proactive background check-ins) has its own sprint directory at `february-sprint/heartbeat-md/`. The heartbeat is what drives the notification system — without it, notifications are purely reactive.

**Total estimated effort**: ~3.5 hours

---

## Key Design Decisions

1. **PostgreSQL queue, not just in-memory**: Notifications survive backend restarts. The existing `devices.py` uses in-memory storage — we'll upgrade to DB.

2. **WebSocket, not polling**: Real-time delivery matters for a proactive assistant. Polling introduces latency and unnecessary network traffic.

3. **Local notifications, not APNs**: Identical UX (banner, sound, badge) without Apple certificate infrastructure.

4. **Reply via existing chat flow**: When Patrick taps a notification reply, it creates a new conversation (or continues the existing one) through the same SSE streaming endpoint already working.

5. **Coordinator tool, not hardcoded triggers**: Margot decides WHEN to notify — this is an LLM-driven decision, consistent with the architectural principle of favoring LLM intelligence over rules.

---

## Implementation Guardrails (to prevent agent misreads)

- iOS app lifecycle is SwiftUI-first. Use `Services/NotificationDelegate.swift` via `@UIApplicationDelegateAdaptor`; do not create a separate root `AppDelegate.swift` file.
- WebSocket protocol is JSON-only with `type` fields (`notification`, `heartbeat`, `flush_complete`, `ack`, `pong`); no plain string ping/pong.
- Backend WebSocket route should remain `/api/ws/notifications` with no extra router prefix (avoid accidental `/api/api/...`).
- Notification priority `critical` is a label only in v1 local notifications; no DND bypass without Apple Critical Alerts entitlement.
- Notification reply sends should use `POST /api/chat/completions` with `ChatRequest` and `stream: false`.
