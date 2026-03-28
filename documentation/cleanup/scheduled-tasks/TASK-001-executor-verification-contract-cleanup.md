# TASK-001 Executor Verification Contract Cleanup

## Goal

Refactor scheduled-task verification tracking so write-verification rules are easier to understand, extend, and audit without weakening trust guarantees.

## Why

The task executor currently encodes strong verification behavior, but the logic is dense and spread across many counters and special cases. That makes it harder to safely evolve.

## Scope

- Sheets verification contract
- Docs verification contract
- Slides verification contract
- file/email verification rules
- self-reported verification interaction with read-back verification

## Candidate Files

- `margot-backend/app/workers/task_executor.py`
- `margot-backend/prompts/scheduled_task_runtime_skill.md`

## Deliverables

- a verification-state model that is easier to inspect
- reduced duplication in verification error/summary logic
- clearer distinction between content mutation, permission mutation, and verification requirements

## Acceptance Criteria

- verification logic is easier to follow in code review
- content-write rules remain strict
- edge cases like Docs permission changes are handled intentionally rather than incidentally

## Guardrail

Do not weaken read-back verification just to shorten code paths.
