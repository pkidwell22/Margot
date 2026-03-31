# Notifications Runbook

## Purpose

Practical procedures for debugging and operating the dual-channel notification system (WebSocket + APNs push).

See `documentation/architecture/auth-connections-and-notifications.md` for the full architecture reference.

## Prerequisites

- backend running on `localhost:8000`
- user ID: `c1d707fd-3cee-4ad4-a20d-3ba4eda2258e`
- for APNs testing: valid APNs credentials configured (`APNS_KEY_ID`, `APNS_TEAM_ID`, `APNS_BUNDLE_ID`, `APNS_PRIVATE_KEY_PATH`)

## Check Notification System Health

```bash
curl -s "http://localhost:8000/notifications/stats" | python3 -m json.tool
```

Response includes:
- `counters`: total dispatched, ws_accepted, ws_no_route, apns_accepted, apns_failed
- `system`: due_lag_seconds, dead_letter_count, retry_count

**What to look for**:
- `ws_no_route` climbing → iOS clients not connecting via WebSocket
- `apns_failed` climbing → APNs credential or environment mismatch
- `due_lag_seconds` > 60 → reminder worker falling behind
- `dead_letter_count` > 0 → failed reminders need manual attention

## Check Pending Notifications

```bash
curl -s "http://localhost:8000/devices/notifications/pending?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e" | python3 -m json.tool
```

Pending notifications are those not yet marked delivered. If pending count grows, either WS delivery is failing and APNs fallback is not working, or the iOS client is not acknowledging.

## Debug Dead-Letter Queue

### List Dead-Lettered Reminders

```bash
curl -s "http://localhost:8000/notifications/dead-letter?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e" | python3 -m json.tool
```

### Requeue A Dead-Lettered Reminder

```bash
curl -X POST "http://localhost:8000/notifications/dead-letter/{reminder_id}/requeue?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"
```

Dead-lettered reminders are those that exhausted `max_attempts` (default 5). Requeue resets attempt count and sets status back to `scheduled`.

## Debug WebSocket Delivery

### Verify WS Connection

The `NotificationService` maintains an in-memory WebSocket registry. If `ws_no_route` is high in stats, the iOS client is not maintaining a WS connection.

Common causes:
- iOS app is backgrounded (WS disconnects on background)
- WebSocket reconnect backoff has reached 120-second max (server was down)
- `POST /devices/register` not called on reconnect

### Force A Test Notification (via database)

Insert a scheduled reminder due in the past to trigger immediate dispatch:

```sql
INSERT INTO scheduled_reminders (user_id, title, body, due_at, priority, idempotency_key)
VALUES (
  'c1d707fd-3cee-4ad4-a20d-3ba4eda2258e',
  'Test notification',
  'Testing delivery pipeline',
  NOW() - INTERVAL '1 minute',
  'normal',
  'test-' || gen_random_uuid()::text
);
```

The reminder worker will pick this up on its next poll cycle and route through `NotificationOrchestrator.dispatch()`.

## Debug APNs Delivery

### Check Registered Push Tokens

```bash
cd ~/Projects/Margot/margot/margot-backend
./venv/bin/python -c "
import asyncio
from app.database import get_db_session
from sqlalchemy import text

async def check():
    async with get_db_session() as db:
        result = await db.execute(
            text('SELECT id, platform, apns_environment, is_active, last_seen_at, invalidated_at FROM device_push_tokens WHERE user_id = :uid ORDER BY last_seen_at DESC'),
            {'uid': 'c1d707fd-3cee-4ad4-a20d-3ba4eda2258e'}
        )
        for row in result.fetchall():
            print(dict(row._mapping))

asyncio.run(check())
"
```

### Common APNs Issues

| Symptom | Likely Cause | Fix |
|---------|-------------|-----|
| token `is_active=false` | token invalidated by Apple | re-register from iOS app |
| `invalidated_at` set | Apple reported token invalid | clear stale token, re-register |
| `apns_environment` mismatch | sandbox token used with production config (or vice versa) | check `APNS_ENVIRONMENT` matches iOS build provisioning |
| no tokens found | iOS never registered | check NotificationDelegate registration flow |

## Mark Notification Delivered / Read

```bash
# Mark delivered
curl -X POST "http://localhost:8000/devices/notifications/{notification_id}/delivered?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"

# Mark read
curl -X POST "http://localhost:8000/devices/notifications/{notification_id}/read?user_id=c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"
```

## Gotchas

- **dual-send duplication**: critical notifications may arrive via both WS and APNs; iOS deduplicates by `event_id` in a 50-item LRU cache — if cache overflows, duplicates can appear
- **encryption key**: changing `settings.encryption_key` invalidates all encrypted APNs tokens — they become undecryptable and delivery silently fails
- **`device_registrations` vs `device_push_tokens`**: `device_registrations` is write-only and not used for delivery; `device_push_tokens` is the table that matters for APNs routing
- **reminder worker must be running**: notifications from scheduled reminders only fire if the background worker is active; check `WORKER_MODE` in config
- **WebSocket backoff**: after server downtime, iOS reconnect backoff can take up to 2 minutes before WS is re-established
