# LOBSTER2-006: Candidate Skill Builder from Trace

Time estimate (aggressive): 6 hours

## Problem statement

Captured failures are not converted into structured candidate skills automatically. Engineering still has to manually inspect traces and handcraft selectors/checkpoints.

## Scope

- Transform a failed trace into a candidate-skill generation prompt.
- Generate candidate package (`skill.py`, `skill_meta.json`, `test_skill.py`) in quarantine space.
- Include domain, checkpoint, and fallback selector context in candidate metadata.

## Non-goals

- No candidate promotion to live runtime yet (ticket 007).
- No autonomous retry orchestration yet (ticket 009).
- No broad model/prompt architecture changes outside candidate generation path.

## Dependencies

- Upstream: LOBSTER2-005, LOBSTER2-001.
- Downstream: LOBSTER2-007, LOBSTER2-009, LOBSTER2-010.

## Files/modules likely touched (exact paths)

- `margot-backend/app/services/skill_generator.py`
- `margot-backend/app/services/skill_validator.py`
- `margot-backend/app/services/skill_registry.py`
- `margot-backend/app/services/skill_executor.py`
- `margot-backend/generated_skills/registry.json`
- `margot-backend/tests/test_skill_validator.py`
- `margot-backend/tests/test_skills_selector.py`

## Data/contracts/events affected

- Candidate package metadata additions: `source_trace_id`, `failure_code`, `domain`, `checkpoint_sequence`, `fallback_selectors`.
- Quarantine path contract: `generated_skills/.candidates/<candidate_id>/`.
- Event: `skill.candidate.generated` with `candidate_id`, `trace_id`, `failure_code`.

## Acceptance criteria (pass/fail)

- Pass: at least one real failed trace generates a syntactically valid candidate package in quarantine.
- Pass: candidate metadata includes domain + checkpoint context from source trace.
- Pass: invalid generated code is rejected by validator and never registered live.
- Fail: candidate generation writes directly into live generated skill tool list.
