# TICKET-HB-03: Heartbeat Watch Registry (Skill-Backed Alerts)

**Priority**: High
**Effort**: 5-8 hours
**Risk**: Medium-High (new stateful logic)
**Status**: Ready for Implementation
**Depends on**: `TICKET-01-heartbeat-service.md`, `TICKET-HB-02-heartbeat-skills-integration.md`

---

## Overview

Add a persistent watch registry so heartbeat can run user-defined recurring checks (for example, "RAM price below $120") with stateful alerting, cooldown, and skill hints.

This turns heartbeat from a static checklist into a configurable automation layer.

---

## Problem

- Current heartbeat checklist is static text and difficult to scale for many recurring checks.
- There is no durable state per watch (last seen value, last alerted time, status).
- Threshold crossings can spam notifications without cooldown/hysteresis.

---

## Goals

- Persist watch definitions in DB.
- Persist per-watch evaluation state.
- Execute enabled watches during heartbeat runs.
- Emit notifications only on actionable changes with cooldown controls.
- Allow optional skill binding per watch (for domain-specific workflows).

---

## Data Model

### `heartbeat_watches`

```sql
CREATE TABLE heartbeat_watches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id VARCHAR(255) NOT NULL,
    name VARCHAR(120) NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    watch_type VARCHAR(50) NOT NULL,  -- price_below, price_above, metric_drop_pct, custom
    schedule_slots TEXT[] NOT NULL DEFAULT ARRAY['09:00','12:00','17:00','21:00'],
    target JSONB NOT NULL,            -- URL/query/identifier payload
    threshold_numeric NUMERIC(14,4),
    threshold_text VARCHAR(255),
    currency VARCHAR(12),
    skill_name VARCHAR(120),          -- optional Skills V2 hint
    cooldown_minutes INTEGER NOT NULL DEFAULT 720,
    hysteresis_pct DOUBLE PRECISION NOT NULL DEFAULT 0,
    prompt_override TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_heartbeat_watches_user_enabled
    ON heartbeat_watches(user_id, enabled);
```

### `heartbeat_watch_state`

```sql
CREATE TABLE heartbeat_watch_state (
    watch_id UUID PRIMARY KEY REFERENCES heartbeat_watches(id) ON DELETE CASCADE,
    last_status VARCHAR(50),          -- ok, triggered, error, skipped_cooldown
    last_observed_numeric NUMERIC(14,4),
    last_observed_text TEXT,
    last_reason TEXT,
    last_evaluated_at TIMESTAMPTZ,
    last_triggered_at TIMESTAMPTZ,
    consecutive_errors INTEGER NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
```

### Optional but recommended: `heartbeat_watch_events`

```sql
CREATE TABLE heartbeat_watch_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    watch_id UUID NOT NULL REFERENCES heartbeat_watches(id) ON DELETE CASCADE,
    scheduled_date_et DATE NOT NULL,
    scheduled_time VARCHAR(10) NOT NULL,
    status VARCHAR(50) NOT NULL,      -- ok, triggered, error, skipped_cooldown
    observed_numeric NUMERIC(14,4),
    observed_text TEXT,
    reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_watch_slot UNIQUE (watch_id, scheduled_date_et, scheduled_time)
);
```

---

## Runtime Behavior

### 1) Watch loading

At each heartbeat run:

- Load enabled watches for `HEARTBEAT_USER_ID`.
- Filter by current slot in `schedule_slots`.

### 2) Watch execution contract

For each watch, execute check and normalize to:

```json
{
  "watch_id": "uuid",
  "status": "ok|triggered|error",
  "observed_numeric": 109.99,
  "observed_text": "Optional normalized value",
  "reason": "RAM dropped below threshold",
  "threshold": 120.0
}
```

Use `Decimal`/numeric-safe parsing for price and threshold comparisons.

### 3) Cooldown and hysteresis

- Skip new notification if `last_triggered_at + cooldown_minutes` not elapsed.
- For numeric thresholds, apply `hysteresis_pct` so noisy oscillation does not spam alerts.

### 4) Notification behavior

- On `triggered`, send at most one notification per watch per run.
- Include watch name + observed vs threshold in payload.
- Persist state update even if notification send fails.

### 5) Skill hint integration

- If `skill_name` is set, include it in heartbeat task text to influence Skills V2 selection.
- Skill hints are advisory; runtime safety allowlists still apply.

### 6) Evaluator architecture (required)

Implement a small evaluator registry instead of ad-hoc conditionals:

- `price_below`
- `price_above`
- `metric_drop_pct`
- `custom` (structured prompt path only, no dynamic code execution)

Each evaluator should return the normalized execution contract payload.

---

## Admin Endpoints

Add authenticated endpoints under `/api/admin/heartbeat/watches`:

- `GET /` list watches
- `POST /` create watch
- `PATCH /{watch_id}` update watch
- `DELETE /{watch_id}` delete watch
- `POST /{watch_id}/test` run one dry evaluation without notification send

All endpoints require existing admin auth dependency.

Input validation requirements:

- `schedule_slots` values must be subset of known slots (`09:00`, `12:00`, `17:00`, `21:00`) unless custom schedule support is explicitly added.
- `cooldown_minutes >= 0`
- `hysteresis_pct >= 0`
- `threshold_numeric` required for numeric watch types.

---

## Coding-agent tripwires (common failure modes)

1. **Do not type `user_id` as UUID**
   - Current app user IDs are string-based in core tables.
2. **Do not use floating-point math for currency thresholds**
   - Use decimal/numeric handling to avoid precision bugs.
3. **Do not allow one watch failure to fail the entire heartbeat slot**
   - Isolate per-watch errors and continue.
4. **Do not send repeated alerts without state checks**
   - Cooldown + hysteresis + last status transition are required.
5. **Do not use dynamic `eval`/code execution for `custom` watches**
   - Only structured model/tool evaluation with allowlists.
6. **Do not skip persistence on notification failure**
   - State/event records must still update for auditability.

---

## Acceptance Criteria

- [ ] Watch definitions and watch state persist in DB.
- [ ] Heartbeat evaluates matching watches for current slot.
- [ ] Cooldown and hysteresis prevent repeated alert spam.
- [ ] Triggered watches produce notifications with useful context.
- [ ] Skill hint field influences heartbeat skill selection but does not bypass tool safety.
- [ ] Admin CRUD + test endpoint works and is auth-protected.

---

## Required Tests

1. **Create/update/delete watch**
   - CRUD endpoints persist and return expected fields.
2. **Threshold trigger**
   - `price_below` watch triggers when value crosses threshold.
3. **Cooldown**
   - Second trigger within cooldown is suppressed.
4. **Hysteresis**
   - Value bouncing around threshold does not re-alert until hysteresis condition met.
5. **State persistence**
   - `last_observed_*`, `last_status`, `last_triggered_at` update correctly.
6. **Skill hint path**
   - Watch with `skill_name` changes selected skill set in heartbeat logs.

---

## Out of Scope

- End-user UI in desktop/iOS for managing watches.
- Complex rule DSL beyond the initial watch types.
