# LOBSTER2-003 Test Plan

## Unit tests

- Add policy-mode tests for `_check_tool_allowed` and shared policy checker logic.
- Verify monitor vs enforce behavior branches with table-driven cases.

## Integration tests

- Simulate a skill that allows only `browser_click`; attempt `browser_type` and assert expected behavior by mode.

## Eval checks

- Include policy violation scenarios in eval harness with expected blocker metadata.

## Exit criteria

- All policy-mode tests pass.
- Violation events include required fields in both runtimes.
