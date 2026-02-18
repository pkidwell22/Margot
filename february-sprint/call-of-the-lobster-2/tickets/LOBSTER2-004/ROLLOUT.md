# LOBSTER2-004 Rollout

## Feature flag

- `ENABLE_BROWSER_SELF_HEALING` enables strict taxonomy output and recovery compatibility.

## Enablement sequence

1. Enable in staging with shadow logging only.
2. Confirm classifier hit-rate on known blockers before exposing to users.
3. Enable user-facing taxonomy payloads for canary.

## Monitoring

- Histogram of `browser.failure.classified.code`.
- Alert on `unknown` or empty code occurrences.

## Rollback

- Disable `ENABLE_BROWSER_SELF_HEALING` and revert to legacy failure payload while keeping classifier logs for debugging.
