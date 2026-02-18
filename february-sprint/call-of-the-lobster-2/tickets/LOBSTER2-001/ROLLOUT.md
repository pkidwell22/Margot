# LOBSTER2-001 Rollout

## Feature flag

- `ENABLE_UNIFIED_SKILL_RUNTIME` (default: off).

## Enablement sequence

1. Enable in local dev and compare inventory outputs.
2. Enable in staging for browser + coordinator traffic.
3. Promote to canary users only after selector parity checks pass.

## Monitoring

- Track `skills.inventory.refreshed` source counts.
- Alert if static skills or generated skills count drops unexpectedly after refresh.

## Rollback

- Toggle `ENABLE_UNIFIED_SKILL_RUNTIME=false` and restart backend.
- Re-run inventory parity smoke test to verify legacy behavior restored.
