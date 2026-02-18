# LOBSTER2-006 Test Plan

## Unit tests

- Add transformer tests: trace input -> deterministic candidate prompt sections.
- Extend validator tests for candidate metadata required keys.

## Integration tests

- Run one end-to-end trace -> candidate package flow in isolated temp directory.
- Verify candidate is quarantined and absent from `get_tool_definitions()` output.

## Eval checks

- Pack D candidate-generation step succeeds for at least 80% of supported failure classes.

## Exit criteria

- Candidate package creation is deterministic for fixed trace fixture.
- All generated candidates include provenance metadata.
