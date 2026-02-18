# LOBSTER2-007 Test Plan

## Unit tests

- Validate status transitions and promotion eligibility checks.
- Test decision rationale generation for pass/fail replay outcomes.

## Integration tests

- Execute shadow replay against a deterministic failing fixture and assert candidate remains quarantined when no improvement.
- Execute improved candidate fixture and assert promotion is allowed only under flag.

## Eval checks

- Pack D promotion precision threshold (`>=90%`) uses persisted decision records.

## Exit criteria

- Decision record exists for 100% of validation attempts.
- No live registry update occurs on failed candidate replay.
