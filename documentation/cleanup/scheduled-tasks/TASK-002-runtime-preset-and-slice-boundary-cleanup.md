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
