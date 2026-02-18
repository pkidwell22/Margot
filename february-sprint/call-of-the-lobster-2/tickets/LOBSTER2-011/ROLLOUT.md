# LOBSTER2-011 Rollout

## Rollout mode

- Phase 1: advisory (report only).
- Phase 2: blocking on pre-release branch and canary merge path.

## Enablement sequence

1. Enable advisory mode for one day to baseline noise.
2. Turn on blocking mode for stage gate 1 and stage gate 2.
3. Enforce production gate for release candidates.

## Monitoring

- Gate pass/fail trend and top failed checks.

## Rollback

- Switch CI job to advisory mode while keeping artifact generation.
