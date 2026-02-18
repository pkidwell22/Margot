# LOBSTER2-002 Rollout

## Feature flags

- Uses `ENABLE_UNIFIED_SKILL_RUNTIME` from ticket 001.

## Enablement sequence

1. Run parity checks locally with flag on.
2. Enable in staging and log selector outputs for coordinator + browser in shadow mode.
3. Promote after 24h with no parity drift alerts.

## Monitoring

- `skills.selection.executed` event by runtime.
- Drift alert when same scenario hash returns different selected skill names.

## Rollback

- Disable `ENABLE_UNIFIED_SKILL_RUNTIME` and redeploy.
- Revert browser runtime to legacy selection path while preserving inventory unification.
