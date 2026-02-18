# LOBSTER2-007: Candidate Validation + Shadow Replay

Time estimate (aggressive): 6 hours

## Problem statement

Candidate skills can be generated, but there is no strict validation/replay gate ensuring only candidates that improve outcomes are promotable.

## Scope

- Validate candidate skill packages with existing validator and test pipeline.
- Run shadow replay of original failed task with candidate injected.
- Persist promotion decision with explicit rationale.

## Non-goals

- No automatic production enablement without flag.
- No broad rewrite of generated skill registry format.
- No CI gate wiring (ticket 011).

## Dependencies

- Upstream: LOBSTER2-006, LOBSTER2-005.
- Downstream: LOBSTER2-009, LOBSTER2-010, LOBSTER2-012.

## Files/modules likely touched (exact paths)

- `margot-backend/app/services/skill_validator.py`
- `margot-backend/app/services/skill_executor.py`
- `margot-backend/app/services/skill_registry.py`
- `margot-backend/app/services/browser_control/agent.py`
- `margot-backend/app/services/browser_control/orchestrator.py`
- `margot-backend/tests/test_skill_validator.py`
- `margot-backend/tests/test_ralph_loop.py`
- `margot-backend/tests/test_browser_planner_v2.py`

## Data/contracts/events affected

- Candidate decision contract: `candidate_id`, `trace_id`, `shadow_result`, `improvement_delta`, `promote`, `rationale`.
- Candidate status lifecycle: `quarantined -> validated -> promoted|rejected`.
- Events: `skill.candidate.validated`, `skill.candidate.promoted`, `skill.candidate.rejected`.

## Acceptance criteria (pass/fail)

- Pass: failing candidates remain quarantined and never appear in live tool definitions.
- Pass: passing candidates are promotable only when promotion flag is enabled.
- Pass: every validation run persists a decision record with rationale.
- Fail: candidate promoted without passing shadow replay threshold.
