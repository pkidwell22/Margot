# Scheduled Tasks V2 - Runtime Continuations and Long-Horizon Execution

## Problem

Scheduled Tasks V1 enforces a single execution timeout (`timeout_seconds`, default 120s). This causes legitimate long-running tasks to fail even when they are progressing correctly. It also allows duplicate manual runs (`Run Now`) while a task is already in-flight.

We need a universal execution model that works for any scheduled task shape and any practical time horizon without unsafe "infinite" runs.

---

## Goals

1. Support short, medium, and long task horizons without requiring prompt hacks.
2. Keep each execution slice bounded and safe.
3. Allow resumable continuation across slices for long tasks.
4. Prevent duplicate concurrent runs for the same task.
5. Preserve Scheduled Tasks as a standalone system (no heartbeat/watch coupling).
6. Keep existing guardrails (max 25 active tasks/user, max 200 executions/day).

---

## Non-Goals

1. No changes to heartbeat/watch tables/services/workers.
2. No "run forever" behavior without hard system caps.
3. No requirement to change coordinator model.

---

## Product Decisions

### Execution Presets

Add task execution presets:

- `short`
- `standard`
- `long`
- `extended`
- `custom`

Important requirement:

- `short` preset `attempt_max_iterations` must always match the coordinator default max tool iterations.
- To prevent drift, introduce one shared config value and consume it from both chat and scheduled-task execution paths.

### Shared Coordinator Iteration Setting

Add a shared setting in backend config:

- `coordinator_max_tool_iterations: int = 30`

Use it in:

- `app/routers/chat.py` ReAct loop max iterations
- scheduled task `short` preset default `attempt_max_iterations`

---

## High-Level Design

Use a **bounded slice + continuation** runtime model:

1. A logical execution starts (one `task_executions` row).
2. Worker runs a bounded slice (time + iteration limits).
3. If complete, mark execution `ok`.
4. If slice limit reached but continuation allowed, persist state checkpoint and requeue immediately.
5. Repeat until completion or total runtime cap reached.

This gives long-horizon support without unsafe unbounded single runs.

---

## Data Model Changes

### `scheduled_tasks` (extend)

Add columns:

```sql
ALTER TABLE scheduled_tasks
  ADD COLUMN execution_preset VARCHAR(20) NOT NULL DEFAULT 'short',
  ADD COLUMN continuation_enabled BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN max_total_runtime_seconds INTEGER,
  ADD COLUMN current_execution_id UUID,
  ADD COLUMN lease_expires_at TIMESTAMPTZ,
  ADD COLUMN running_worker_id TEXT,
  ADD COLUMN lease_heartbeat_at TIMESTAMPTZ;
```

Notes:

- Keep existing `timeout_seconds` and `max_iterations`.
- In V2 semantics, these are per-slice limits (`attempt_timeout_seconds`, `attempt_max_iterations`).

### `task_executions` (extend)

Add columns:

```sql
ALTER TABLE task_executions
  ADD COLUMN slice_count INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN continuation_count INTEGER NOT NULL DEFAULT 0,
  ADD COLUMN max_runtime_reached BOOLEAN NOT NULL DEFAULT FALSE;
```

Notes:

- Existing `tool_calls` and `iterations` become cumulative totals across slices.

### New table: `task_execution_slices`

```sql
CREATE TABLE task_execution_slices (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  execution_id UUID NOT NULL REFERENCES task_executions(id) ON DELETE CASCADE,
  task_id UUID NOT NULL REFERENCES scheduled_tasks(id) ON DELETE CASCADE,
  user_id VARCHAR(255) NOT NULL,
  slice_index INTEGER NOT NULL,
  status VARCHAR(20) NOT NULL,      -- yielded | ok | error | timeout
  summary TEXT,
  error TEXT,
  tool_calls INTEGER DEFAULT 0,
  iterations INTEGER DEFAULT 0,
  duration_ms INTEGER,
  checkpoint JSONB DEFAULT '{}',
  started_at TIMESTAMPTZ DEFAULT NOW(),
  completed_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX ix_task_execution_slices_execution
  ON task_execution_slices(execution_id, slice_index);
```

### New table: `task_execution_state`

Stores resumable coordinator state for in-flight logical executions:

```sql
CREATE TABLE task_execution_state (
  execution_id UUID PRIMARY KEY REFERENCES task_executions(id) ON DELETE CASCADE,
  task_id UUID NOT NULL REFERENCES scheduled_tasks(id) ON DELETE CASCADE,
  user_id VARCHAR(255) NOT NULL,
  messages JSONB NOT NULL,          -- pruned ReAct transcript
  next_iteration INTEGER NOT NULL DEFAULT 0,
  total_tool_calls INTEGER NOT NULL DEFAULT 0,
  total_iterations INTEGER NOT NULL DEFAULT 0,
  total_runtime_ms BIGINT NOT NULL DEFAULT 0,
  checkpoint JSONB DEFAULT '{}',
  updated_at TIMESTAMPTZ DEFAULT NOW()
);
```

---

## Execution Policy

### Preset Definitions

`short`

- `timeout_seconds` = 120
- `max_iterations` = `settings.coordinator_max_tool_iterations`
- `continuation_enabled` = false
- `max_total_runtime_seconds` = 120

`standard`

- `timeout_seconds` = 600
- `max_iterations` = `settings.coordinator_max_tool_iterations * 2`
- `continuation_enabled` = true
- `max_total_runtime_seconds` = 1800

`long`

- `timeout_seconds` = 1800
- `max_iterations` = `settings.coordinator_max_tool_iterations * 4`
- `continuation_enabled` = true
- `max_total_runtime_seconds` = 7200

`extended`

- `timeout_seconds` = 3600
- `max_iterations` = `settings.coordinator_max_tool_iterations * 6`
- `continuation_enabled` = true
- `max_total_runtime_seconds` = NULL (fall back to hard global runtime cap)

`custom`

- Explicit user-provided values, validated by hard caps.

### Hard Safety Caps (config)

Add settings:

- `task_executor_max_attempt_timeout_seconds` (default 3600)
- `task_executor_max_attempt_iterations` (default 300)
- `task_executor_hard_total_runtime_seconds` (default 86400)
- `task_executor_lease_heartbeat_seconds` (default 15)

---

## Worker Behavior (V2)

### Claiming and Lease

Claim query should allow stale lease recovery:

- claim when due and either:
  - `is_running = FALSE`, or
  - `is_running = TRUE AND lease_expires_at < NOW()`

On claim:

- set `is_running = TRUE`
- set `running_worker_id`
- set `lease_expires_at = NOW() + lease_seconds`
- set `lease_heartbeat_at = NOW()`

### Heartbeat

While executing each slice, refresh lease every heartbeat interval.

### Slice Execution

Refactor coordinator execution into resumable slices:

- load existing `task_execution_state` if present
- run until one of:
  - final answer produced (complete)
  - slice time budget reached
  - slice iteration budget reached
  - terminal error

On slice limit reached and continuation enabled:

- persist state
- insert `task_execution_slices` row with `status='yielded'`
- increment `continuation_count`
- release running lock
- set `next_run_at = NOW()` for immediate continuation

On completion:

- insert final slice (`ok`)
- mark `task_executions.status='ok'`
- clear `task_execution_state`
- clear running/lease fields
- compute next schedule as usual

On terminal timeout (total runtime cap reached):

- mark execution `status='timeout'`, `max_runtime_reached=true`
- clear state
- update task failure fields

On terminal error:

- mark execution `status='error'`
- clear state
- update task failure fields

---

## Manual Run De-Dupe

Update `POST /api/scheduled-tasks/{task_id}/run`:

1. Acquire row lock on task.
2. If task has active lease (`is_running=true` and `lease_expires_at > NOW()`):
   - return `202` with `status='already_running'` and current `execution_id`.
3. Otherwise start new logical execution and return `202` with `status='started'` and new `execution_id`.

Response shape:

```json
{
  "task_id": "...",
  "execution_id": "...",
  "status": "started | already_running",
  "message": "..."
}
```

---

## API Contract Changes

### Create/Update Task

Support these fields (in addition to existing V1 fields):

- `execution_preset`
- `continuation_enabled`
- `max_total_runtime_seconds`

Rules:

- If preset is not `custom`, backend sets timeout/iteration/continuation defaults from preset.
- If preset is `custom`, client may set values directly (validated by caps).
- Existing clients that send only `timeout_seconds` and `max_iterations` must continue to work.

### Get Task

Include runtime details:

- `execution_preset`
- `continuation_enabled`
- `max_total_runtime_seconds`
- `current_execution_id`
- optional `running_worker_id` (debug-only for admin)

### Get Task History

Add optional inclusion of slice history:

- `GET /api/scheduled-tasks/{id}?include_slices=true`

---

## UI Changes (Desktop + iOS)

### Task Create/Edit

Add Execution section:

1. Preset selector: Short / Standard / Long / Extended / Custom
2. Short helper text: "Uses coordinator default max iterations"
3. For Custom, show advanced fields:
   - Slice timeout seconds
   - Slice max iterations
   - Continuation enabled
   - Max total runtime seconds

### Task Detail

Show:

- current execution status
- logical execution runtime
- slice count
- whether continuation is active

### Run Now UX

- If backend returns `already_running`, show non-error info state and link to existing running execution.

---

## Backward Compatibility and Migration

1. Existing tasks are backfilled as `execution_preset='custom'` using their current `timeout_seconds` and `max_iterations`.
2. Existing behavior remains unchanged unless task is edited to a preset.
3. New tasks default to `short` preset.

---

## Telemetry and Logging

Log with `task_id`, `execution_id`, `slice_index`, `worker_id`:

- claim
- heartbeat
- yielded continuation
- completion
- timeout by total runtime cap
- stale lease recovery

Add counters:

- total logical executions
- total slices
- average slices per execution
- continuation success rate
- duplicate run requests deduped

---

## Acceptance Criteria

1. A task configured as `long` can exceed 120s and complete via continuation slices.
2. A task configured as `short` uses the same max iterations as coordinator chat loop default.
3. Double-tapping `Run Now` returns `already_running` for second request and does not create a second logical execution.
4. Worker crash during execution can be recovered by lease expiry and continuation.
5. Existing V1 tasks continue running without migration regressions.
6. Daily cap remains enforced at logical execution level (not per slice).

---

## Implementation Plan (Claude)

1. Add migration for new columns/tables and indexes.
2. Add shared config `coordinator_max_tool_iterations` and replace chat hardcoded iteration constant usage.
3. Extend scheduled-task models/validation for preset + continuation fields.
4. Implement execution policy resolver (preset -> concrete values).
5. Refactor task executor into slice-based resumable loop with state persistence.
6. Add lease heartbeat + stale lease recovery logic.
7. Implement manual run dedupe returning `execution_id`.
8. Update API responses and optional slice history payload.
9. Update desktop and iOS Scheduled Tasks forms/detail views.
10. Add tests and run full backend + UI validation.

---

## Test Plan

### Backend Unit

- preset resolver outputs expected values
- short preset iteration derives from shared coordinator setting
- cap validation rejects unsafe custom values
- run-now dedupe returns existing execution
- lease heartbeat extends lease
- stale lease claim recovery works

### Backend Integration

- continuation path creates multiple `task_execution_slices`
- final status aggregates tool_calls/iterations across slices
- max total runtime terminal timeout behavior
- logical execution daily cap counting remains correct

### UI

- preset selection persists correctly on create/edit
- custom fields visible only in custom mode
- already-running run-now response renders proper status

---

## Notes

- This spec intentionally keeps Scheduled Tasks independent from heartbeat/watch architecture.
- This model scales to long-horizon work safely by combining bounded slices with resumable continuation.
