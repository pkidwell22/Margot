# LOBSTER2-006 Rollout

## Feature flags

- Candidate builder runs under `ENABLE_BROWSER_SELF_HEALING` in shadow mode only.

## Enablement sequence

1. Enable in staging with quarantine-only output.
2. Confirm candidate generation quality using Pack D fixtures.
3. Keep production in shadow until validation gate from ticket 007 is live.

## Monitoring

- Candidate generation success/failure rate by failure code.
- Invalid candidate rejection reasons from validator.

## Rollback

- Disable candidate generation flag and stop writing `.candidates` artifacts.
- Preserve existing traces for manual debugging.
