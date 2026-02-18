# LOBSTER2-010 Rollout

## Rollout mode

- Start as local/staging quality signal before hard CI enforcement.

## Enablement sequence

1. Validate harness output in dev on fixture data.
2. Run nightly staging evals and capture trendline artifacts.
3. Promote to pre-release mandatory check after variance stabilizes.

## Monitoring

- Eval run duration and failure reasons.
- Pack-level pass rates over time.

## Rollback

- Revert to report-only mode if scenario flakiness exceeds tolerance.
- Keep artifact generation to preserve historical comparisons.
