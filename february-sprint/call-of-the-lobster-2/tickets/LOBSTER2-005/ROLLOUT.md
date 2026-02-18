# LOBSTER2-005 Rollout

## Feature flags

- Controlled by `ENABLE_BROWSER_SELF_HEALING` plus trace retention config.

## Enablement sequence

1. Turn on trace persistence in staging only.
2. Verify storage volume and redaction correctness.
3. Enable in canary once replay tooling is validated.

## Monitoring

- Trace write success/failure counts.
- Average trace size and total retained traces.

## Rollback

- Disable trace persistence and keep taxonomy-only output.
- Run cleanup script to remove newly written traces if needed.
