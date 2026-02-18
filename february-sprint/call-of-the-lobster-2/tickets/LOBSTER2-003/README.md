# LOBSTER2-003: Skill Capability Enforcement

Time estimate (aggressive): 4 hours

## Problem statement

Current `allowed_tools` handling is permissive warning-only behavior. Out-of-policy tool actions are allowed silently at runtime, reducing skill safety guarantees and making policy breaches hard to audit.

## Scope

- Introduce two policy modes: `monitor` (default) and `enforce` (flagged).
- Make out-of-policy tool attempts explicit in runtime responses and logs.
- Apply policy handling consistently in browser and coordinator execution paths.

## Non-goals

- No redesign of selector scoring.
- No changes to skill inventory format.
- No expansion of allowed tool schema beyond current frontmatter contract.

## Dependencies

- Upstream: LOBSTER2-001, LOBSTER2-002.
- Downstream: LOBSTER2-009, LOBSTER2-010.

## Files/modules likely touched (exact paths)

- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_v2/executor/loop.py`
- `margot-backend/app/services/skills/types.py`
- `margot-backend/app/config.py`
- `margot-backend/app/routers/chat.py`
- `margot-backend/tests/test_skills_selector.py`
- `margot-backend/tests/test_ralph_loop.py`
- `margot-backend/tests/integration/test_skills_integration.py`

## Data/contracts/events affected

- New config contract: `skills_policy_mode in {monitor,enforce}`.
- Tool violation payload: `{tool_name, skill_name, mode, blocked, allowed_tools}`.
- New telemetry event: `skills.tool_policy_violation`.

## Acceptance criteria (pass/fail)

- Pass: monitor mode logs violations and allows execution.
- Pass: enforce mode blocks disallowed tools and returns structured error with allowed tool list.
- Pass: violations are queryable via logs/events with skill and tool identifiers.
- Fail: disallowed action executes in enforce mode without explicit override.
