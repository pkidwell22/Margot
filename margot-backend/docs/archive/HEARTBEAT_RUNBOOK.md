> **ARCHIVED** — Heartbeat subsystem retired in v2.0 (2025-12). Kept for historical reference.

# Heartbeat Service Runbook

Operator procedures for the Margot heartbeat service. All SQL targets the `margot` PostgreSQL database.

---

## Disable heartbeat immediately

```bash
# Set environment variable and restart backend
export HEARTBEAT_ENABLED=false
# Restart backend (uvicorn will pick up the new env on restart)
```

There is no runtime stop endpoint today. To disable without restart, set the env var and restart the process.

---

## Run dry-run check before deploy

```bash
curl -X POST -H "X-Admin-Key: $ADMIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"simulate_time_et": "2026-02-15T09:00:00-05:00", "slot": "09:00"}' \
  http://localhost:8000/api/admin/heartbeat/dry-run | python3 -m json.tool
```

### With notifications (non-production only)
```bash
curl -X POST -H "X-Admin-Key: $ADMIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"simulate_time_et": "2026-02-15T09:00:00-05:00", "allow_notifications": true}' \
  http://localhost:8000/api/admin/heartbeat/dry-run | python3 -m json.tool
```

### With notifications (production)
```bash
curl -X POST -H "X-Admin-Key: $ADMIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"allow_notifications": true, "force_notifications": true}' \
  http://localhost:8000/api/admin/heartbeat/dry-run | python3 -m json.tool
```

---

## Interpret status during incident

```bash
curl -H "X-Admin-Key: $ADMIN_API_KEY" \
  http://localhost:8000/api/admin/heartbeat/status | python3 -m json.tool
```

Key fields to check:
- `health.consecutive_failures` - non-zero means recent failures
- `health.stale_running_count` - non-zero means stuck executions
- `alerts[]` - active alert conditions with severity
- `health_query_errors[]` - any DB query failures

---

## Inspect stale running rows

```sql
SELECT id, scheduled_date_et, scheduled_time, instance_id,
       claimed_at, started_at,
       EXTRACT(EPOCH FROM (NOW() - COALESCE(started_at, claimed_at))) AS age_seconds
FROM heartbeat_log
WHERE status = 'running'
ORDER BY claimed_at DESC;
```

---

## Force-recover stale rows

```sql
UPDATE heartbeat_log
SET status = 'timeout',
    error_message = 'Manual recovery by operator',
    executed_at = NOW()
WHERE status = 'running'
  AND COALESCE(started_at, claimed_at) < NOW() - INTERVAL '5 minutes'
RETURNING id, scheduled_date_et, scheduled_time;
```

---

## Verify last successful slot/day

```sql
SELECT scheduled_date_et, scheduled_time, status, executed_at, duration_ms
FROM heartbeat_log
WHERE status IN ('ok', 'notified')
ORDER BY executed_at DESC
LIMIT 5;
```

---

## Validate watch trigger volume in 24h

```sql
SELECT w.name, COUNT(e.id) AS triggers_24h
FROM heartbeat_watch_events e
JOIN heartbeat_watches w ON w.id = e.watch_id
WHERE e.status = 'triggered'
  AND e.created_at > NOW() - INTERVAL '24 hours'
GROUP BY w.name
ORDER BY triggers_24h DESC;
```

---

## View recent errors

```sql
SELECT scheduled_date_et, scheduled_time, status, error_message, executed_at
FROM heartbeat_log
WHERE status IN ('error', 'timeout')
ORDER BY executed_at DESC
LIMIT 10;
```

---

## Notification volume check

```sql
SELECT scheduled_date_et, scheduled_time, notifications_sent, executed_at
FROM heartbeat_log
WHERE notifications_sent > 0
ORDER BY executed_at DESC
LIMIT 20;
```

---

## Alert thresholds reference

| Condition | Threshold | Severity |
|-----------|-----------|----------|
| consecutive_failures >= 2 | 2 | warning |
| consecutive_failures >= 4 | 4 | critical |
| timeouts_last_24h >= 3 | 3 | warning |
| no success in 24h | - | critical |
| notifications_last_24h >= 15 | 15 | warning |
| stale_running_count >= 1 | 1 | warning |
