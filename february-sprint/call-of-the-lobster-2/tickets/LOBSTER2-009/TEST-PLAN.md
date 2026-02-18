# LOBSTER2-009 Test Plan

## Unit tests

- Test recovery state machine transitions for success, candidate reject, and retry exhaustion.
- Test stop-reason formatting and user-safe message generation.

## Integration tests

- Trigger synthetic failure trace and verify full orchestrator path executes automatically.
- Verify budget stop at configured attempt limit.

## Eval checks

- Pack D uses recovery pipeline as execution path and validates end-to-end behavior.

## Exit criteria

- Recovery loop deterministic for fixed fixture inputs.
- No infinite-loop behavior in failure scenarios.
