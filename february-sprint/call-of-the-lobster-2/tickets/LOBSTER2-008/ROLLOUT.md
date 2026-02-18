# LOBSTER2-008 Rollout

## Feature flag

- `ENABLE_UPWORK_ADAPTER` (default: off).

## Enablement sequence

1. Enable in staging with controlled Upwork test profiles only.
2. Validate Pack B and LinkedIn regression metrics.
3. Enable canary domain rollout after two consecutive green runs.

## Monitoring

- Upwork checkpoint completion rates.
- Blocker taxonomy histogram for Upwork-only runs.

## Rollback

- Disable `ENABLE_UPWORK_ADAPTER` and route Upwork tasks back to generic loop.
- Keep taxonomy logging to preserve failure visibility.
