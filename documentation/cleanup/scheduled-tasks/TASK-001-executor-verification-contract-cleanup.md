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

---

## Current Status (updated 2026-03-28)

### Completed

- **Characterization tests**: 94 tests in `tests/unit/test_executor_verification.py`
  covering all verification helper methods, retryable-error classification,
  summary/note generation, prompt heuristics, file path normalization, and
  the new `VerificationState.from_checkpoint()` extraction.
- **Checkpoint extraction refactor**: manual ~90-line dict extraction replaced
  with typed `VerificationState` dataclass in `app/workers/verification_state.py`.
  All downstream code unchanged — fields aliased to local variables so the
  guard chain, summary generation, and retry logic remain identical.
- **Behavior verified**: 136 tests pass across all scheduled-task test files
  (verification, presets, runtime guard, tags).

- **Summary kwargs consolidation**: the 11 `_append_verification_note` calls
  and 2 `_append_email_verification_note` calls each repeated ~15 keyword args.
  Pre-built kwargs dicts (`_vn_sheet`, `_vn_full`, `_vn_docs`, `_email_note_kw`)
  now bundle the common args, reducing each summary call to a one-liner.
  Three variants match the original per-guard call patterns exactly:
  sheet-only (guards 2, 6, 17), full (guards 1, 5, 7-11, 15-16), docs
  (pre-guard "ok" path). Email guards use `_email_note_kw`.
- **Destructive/truncation guard consolidation**: the two `preserve_existing_entries`
  guards shared identical `candidate_paths` computation. Merged into a single
  outer block with two sequential checks, removing the duplicated path filtering.
- **Net reduction**: ~177 lines removed from `task_executor.py` while preserving
  exact guard evaluation order, error messages, and summary note content.
- **Guard chain structure preserved**: the 17 if-blocks remain sequential with
  their original mixed gating pattern (some check `verification_error_msg is None`,
  some don't). This is intentional — guards 1, 2, 5, 6 can overwrite earlier
  errors, which is correct behavior. Converting to a uniform guard-function list
  would change this semantics.
- **Behavior verified**: 136 tests pass after refactor (same baseline).

### Remaining (low priority, cosmetic)

- **Self-reported verification field consolidation**: `self_verified_false_seen`
  is extracted via `VerificationState`, but still consumed by scattered local
  code. Low priority; the extraction was the main structural win.
- **Guard-function list**: a uniform list-of-guards architecture would require
  handling the mixed gating pattern explicitly. Not worth the risk for the
  readability gain, given the kwargs consolidation already makes each guard
  block scan cleanly.
