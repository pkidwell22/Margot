# Auth, Connections, And Notifications

## Purpose

This document maps three tightly coupled subsystems: general authentication, Google multi-connection OAuth management, and the dual-channel notification delivery system (WebSocket + APNs push).

## Canonical Backend Files

### Auth And Connections

- `margot-backend/app/routers/auth.py` — legacy single-connection OAuth endpoints
- `margot-backend/app/routers/google_cloud_connections.py` — multi-connection OAuth management
- `margot-backend/app/services/google_oauth.py` — desktop OAuth flow (single-connection)
- `margot-backend/app/services/google_cloud/oauth_service.py` — multi-client OAuth service (production path)
- `margot-backend/app/services/google_cloud/connection_manager.py` — connection lifecycle management
- `margot-backend/app/models/google_cloud.py` — `GoogleCloudConnection` database model

### Device Registration

- `margot-backend/app/routers/devices.py` — device registration, APNs token management, notification delivery status, notification stats

### Notification Services

- `margot-backend/app/services/notification_service.py` — `NotificationService`: WebSocket registry, in-memory delivery, notification queue management
- `margot-backend/app/services/notification_orchestrator.py` — `NotificationOrchestrator`: channel evaluation, deduplication, dispatch routing

---

## Google OAuth Connections

### Connection Types

- **productivity** — Google Workspace (Gmail, Drive, Sheets, Calendar, Docs, Slides); typically uses secondary OAuth client
- **marketing** — Analytics, Search Console, Merchant Center; uses primary OAuth client
- **custom** — user-defined scope set

### Multi-Connection Flow

1. `POST /api/google-cloud/connections/oauth/start` with connection name, type, and client selection
2. backend starts temporary HTTP server on localhost for OAuth callback
3. browser opens Google consent screen; user grants permissions
4. callback receives auth code; exchanged for tokens
5. refresh token encrypted and stored in `google_cloud_connections` table
6. connection created with: id, user_id, name, type, google_email, scopes, is_active, is_default

### Connection Model (database)

- `google_cloud_connections` table: id (UUID), user_id, name, description, connection_type, google_email, google_user_id, refresh_token (encrypted), access_token (encrypted), token_expiry, scopes (JSONB), is_active, is_default, last_used_at, timestamps
- encryption: Fernet via `settings.encryption_key`

### API Surface — Connections

| Method | Endpoint | Purpose |
|--------|----------|---------|
| GET | `/api/google-cloud/connections` | list connections (user_id, active_only filter) |
| GET | `/api/google-cloud/connections/{id}` | single connection detail |
| POST | `/api/google-cloud/connections/oauth/start` | initiate OAuth flow |

### Legacy Auth

- `POST /api/auth/google/start` — single-connection OAuth (legacy)
- `GET /api/auth/google/status` — check auth status (legacy)
- `POST /api/auth/google/logout` — clear tokens (legacy)

The multi-connection path (`/api/google-cloud/connections/`) is canonical.

---

## Device Registration And APNs

### Registration Flow

1. iOS app launches → registers for remote notifications
2. iOS system returns APNs device token
3. `POST /devices/apns-token` with token, platform, bundle_id, apns_environment, app_version, os_version, device_model
4. token hashed (SHA-256) and encrypted (Fernet) before storage
5. upsert into `device_push_tokens` table keyed on `(user_id, token_hash)`

### Database Tables

**`device_push_tokens`** (canonical, read for push delivery):
- token_hash (SHA-256), token_encrypted (Fernet), platform, bundle_id, apns_environment, app_version, os_version, device_model, is_active, last_seen_at, invalidated_at, invalid_reason

**`device_registrations`** (write-only, legacy tracking):
- user_id, device_token, platform, app_version, last_seen, is_active
- written on WebSocket reconnect via `POST /devices/register`; not read for delivery

### API Surface — Devices

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/devices/register` | register device (WebSocket reconnect) |
| POST | `/devices/apns-token` | register APNs push token |
| DELETE | `/devices/apns-token/{token_hash}` | deactivate push token |

---

## Notification Delivery

### Dual-Channel Architecture

Notifications are delivered via two channels with automatic routing:

1. **WebSocket** — real-time, in-app delivery when iOS client has active connection
2. **APNs push** — background/offline delivery via Apple Push Notification service

### Dispatch Flow

1. backend generates notification (e.g., scheduled reminder fires, chat complete)
2. `NotificationOrchestrator.dispatch(user_id, title, body, event_type, priority, dedupe_key, ...)`
3. deduplication: upsert into `notification_events` table via `dedupe_key` (ON CONFLICT)
4. channel evaluation:
   - WebSocket connected? → attempt WS delivery
   - critical priority + `dual_send_critical_enabled`? → send both WS and APNs
   - WS not connected or delivery failed? → fallback to APNs
5. WS delivery: broadcast via `NotificationService` in-memory WebSocket registry
6. APNs delivery: send to all active `device_push_tokens` for user
7. return `DispatchResult(event_id, ws_sent, apns_sent, has_retryable)`

### Database Tables — Notifications

**`notification_events`** (canonical, dedup + audit):
- user_id, reminder_id (FK), conversation_id, event_type, title, body, payload (JSONB), dedupe_key (UNIQUE), created_at

**`notification_queue`** (legacy compat):
- user_id, title, body, category, priority, metadata (JSONB), conversation_id, status (pending/delivered/read), delivered_at, read_at

**`scheduled_reminders`** (for reminder worker):
- user_id, conversation_id, title, body, due_at, priority, status (scheduled/retry_wait/completed/dead_letter), idempotency_key, attempt_count, max_attempts, next_attempt_at, lock_owner, lock_expires_at, last_error, metadata (JSONB)

### API Surface — Notifications

| Method | Endpoint | Purpose |
|--------|----------|---------|
| POST | `/devices/notifications/{id}/delivered` | mark notification delivered |
| POST | `/devices/notifications/{id}/read` | mark notification read |
| GET | `/devices/notifications/pending` | fetch pending notifications |
| GET | `/notifications/stats` | dispatch counters + system health |
| GET | `/notifications/dead-letter` | dead-lettered reminders |
| POST | `/notifications/dead-letter/{id}/requeue` | requeue dead-lettered reminder |

### WebSocket Protocol

```
Endpoint: wss://host/api/ws/notifications?user_id={user_id}

Server → Client:
  {"type": "heartbeat"}
  {"type": "notification", "id": "...", "title": "...", "body": "...",
   "priority": "normal|high|critical", "conversation_id": "...", "event_id": "..."}

Client → Server:
  {"type": "ack", "notification_id": "...", "event_id": "..."}
  {"type": "pong"}
```

---

## Client Surfaces

### Desktop / Web

- `margot-ui/src/components/ConfigurationPage.tsx` — OAuth connection management, env key configuration
- no WebSocket notification surface on desktop (notifications are an iOS feature)

### iOS

- `IOS-APP/Margot/Services/NotificationDelegate.swift` — APNs registration, remote notification handling, foreground banner display
- `IOS-APP/Margot/Services/NotificationManager.swift` — local notification display, permission management, category registration (MARGOT_MESSAGE, MARGOT_ALERT with reply/dismiss actions), event deduplication via `recentEventIds` (50-item LRU)
- `IOS-APP/Margot/Services/NotificationReplyHandler.swift` — action handling (reply text → backend POST, tap → navigation to conversation)
- `IOS-APP/Margot/Services/WebSocketManager.swift` — WS connection/reconnect (exponential backoff 2s → 120s max), heartbeat pong, notification ACK, device re-registration on reconnect

## Important Invariants

- user identity: UUID `c1d707fd-3cee-4ad4-a20d-3ba4eda2258e` (see `margot-ui/src/utils/userManager.ts`); older `default-user` references are stale
- tokens (OAuth refresh, APNs device) are encrypted at rest via Fernet (`settings.encryption_key`)
- notification deduplication operates at two levels: backend `dedupe_key` in `notification_events`, and iOS `recentEventIds` in-memory LRU
- `device_registrations` table is write-only — not used for delivery routing
- dead-lettered reminders require manual requeue; no auto-retry after max_attempts

## Gotchas

- **encryption key rotation**: not implemented; changing `encryption_key` renders all existing encrypted tokens unrecoverable
- **dual-send duplication**: critical notifications sent via both WS and APNs may appear twice if iOS deduplication (event_id check) fails
- **APNs environment mismatch**: token registered with sandbox environment but server sends to production (or vice versa) causes silent delivery failure
- **WebSocket reconnect backoff**: exponential backoff caps at 120 seconds; long server outages mean 2-minute reconnect gaps
- **OAuth timeout**: 120-second window to complete browser authentication; timeout requires re-running the OAuth start command
- **user_id resolution**: backend accepts both `X-User-Id` header and `user_id` query param; mismatch can cause 401 errors

## Active vs Compatibility

### Active

- `margot-backend/app/routers/google_cloud_connections.py`
- `margot-backend/app/routers/devices.py`
- `margot-backend/app/services/google_cloud/oauth_service.py`
- `margot-backend/app/services/notification_service.py`
- `margot-backend/app/services/notification_orchestrator.py`
- `device_push_tokens` table
- `notification_events` table

### Compatibility / Legacy

- `margot-backend/app/routers/auth.py` — single-connection OAuth (legacy)
- `margot-backend/app/services/google_oauth.py` — desktop single-connection flow (legacy)
- `device_registrations` table — write-only, not used for delivery
- `notification_queue` table — legacy, maintained for backward compat; canonical events use `notification_events`
