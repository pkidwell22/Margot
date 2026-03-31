# Scheduled Tasks Runbook

## Purpose

Operate, verify, and troubleshoot the active scheduled-task system, including task CRUD, manual runs, pause/resume/stop behavior, and verification guardrails.

For the underlying runtime lifecycle (preset resolution, slice execution, continuation gaps, lease management): see [Scheduled Task Lifecycle](../architecture/scheduled-task-lifecycle.md).

## Canonical Files

- `margot-backend/app/routers/scheduled_tasks.py`
- `margot-backend/app/workers/task_executor.py`
- `margot-backend/prompts/scheduled_task_runtime_skill.md`
- `margot-backend/app/workers/execution_presets.py`
- `margot-ui/src/components/ScheduledTasksPage.tsx`
- `IOS-APP/Margot/Views/ScheduledTasksView.swift`

## Important Rules

- scheduled tasks are the canonical proactive automation path
- the old heartbeat/watch runtime is retired
- executor startup depends on config; it is not always running in local sessions
- writes to Docs, Sheets, Slides, files, and some email flows are guarded by verification logic
- scheduled tasks are pinned to the default certified coordinator path rather than user-selected chat model routing

## Relevant Config

From `margot-backend/app/config.py`:

- `task_executor_enabled`
- `task_executor_batch_size`
- `task_executor_lease_seconds`
- `task_executor_lease_heartbeat_seconds`
- `task_executor_max_daily_executions`
- `task_executor_max_attempt_timeout_seconds`
- `task_executor_max_attempt_iterations`
- `task_executor_hard_total_runtime_seconds`

## Core Endpoints

### List tasks

```bash
curl "http://127.0.0.1:8000/api/scheduled-tasks/?status=active&limit=50&offset=0"
```

### Create task

```bash
curl -X POST "http://127.0.0.1:8000/api/scheduled-tasks/" \
  -H "Content-Type: application/json" \
  -d '{
    "name":"Example Task",
    "schedule_mode":"once",
    "due_at":"2026-03-28T15:00:00+00:00",
    "timezone":"America/New_York",
    "prompt":"Create a report and verify it.",
    "execution_preset":"standard"
  }'
```

### Get one task

```bash
curl "http://127.0.0.1:8000/api/scheduled-tasks/<TASK_ID>?include_slices=true"
```

### Update task

```bash
curl -X PATCH "http://127.0.0.1:8000/api/scheduled-tasks/<TASK_ID>" \
  -H "Content-Type: application/json" \
  -d '{"status":"paused"}'
```

Note: use the dedicated pause/resume endpoints for operational state changes.

### Delete task

```bash
curl -X DELETE "http://127.0.0.1:8000/api/scheduled-tasks/<TASK_ID>"
```

### Pause task

```bash
curl -X POST "http://127.0.0.1:8000/api/scheduled-tasks/<TASK_ID>/pause"
```

### Resume task

```bash
curl -X POST "http://127.0.0.1:8000/api/scheduled-tasks/<TASK_ID>/resume"
```

### Run task now

```bash
curl -X POST "http://127.0.0.1:8000/api/scheduled-tasks/<TASK_ID>/run"
```

### Stop running task

```bash
curl -X POST "http://127.0.0.1:8000/api/scheduled-tasks/<TASK_ID>/stop"
```

## Operational Notes

### Create/update behavior

- schedule fields recompute `next_run_at`
- non-custom execution presets can override timeout/iteration values
- there is a max of 25 active tasks per user

### Run-now behavior

- manual run uses row locking to avoid manual-vs-scheduler races
- if the task is already running with an active lease, the API returns the existing execution instead of double-starting
- daily execution limits are enforced

### Pause/stop behavior

- pause can request cooperative cancellation if a run is active
- stop sets cancellation intent and the executor detects it on heartbeat
- stop is not necessarily instantaneous; it is cooperative

## Verification Guardrails

The executor tracks mutating tools and expects verification for them.

Examples from `margot-backend/app/workers/task_executor.py`:

- Sheets write tools require read-back verification
- Docs write tools require document structure/QA verification
- Slides writes require structure verification
- file/email workflows have additional verification logic

Important implication: a task can look logically complete but still fail if required verification was missing.

## Common Checks

### Task never fires

1. verify `task_executor_enabled`
2. verify `next_run_at`
3. verify task status is `active`

### Manual run says already running

Expected when an active lease exists. Inspect the current execution instead of retrying immediately.

### Stop requested but task did not vanish instantly

Expected. Cancellation is cooperative and tied to executor heartbeat/continuation logic.

### Task finished but status still failed

Check verification requirements. Missing read-back verification for writes can convert an apparently successful run into a failed one.

## Troubleshooting Checklist

1. verify executor config in `app/config.py`
2. inspect task details with `include_slices=true`
3. check whether the task is paused, failed, or actively leased
4. check whether verification guardrails were satisfied
5. remember that scheduled tasks use the task runtime skill and can continue across slices

## Legacy Warning

- do not frame scheduled tasks as an extension of heartbeat/watch
- scheduled tasks are the active standalone automation system
