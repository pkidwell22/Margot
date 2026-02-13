# TICKET-HB-04: Heartbeat Verification Harness and Ops Controls

**Priority**: Medium-High
**Effort**: 3-4 hours
**Risk**: Low-Medium
**Status**: Ready for Implementation
**Depends on**: `TICKET-01-heartbeat-service.md`, `TICKET-HB-02-heartbeat-skills-integration.md`, `TICKET-HB-03-heartbeat-watch-registry.md`

---

## Overview

Add deterministic verification tools and operational controls so heartbeat changes can be validated quickly and safely before production rollout.

This ticket exists to prevent coding-agent drift and to make Go/No-Go decisions objective.

---

## Goals

- Provide a repeatable dry-run path for heartbeat execution.
- Add machine-checkable release gates.
- Improve observability and failure triage.

---

## Implementation

### 1) Dry-run endpoint

Add authenticated endpoint:

- `POST /api/admin/heartbeat/dry-run`

Request payload (example):

```json
{
  "simulate_time_et": "2026-02-15T09:00:00-05:00",
  "slot": "09:00",
  "watch_ids": ["optional-watch-id"],
  "allow_notifications": false
}
```

Rules:

- Uses same execution stack as real heartbeat.
- Does not create duplicate slot claims for current day real runs.
- `allow_notifications=false` must block `send_notification` and return mocked result.
- Dry-run must be side-effect safe by default:
  - No writes to `heartbeat_log` production slot rows
  - No writes to `conversations`/`messages`
  - No external writes (notifications, file mutations, destructive tools)

Recommended implementation:

- Add a `mode="dry_run"` execution flag in heartbeat runtime.
- Route logging to explicit dry-run event rows (or in-memory response payload) separate from production slot claims.

### 2) Structured health checks

Enhance status response with:

- `last_success_at`
- `consecutive_failures`
- `timeouts_last_24h`
- `notifications_last_24h`
- `stale_running_count`

### 3) Metrics and alerts contract

Emit or log-count these metrics at minimum:

- `heartbeat_executed_total`
- `heartbeat_error_total`
- `heartbeat_timeout_total`
- `heartbeat_watch_trigger_total`
- `heartbeat_notification_sent_total`
- `heartbeat_duration_ms`

Define alert thresholds:

- 2+ consecutive `error|timeout`
- no `ok|notified` in 24h
- notification surge > configured threshold

### 4) Runbook

Add/extend ops doc with:

- How to disable heartbeat quickly
- How to inspect stale claims and force recovery
- How to run dry-run checks before deploy
- How to interpret status/metrics during incidents

Include copy/paste SQL snippets for:

- listing stale `running` rows
- forcing stale rows to `timeout`
- checking last successful slot/day
- checking watch trigger frequency in last 24h

---

## Go/No-Go Gates

All must pass before enabling in production:

1. Exactly-once concurrent claim test
2. Timeout + scheduler survival test
3. Skill loading + `read_skill` validation test
4. Watch threshold + cooldown/hysteresis test
5. Redaction test (no raw PII in persisted log fields)
6. Admin auth test (unauthenticated requests rejected)
7. Dry-run parity test (dry-run mirrors real execution decisions)

8. Side-effect safety test (dry-run produces no external mutations)

---

## Coding-agent tripwires (common failure modes)

1. **Do not implement dry-run as a normal run with just "no notifications"**
   - It must avoid slot claims and external write side effects by default.
2. **Do not hide status query failures silently**
   - Log warning/error with enough context for incident triage.
3. **Do not add a second auth mechanism**
   - Reuse existing admin key dependency path for all heartbeat admin endpoints.
4. **Do not make release gates manual-only prose**
   - Add executable commands/tests for each gate.
5. **Do not ship without 24h health signals**
   - `last_success_at`, `consecutive_failures`, and timeout counts are required.

---

## Acceptance Criteria

- [ ] Dry-run endpoint exists, authenticated, and safe by default (`allow_notifications=false`).
- [ ] Status endpoint exposes operational health fields.
- [ ] Metrics and alert conditions are implemented/documented.
- [ ] Runbook includes disable/recover/verify procedures.
- [ ] Go/No-Go gate checklist is executable in staging.

---

## Out of Scope

- Full dashboard implementation.
- Pager/on-call integrations beyond threshold definitions.
