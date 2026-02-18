# LOBSTER2-008: Upwork Adapter v1

Time estimate (aggressive): 8 hours

## Problem statement

Upwork automation currently relies on generic loop behavior and does not have a deterministic adapter/state machine for application flow checkpoints. This makes success rate and blocker classification unstable.

## Scope

- Implement Upwork adapter state machine for the first supported application workflow.
- Add checkpoint verifiers for search, detail, CTA, proposal form, required fields, and submit.
- Return explicit taxonomy blockers for auth, captcha, permission, and form validation paths.

## Non-goals

- No support for all Upwork variants or advanced proposal customization.
- No direct production rollout without eval gates.
- No LinkedIn flow refactor.

## Dependencies

- Upstream: LOBSTER2-004, LOBSTER2-002.
- Downstream: LOBSTER2-009, LOBSTER2-010, LOBSTER2-012.

## Files/modules likely touched (exact paths)

- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/orchestrator.py`
- `margot-backend/app/services/browser_control/verification.py`
- `margot-backend/app/mcp/tools/browser_control.py`
- `margot-backend/app/services/browser_control/prompts.py`
- `margot-backend/tests/test_ralph_loop.py`
- `margot-backend/tests/test_browser_easy_apply_verification.py`
- `margot-backend/tests/test_browser_planner_v2.py`

## Data/contracts/events affected

- Upwork checkpoint contract: `checkpoint`, `status`, `timestamp`, `details`.
- Adapter result contract adds `adapter=upwork_v1` and `last_checkpoint`.
- Event: `browser.upwork.checkpoint` and `browser.upwork.blocker`.

## Acceptance criteria (pass/fail)

- Pass: controlled staging pack achieves `>=90%` Upwork happy-path success.
- Pass: non-happy paths return one canonical blocker taxonomy code and message.
- Pass: LinkedIn regression scenarios remain within baseline tolerance.
- Fail: Upwork flow exits with generic failure text or missing checkpoint metadata.
