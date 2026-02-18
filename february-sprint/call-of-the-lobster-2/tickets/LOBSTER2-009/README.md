# LOBSTER2-009: Recovery Orchestrator Loop

Time estimate (aggressive): 7 hours

## Problem statement

Failure handling steps are currently disconnected. There is no end-to-end automated loop that classifies failure, creates candidate skill, validates it, and retries safely within a retry budget.

## Scope

- Implement a deterministic recovery orchestrator pipeline: classify -> trace -> candidate -> validate -> shadow retry.
- Add retry budget with hard stop and user-safe output.
- Persist per-attempt recovery state for observability and debugging.

## Non-goals

- No automatic full production promotion of candidates.
- No UI redesign for recovery controls.
- No replacement of core browser orchestration runtime.

## Dependencies

- Upstream: LOBSTER2-004, LOBSTER2-005, LOBSTER2-006, LOBSTER2-007.
- Downstream: LOBSTER2-010, LOBSTER2-012.

## Files/modules likely touched (exact paths)

- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/orchestrator.py`
- `margot-backend/app/services/skill_registry.py`
- `margot-backend/app/services/skill_generator.py`
- `margot-backend/app/services/skill_validator.py`
- `margot-backend/app/routers/chat.py`
- `margot-backend/tests/test_ralph_loop.py`
- `margot-backend/tests/test_browser_control_hybrid_writeback.py`

## Data/contracts/events affected

- Recovery attempt contract: `{run_id, attempt, max_attempts, failure_code, candidate_id, replay_outcome}`.
- Final recovery payload: `{status, failure_code, retries_used, stopped_reason, user_message}`.
- Events: `browser.recovery.started`, `browser.recovery.attempted`, `browser.recovery.completed`.

## Acceptance criteria (pass/fail)

- Pass: recovery loop executes end-to-end in test harness without manual intervention.
- Pass: hard stop occurs when retry budget is exhausted with explicit user-safe message.
- Pass: successful recovery run records candidate and replay details.
- Fail: orchestrator retries indefinitely or returns ambiguous failure state.
