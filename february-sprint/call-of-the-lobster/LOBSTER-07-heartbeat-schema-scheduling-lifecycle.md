# LOBSTER-07: Heartbeat Extension — Schema Updates, Flexible Scheduling, Alert Lifecycle

**Feature:** Proactive Behavior  
**Priority:** P2  
**Est. Time:** 4-5 hours  
**Dependencies:** None (extends existing production code)  
**Replaces:** Old LOBSTER-07 (monitor database schema) + Old LOBSTER-08 (scheduler service)

---

## Problem

The heartbeat/watch system is production-deployed and substantial (`heartbeat_service.py`, `watch_registry.py`, `watch_evaluators.py`, admin API, 4 DB tables). But it has three limitations that prevent it from being a full proactive monitoring platform:

1. **Fixed 4-slot schedule.** `HEARTBEAT_SCHEDULE = ["09:00", "12:00", "17:00", "21:00"]` is global. Individual watches can only opt into these 4 times. There's no per-watch custom interval (e.g., "every 15 minutes") or cron expression.

2. **No ack/resolve lifecycle.** The watch state machine has `ok`, `triggered`, `error`, `skipped_cooldown` — but no way to acknowledge ("I've seen this, stop bugging me") or resolve ("this is fixed, reset"). Once a watch triggers and the cooldown expires, if the condition persists, it re-triggers with no way to suppress without disabling the watch entirely.

3. **Limited watch types.** `VALID_WATCH_TYPES` only includes `price_below`, `price_above`, `metric_drop_pct`, and `custom`. Common use cases like uptime checks, content change detection, and deadline monitoring require new types.

## Goal

Extend the existing heartbeat/watch system with flexible per-watch scheduling, alert lifecycle management, and schema support for new evaluator types — without breaking any existing functionality.

---

## Current Architecture (Do Not Replace)

| Component | File | What It Does |
|-----------|------|-------------|
| `HeartbeatService` | `app/services/heartbeat_service.py` | Singleton scheduler loop, 60s tick, slot-based execution, claim-first DB locking, ReAct coordinator loop, watch dispatch |
| `watch_registry.py` | `app/services/watch_registry.py` | Watch CRUD, slot execution, evaluation pipeline, cooldown/hysteresis, notification dispatch via `NotificationOrchestrator` |
| `watch_evaluators.py` | `app/services/watch_evaluators.py` | Evaluator base class, `PriceBelowEvaluator`, `PriceAboveEvaluator`, `MetricDropPctEvaluator`, `CustomEvaluator`, evaluator registry |
| Admin API | `app/routers/admin.py` | REST endpoints under `/admin/heartbeat/` for watch CRUD and dry-run |
| DB Tables | Alembic migrations | `heartbeat_log`, `heartbeat_watches`, `heartbeat_watch_state`, `heartbeat_watch_events` |
| Config | `app/config.py` | `heartbeat_enabled: bool = False`, `heartbeat_user_id: str` |

---

## Implementation

### Step 1: Database Migration — Extend Watch Tables

**New file:** `margot-backend/alembic/versions/XXX_extend_heartbeat_watches.py`

Check existing migrations in `alembic/versions/` for naming pattern and previous revision ID.

```python
"""Extend heartbeat watches with flexible scheduling and alert lifecycle.

Revision ID: <generate>
Revises: <previous migration ID>
"""
from alembic import op
import sqlalchemy as sa

def upgrade():
    # --- heartbeat_watches: add flexible scheduling ---
    op.add_column('heartbeat_watches', sa.Column(
        'schedule_mode', sa.String(20), server_default='slot', nullable=False,
        comment="'slot' = legacy slot-based, 'interval' = every N minutes, 'cron' = cron expression"
    ))
    op.add_column('heartbeat_watches', sa.Column(
        'interval_minutes', sa.Integer(), nullable=True,
        comment="For schedule_mode='interval': run every N minutes"
    ))
    op.add_column('heartbeat_watches', sa.Column(
        'cron_expression', sa.String(100), nullable=True,
        comment="For schedule_mode='cron': standard 5-field cron expression"
    ))
    op.add_column('heartbeat_watches', sa.Column(
        'last_interval_run', sa.DateTime(timezone=True), nullable=True,
        comment="Timestamp of last interval/cron execution (for scheduling)"
    ))

    # --- heartbeat_watch_state: add ack/resolve lifecycle ---
    op.add_column('heartbeat_watch_state', sa.Column(
        'acknowledged_at', sa.DateTime(timezone=True), nullable=True,
        comment="When user acknowledged this alert (suppresses re-notification)"
    ))
    op.add_column('heartbeat_watch_state', sa.Column(
        'resolved_at', sa.DateTime(timezone=True), nullable=True,
        comment="When user marked this as resolved (resets state machine)"
    ))
    op.add_column('heartbeat_watch_state', sa.Column(
        'acknowledged_by', sa.String(50), nullable=True,
        comment="'user' (via coordinator tool) or 'auto' (condition cleared)"
    ))

    # --- heartbeat_watches: add seed_message template ---
    op.add_column('heartbeat_watches', sa.Column(
        'seed_message_template', sa.Text(), nullable=True,
        comment="Optional template for notification tap-to-conversation seed message"
    ))

def downgrade():
    op.drop_column('heartbeat_watch_state', 'acknowledged_by')
    op.drop_column('heartbeat_watch_state', 'resolved_at')
    op.drop_column('heartbeat_watch_state', 'acknowledged_at')
    op.drop_column('heartbeat_watches', 'seed_message_template')
    op.drop_column('heartbeat_watches', 'last_interval_run')
    op.drop_column('heartbeat_watches', 'cron_expression')
    op.drop_column('heartbeat_watches', 'interval_minutes')
    op.drop_column('heartbeat_watches', 'schedule_mode')
```

### Step 2: Extend HeartbeatService Scheduler Loop for Interval/Cron Watches

**File:** `margot-backend/app/services/heartbeat_service.py`

The existing `_scheduler_loop()` ticks every 60 seconds and checks the 4 hardcoded slots. Extend it to also evaluate interval-based and cron-based watches on each tick.

Add a new method called from `_check_and_execute()`:

```python
async def _check_and_execute(self):
    """If the current time is within tolerance of a scheduled slot, execute."""
    now = datetime.now(ET)
    
    # Existing slot-based execution (unchanged)
    for scheduled_time in HEARTBEAT_SCHEDULE:
        if self._is_within_tolerance(now, scheduled_time):
            await self._execute_heartbeat(now.date(), scheduled_time, now)
            break  # only one slot per tick

    # NEW: Run interval/cron watches independently of the coordinator slot
    await self._run_interval_watches(now)
```

```python
async def _run_interval_watches(self, now: datetime):
    """Evaluate watches with schedule_mode='interval' or 'cron' that are due."""
    try:
        from app.services.watch_registry import run_interval_watches
        summary = await run_interval_watches(now, settings.heartbeat_user_id)
        if summary and summary.get("evaluated", 0) > 0:
            logger.info(
                "[HEARTBEAT] Interval watches: %d evaluated, %d triggered",
                summary["evaluated"], summary["triggered"],
            )
    except Exception:
        logger.exception("[HEARTBEAT] Interval watch execution failed (non-fatal)")
```

### Step 3: Add Interval Watch Execution to Watch Registry

**File:** `margot-backend/app/services/watch_registry.py`

Add a new function alongside `run_watches_for_slot()`:

```python
async def run_interval_watches(now: datetime, user_id: str) -> Dict[str, Any]:
    """Run watches with schedule_mode='interval' or 'cron' that are due.
    
    Called every 60s from the heartbeat scheduler loop.
    """
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT
                    CAST(id AS text), name, watch_type, target,
                    threshold_numeric, threshold_text, currency, skill_name,
                    cooldown_minutes, hysteresis_pct, prompt_override,
                    schedule_mode, interval_minutes, cron_expression, last_interval_run
                FROM heartbeat_watches
                WHERE user_id = :user_id
                  AND enabled = true
                  AND schedule_mode IN ('interval', 'cron')
                ORDER BY created_at
            """),
            {"user_id": user_id},
        )
        watches = result.fetchall()

    if not watches:
        return {"evaluated": 0, "triggered": 0, "errors": 0}

    summary = {"evaluated": 0, "triggered": 0, "errors": 0}

    for watch_row in watches:
        watch_id = watch_row[0]
        schedule_mode = watch_row[11]
        interval_minutes = watch_row[12]
        cron_expression = watch_row[13]
        last_interval_run = watch_row[14]

        # Check if this watch is due
        if not _is_interval_due(now, schedule_mode, interval_minutes, cron_expression, last_interval_run):
            continue

        # Evaluate (reuse existing single-watch evaluation pipeline)
        try:
            result_status = await _evaluate_single_watch(
                watch_id=watch_id,
                watch_name=watch_row[1],
                watch_type=watch_row[2],
                target=watch_row[3] if isinstance(watch_row[3], dict) else {},
                threshold_numeric=watch_row[4],
                threshold_text=watch_row[5],
                skill_name=watch_row[7],
                cooldown_minutes=watch_row[8],
                hysteresis_pct=watch_row[9] or Decimal("0"),
                prompt_override=watch_row[10],
                date_et=now.date(),
                scheduled_time=now.strftime("%H:%M"),
                user_id=user_id,
            )
            summary["evaluated"] += 1
            if result_status == "triggered":
                summary["triggered"] += 1
            elif result_status == "error":
                summary["errors"] += 1
        except Exception:
            logger.exception("[WATCHES] Interval watch %s failed", watch_id)
            summary["errors"] += 1

        # Update last_interval_run regardless of result
        async with get_db_session() as db:
            await db.execute(
                text("""
                    UPDATE heartbeat_watches 
                    SET last_interval_run = :now 
                    WHERE id = CAST(:wid AS uuid)
                """),
                {"now": now, "wid": watch_id},
            )

    return summary


def _is_interval_due(
    now: datetime,
    schedule_mode: str,
    interval_minutes: Optional[int],
    cron_expression: Optional[str],
    last_run: Optional[datetime],
) -> bool:
    """Check if an interval/cron watch is due for execution."""
    if schedule_mode == "interval":
        if not interval_minutes or interval_minutes < 1:
            return False
        if last_run is None:
            return True  # Never run before
        elapsed = (now - last_run).total_seconds() / 60
        return elapsed >= interval_minutes

    elif schedule_mode == "cron":
        if not cron_expression:
            return False
        try:
            from croniter import croniter
            cron = croniter(cron_expression, last_run or now - timedelta(days=1))
            next_run = cron.get_next(datetime)
            return now >= next_run
        except Exception:
            logger.warning("[WATCHES] Invalid cron expression: %s", cron_expression)
            return False

    return False
```

**Dependency:** Add `croniter` to `requirements.txt`:
```
croniter>=2.0.0
```

### Step 4: Add Ack/Resolve Logic to Watch State Machine

**File:** `margot-backend/app/services/watch_registry.py`

Update `_should_notify()` to respect acknowledged state:

```python
def _should_notify(
    *,
    effective_status: str,
    prior_state: Dict[str, Any],
    cooldown_minutes: int,
) -> tuple:
    if effective_status != "triggered":
        return False, effective_status

    # NEW: If acknowledged, suppress until resolved or condition clears
    if prior_state.get("acknowledged_at") and not prior_state.get("resolved_at"):
        return False, "skipped_acknowledged"

    # Existing cooldown check (unchanged)
    last_notified_at = prior_state.get("last_notified_at")
    # ... rest of existing cooldown logic ...
```

Update `_load_prior_state()` to include the new columns:

```python
async def _load_prior_state(watch_id: str) -> Dict[str, Any]:
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                SELECT last_status, last_notified_at, consecutive_errors,
                       acknowledged_at, resolved_at
                FROM heartbeat_watch_state
                WHERE watch_id = CAST(:watch_id AS uuid)
            """),
            {"watch_id": watch_id},
        )
        row = result.fetchone()
        if row is None:
            return {}
        return {
            "last_status": row[0],
            "last_notified_at": row[1],
            "consecutive_errors": row[2] or 0,
            "acknowledged_at": row[3],
            "resolved_at": row[4],
        }
```

Add ack/resolve functions (called by coordinator tools in LOBSTER-09):

```python
async def acknowledge_watch(watch_id: str, user_id: str, by: str = "user") -> bool:
    """Mark a watch as acknowledged — suppresses re-notification until resolved."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                UPDATE heartbeat_watch_state
                SET acknowledged_at = NOW(), acknowledged_by = :by, updated_at = NOW()
                WHERE watch_id = CAST(:watch_id AS uuid)
                  AND EXISTS (
                      SELECT 1 FROM heartbeat_watches
                      WHERE id = CAST(:watch_id AS uuid) AND user_id = :user_id
                  )
                RETURNING CAST(watch_id AS text)
            """),
            {"watch_id": watch_id, "user_id": user_id, "by": by},
        )
        return result.fetchone() is not None


async def resolve_watch(watch_id: str, user_id: str) -> bool:
    """Mark a watch as resolved — resets state machine for fresh evaluation."""
    async with get_db_session() as db:
        result = await db.execute(
            text("""
                UPDATE heartbeat_watch_state
                SET resolved_at = NOW(),
                    last_status = 'ok',
                    acknowledged_at = NULL,
                    acknowledged_by = NULL,
                    updated_at = NOW()
                WHERE watch_id = CAST(:watch_id AS uuid)
                  AND EXISTS (
                      SELECT 1 FROM heartbeat_watches
                      WHERE id = CAST(:watch_id AS uuid) AND user_id = :user_id
                  )
                RETURNING CAST(watch_id AS text)
            """),
            {"watch_id": watch_id, "user_id": user_id},
        )
        return result.fetchone() is not None
```

### Step 5: Add Feature Flags

**File:** `margot-backend/app/config.py`

```python
# Heartbeat extensions (LOBSTER sprint)
heartbeat_interval_watches_enabled: bool = False  # Enable per-watch interval/cron scheduling
heartbeat_coordinator_tools_enabled: bool = False  # Enable coordinator watch CRUD tools (LOBSTER-09)
```

Gate the new `_run_interval_watches()` call in `heartbeat_service.py`:

```python
async def _check_and_execute(self):
    now = datetime.now(ET)
    for scheduled_time in HEARTBEAT_SCHEDULE:
        if self._is_within_tolerance(now, scheduled_time):
            await self._execute_heartbeat(now.date(), scheduled_time, now)
            break

    # Only run interval watches if feature flag is on
    if settings.heartbeat_interval_watches_enabled:
        await self._run_interval_watches(now)
```

### Step 6: Extend Admin API Validation

**File:** `margot-backend/app/routers/admin.py`

Update `WatchCreate` and `WatchUpdate` Pydantic models to accept the new scheduling fields:

```python
class WatchCreate(BaseModel):
    # ... existing fields ...
    schedule_mode: str = "slot"  # NEW: "slot", "interval", or "cron"
    interval_minutes: Optional[int] = None  # NEW
    cron_expression: Optional[str] = None  # NEW

    @field_validator("schedule_mode")
    @classmethod
    def validate_schedule_mode(cls, v):
        if v not in ("slot", "interval", "cron"):
            raise ValueError("schedule_mode must be 'slot', 'interval', or 'cron'")
        return v

    @field_validator("interval_minutes")
    @classmethod
    def validate_interval(cls, v, info):
        if v is not None and v < 1:
            raise ValueError("interval_minutes must be >= 1")
        return v
```

Update `create_watch()` endpoint to pass new fields through to `watch_registry.create_watch()`.

### Step 7: Update Valid Watch Types

**File:** `margot-backend/app/services/watch_evaluators.py`

Extend the valid types constant to include types that will be implemented in LOBSTER-08:

```python
VALID_WATCH_TYPES = {
    "price_below", "price_above", "metric_drop_pct", "custom",
    # LOBSTER-08 will add evaluators for these:
    "uptime_check", "content_change", "github_pr_stale",
}
```

---

## Files Modified

| File | Change |
|------|--------|
| New Alembic migration | Add columns to `heartbeat_watches` and `heartbeat_watch_state` |
| `app/services/heartbeat_service.py` | Add `_run_interval_watches()`, gate with feature flag |
| `app/services/watch_registry.py` | Add `run_interval_watches()`, `_is_interval_due()`, `acknowledge_watch()`, `resolve_watch()`. Update `_should_notify()` and `_load_prior_state()`. |
| `app/services/watch_evaluators.py` | Extend `VALID_WATCH_TYPES` |
| `app/routers/admin.py` | Extend `WatchCreate`/`WatchUpdate` with scheduling fields |
| `app/config.py` | Add `heartbeat_interval_watches_enabled`, `heartbeat_coordinator_tools_enabled` flags |
| `requirements.txt` | Add `croniter>=2.0.0` |

## Testing

| Scenario | Expected Behavior |
|----------|-------------------|
| Create watch with `schedule_mode='slot'` | Existing behavior — runs at matching HEARTBEAT_SCHEDULE slots |
| Create watch with `schedule_mode='interval', interval_minutes=5` | Runs every 5 minutes independently of heartbeat slots (when flag is on) |
| Create watch with `schedule_mode='cron', cron_expression='*/15 * * * *'` | Runs every 15 minutes via croniter |
| Watch triggers → ack via `acknowledge_watch()` → condition persists | No re-notification while acknowledged |
| Watch triggers → ack → resolve → condition persists | Re-triggers normally (state machine reset) |
| Watch triggers → condition clears naturally | Returns to `ok` status, ack state irrelevant |
| `heartbeat_interval_watches_enabled = False` | Interval watches never execute even if they exist in DB |
| Existing slot-based watches | Completely unchanged behavior |

## Rollback

Run `alembic downgrade -1` to drop the new columns. Remove the `_run_interval_watches()` call from `heartbeat_service.py`. Feature flags default to `False` so disabling is instant.

## Architecture Review Addendum (February 16, 2026)

### Croniter Dependency Verification

Before implementing, verify `croniter` is already in `requirements.txt`. If not, adding a new dependency to a production system has risks (version conflicts, build failures). Steps:
1. `grep croniter requirements.txt` — if missing, add `croniter>=2.0.0`
2. `pip install croniter` in the dev environment and verify no conflicts
3. Add a fallback in `_is_interval_due()` that logs a warning if croniter import fails rather than crashing the entire heartbeat loop

### Migration Rollback Testing

The Alembic migration adds columns to `heartbeat_watches` — a table with live data. Before applying to production:
1. Test `alembic upgrade head` on a copy of the production DB
2. Verify existing slot-based watches still query correctly (the new columns have defaults / are nullable)
3. Test `alembic downgrade -1` works cleanly
4. Verify the downgrade doesn't orphan data (existing watches with `schedule_mode='slot'` default are unaffected)

### Interval/Slot Overlap Behavior

When the 60-second tick coincides with a slot execution, both the slot-based heartbeat coordinator loop AND interval watches could fire simultaneously. The implementation already handles this correctly because:
- Slot execution runs `_execute_heartbeat()` which claims a DB lock (slot-based)
- `_run_interval_watches()` runs independently with per-watch last_run tracking
- They don't compete for the same lock

However, a heavy slot execution (full HEARTBEAT.md coordinator checklist with multiple tool calls) could delay interval watch evaluation if they're in the same async coroutine. The implementation should use `asyncio.create_task()` for `_run_interval_watches()` so it runs concurrently:

```python
async def _check_and_execute(self):
    now = datetime.now(ET)
    for scheduled_time in HEARTBEAT_SCHEDULE:
        if self._is_within_tolerance(now, scheduled_time):
            await self._execute_heartbeat(now.date(), scheduled_time, now)
            break
    
    if settings.heartbeat_interval_watches_enabled:
        # Run concurrently so heavy slot execution doesn't block interval watches
        asyncio.create_task(self._run_interval_watches(now))
```

### Minimum Interval Guard

Add a minimum interval of 1 minute (matching the heartbeat tick rate). A watch with `interval_minutes=0` or negative should be rejected at creation time, not at evaluation time.

## Success Criteria

- [ ] Migration runs cleanly without affecting existing data
- [ ] Migration rollback (`alembic downgrade -1`) works cleanly
- [ ] Slot-based watches continue working identically
- [ ] Interval-based watches run on their configured schedule
- [ ] Cron-based watches evaluate correctly via croniter
- [ ] Ack suppresses re-notification, resolve resets state
- [ ] Feature flags gate all new behavior
- [ ] Admin API accepts new scheduling fields
- [ ] `heartbeat_enabled = False` still prevents everything (existing kill switch)
- [ ] Interval watches run concurrently with slot execution (no blocking)
- [ ] Croniter import failure is non-fatal (logs warning, skips cron watches)
