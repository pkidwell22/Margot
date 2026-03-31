# Scheduled Task Lifecycle

Runtime lifecycle for the scheduled-task executor: preset resolution,
slice execution, continuation, lease management, and manual runs.

See also: [Scheduled Tasks Runbook](../operations/scheduled-tasks-runbook.md)

## Canonical Files

| File | Role |
|------|------|
| `app/workers/execution_presets.py` | Preset table and resolution |
| `app/workers/task_executor.py` | Executor: claim, execute, verify, release |
| `app/routers/scheduled_tasks.py` | CRUD, manual run, stop, pause/resume |
| `prompts/scheduled_task_runtime_skill.md` | Runtime skill prompt injected per slice |

## Preset Resolution

Presets map a symbolic name (`short`, `standard`, `long`, `extended`, `custom`)
to per-slice and total execution parameters:

| Preset | Slice timeout | Continuation | Max total |
|--------|--------------|--------------|-----------|
| short | 120s | No | 120s |
| standard | 600s | Yes | 1800s |
| long | 1800s | Yes | 7200s |
| extended | 3600s | Yes | hard cap |
| custom | task-level | task-level | task-level (clamped) |

`resolve_preset(task)` is called from **two places** by design:

1. **Router** (task create/update) — derives `continuation_enabled` and
   `max_total_runtime_seconds` defaults when the client doesn't send them.
   These are persisted on the task row for API response convenience.

2. **Executor** (slice start) — re-resolves to get authoritative runtime
   limits.  This ensures the current preset table always governs execution,
   even if the task row was created under an older preset definition.

Both call the same function, so derivation logic is always consistent.

## Slice Lifecycle

Each task execution runs as one or more **slices**.  A slice is a single
coordinator LLM call with tool-use iterations, bounded by the preset's
per-slice timeout and iteration limit.

```
                         _claim_batch / manual /run
                                   |
                                   v
                          +-----------------+
                          |  Execute slice  |
                          +-----------------+
                                   |
                     +-------------+-------------+
                     |             |             |
                     v             v             v
               [finished]   [!finished,     [!finished,
                            budget left]    budget exhausted
                            continuation    or !continuation]
                            enabled]
                     |             |             |
                     v             v             v
               Terminal      Continuation   Terminal
               completion    release        completion
               (run_count    (is_running    (run_count
                incremented)  = FALSE,       incremented,
                              next_run_at    timeout note)
                              = NOW())
```

### Terminal completion

`_release_task(continuation=False)`:
- Clears `is_running`, `current_execution_id`, lease fields
- Increments `run_count`
- Calls `compute_next_run` for recurring tasks
- For `once` mode with last_run_status `ok` or `cancelled`: sets status to `completed`

### Continuation release

`_release_task(continuation=True)`:
- Sets `is_running = FALSE`, clears lease fields
- **Keeps** `current_execution_id` (so the next claim resumes, not starts fresh)
- Sets `next_run_at = NOW()` for immediate re-queue
- Does **not** increment `run_count`

## Continuation Gap

Between slices, a task is in the "continuation gap":

| Field | Value | Why |
|-------|-------|-----|
| `is_running` | `FALSE` | Lease released; no executor holds it |
| `current_execution_id` | set (UUID) | Signals "resume this execution" to next claim |
| `next_run_at` | `NOW()` | Immediately eligible for `_claim_batch` |
| `lease_expires_at` | `NULL` | No active lease |

This gap is typically very short (one scheduler poll interval, ~5s).

**Stop during gap**: The `stop_task` endpoint handles this with an OR clause:
```sql
(is_running = TRUE AND valid_lease)
OR (is_running = FALSE AND current_execution_id IS NOT NULL)
```
This ensures cancellation is applied even during the gap.  The next slice
sees `cancellation_requested_at` on pickup and bails early.

## run_count Semantics

`run_count` tracks **completed executions**, not individual slices.

- Initialized to `0` at task creation
- Incremented by `_release_task` only on **terminal** completion (all three
  terminal branches: manual, failed/completed status, and normal scheduled)
- **Not** incremented during continuation releases
- For `once` mode: `compute_next_run` returns `None` when `run_count > 0`,
  preventing re-scheduling after the single execution completes

Continuation slices update `slice_count` and `continuation_count` on the
`task_executions` row, but these are per-execution counters, not the
task-level `run_count`.

## Lease and Heartbeat

Each running slice holds a **lease** on the task row:

| Field | Purpose |
|-------|---------|
| `is_running` | Coarse "someone owns this" flag |
| `running_worker_id` | Which worker/process holds it (`'manual'` for API runs) |
| `lease_expires_at` | Absolute expiry; extended by heartbeat |
| `lease_heartbeat_at` | Last heartbeat timestamp |

The executor runs a background heartbeat task that periodically extends
`lease_expires_at`.  If the executor crashes, the lease expires and the
task becomes eligible for stale-lease recovery.

### Stale-Lease Recovery

`_claim_batch` includes stale tasks in its query:
```sql
WHERE (is_running = FALSE OR (is_running = TRUE AND lease_expires_at < NOW()))
```

When a stale task is claimed:
1. `_execute_task` sees `current_execution_id` is set but no saved state exists
2. It marks the old execution as abandoned (`stale_execution_id`)
3. A fresh execution begins with a new `execution_id`

## Manual Run Flow

Manual runs (`POST /{task_id}/run`) differ from scheduled runs:

| Step | Manual | Scheduled |
|------|--------|-----------|
| Row lock | `SELECT ... FOR UPDATE` (exclusive) | `FOR UPDATE SKIP LOCKED` |
| Execution row | Pre-created in router transaction | Created by executor in `_claim_batch` |
| Dedupe | Returns existing `execution_id` if active lease | `SKIP LOCKED` skips already-claimed rows |
| Worker ID | `'manual'` | Executor's `_worker_id` |
| Dispatch | `BackgroundTasks.add_task` | Executor poll loop |

The manual path pre-creates the execution row so the API can return
`execution_id` synchronously.  The executor receives `pre_claimed_execution_id`
and skips its own claim step.

Both paths converge at `_execute_task` and follow the same slice lifecycle.

## Cancellation

Cancellation is **cooperative**, not preemptive:

1. `stop_task` sets `cancellation_requested_at = NOW()` on the task row
2. The executor's heartbeat task checks for cancellation every heartbeat interval
3. On detection, it sets a `cancel_event` that the slice loop checks between iterations
4. The current iteration completes, then the slice exits gracefully
5. `_release_task` runs with terminal completion

Typical latency: one heartbeat interval (~15s).
