# LOBSTER2-004: Browser Failure Taxonomy

Time estimate (aggressive): 6 hours

## Problem statement

Browser failures return mixed strings (`failure_reason`, ad-hoc errors) and cannot be consistently categorized into actionable blockers. Unknown-site failures especially lack deterministic stop reasons.

## Scope

- Introduce normalized taxonomy codes for browser failures.
- Add retriable/non-retriable classification and user-safe blocker messages.
- Emit final status payloads with one canonical code per failed task.

## Non-goals

- No trace persistence (ticket 005).
- No candidate generation (tickets 006/007).
- No Upwork domain adapter logic (ticket 008).

## Dependencies

- Upstream: LOBSTER2-002.
- Downstream: LOBSTER2-005, LOBSTER2-008, LOBSTER2-009, LOBSTER2-010.

## Files/modules likely touched (exact paths)

- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/orchestrator.py`
- `margot-backend/app/services/browser_control/ralph_loop.py`
- `margot-backend/app/services/browser_control/verification.py`
- `margot-backend/app/services/browser_v2/core/failures.py`
- `margot-backend/app/mcp/tools/browser_control.py`
- `margot-backend/tests/test_ralph_loop.py`
- `margot-backend/tests/test_browser_easy_apply_verification.py`
- `margot-backend/tests/test_browser_planner_v2.py`

## Data/contracts/events affected

- Canonical codes: `captcha_blocked`, `auth_required`, `permission_blocked`, `ui_not_found`, `navigation_loop`, `form_validation_blocked`.
- Failure payload contract: `{code, retriable, message, checkpoint, raw_reason}`.
- Event: `browser.failure.classified` with `runtime`, `domain`, `code`, `retriable`.

## Acceptance criteria (pass/fail)

- Pass: every failed browser run returns exactly one canonical taxonomy code.
- Pass: unknown-domain failures always include deterministic blocker message + next action.
- Pass: failure payload exposes retriable boolean for recovery orchestration.
- Fail: generic/empty failure strings returned to caller without taxonomy code.
