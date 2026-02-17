# CLEANUP-04: LOBSTER Heartbeat Reconciliation

**Priority**: P0 — Must be resolved before starting LOBSTER-07/08/09  
**Estimated Time**: 2-3 hours (audit + ticket rewrites)  
**Risk**: If skipped, LOBSTER-07/08/09 will build parallel systems that duplicate existing code

---

## Discovery

During the CLEANUP filesystem audit, we confirmed that the heartbeat/watch system is **fully implemented production code**, not specs or stubs:

| File | Size | What It Does |
|------|------|--------------|
| `app/services/heartbeat_service.py` | ~500+ lines | Scheduled background check runner. Runs at 09:00, 12:00, 17:00, 21:00 ET. Quiet hours 00:00-09:00. Has tool restrictions, notification budgets, metrics tracking. |
| `app/services/watch_registry.py` | 32KB | Full CRUD against `heartbeat_watches` DB table. Watch evaluation with per-watch timeouts (30s) and slot budgets (90s). Cooldown/hysteresis notification logic. Audit event persistence. |
| `app/services/watch_evaluators.py` | Unknown | Evaluator classes for different watch types (at minimum referenced by watch_registry via `get_evaluator()`). |

### Config flags (from `app/config.py`):
- `heartbeat_enabled` — gates the service in `main.py` lifespan
- `heartbeat_user_id` — single-user assumption (hardcoded user scope)

### Startup behavior (from `main.py`):
```python
if settings.heartbeat_enabled:
    heartbeat_svc = get_heartbeat_service()
    await heartbeat_svc.start()
    app.state.heartbeat_service = heartbeat_svc
```

### Allowed tools during heartbeat:
```python
HEARTBEAT_ALLOWED_TOOLS = {
    "search_web",
    "gcloud_gmail_search_messages",
    "gcloud_calendar_list_events",
    "gcloud_run_ga4_report",
    "gcloud_search_console_query",
    "github_list_pull_requests",
    "send_notification",
}
```

### DB schema (from watch_registry.py SQL):
Table `heartbeat_watches` with columns:
- `id`, `user_id`, `name`, `enabled`, `watch_type`
- `schedule_slots` (per-watch schedule override)
- `target` (JSONB), `threshold_numeric`, `threshold_text`, `currency`
- `skill_name`, `cooldown_minutes`, `hysteresis_pct`, `prompt_override`
- `created_at`, `updated_at`

---

## Impact on LOBSTER Tickets

### LOBSTER-07 (Monitor Database Schema)
**Original plan**: Create new `monitors`, `monitor_runs`, `monitor_alerts` tables from scratch.  
**Reality**: `heartbeat_watches` table already exists with watch definitions, thresholds, cooldowns, and per-watch scheduling. There may also be companion tables for watch state and audit events (need to verify in watch_registry.py SQL).  
**Action needed**: Audit the existing schema. Determine if LOBSTER-07 should extend the existing tables or if the new schema design is sufficiently different to warrant separate tables. If extending, LOBSTER-07 becomes an ALTER TABLE migration, not CREATE TABLE.

### LOBSTER-08 (Scheduler Service)
**Original plan**: Build a new scheduler service with cron-like intervals.  
**Reality**: `heartbeat_service.py` IS a scheduler — it runs on fixed time slots, manages active conversation detection, respects quiet hours, and has boot grace periods. It evaluates all watches at each slot via `watch_registry`.  
**Action needed**: Determine if LOBSTER-08 should extend heartbeat_service or replace it. The existing service uses fixed time slots (09:00, 12:00, 17:00, 21:00) rather than arbitrary intervals. If LOBSTER needs flexible per-monitor intervals (every 5 minutes, every hour), the existing scheduler may need to be refactored rather than built from scratch.

### LOBSTER-09 (Built-in Monitors / Coordinator Watch Tools)
**Original plan**: Create watch CRUD tools for the coordinator and build alert injection into chat messages.  
**Reality**: Watch CRUD already exists in `watch_registry.py` (`create_watch`, `list_watches`, and likely update/delete). What's missing is coordinator-facing tool wrappers and the alert injection into chat messages.  
**Action needed**: LOBSTER-09 may reduce to: (1) wrapping existing CRUD functions as coordinator tools, (2) building the alert injection into message construction. The watch evaluation and notification logic already exist.

### LOBSTER-10/11 (Consolidated into LOBSTER-09)
These were already folded into other tickets. No additional impact, but the "Replaces" header should note the existing heartbeat system.

---

## Required Audit (Step 1 of this ticket)

Before rewriting LOBSTER-07/08/09, Claude Code must produce a complete inventory of the existing system. Run CLEANUP-01 Step 7 first (which creates `HEARTBEAT_INVENTORY.md`), then extend it with:

### 1. Full watch_registry.py function inventory
```bash
grep -n "^async def\|^def\|^class" app/services/watch_registry.py
```
Document every public function with its signature and purpose.

### 2. Full watch_evaluators.py class inventory
```bash
grep -n "^class\|^async def\|^def" app/services/watch_evaluators.py
```
Document every evaluator class and what watch types it handles.

### 3. Database tables
```bash
grep -n "heartbeat_\|watch_\|audit_" app/services/watch_registry.py app/services/heartbeat_service.py app/services/watch_evaluators.py
```
List every table referenced in SQL queries.

### 4. Notification integration
How do watches currently send notifications? Do they use `send_notification` tool, `APNsService` directly, or something else?

### 5. Admin API endpoints
```bash
grep -n "heartbeat\|watch" app/routers/admin.py
```
Are there existing admin endpoints for watch management?

---

## Decision Matrix

After the audit, make one of these calls for each LOBSTER ticket:

| Scenario | LOBSTER-07 | LOBSTER-08 | LOBSTER-09 |
|----------|------------|------------|------------|
| **Existing system is sufficient** | ALTER TABLE only | Extend heartbeat_service | Wrap existing CRUD as tools |
| **Existing system needs major changes** | New tables + migration from old | Refactor heartbeat_service | New tools + migrate watch data |
| **Existing system is incompatible** | New tables (keep old for backward compat) | New scheduler (deprecate heartbeat) | New tools (both systems coexist) |

The audit results will determine which row applies. Do NOT start LOBSTER-07/08/09 until this decision is made.

---

## Files to Audit

- `app/services/heartbeat_service.py`
- `app/services/watch_registry.py`
- `app/services/watch_evaluators.py`
- `app/routers/admin.py` (for existing heartbeat/watch endpoints)
- `app/config.py` (for heartbeat-related settings)
- Database migration files (if any exist for `heartbeat_watches` table)
