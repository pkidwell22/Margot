# LOBSTER2-012 Test Plan

## Unit tests

- Validate flag parsing defaults and startup status log formatting.
- Validate scorecard aggregation from eval/gate artifact fixtures.

## Integration tests

- Run staged rollout drill in staging: toggle flags and verify expected behavior changes.
- Verify telemetry payloads include required dimensions for failed and recovered runs.

## Eval checks

- Scorecard output must align with latest successful gate results.

## Exit criteria

- Operator runbook steps are validated by a dry-run incident drill.
- Rollback path tested and documented.
