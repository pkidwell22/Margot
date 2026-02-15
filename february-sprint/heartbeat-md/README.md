# Heartbeat Planning Directory

## Implementation Tickets (in order)

1. `TICKET-01-heartbeat-service.md`
   - Core scheduler, exactly-once slot claim, timeout/safety controls, admin status.
2. `TICKET-HB-02-heartbeat-skills-integration.md`
   - Skills V2 integration (`prepare_skills_for_request`, `read_skill`) in heartbeat runs.
3. `TICKET-HB-03-heartbeat-watch-registry.md`
   - Persistent watch definitions/state (for checks like price-below thresholds).
4. `TICKET-HB-04-heartbeat-verification-and-ops.md`
   - Dry-run harness, metrics/alerts contract, runbook, go/no-go gates.

## Archived

- `TICKET-01-heartbeat-service-draft.md` (historical draft, do not implement)

## Cross-ticket gates

- Shared coordinator runtime, non-streaming, no conversation persistence side effects.
- DB-backed exactly-once slot claiming tested under concurrency.
- Heartbeat tool safety allowlist enforced (skills cannot widen permissions).
- Timeout/rate-limit/redaction/retention requirements covered by acceptance tests.

## Coding-Agent Rule

Before coding each ticket, read its `Coding-agent tripwires`/`Known Runtime Tripwires` section first and implement those constraints explicitly. Do not infer behavior from adjacent systems when the ticket defines stricter heartbeat behavior.
