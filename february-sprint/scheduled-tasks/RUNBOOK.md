# Notification & Reminder System — Runbook

## Feature Flag Enable Order

**Critical**: Enable orchestrator BEFORE the scheduler/worker.

| Step | Flag | Set To | Gate Before Next |
|------|------|--------|------------------|
| 1 | `NOTIFICATION_ORCHESTRATOR_ENABLED` | `True` | No visible effect yet |
| 2 | `WORKER_MODE` | `colocated` | Create 3 reminders, verify WS delivery, check `due_lag < 5s` |
| 3 | `APNS_ENABLED` | `True` | Background iOS app, create reminder, verify APNs push |
| 4 | `DUAL_SEND_CRITICAL_ENABLED` | `True` | Create critical reminder, verify both channels |

## Rollback Order (reverse)

**Critical**: Disable worker BEFORE orchestrator.

| Step | Action | Effect |
|------|--------|--------|
| 1 | `DUAL_SEND_CRITICAL_ENABLED=False` | Critical goes single-channel |
| 2 | `APNS_ENABLED=False` | All delivery via WS only |
| 3 | `WORKER_MODE=off` | Worker stops on restart. Pending reminders preserved. |
| 4 | `NOTIFICATION_ORCHESTRATOR_ENABLED=False` | Orchestrator disabled |

## Troubleshooting

### APNs Auth Failure
1. Check `.p8` key exists at `APNS_PRIVATE_KEY_PATH`
2. Verify `APNS_KEY_ID` and `APNS_TEAM_ID` match Apple Developer portal
3. Check `APNS_ENVIRONMENT` matches the provisioning profile (`sandbox` vs `production`)
4. Look for `[APNS] InvalidProviderToken` in logs

### Dead-Letter Replay
1. List: `GET /api/notifications/dead-letter?user_id=<UUID>`
2. Review `last_error` for each reminder
3. Fix root cause (APNs config, network, etc.)
4. Requeue: `POST /api/notifications/dead-letter/<reminder_id>/requeue?user_id=<UUID>`

### Token Invalidation Spike
```sql
SELECT COUNT(*), invalid_reason
FROM device_push_tokens
WHERE is_active = FALSE AND invalidated_at > NOW() - INTERVAL '1 hour'
GROUP BY invalid_reason;
```
Common causes: environment mismatch (sandbox token sent to production), app reinstall.

### Worker Not Processing
1. Check `WORKER_MODE` is `colocated` or `dedicated`
2. Check health: `GET /api/notifications/stats` — look at `due_lag_seconds`
3. Check logs for `[WORKER]` entries
4. If `due_lag > 30s`, restart backend

### Token Encryption Issues
- All new tokens are encrypted automatically
- Legacy plaintext tokens are handled via `decrypt_or_passthrough`
- Run backfill: `./venv/bin/python scripts/backfill_encrypt_tokens.py`
- Verify: `SELECT COUNT(*) FROM device_push_tokens WHERE token_encrypted NOT LIKE 'gAAAAA%' AND is_active = TRUE;`
