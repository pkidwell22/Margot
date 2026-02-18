# LOBSTER2-010 Implementation

## Authoritative spec

- Source of truth: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#lobster2-010-eval-harness-and-scenario-packs`.
- Cross-ticket autonomy requirements also apply: `../../LOBSTER2-IMPLEMENTATION-CONTRACT.md#8-autonomy-uplift-integrated-into-existing-lobster2-tickets`.
- If this file conflicts with the contract, follow the contract.

## Build plan

1. Create eval scenario definitions for Pack A/B/C/D with deterministic fixtures.
2. Implement runner that executes scenarios, aggregates metrics, and writes report JSON.
3. Add assertions module encoding stage/prod threshold logic from `LOBSTER2-EVALS.md`.
4. Add CLI script (`run_lobster2_evals.py`) with `--stage-gate` option.
5. Add artifact retention and summary printout for local and CI usage.

## Risk and rollback

- Risk: flaky browser scenarios make gate signals noisy.
- Risk: fixture drift from real flows creates false confidence.
- Rollback: keep harness in report-only mode while stabilizing fixtures and scenario determinism.
