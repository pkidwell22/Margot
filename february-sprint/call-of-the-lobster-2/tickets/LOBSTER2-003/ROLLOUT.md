# LOBSTER2-003 Rollout

## Feature flag

- `skills_policy_mode` (`monitor` first, `enforce` later).

## Enablement sequence

1. Deploy in `monitor` mode to staging and production canary.
2. Clean up high-frequency violations caused by metadata gaps.
3. Enable `enforce` for canary users, then target domains.

## Monitoring

- Violation rate by `skill_name` and `tool_name`.
- Enforcement block count by domain and runtime.

## Rollback

- Revert to `monitor` mode without redeploying code.
- Preserve violation logs for postmortem and metadata fixes.
