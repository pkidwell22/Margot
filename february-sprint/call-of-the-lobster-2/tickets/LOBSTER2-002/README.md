# LOBSTER2-002: Shared Skill Selection Engine

Time estimate (aggressive): 6 hours

## Problem statement

Coordinator and browser do not fully share one selection/scoring path. Browser still carries runtime-specific selection behavior, which creates inconsistent choices for the same task and URL context.

## Scope

- Route orchestrator and browser selection through the same selector entrypoints.
- Keep agent-type filtering, thresholds, and token budgets consistent.
- Normalize selection telemetry for both runtimes.

## Non-goals

- No inventory loading changes beyond ticket 001.
- No policy-mode enforcement changes (ticket 003).
- No browser failure/recovery logic changes.

## Dependencies

- Upstream: LOBSTER2-001.
- Downstream: LOBSTER2-003, LOBSTER2-008, LOBSTER2-009.

## Files/modules likely touched (exact paths)

- `margot-backend/app/services/skills_selector.py`
- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/routers/chat.py`
- `margot-backend/app/services/browser_v2/skills/loader.py`
- `margot-backend/tests/test_skills_selector.py`
- `margot-backend/tests/integration/test_skills_integration.py`
- `margot-backend/tests/test_ralph_loop.py`

## Data/contracts/events affected

- Shared selection input contract: `{task, url, agent_type, budget_tokens, thresholds}`.
- Shared selection output contract: ranked `selected`, `available`, and `ignored` skills with `reasons`.
- Telemetry event normalization: `skills.selection.executed` including `runtime` (`coordinator` or `browser`).

## Acceptance criteria (pass/fail)

- Pass: same `task + url` and same `agent_type` produce identical ranked results in coordinator and browser paths.
- Pass: budget and threshold behavior matches between chat and browser execution.
- Pass: `read_skill` and browser injected skill context are derived from the same partition logic.
- Pass: selection tests remain green and gain parity regression cases.
- Fail: divergence in selected skill names for matched inputs without explicit runtime override.
