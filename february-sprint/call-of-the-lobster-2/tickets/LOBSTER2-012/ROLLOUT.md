# LOBSTER2-012 Rollout

## Staged rollout

1. Staging: enable all three LOBSTER2 flags and run full stage gate suite.
2. Canary: enable for limited supported domains/users.
3. Full: enable globally only after two consecutive green production-gate runs.

## Operational checks

- Verify blocker telemetry dashboard updates in near real time.
- Verify scorecard generation after each gate run.

## Rollback triggers

- Supported-domain success drops below 95%.
- Graceful failure rate drops below 99%.
- LinkedIn regression exceeds allowed delta.

## Rollback actions

- Disable `ENABLE_BROWSER_SELF_HEALING` first.
- Disable `ENABLE_UPWORK_ADAPTER` if Pack B quality regresses.
- Disable `ENABLE_UNIFIED_SKILL_RUNTIME` if selector parity regressions appear.
