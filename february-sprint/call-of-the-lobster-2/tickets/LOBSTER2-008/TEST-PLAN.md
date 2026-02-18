# LOBSTER2-008 Test Plan

## Unit tests

- Add adapter state transition tests for all six checkpoints.
- Add selector fallback tests for primary and secondary locators.

## Integration tests

- Run controlled Upwork happy-path simulation and assert checkpoint order.
- Add blocker-path tests (auth wall, captcha, validation errors) and verify taxonomy outputs.

## Eval checks

- Pack B scenarios must meet success and blocker-output gates.
- Pack A LinkedIn regression must remain green.

## Exit criteria

- Happy path pass rate >= 90% in staging pack.
- All failure runs include explicit blocker taxonomy.
