# TICKET-05: APNs Provider Service + Secrets

**Priority**: High  
**Effort**: 75 minutes  
**Risk**: Medium (external provider integration)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-01

---

## Overview

Implement APNs HTTP/2 provider integration using token-based auth (`.p8`) and map APNs responses to retry/permanent-failure semantics.

---

## Files

Create:
- `margot-backend/app/services/apns_service.py`

Update:
- `margot-backend/app/config.py`
- `.env.example`

---

## Configuration

Required settings:
- `APNS_ENABLED`
- `APNS_KEY_ID`
- `APNS_TEAM_ID`
- `APNS_BUNDLE_ID`
- `APNS_PRIVATE_KEY_PATH` (or secret manager reference)
- `APNS_ENV` (`sandbox`/`production`)

Security requirements:
- never log private key or raw bearer token
- mask device tokens in logs
- use secret manager for key material in production

`.env.example` block:

```bash
APNS_ENABLED=false
APNS_ENV=sandbox
APNS_KEY_ID=
APNS_TEAM_ID=
APNS_BUNDLE_ID=com.mountainmeadowsystems.margot
APNS_PRIVATE_KEY_PATH=
```

---

## Send Semantics

Request headers:
- `authorization: bearer <jwt>`
- `apns-topic: <bundle_id>`
- `apns-push-type: alert`
- `apns-priority: 10` (or policy-dependent)

Payload fields:
- `aps.alert.title`
- `aps.alert.body`
- `aps.sound`
- `event_id`, `conversation_id`, `reminder_id`, `priority`

HTTP target:
- production: `https://api.push.apple.com/3/device/<token>`
- sandbox: `https://api.sandbox.push.apple.com/3/device/<token>`

JWT guidance:
- token signed with ES256 using `.p8`
- include `iss=<team_id>`, `iat=<epoch_seconds>`
- cache token for up to 50 minutes and rotate before 60-minute APNs limit

---

## Response Mapping

- `200` -> `accepted`
- `410` / `Unregistered` -> permanent failure, invalidate token
- `400` malformed/bad topic -> permanent failure
- `429`, `500`, `503` -> retryable failure with backoff

Common APNs reason mapping:

| HTTP | Reason | Action |
|------|--------|--------|
| 400 | `BadDeviceToken` | permanent failure, invalidate token |
| 400 | `DeviceTokenNotForTopic` | permanent failure, config check |
| 403 | `InvalidProviderToken` | permanent failure, key/jwt issue |
| 410 | `Unregistered` | permanent failure, deactivate token |
| 429 | `TooManyRequests` | retry with backoff |
| 500/503 | server unavailable | retry with backoff |

---

## Request/Response Example

Pseudo request payload:

```json
{
  "aps": {
    "alert": {
      "title": "Reminder",
      "body": "Client call in 15 minutes."
    },
    "sound": "default"
  },
  "event_id": "ccce90c6-bf95-43a1-a019-c65304e9fb58",
  "conversation_id": "d6f3f2d2-7f6b-4afe-b85d-a3bbf306f4f6"
}
```

Persisted attempt example after send:

```json
{
  "channel": "apns",
  "status": "accepted",
  "provider_status_code": 200,
  "provider_response": {"apns_id": "4F5A-..."}
}
```

---

## Claude Code Pitfalls / Clarifications

- APNs env must match app provisioning profile (`sandbox` vs `production`), or tokens will fail.
- Keep APNs send path stateless except JWT cache; no long-lived per-token clients needed.
- Do not put raw APNs token in logs, DB indexes, or metrics labels.
- Return structured provider error reasons in attempt rows; do not only store generic exception text.

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/pytest tests -k "apns or notification" -q
```

Manual integration check:
1. Register known test token (sandbox).
2. Trigger APNs send via orchestrator path.
3. Verify `notification_delivery_attempts` row has `channel='apns'` and mapped status.

---

## Success Criteria

- [ ] APNs client sends valid requests in sandbox.
- [ ] Provider errors are mapped to retryable/permanent states.
- [ ] Token invalidation is triggered for unregistered tokens.
- [ ] Secrets are loaded securely and never exposed in logs.
