# LOBSTER2-011 Test Plan

## Unit tests

- Add gate-rule parser tests for each stage config.
- Add exit-code tests for pass/fail report fixtures.

## Integration tests

- Run gate command against synthetic failing report and verify non-zero exit.
- Run gate command against passing report and verify zero exit.

## Eval checks

- Validate stage mappings against release gate definitions from `LOBSTER2-EVALS.md`.

## Exit criteria

- Gate behavior deterministic for fixture reports.
- CI can consume gate output without manual parsing.
