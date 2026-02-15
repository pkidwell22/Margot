# TICKET-02: Reminder Worker Claim/Retry/Recovery

**Priority**: High  
**Effort**: 90 minutes  
**Risk**: Medium (concurrency + retry semantics)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-01

---

## Overview

Implement a dedicated reminder worker process that safely claims due reminders, dispatches events, retries transient failures, and recovers from crashes/restarts.

---

## Files

Create:
- `margot-backend/app/workers/reminder_worker.py`
- `margot-backend/app/services/reminder_scheduler.py`

Update:
- `margot-backend/app/main.py` (optional worker bootstrap only if co-located)

---

## Worker Behavior

### Claim algorithm
- Poll interval: 1-5s.
- Select due reminders where:
  - `status IN ('scheduled','retry_wait')`
  - `COALESCE(next_attempt_at, due_at) <= now()`
  - lock missing or expired.
- Claim with `FOR UPDATE SKIP LOCKED`.
- Set:
  - `status = 'processing'`
  - `lock_owner = <worker_id>`
  - `lock_expires_at = now() + interval '30 seconds'`

### Dispatch result handling
- Success:
  - create/associate `notification_events`
  - mark reminder `dispatched`.
- Retryable failure:
  - increment `attempt_count`
  - set `status = 'retry_wait'`
  - compute `next_attempt_at` via backoff + jitter.
- Permanent failure or max attempts:
  - set `status = 'dead_letter'`
  - persist `last_error`.

### Retry policy
- Recommended backoff sequence: `2s, 10s, 30s, 2m, 10m` + jitter.
- Retryable classes:
  - transport timeout
  - APNs 429/5xx
  - transient DB/network issues.

---

## SQL Claim/Lease Queries (Reference)

Claim due reminders safely:

```sql
WITH due AS (
  SELECT id
  FROM scheduled_reminders
  WHERE status IN ('scheduled', 'retry_wait')
    AND COALESCE(next_attempt_at, due_at) <= NOW()
    AND (lock_expires_at IS NULL OR lock_expires_at < NOW())
  ORDER BY due_at ASC
  LIMIT :batch_size
  FOR UPDATE SKIP LOCKED
)
UPDATE scheduled_reminders sr
SET status = 'processing',
    lock_owner = :worker_id,
    lock_expires_at = NOW() + INTERVAL '30 seconds',
    updated_at = NOW()
FROM due
WHERE sr.id = due.id
RETURNING sr.*;
```

Mark retryable failure:

```sql
UPDATE scheduled_reminders
SET status = 'retry_wait',
    attempt_count = attempt_count + 1,
    next_attempt_at = :next_retry_at,
    last_error = :error,
    lock_owner = NULL,
    lock_expires_at = NULL,
    updated_at = NOW()
WHERE id = :id;
```

Mark dead-letter:

```sql
UPDATE scheduled_reminders
SET status = 'dead_letter',
    attempt_count = attempt_count + 1,
    last_error = :error,
    lock_owner = NULL,
    lock_expires_at = NULL,
    updated_at = NOW()
WHERE id = :id;
```

Recovery on boot (expired leases):

```sql
UPDATE scheduled_reminders
SET status = 'retry_wait',
    next_attempt_at = NOW(),
    lock_owner = NULL,
    lock_expires_at = NULL,
    updated_at = NOW()
WHERE status = 'processing'
  AND lock_expires_at < NOW();
```

EXPLAIN target for claim query:

```sql
EXPLAIN ANALYZE
SELECT id
FROM scheduled_reminders
WHERE status IN ('scheduled', 'retry_wait')
  AND COALESCE(next_attempt_at, due_at) <= NOW()
  AND (lock_expires_at IS NULL OR lock_expires_at < NOW())
ORDER BY due_at
LIMIT 100;
```

---

## Worker Loop Pseudocode

```python
while running:
    claimed = claim_due(batch_size=100)
    if not claimed:
        sleep(poll_interval)
        continue

    for reminder in claimed:
        try:
            event = orchestrator.dispatch_reminder(reminder)
            mark_dispatched(reminder.id)
        except RetryableError as exc:
            if reminder.attempt_count + 1 >= reminder.max_attempts:
                mark_dead_letter(reminder.id, str(exc))
            else:
                schedule_retry(reminder.id, next_retry_time(reminder.attempt_count + 1), str(exc))
        except Exception as exc:
            mark_dead_letter(reminder.id, f"permanent:{exc}")
```

---

## Run/Smoke Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
alembic upgrade head
./venv/bin/python -m app.workers.reminder_worker
```

Local concurrency test:

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/python -m app.workers.reminder_worker &
./venv/bin/python -m app.workers.reminder_worker &
```

---

## Claude Code Pitfalls / Clarifications

- Do not keep worker lock state only in memory; lock ownership must be persisted in DB.
- Avoid `SELECT ... LIMIT ...` then separate `UPDATE` without lock/CTE; that can double-claim.
- Always clear `lock_owner` and `lock_expires_at` on terminal state transitions.
- Keep poll interval low but non-zero to avoid hot-loop DB churn.
- Prefer fixed batch size + loop over loading all due reminders at once.

---

## Startup/Recovery

On worker boot:
- Reclaim reminders stuck in `processing` with expired lease.
- Move them to `retry_wait` and schedule immediate retry (`next_attempt_at = now()`).
- Emit boot recovery metrics.

---

## Concurrency Guarantees

- Multiple workers can run concurrently.
- No duplicate processing because of row-level lock + lease.
- At-least-once semantics; dedupe at `notification_events` and attempts layers.

---

## Success Criteria

- [ ] Two workers running in parallel do not process same reminder simultaneously.
- [ ] Crash during `processing` recovers after lease expiry.
- [ ] Retry/backoff states are persisted correctly.
- [ ] Max attempts transitions to `dead_letter`.
- [ ] Polling loop handles empty queue with low DB cost.
