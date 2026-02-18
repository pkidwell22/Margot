# LOBSTER2-009 Rollout

## Feature flag

- Recovery orchestration controlled under `ENABLE_BROWSER_SELF_HEALING`.

## Enablement sequence

1. Enable shadow mode: run recovery but do not alter live behavior.
2. Validate latency overhead and decision quality.
3. Enable active recovery for canary domains.

## Monitoring

- Recovery attempt count per run.
- Recovery success rate and average added latency.

## Rollback

- Disable active recovery mode and return to direct fail-fast behavior.
- Preserve recovery records for analysis.
