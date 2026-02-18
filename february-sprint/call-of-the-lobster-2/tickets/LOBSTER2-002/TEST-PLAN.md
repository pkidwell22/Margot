# LOBSTER2-002 Test Plan

## Unit tests

- Add parity assertions to `margot-backend/tests/test_skills_selector.py` for shared task/url inputs.
- Add browser selection unit coverage in `margot-backend/tests/test_ralph_loop.py` for initialization and re-eval paths.

## Integration tests

- Extend `margot-backend/tests/integration/test_skills_integration.py` to compare coordinator and browser outputs for LinkedIn and unknown-domain cases.

## Eval checks

- In eval dry-run, capture selector outputs from both runtimes and assert same selected names and order.

## Exit criteria

- Deterministic parity checks pass across at least 10 representative scenarios.
- No regression in existing LinkedIn skill selection tests.
