# LOBSTER2-007 Rollout

## Feature flags

- Validation runs in shadow by default.
- Promotion requires explicit `ENABLE_BROWSER_SELF_HEALING` promotion sub-flag.

## Enablement sequence

1. Stage with validation + replay only (no promotion).
2. Review decision quality for at least one day of failures.
3. Enable promotion for canary domains only.

## Monitoring

- Validation pass rate.
- Promotion precision and post-promotion regression count.

## Rollback

- Disable promotion flag and revert candidates to quarantine-only mode.
- Invalidate newly promoted skill modules from runtime cache.
