# LOBSTER2-001 Test Plan

## Unit tests

- Extend `margot-backend/tests/test_skills_manager.py` with normalized inventory schema assertions.
- Add generated skill merge tests in `margot-backend/tests/test_skills_api.py`.

## Integration tests

- Extend `margot-backend/tests/integration/test_skills_integration.py` to verify coordinator and browser observe the same inventory set.
- Add compatibility case for `enable_skills_v2=false` to confirm legacy behavior remains intact.

## Eval checks

- Run smoke inventory diff: coordinator inventory vs browser inventory is empty for shared skill names.

## Exit criteria

- All target tests pass locally.
- No inventory drift for shared skills in a cold-start run.
