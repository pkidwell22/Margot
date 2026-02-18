# LOBSTER2-012 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-012-rollout-telemetry-and-runbook`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Add rollout flags in config and startup logging for active mode visibility.
2. Add telemetry emission at key points: failure classification, recovery attempts, candidate decisions, eval gate outcomes.
3. Implement scorecard generator script from latest eval and gate artifacts.
4. Write runbook with triage flow by blocker class and rollback procedure.
5. Validate operator drill with staged flag enable/disable.

## Risk and rollback

- Risk: telemetry cardinality explosion from unbounded tags.
- Risk: stale runbook steps after late sprint changes.
- Rollback: disable new flags and use previous baseline modes; keep telemetry in observe-only mode until corrected.
