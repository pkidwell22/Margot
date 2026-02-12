# TICKET-10: Reliability, Observability, Security Hardening

**Priority**: High  
**Effort**: 75 minutes  
**Risk**: Medium (operational correctness)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-04, TICKET-05, TICKET-06

---

## Overview

Add production-grade metrics, logs, alerts, and security controls for scheduler + APNs pipeline.

---

## Metrics

Add counters/histograms/gauges:
- `reminder_scheduled_total`
- `reminder_due_total`
- `reminder_dispatch_success_total`
- `reminder_dispatch_dead_letter_total`
- `reminder_due_lag_seconds` (histogram)
- `notification_attempt_total{channel,status}`
- `notification_retry_total{channel,reason}`
- `queue_depth{state}`

Metric semantics:
- increment `reminder_due_total` when reminder becomes eligible for claim (not when created).
- increment `notification_attempt_total` for every channel attempt record.
- track `reminder_due_lag_seconds = now - due_at` at claim time.

---

## Logging and Traceability

- Correlation IDs: always include `event_id` and `reminder_id`.
- Structured logs for each state transition.
- Mask APNs token values and auth materials.

Recommended structured log fields:
- `event`: state transition name
- `reminder_id`, `event_id`, `attempt_id`
- `channel`
- `status_from`, `status_to`
- `worker_id`
- `latency_ms`
- `error_code`

---

## Alerts

- due lag p95 above threshold (e.g., >30s for 10m)
- dead-letter rate above threshold
- APNs permanent failure spike
- retry backlog growth

Suggested alert thresholds (initial):
- `reminder_due_lag_seconds` p95 > 30s for 10m
- dead-letter ratio > 1% over 15m
- APNs permanent failures > 20 in 10m for same app build
- retry queue depth > 1000 for 15m

---

## Security Notes

- APNs `.p8` key stored in secrets manager, not in repo.
- least-privilege access for secret retrieval.
- token encryption at rest; hash for lookup.
- prevent PII leakage in payload logs.

Hard requirements:
- APNs key file path must come from env/secret store and never be committed.
- rotate APNs key on a schedule and document runbook.
- redact notification body from error logs when possible for privacy.

---

## Operational Runbook Stubs

Required runbooks to include in implementation PR:
1. APNs auth failure (`InvalidProviderToken`) incident response.
2. Dead-letter replay procedure.
3. Token invalidation spike triage.
4. Safe feature-flag rollback steps.

---

## Validation Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
./venv/bin/pytest tests -k "notification or reminder" -q
```

DB inspection examples:

```sql
SELECT status, COUNT(*) FROM scheduled_reminders GROUP BY status;
SELECT channel, status, COUNT(*) FROM notification_delivery_attempts GROUP BY channel, status;
```

---

## Claude Code Pitfalls / Clarifications

- Avoid high-cardinality metric labels (do not label by `user_id` or full token hash).
- Don't log full APNs provider response blindly; sanitize before persistence/logging.
- Keep retry reason taxonomy finite (`timeout`, `provider_429`, `provider_5xx`, etc.) for clean dashboards.

---

## Success Criteria

- [ ] Key scheduler and delivery metrics emitted.
- [ ] Alert rules defined and tested with synthetic failures.
- [ ] Logs allow full event lifecycle tracing from schedule to read.
- [ ] Secret handling passes internal review.
