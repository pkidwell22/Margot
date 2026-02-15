# TICKET-06: Device Token API + Lifecycle

**Priority**: High  
**Effort**: 60 minutes  
**Risk**: Medium (token lifecycle correctness)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-01, TICKET-05

---

## Overview

Add backend APIs for APNs token registration/update/invalidation and align token lifecycle with login/logout/app updates.

---

## API Endpoints

Create router (recommended):
- `POST /api/devices/apns-token`
  - upsert token for user/device/app/environment
- `DELETE /api/devices/apns-token`
  - deactivate token
- `PUT /api/devices/apns-token/refresh`
  - optional explicit refresh path

Request fields:
- `user_id`
- `token`
- `apns_environment`
- `bundle_id`
- `app_version`
- `device_model`
- `os_version`

---

## API Examples

Register/upsert token:

```http
POST /api/devices/apns-token
Content-Type: application/json
```

```json
{
  "user_id": "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e",
  "token": "ab12cd34...",
  "apns_environment": "sandbox",
  "bundle_id": "com.mountainmeadowsystems.margot",
  "app_version": "1.2.0 (45)",
  "device_model": "iPhone16,2",
  "os_version": "iOS 18.2"
}
```

Success response:

```json
{
  "success": true,
  "token_id": "95b8b8c6-0f6e-480d-af4f-f798607f61b3",
  "is_active": true,
  "last_seen_at": "2026-02-12T18:10:00Z"
}
```

Deactivate token:

```http
DELETE /api/devices/apns-token
Content-Type: application/json
```

```json
{
  "user_id": "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e",
  "token": "ab12cd34..."
}
```

Response:

```json
{
  "success": true,
  "deactivated": true
}
```

Recommended status codes:
- `200`: upsert/deactivate success
- `400`: invalid payload or env
- `401/403`: auth failure
- `409`: conflicting user/token ownership

---

## Lifecycle Rules

- New token upload on first registration and token change.
- Heartbeat refresh (or app foreground) updates `last_seen_at`.
- Logout deactivates token for current user session.
- APNs `Unregistered` marks token invalid with reason and timestamp.

---

## Storage Rules

- Store encrypted token + hash.
- Use hash for uniqueness checks.
- Never return raw token in API responses.

Hashing/encryption expectations:
- `token_hash = SHA-256(token)` for lookup/uniqueness
- `token_encrypted = envelope_encrypt(token)` for send-time recovery
- masked logs: first 6 + last 4 chars only

---

## Files

Create:
- `margot-backend/app/routers/devices_push.py` (or extend existing devices router)

Update:
- `margot-backend/app/services/notification_service.py` or new token service
- `margot-backend/app/main.py` router registration

---

## Success Criteria

- [ ] iOS can register token successfully.
- [ ] Re-registering same token upserts cleanly.
- [ ] Deactivate endpoint marks token inactive.
- [ ] Invalid APNs token is auto-disabled after provider response.
- [ ] Token values are never logged in plaintext.

---

## Claude Code Pitfalls / Clarifications

- Current app already has a legacy device registration flow in WS manager; APNs token APIs must be additive, not replace legacy endpoint in first pass.
- Ensure idempotent upsert by `(user_id, token_hash)`, not by plaintext token.
- Keep `bundle_id` and `apns_environment` in storage; they are required for diagnosing topic/env mismatch.

---

## Validation Commands

Register:

```bash
curl -X POST http://localhost:8000/api/devices/apns-token \
  -H "Content-Type: application/json" \
  -d '{"user_id":"c1d707fd-3cee-4ad4-a20d-3ba4eda2258e","token":"ab12cd34","apns_environment":"sandbox","bundle_id":"com.mountainmeadowsystems.margot","app_version":"1.0.0","device_model":"iPhone16,2","os_version":"iOS 18.2"}'
```

Deactivate:

```bash
curl -X DELETE http://localhost:8000/api/devices/apns-token \
  -H "Content-Type: application/json" \
  -d '{"user_id":"c1d707fd-3cee-4ad4-a20d-3ba4eda2258e","token":"ab12cd34"}'
```
