# LOBSTER2-011: CI/Pre-Release Quality Gates

Time estimate (aggressive): 4 hours

## Problem statement

Even with eval harness, there is no enforced gate that blocks merges/releases when reliability thresholds are not met.

## Scope

- Add gate runner that consumes LOBSTER2 eval report and enforces stage/prod thresholds.
- Return non-zero exit on gate failure for CI/pre-release usage.
- Emit concise gate summary with failed metrics and deltas.

## Non-goals

- No new scenario definitions (ticket 010 owns scenarios).
- No operational rollout logic (ticket 012).
- No browser runtime feature changes.

## Dependencies

- Upstream: LOBSTER2-010.
- Downstream: LOBSTER2-012.

## Files/modules likely touched (exact paths)

- `margot-backend/scripts/run_lobster2_gates.py`
- `margot-backend/tests/evals/lobster2/assertions.py`
- `margot-backend/tests/evals/lobster2/gates.json`
- `margot-backend/README.md`
- `.github/workflows/lobster2-gates.yml`

## Data/contracts/events affected

- Gate config contract by stage: `stage1`, `stage2`, `production` thresholds.
- Gate output contract: `{stage, passed, failed_checks[], report_path}`.
- Event: `lobster2.gate.evaluated`.

## Acceptance criteria (pass/fail)

- Pass: gate command fails fast with clear metric-level reasons when below threshold.
- Pass: stage gate mappings exactly reflect `LOBSTER2-EVALS.md` release gates.
- Pass: successful gate returns machine-readable pass summary and zero exit code.
- Fail: below-threshold eval reports still exit zero.
