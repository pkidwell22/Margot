# LOBSTER2-010: Eval Harness and Scenario Packs

Time estimate (aggressive): 7 hours

## Problem statement

Reliability is measured ad hoc. There is no single repeatable command that runs LinkedIn regression, Upwork scenarios, unknown-domain graceful failure checks, and self-healing validation with gate-ready metrics.

## Scope

- Build eval harness with scenario packs A/B/C/D from `LOBSTER2-EVALS.md`.
- Emit machine-readable report with pass/fail verdict and core metrics.
- Store run artifacts for trend comparisons.

## Non-goals

- No CI enforcement wiring (ticket 011).
- No production rollout decisions (ticket 012).
- No browser core algorithm changes.

## Dependencies

- Upstream: LOBSTER2-004, LOBSTER2-008, LOBSTER2-009.
- Downstream: LOBSTER2-011, LOBSTER2-012.

## Files/modules likely touched (exact paths)

- `margot-backend/tests/evals/lobster2/runner.py`
- `margot-backend/tests/evals/lobster2/scenarios.py`
- `margot-backend/tests/evals/lobster2/assertions.py`
- `margot-backend/tests/evals/lobster2/report_schema.py`
- `margot-backend/scripts/run_lobster2_evals.py`
- `margot-backend/pytest.ini`
- `margot-backend/tests/test_ralph_loop.py`
- `margot-backend/tests/test_browser_planner_v2.py`

## Data/contracts/events affected

- Eval report contract: `run_id`, `timestamp`, `commit`, `pack_results`, `task_success_rate`, `graceful_failure_rate`, `mean_retries_to_success`, `candidate_promotion_precision`, `regression_delta_linkedin`.
- Artifact location contract: `margot-backend/test-artifacts/lobster2/<run_id>.json`.
- Event: `lobster2.eval.run.completed`.

## Acceptance criteria (pass/fail)

- Pass: one command runs all scenario packs and outputs a verdict.
- Pass: report includes blocker histogram, retry histogram, promoted/rejected counts, and top failing checkpoints.
- Pass: results are reproducible with fixed seed fixtures.
- Fail: report missing any core metric or pack-level pass/fail status.
