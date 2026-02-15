# TICKET-12: Rollout, Backward Compatibility, Migration

**Priority**: High  
**Effort**: 60 minutes  
**Risk**: Low-Medium (release coordination)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-01 through TICKET-11

---

## Overview

Roll out scheduler + APNs in phases with feature flags, preserving existing WS behavior and allowing fast rollback.

---

## Feature Flags

Add runtime flags:
- `REMINDERS_SCHEDULER_ENABLED`
- `NOTIFICATION_ORCHESTRATOR_ENABLED`
- `APNS_ENABLED`
- `APNS_FALLBACK_ON_WS_UNACK`
- `DUAL_SEND_CRITICAL_ENABLED`

Recommended defaults at deploy:
- Scheduler/orchestrator disabled by default in production first deploy.
- APNs disabled until token coverage baseline is measured.

---

## Phased Rollout Plan

Phase 1: Schema only
- deploy migrations, no behavior change.

Phase 2: Scheduler + WS-only dispatch
- enable reminder worker and due execution.

Phase 3: APNs token APIs + iOS token sync
- collect token coverage before APNs send enablement.

Phase 4: APNs for internal cohort
- enable fallback matrix for small user cohort.

Phase 5: General availability
- increase rollout percentage while monitoring lag, duplicates, dead-letter rates.

Rollout gates per phase:
- Phase 2 gate: due lag p95 < 10s, duplicate complaints = 0
- Phase 3 gate: active token coverage > 70% of daily active iOS users
- Phase 4 gate: APNs permanent failure rate < 2%
- Phase 5 gate: dead-letter ratio < 1%

---

## Backward Compatibility

- WS payload remains additive; old clients ignore unknown fields.
- Existing `send_notification` continues to work.
- If APNs disabled, system still behaves as WS-only path.

---

## Migration Strategy

- No destructive migration of existing notification rows.
- Legacy rows remain readable; new reminder/event model handles new traffic.
- Optional backfill job only if historical analytics needed.

Optional backfill SQL skeleton (analytics-only):

```sql
INSERT INTO notification_events (id, user_id, event_type, title, body, payload, dedupe_key, created_at)
SELECT gen_random_uuid(),
       nq.user_id,
       'legacy_queue_backfill',
       nq.title,
       nq.body,
       COALESCE(nq.metadata, '{}'::jsonb),
       'legacy:' || nq.id::text,
       nq.created_at
FROM notification_queue nq
WHERE nq.created_at >= NOW() - INTERVAL '30 days'
ON CONFLICT (dedupe_key) DO NOTHING;
```

---

## Rollback Plan

- Disable flags in reverse order: APNs -> orchestrator fallback -> scheduler.
- Keep schema in place (safe additive rollback at feature layer).
- If critical issue, route all sends to current WS-only behavior.

Emergency rollback sequence:
1. disable APNs flags
2. disable fallback logic
3. disable scheduler dispatch loop
4. keep reminder creation enabled only if business accepts delayed execution pause
5. communicate incident + manual replay plan

---

## Release Checklist

- [ ] Migration reviewed and applied in staging.
- [ ] Feature flags present in config and environment.
- [ ] On-call runbooks linked in release notes.
- [ ] APNs credentials validated in staging env.
- [ ] Rollback plan tested once in staging.
- [ ] Product/comms aware of behavior changes.

---

## Post-Deploy Verification Commands

```bash
cd /Users/user/Projects/Margot/margot/margot-backend
alembic current
./venv/bin/pytest tests/test_chat_integration.py -q
```

Operational SQL spot checks:

```sql
SELECT COUNT(*) FROM scheduled_reminders WHERE created_at > NOW() - INTERVAL '1 hour';
SELECT channel, status, COUNT(*) FROM notification_delivery_attempts WHERE created_at > NOW() - INTERVAL '1 hour' GROUP BY channel, status;
```

---

## Claude Code Pitfalls / Clarifications

- Do not couple schema migration with full behavior enablement; keep behavior flag-controlled.
- Avoid removing legacy WS fields during rollout; old clients may still depend on them.
- Validate token coverage before enabling APNs fallback globally, otherwise reminders may appear dropped when WS is unavailable.

---

## Success Criteria

- [ ] Rollout can be advanced/reversed using flags only.
- [ ] No downtime required for migration.
- [ ] Older clients continue functioning during rollout.
- [ ] Operational SLOs stable before 100% rollout.
