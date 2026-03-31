# TASK-002 Runtime Preset And Slice Boundary Cleanup

## Goal

Clarify and simplify how execution presets, continuation slices, leases, and manual runs interact.

## Why

Scheduled tasks are powerful, but their lifecycle is complex: presets derive runtime values, manual runs pre-claim executions, and continuation slices alter running-state assumptions. That complexity should be made more explicit and less fragile.

## Scope

- preset resolution ownership
- slice lifecycle state transitions
- manual run pre-claim behavior
- pause/resume/stop interactions with lease state

## Candidate Files

- `margot-backend/app/routers/scheduled_tasks.py`
- `margot-backend/app/workers/task_executor.py`
- `margot-backend/app/workers/execution_presets.py`

## Acceptance Criteria

- lifecycle transitions are easier to trace and reason about
- running-state assumptions are less surprising during continuation gaps
- manual-vs-scheduler behavior is still safe and deduped

---

## Current Status (updated 2026-03-28)

### Already clean (no changes needed)

- `execution_presets.py`: preset table is isolated, well-defined, hard-cap clamped
- Manual pre-claim in router: atomic SELECT...FOR UPDATE, race-free, deduplicated
- Slice lifecycle branching in executor: three clear outcomes (finished, continue, max_runtime)
- Lease heartbeat and stale-lease recovery: functional via _claim_batch WHERE clause

### Clarified in Phase 2 (comments + docs)

- **Preset resolution ownership**: docstring in `execution_presets.py` and inline
  comments in both call sites (router and executor) now explain why both exist
- **Continuation gap semantics**: inline comments in `_release_task`, the stop
  endpoint, and the slice branch explain the gap state and how stop handles it
- **run_count semantics**: comment at initialization (router) and at all
  increment sites (executor _release_task) clarify that only terminal
  completion increments it, not continuation slices
- **Manual run lifecycle**: expanded docstring on the /run endpoint explains
  the pre-claim flow and how it differs from the scheduler path
- **Stale-lease recovery**: expanded docstring on _claim_batch explains the
  recovery path and what happens to stale execution IDs
- **Lifecycle doc**: `documentation/architecture/scheduled-task-lifecycle.md`
  covers all of the above with a slice-outcome diagram

### Remaining / deferred

- Pause/resume interaction with lease state is lightly documented in the
  runbook but not fully traced in code comments.  Low priority — the
  mechanism is straightforward (pause sets status, executor checks status).
- Whether an explicit DB state (e.g., `status='yielded'`) should replace
  the implicit continuation gap is a design question deferred to a future
  ticket if the gap ever causes operational confusion.
- Preset resolution is intentionally duplicated; no consolidation needed
  unless the preset table grows significantly.
