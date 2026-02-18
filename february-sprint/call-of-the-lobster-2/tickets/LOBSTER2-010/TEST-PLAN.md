# LOBSTER2-010 Test Plan

## Unit tests

- Test metric aggregators and report schema validation.
- Test pack gate assertions with synthetic pass/fail payloads.

## Integration tests

- Run eval CLI against fixture scenarios and verify artifact output structure.
- Validate stage gate 1/2 and production gate logic.

## Eval checks

- This ticket produces the eval checks consumed by tickets 011 and 012.

## Exit criteria

- `python scripts/run_lobster2_evals.py --stage-gate stage2` produces deterministic verdict and artifact.
- Report matches required sections in `LOBSTER2-EVALS.md`.
