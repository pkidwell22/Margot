# TICKET-01: Reminder Data Model + Migrations

**Priority**: High  
**Effort**: 60 minutes  
**Risk**: Medium (new schema + indexes)  
**Status**: Ready for Implementation

---

## Overview

Create additive database schema for scheduled reminders, notification events, delivery attempts, and APNs device tokens.

---

## New Tables

### `scheduled_reminders`

Purpose: durable delayed reminders and worker claim/retry state.

Minimum columns:
- `id` UUID PK
- `user_id` VARCHAR(255) NOT NULL
- `conversation_id` UUID NULL
- `title` VARCHAR(255) NOT NULL
- `body` TEXT NOT NULL
- `due_at` TIMESTAMPTZ NOT NULL
- `status` VARCHAR(32) NOT NULL DEFAULT `scheduled`
- `idempotency_key` VARCHAR(255) NOT NULL
- `attempt_count` INT NOT NULL DEFAULT 0
- `max_attempts` INT NOT NULL DEFAULT 5
- `next_attempt_at` TIMESTAMPTZ NULL
- `lock_owner` VARCHAR(128) NULL
- `lock_expires_at` TIMESTAMPTZ NULL
- `last_error` TEXT NULL
- `metadata` JSONB NOT NULL DEFAULT '{}'
- `created_at`, `updated_at`, `completed_at`, `cancelled_at`

Indexes/constraints:
- Unique `(user_id, idempotency_key)`
- Index on `(status, due_at)` for due scans
- Partial index on `(status, next_attempt_at)` where `status = 'retry_wait'`
- Index on `lock_expires_at`

### `notification_events`

Purpose: logical notification event to unify WS/APNs fan-out.

Minimum columns:
- `id` UUID PK
- `user_id` VARCHAR(255) NOT NULL
- `reminder_id` UUID NULL FK -> `scheduled_reminders(id)`
- `conversation_id` UUID NULL
- `event_type` VARCHAR(32) NOT NULL
- `title` VARCHAR(255) NOT NULL
- `body` TEXT NOT NULL
- `payload` JSONB NOT NULL DEFAULT '{}'
- `dedupe_key` VARCHAR(255) NOT NULL UNIQUE
- `created_at` TIMESTAMPTZ NOT NULL DEFAULT `now()`

### `notification_delivery_attempts`

Purpose: per-channel delivery state and retries.

Minimum columns:
- `id` UUID PK
- `event_id` UUID NOT NULL FK -> `notification_events(id)`
- `channel` VARCHAR(16) NOT NULL (`ws`, `apns`)
- `device_token_id` UUID NULL FK -> `device_push_tokens(id)`
- `attempt_no` INT NOT NULL
- `status` VARCHAR(32) NOT NULL
- `provider_status_code` INT NULL
- `provider_response` JSONB NULL
- `error_code` VARCHAR(128) NULL
- `error_message` TEXT NULL
- `next_retry_at` TIMESTAMPTZ NULL
- `acked_at` TIMESTAMPTZ NULL
- `read_at` TIMESTAMPTZ NULL
- `created_at`, `updated_at`

Indexes/constraints:
- Unique `(event_id, channel, attempt_no, COALESCE(device_token_id::text, ''))`
- Index `(channel, status, next_retry_at)`
- Index `(event_id, channel)`

### `device_push_tokens`

Purpose: APNs device token lifecycle, invalidation, environment tracking.

Minimum columns:
- `id` UUID PK
- `user_id` VARCHAR(255) NOT NULL
- `platform` VARCHAR(16) NOT NULL DEFAULT `ios`
- `apns_environment` VARCHAR(16) NOT NULL (`sandbox`, `production`)
- `bundle_id` VARCHAR(255) NOT NULL
- `token_hash` VARCHAR(128) NOT NULL
- `token_encrypted` TEXT NOT NULL
- `is_active` BOOLEAN NOT NULL DEFAULT TRUE
- `last_seen_at` TIMESTAMPTZ NOT NULL DEFAULT `now()`
- `invalidated_at` TIMESTAMPTZ NULL
- `invalid_reason` VARCHAR(128) NULL
- `app_version`, `device_model`, `os_version` nullable
- `created_at`, `updated_at`

Indexes/constraints:
- Unique `(user_id, token_hash)`
- Partial index on active tokens by user

---

## Reminder Lifecycle States

- `scheduled`
- `processing`
- `retry_wait`
- `dispatched`
- `completed`
- `dead_letter`
- `cancelled`

Notes:
- `dispatched` means at least one channel accepted by transport/provider.
- `completed` is terminal after read/ack criteria, or after policy-defined success criteria.

---

## Migration Files

Add new Alembic revision after current head, for example:
- `margot-backend/alembic/versions/013_add_scheduled_reminder_and_apns_tables.py`

Implementation requirements:
- Add downgrade paths.
- Keep all changes additive.
- Ensure `pgcrypto` extension exists if `gen_random_uuid()` is used.

---

## SQL Snippets (Implementation-Ready)

Use these as reference shapes (adapt naming to project conventions):

```sql
-- Required extension for gen_random_uuid()
CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS scheduled_reminders (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    conversation_id UUID NULL,
    title VARCHAR(255) NOT NULL,
    body TEXT NOT NULL,
    due_at TIMESTAMPTZ NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'scheduled',
    idempotency_key VARCHAR(255) NOT NULL,
    attempt_count INT NOT NULL DEFAULT 0,
    max_attempts INT NOT NULL DEFAULT 5,
    next_attempt_at TIMESTAMPTZ NULL,
    lock_owner VARCHAR(128) NULL,
    lock_expires_at TIMESTAMPTZ NULL,
    last_error TEXT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ NULL,
    cancelled_at TIMESTAMPTZ NULL,
    UNIQUE (user_id, idempotency_key)
);

CREATE INDEX IF NOT EXISTS idx_sr_due_scan
  ON scheduled_reminders (status, due_at)
  WHERE status IN ('scheduled', 'retry_wait');

CREATE INDEX IF NOT EXISTS idx_sr_retry_scan
  ON scheduled_reminders (status, next_attempt_at)
  WHERE status = 'retry_wait';

CREATE INDEX IF NOT EXISTS idx_sr_lock_expiry
  ON scheduled_reminders (lock_expires_at)
  WHERE lock_expires_at IS NOT NULL;
```

```sql
CREATE TABLE IF NOT EXISTS notification_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    reminder_id UUID NULL REFERENCES scheduled_reminders(id) ON DELETE SET NULL,
    conversation_id UUID NULL,
    event_type VARCHAR(32) NOT NULL,
    title VARCHAR(255) NOT NULL,
    body TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    dedupe_key VARCHAR(255) NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS device_push_tokens (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    platform VARCHAR(16) NOT NULL DEFAULT 'ios',
    apns_environment VARCHAR(16) NOT NULL,
    bundle_id VARCHAR(255) NOT NULL,
    token_hash VARCHAR(128) NOT NULL,
    token_encrypted TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    invalidated_at TIMESTAMPTZ NULL,
    invalid_reason VARCHAR(128) NULL,
    app_version VARCHAR(50) NULL,
    device_model VARCHAR(100) NULL,
    os_version VARCHAR(50) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, token_hash)
);

CREATE INDEX IF NOT EXISTS idx_dpt_user_active
  ON device_push_tokens (user_id, last_seen_at DESC)
  WHERE is_active = TRUE;

CREATE TABLE IF NOT EXISTS notification_delivery_attempts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    event_id UUID NOT NULL REFERENCES notification_events(id) ON DELETE CASCADE,
    channel VARCHAR(16) NOT NULL,
    device_token_id UUID NULL REFERENCES device_push_tokens(id) ON DELETE SET NULL,
    attempt_no INT NOT NULL,
    status VARCHAR(32) NOT NULL,
    provider_status_code INT NULL,
    provider_response JSONB NULL,
    error_code VARCHAR(128) NULL,
    error_message TEXT NULL,
    next_retry_at TIMESTAMPTZ NULL,
    acked_at TIMESTAMPTZ NULL,
    read_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- NOTE: nullable device_token_id requires expression index for strict dedupe.
CREATE UNIQUE INDEX IF NOT EXISTS uq_nda_event_channel_attempt_device
  ON notification_delivery_attempts (
    event_id,
    channel,
    attempt_no,
    COALESCE(device_token_id::text, '00000000-0000-0000-0000-000000000000')
  );

CREATE INDEX IF NOT EXISTS idx_nda_retry_scan
  ON notification_delivery_attempts (channel, status, next_retry_at);

CREATE INDEX IF NOT EXISTS idx_nda_event_channel
  ON notification_delivery_attempts (event_id, channel);
```

---

## EXPLAIN Verification Targets

Run these after migration to ensure index usage:

```sql
EXPLAIN ANALYZE
SELECT id
FROM scheduled_reminders
WHERE status IN ('scheduled', 'retry_wait')
  AND COALESCE(next_attempt_at, due_at) <= NOW()
ORDER BY due_at
LIMIT 100;
```

```sql
EXPLAIN ANALYZE
SELECT id
FROM notification_delivery_attempts
WHERE channel = 'apns'
  AND status = 'retryable_failure'
  AND next_retry_at <= NOW()
ORDER BY next_retry_at
LIMIT 100;
```

Expected outcome:
- Uses `idx_sr_due_scan`/`idx_sr_retry_scan` and `idx_nda_retry_scan`.
- Avoids full-table seq scans under expected workload.

---

## API Contract (Data Model Consumers)

Reminder creation response target:

```json
{
  "success": true,
  "reminder_id": "1e6a8f2f-37b8-44d2-9d89-ef3a79f70395",
  "status": "scheduled",
  "due_at": "2026-02-12T15:20:00Z",
  "idempotency_key": "reminder:c1d707fd:conv123:2026-02-12T15:20:00Z:followup"
}
```

---

## Claude Code Pitfalls / Clarifications

- Keep `conversation_id` nullable; some reminders will be standalone and not tied to existing thread.
- Use UTC (`TIMESTAMPTZ`) consistently; do not store local timezone offsets as text.
- Do not over-normalize early (e.g., splitting titles/bodies into separate content table) - keep migration small and safe.
- `notification_delivery_attempts` should track channel-specific outcomes; do not collapse into a single reminder status field.
- Add constraints/indexes in same migration to avoid deploying slow scans between migrations.

---

## Success Criteria

- [ ] Migration upgrades cleanly on existing DB.
- [ ] Downgrade works.
- [ ] Due-scan and retry queries use indexes (verify with `EXPLAIN`).
- [ ] Unique constraints enforce idempotency as designed.
- [ ] SQL snippets above can be executed with minor naming adjustments only.
