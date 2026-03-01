# Scheduled Tasks V1 — End-to-End Spec

## Problem

The Scheduled Tasks UI exists on both desktop and iOS but displays hardcoded dummy data. Users cannot create, view, pause, or receive failure notifications for scheduled work. This system is **independent of the existing heartbeat/watch infrastructure** — it is a standalone task scheduling and execution system.

---

## Design Principles

1. **Standalone** — no dependency on heartbeat service, heartbeat_watches, or heartbeat_log. Coexists but does not share tables or workers.
2. **One task type** — every scheduled task is a coordinator execution with a prompt. Simple reminders are just tasks with a `send_notification` prompt. Monitoring is a task with a "check X and notify if Y" prompt.
3. **Own worker** — dedicated `task_executor` worker with its own polling loop, independent schedule.
4. **Failure-aware** — push notifications on failure, auto-disable after repeated failures.

---

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│  Frontend (Desktop / iOS)                                    │
│  ScheduledTasksPage.tsx / ScheduledTasksView.swift           │
│  ↕ REST API                                                  │
├──────────────────────────────────────────────────────────────┤
│  /api/scheduled-tasks router                                 │
│  CRUD + pause/resume + manual trigger                        │
├──────────────────────────────────────────────────────────────┤
│  scheduled_tasks table          task_executions table         │
│  (definition + schedule)        (execution history + output)  │
├──────────────────────────────────────────────────────────────┤
│  Task Executor Worker                                        │
│  - Polls every 15s for due tasks                             │
│  - Claims with FOR UPDATE SKIP LOCKED                        │
│  - Runs coordinator with task prompt + tool allowlist         │
│  - Records result in task_executions                         │
│  - Dispatches failure/success notifications via orchestrator │
├──────────────────────────────────────────────────────────────┤
│  Notification Orchestrator (existing)                        │
│  WS / APNs delivery                                          │
└──────────────────────────────────────────────────────────────┘
```

The only shared dependency is the **Notification Orchestrator** for delivering push notifications — same as any other part of the system that sends notifications.

---

## Data Model

### Table: `scheduled_tasks`

```sql
CREATE TABLE scheduled_tasks (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             VARCHAR(255) NOT NULL,

    -- Display
    name                TEXT NOT NULL,
    description         TEXT,

    -- Schedule
    schedule_mode       VARCHAR(20) NOT NULL DEFAULT 'once',
        -- 'once'      → fires at due_at, then status → 'completed'
        -- 'daily'     → fires daily at time_of_day
        -- 'weekly'    → fires weekly on day_of_week at time_of_day
        -- 'monthly'   → fires monthly on day_of_month at time_of_day
        -- 'interval'  → fires every interval_minutes
        -- 'cron'      → fires on cron_expression
    due_at              TIMESTAMPTZ,             -- for 'once' mode
    time_of_day         VARCHAR(5),              -- "09:00" HH:MM
    day_of_week         SMALLINT,                -- 0=Mon..6=Sun (for 'weekly')
    day_of_month        SMALLINT,                -- 1..28 (for 'monthly')
    interval_minutes    INTEGER,                 -- for 'interval' mode
    cron_expression     TEXT,                    -- for 'cron' mode
    timezone            VARCHAR(50) DEFAULT 'America/New_York',

    -- Execution config
    prompt              TEXT NOT NULL,            -- instruction for the coordinator
    tool_allowlist      TEXT[],                  -- NULL = all tools available
    max_iterations      INTEGER DEFAULT 10,      -- ReAct loop iteration limit
    timeout_seconds     INTEGER DEFAULT 120,     -- execution timeout

    -- Status
    status              VARCHAR(20) NOT NULL DEFAULT 'active',
        -- 'active'    → will execute on schedule
        -- 'paused'    → user paused, skips execution
        -- 'completed' → one-off task that has fired successfully
        -- 'failed'    → auto-disabled after consecutive failures
    is_running          BOOLEAN DEFAULT FALSE,   -- prevents concurrent execution
    last_run_at         TIMESTAMPTZ,
    last_run_status     VARCHAR(20),             -- 'ok' | 'error' | 'timeout'
    last_run_summary    TEXT,                    -- brief result from coordinator
    last_error          TEXT,                    -- error message if failed
    next_run_at         TIMESTAMPTZ,             -- pre-computed next execution time
    run_count           INTEGER DEFAULT 0,
    error_count         INTEGER DEFAULT 0,
    consecutive_errors  INTEGER DEFAULT 0,

    -- Notification preferences
    notify_on_failure   BOOLEAN DEFAULT TRUE,
    notify_on_success   BOOLEAN DEFAULT FALSE,

    -- Metadata
    conversation_id     UUID,                    -- optional: link to a conversation
    metadata            JSONB DEFAULT '{}',
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX ix_scheduled_tasks_user ON scheduled_tasks(user_id, status);
CREATE INDEX ix_scheduled_tasks_due ON scheduled_tasks(next_run_at)
    WHERE status = 'active' AND is_running = FALSE;
```

### Table: `task_executions`

Separate execution history table — keeps `scheduled_tasks` rows lean.

```sql
CREATE TABLE task_executions (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id             UUID NOT NULL REFERENCES scheduled_tasks(id) ON DELETE CASCADE,
    user_id             VARCHAR(255) NOT NULL,

    -- Result
    status              VARCHAR(20) NOT NULL,    -- 'ok' | 'error' | 'timeout'
    summary             TEXT,                    -- coordinator's final response (truncated)
    error               TEXT,                    -- error message if failed
    tool_calls          INTEGER DEFAULT 0,       -- how many tools were invoked
    iterations          INTEGER DEFAULT 0,       -- ReAct loop iterations used
    duration_ms         INTEGER,                 -- wall-clock execution time

    -- Notification sent?
    notification_sent   BOOLEAN DEFAULT FALSE,
    notification_type   VARCHAR(20),             -- 'success' | 'failure'

    -- Audit
    started_at          TIMESTAMPTZ DEFAULT NOW(),
    completed_at        TIMESTAMPTZ,
    created_at          TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX ix_task_executions_task ON task_executions(task_id, created_at DESC);
CREATE INDEX ix_task_executions_user ON task_executions(user_id, created_at DESC);
```

---

## API Endpoints

### Router: `/api/scheduled-tasks`

All endpoints require `user_id` (via `X-User-Id` header or query param).

### List Tasks

```
GET /api/scheduled-tasks?status=active&limit=50&offset=0

Response 200:
{
    "tasks": [
        {
            "id": "uuid",
            "name": "Daily Analytics Report",
            "description": "Pull GA4 metrics and email summary",
            "schedule_mode": "daily",
            "schedule_display": "Daily at 9:00 AM ET",
            "status": "active",
            "last_run_at": "2026-02-25T14:00:00Z",
            "last_run_status": "ok",
            "last_run_summary": "Sent analytics email — sessions up 12%",
            "next_run_at": "2026-02-26T14:00:00Z",
            "run_count": 12,
            "error_count": 1,
            "created_at": "2026-02-14T10:00:00Z"
        }
    ],
    "total": 8,
    "counts": { "active": 5, "paused": 2, "failed": 1 }
}
```

### Create Task

```
POST /api/scheduled-tasks
{
    "name": "Weekly SEO Audit",
    "description": "Check Search Console for ranking drops",
    "schedule_mode": "weekly",
    "day_of_week": 0,
    "time_of_day": "09:00",
    "prompt": "Run a Search Console audit: check for ranking drops >10% in the last 7 days, identify any new crawl errors, and summarize the top 5 gaining and losing queries. Send me a notification with the results.",
    "notify_on_failure": true,
    "notify_on_success": true
}

Response 201:
{
    "id": "uuid",
    "name": "Weekly SEO Audit",
    "status": "active",
    "next_run_at": "2026-03-02T14:00:00Z",
    "schedule_display": "Weekly on Monday at 9:00 AM ET"
}
```

### Get Task (with execution history)

```
GET /api/scheduled-tasks/{task_id}

Response 200:
{
    ...full task object...,
    "executions": [
        {
            "id": "uuid",
            "status": "ok",
            "summary": "Sent analytics email — sessions up 12%",
            "duration_ms": 4200,
            "tool_calls": 5,
            "iterations": 3,
            "started_at": "2026-02-25T14:00:00Z",
            "completed_at": "2026-02-25T14:00:04Z"
        },
        {
            "id": "uuid",
            "status": "error",
            "error": "GA4 API rate limited after 2 attempts",
            "duration_ms": 2100,
            "tool_calls": 2,
            "iterations": 2,
            "started_at": "2026-02-24T14:00:00Z",
            "completed_at": "2026-02-24T14:00:02Z"
        }
    ]
}
```

### Update Task

```
PATCH /api/scheduled-tasks/{task_id}
{
    "time_of_day": "10:00",
    "prompt": "Updated prompt..."
}

Response 200: { ...updated task... }
```

Recomputes `next_run_at` if schedule fields changed.

### Delete Task

```
DELETE /api/scheduled-tasks/{task_id}
Response 204
```

Cascades to `task_executions`.

### Pause / Resume

```
POST /api/scheduled-tasks/{task_id}/pause
POST /api/scheduled-tasks/{task_id}/resume

Response 200: { "id": "...", "status": "paused|active", "next_run_at": "..." }
```

Resume recomputes `next_run_at` and resets `consecutive_errors` to 0.

### Manual Trigger

```
POST /api/scheduled-tasks/{task_id}/run

Response 202:
{
    "execution_id": "uuid",
    "status": "started",
    "message": "Task execution started"
}
```

Runs immediately in background regardless of schedule. Does not affect `next_run_at`.

---

## Task Executor Worker

### `app/workers/task_executor.py`

Modeled on the existing `reminder_worker.py` pattern. Runs as a co-located asyncio task in the FastAPI lifespan (same as the reminder worker).

### Polling Loop

```python
POLL_INTERVAL_IDLE = 15    # seconds — no tasks due
POLL_INTERVAL_BUSY = 2     # seconds — just executed something
BATCH_SIZE = 5             # max tasks to claim per poll
LEASE_SECONDS = 300        # 5 min lease (longer than timeout_seconds)

async def _poll_loop(self):
    while self.running:
        claimed = await self._claim_batch()
        if claimed:
            for task in claimed:
                await self._execute_task(task)
            await asyncio.sleep(POLL_INTERVAL_BUSY)
        else:
            await asyncio.sleep(POLL_INTERVAL_IDLE)
```

### Claiming

```sql
WITH claimable AS (
    SELECT id FROM scheduled_tasks
    WHERE status = 'active'
      AND is_running = FALSE
      AND next_run_at <= NOW()
    ORDER BY next_run_at ASC
    LIMIT :batch_size
    FOR UPDATE SKIP LOCKED
)
UPDATE scheduled_tasks
SET is_running = TRUE, updated_at = NOW()
FROM claimable
WHERE scheduled_tasks.id = claimable.id
RETURNING scheduled_tasks.*
```

### Execution

```python
async def _execute_task(self, task):
    execution_id = uuid4()
    started_at = datetime.now(UTC)

    try:
        # Insert execution row
        await self._insert_execution(execution_id, task, "running")

        # Run coordinator with task prompt
        result = await self._run_coordinator(
            prompt=task.prompt,
            tool_allowlist=task.tool_allowlist,
            max_iterations=task.max_iterations,
            timeout=task.timeout_seconds,
            user_id=task.user_id,
        )

        # Success
        duration = (datetime.now(UTC) - started_at).total_seconds() * 1000
        summary = self._extract_summary(result)

        await self._complete_execution(
            execution_id, "ok", summary, duration, result.tool_calls, result.iterations
        )
        await self._update_task_success(task, summary)

        if task.notify_on_success:
            await self._notify_success(task, summary)

    except asyncio.TimeoutError:
        await self._complete_execution(execution_id, "timeout", error="Execution timed out")
        await self._update_task_failure(task, "Execution timed out")
        if task.notify_on_failure:
            await self._notify_failure(task)

    except Exception as e:
        await self._complete_execution(execution_id, "error", error=str(e))
        await self._update_task_failure(task, str(e))
        if task.notify_on_failure:
            await self._notify_failure(task)

    finally:
        # Release lock and compute next run
        await self._release_and_schedule(task)
```

### Running the Coordinator

```python
async def _run_coordinator(self, prompt, tool_allowlist, max_iterations, timeout, user_id):
    """Execute a non-streaming ReAct loop with the task's prompt."""
    # Load system prompt
    system_prompt = load_coordinator_prompt()

    # Build messages
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt},
    ]

    # Load tools (filtered by allowlist if set)
    tools = await load_all_tools()
    if tool_allowlist:
        tools = [t for t in tools if t["function"]["name"] in tool_allowlist]

    # Always include send_notification so tasks can notify the user
    if "send_notification" not in (tool_allowlist or []):
        tools.append(send_notification_tool_def)

    # Execute ReAct loop with timeout
    async with asyncio.timeout(timeout):
        result = await react_loop(
            messages=messages,
            tools=tools,
            max_iterations=max_iterations,
            user_id=user_id,
        )

    return result
```

### Failure Handling

```python
async def _update_task_failure(self, task, error_msg):
    consecutive = task.consecutive_errors + 1
    new_status = "failed" if consecutive >= 3 else "active"

    await db.execute("""
        UPDATE scheduled_tasks
        SET last_run_at = NOW(),
            last_run_status = 'error',
            last_error = :error,
            error_count = error_count + 1,
            consecutive_errors = :consecutive,
            status = :new_status,
            updated_at = NOW()
        WHERE id = :id
    """, ...)
```

### Failure Notifications

```python
async def _notify_failure(self, task):
    if task.consecutive_errors + 1 >= 3:
        title = f"Task Disabled: {task.name}"
        body = f"Failed 3 times in a row. Paused automatically."
        priority = "high"
    else:
        title = f"Task Failed: {task.name}"
        body = (task.last_error or "Unknown error")[:200]
        priority = "normal"

    await NotificationOrchestrator.get_instance().dispatch(
        user_id=task.user_id,
        title=title,
        body=body,
        event_type="task_failure",
        priority=priority,
        payload={
            "notification_type": "task_failure",
            "task_id": str(task.id),
            "task_name": task.name,
        },
    )
```

### Success Notifications

```python
async def _notify_success(self, task, summary):
    await NotificationOrchestrator.get_instance().dispatch(
        user_id=task.user_id,
        title=task.name,
        body=(summary or "Task completed successfully")[:200],
        event_type="task_success",
        priority="normal",
        payload={
            "notification_type": "task_success",
            "task_id": str(task.id),
            "task_name": task.name,
        },
    )
```

### Schedule Computation

```python
def compute_next_run(task, after=None) -> Optional[datetime]:
    tz = ZoneInfo(task.timezone)
    now = (after or datetime.now(UTC)).astimezone(tz)

    match task.schedule_mode:
        case "once":
            # Already fired → no next run
            return None if task.run_count > 0 else task.due_at

        case "daily":
            h, m = int(task.time_of_day[:2]), int(task.time_of_day[3:])
            next_t = now.replace(hour=h, minute=m, second=0, microsecond=0)
            if next_t <= now:
                next_t += timedelta(days=1)
            return next_t.astimezone(UTC)

        case "weekly":
            h, m = int(task.time_of_day[:2]), int(task.time_of_day[3:])
            days_ahead = (task.day_of_week - now.weekday()) % 7
            next_t = now.replace(hour=h, minute=m, second=0, microsecond=0)
            next_t += timedelta(days=days_ahead)
            if next_t <= now:
                next_t += timedelta(weeks=1)
            return next_t.astimezone(UTC)

        case "monthly":
            h, m = int(task.time_of_day[:2]), int(task.time_of_day[3:])
            next_t = now.replace(day=task.day_of_month, hour=h, minute=m, second=0, microsecond=0)
            if next_t <= now:
                # Advance to next month
                if now.month == 12:
                    next_t = next_t.replace(year=now.year + 1, month=1)
                else:
                    next_t = next_t.replace(month=now.month + 1)
            return next_t.astimezone(UTC)

        case "interval":
            base = task.last_run_at or task.created_at
            return base + timedelta(minutes=task.interval_minutes)

        case "cron":
            from croniter import croniter
            return croniter(task.cron_expression, now).get_next(datetime).astimezone(UTC)
```

### Release and Schedule Next

```python
async def _release_and_schedule(self, task):
    next_run = compute_next_run(task)
    new_status = task.status

    # Mark completed for one-off tasks
    if task.schedule_mode == "once" and task.status == "active":
        new_status = "completed"
        next_run = None

    await db.execute("""
        UPDATE scheduled_tasks
        SET is_running = FALSE,
            next_run_at = :next_run,
            status = :status,
            run_count = run_count + 1,
            updated_at = NOW()
        WHERE id = :id
    """, ...)
```

---

## Frontend Integration

### Desktop (`ScheduledTasksPage.tsx`)

Replace hardcoded `dummyTasks` with API calls:

```typescript
// New API methods
async fetchTasks(status?: string): Promise<TaskListResponse>
async createTask(task: CreateTaskRequest): Promise<ScheduledTask>
async updateTask(id: string, updates: Partial<ScheduledTask>): Promise<ScheduledTask>
async deleteTask(id: string): Promise<void>
async pauseTask(id: string): Promise<ScheduledTask>
async resumeTask(id: string): Promise<ScheduledTask>
async runTask(id: string): Promise<{ execution_id: string }>
```

**Changes to existing UI:**
- Replace `dummyTasks` array with `useEffect` fetch on mount + polling every 30s
- Wire "New Task" button → modal with form (name, description, schedule, prompt)
- Wire three-dot menu → Pause/Resume, Edit, Run Now, Delete
- Add task detail panel (click row) → execution history, last output, error details
- Wire status counts from API response (`counts.active`, etc.)

### iOS (`ScheduledTasksView.swift`)

Replace hardcoded `sampleTasks` with API calls:

```swift
// New APIClient methods
func fetchScheduledTasks() async throws -> [ScheduledTask]
func createScheduledTask(_ request: CreateTaskRequest) async throws -> ScheduledTask
func deleteScheduledTask(id: String) async throws
func pauseScheduledTask(id: String) async throws -> ScheduledTask
func resumeScheduledTask(id: String) async throws -> ScheduledTask
func runScheduledTask(id: String) async throws
```

**Changes to existing UI:**
- Replace `sampleTasks` with `@State private var tasks: [ScheduledTask] = []`
- Add `.task { await loadTasks() }` for data loading
- Wire "+" button → creation sheet
- Add swipe actions (pause/resume, delete)
- Add pull-to-refresh
- Add task detail view on tap

### iOS Notification Tap Handling

Update `NotificationDelegate.swift`:

```swift
case UNNotificationDefaultActionIdentifier:
    let notificationType = userInfo["notification_type"] as? String
    if notificationType == "task_failure" || notificationType == "task_success" {
        info["navigate_to"] = "scheduled_tasks"
        if let taskId = userInfo["task_id"] as? String {
            info["task_id"] = taskId
        }
    }
```

---

## Example Tasks

### Simple Reminder
```json
{
    "name": "Follow up with client",
    "schedule_mode": "once",
    "due_at": "2026-02-27T18:00:00Z",
    "prompt": "Send me a notification reminding me to follow up with the Gate Depot client about the proposal.",
    "notify_on_failure": true
}
```

### Daily Report
```json
{
    "name": "Daily Analytics Report",
    "schedule_mode": "daily",
    "time_of_day": "09:00",
    "prompt": "Pull yesterday's GA4 metrics for Gate Depot (sessions, revenue, top pages). Compare to the prior day. Send me a notification with a 2-sentence summary. If revenue dropped more than 20%, mark it as high priority.",
    "notify_on_success": true,
    "notify_on_failure": true
}
```

### Weekly Audit
```json
{
    "name": "Weekly SEO Audit",
    "schedule_mode": "weekly",
    "day_of_week": 0,
    "time_of_day": "09:00",
    "prompt": "Run a Search Console audit for gatedepot.com: check for ranking drops >10% in the last 7 days, identify new crawl errors, and summarize top 5 gaining and losing queries. Send me the results as a notification.",
    "tool_allowlist": ["gcloud_search_console_query", "gcloud_top_queries", "gcloud_top_pages", "send_notification"],
    "notify_on_failure": true,
    "notify_on_success": true
}
```

### Price Monitor
```json
{
    "name": "Competitor Price Check",
    "description": "Alert when competitor drops below $49",
    "schedule_mode": "interval",
    "interval_minutes": 360,
    "prompt": "Search the web for 'CompetitorCo Widget Pro price'. Extract the current price. If it's below $49, send me a high-priority notification with the current price. If it's $49 or above, do nothing.",
    "notify_on_failure": true
}
```

---

## Implementation Order

| Phase | Scope | Files | Effort |
|-------|-------|-------|--------|
| **1** | DB migration | `alembic/versions/add_scheduled_tasks.py` | S |
| **2** | REST API (CRUD) | `app/routers/scheduled_tasks.py`, register in `main.py` | M |
| **3** | Task executor worker | `app/workers/task_executor.py`, register in lifespan | L |
| **4** | Desktop frontend wiring | `ScheduledTasksPage.tsx`, API client | M |
| **5** | iOS frontend wiring | `ScheduledTasksView.swift`, `APIClient.swift` | M |
| **6** | Task creation UI (both) | New modal/sheet components | M |
| **7** | Execution history views | Both platforms | S |

Phase 2 unblocks Phase 4 + 5 in parallel. Phase 3 can proceed independently.

---

## Open Questions

1. **Task creation UX**: Form-based, or describe in natural language and let the coordinator parse it into task fields? (Recommend: form for v1, natural language for v2.)
2. **Tool allowlist defaults**: All tools if NULL, or a safe subset? (Recommend: all tools, per-task override.)
3. **Execution history retention**: How long? (Recommend: 90 days, then prune via maintenance task.)
4. **Cost guardrails**: Max active tasks per user? Max executions per day? (Recommend: 20 active tasks, 100 executions/day for v1.)
5. **Coordinator model**: Same model as main coordinator (`x-ai/grok-4.1-fast`), or allow per-task model selection? (Recommend: same model for v1, per-task for v2.)
