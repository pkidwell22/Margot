# Heartbeat System Inventory

Scheduled background service that runs health checks at fixed times (09:00, 12:00, 17:00, 21:00 ET) and evaluates user-defined watches with iOS push notifications.

---

## heartbeat_service.py

### HeartbeatMetrics
In-memory counters (process-local, resets on restart): executed, errors, timeouts, triggers, notifications, durations (last 100).

### HeartbeatService
Main service with claim-first execution pipeline:

- **Scheduler loop** — Runs every 60s, checks if a scheduled slot is due (±5 min tolerance), calls the coordinator.
- **Claim slot** — `INSERT...ON CONFLICT DO NOTHING` for exactly-once execution across instances.
- **Skip checks** — Quiet hours (0–9 AM ET), boot grace (first 2 min), active conversation (user message within 10 min).
- **Coordinator loop** — Non-streaming ReAct loop (max 15 iterations, 90s timeout) with tool allowlist enforcement, notification cap (max 5), and PII sanitization.
- **Watch execution** — Fire-and-forget call to `run_watches_for_slot()` after coordinator finishes.
- **Dry-run mode** — Same pipeline without DB writes; supports simulated time and watch filtering.

### Utility functions
- `_extract_tool_call_fields()` — Normalize tool call payloads (object or dict) into (id, name, arguments_json).
- `_sanitize_log_text()` — Redact emails, phone numbers, calendar titles, and long tokens before persisting.

---

## watch_registry.py

### CRUD
- `create_watch()`, `list_watches()`, `get_watch()`, `update_watch()`, `delete_watch()` — Standard operations on `heartbeat_watches` table. Update resets state if `watch_type` changes.

### Slot execution
- `run_watches_for_slot()` — Load enabled watches matching the current slot, evaluate each with a 30s per-watch timeout under a 90s global budget.
- `evaluate_watch_dry_run()` — Single watch evaluation without persisting state/events.

### Single watch evaluation
`_evaluate_single_watch()` pipeline:
1. Load prior state
2. Run evaluator with timeout
3. Apply hysteresis (prevent oscillation at threshold boundary)
4. Check notification decision (cooldown + transition-only)
5. Send notification if triggered
6. Persist state and audit event

### Decision logic
- `_apply_hysteresis()` — Sticky "triggered" status until value crosses threshold ± hysteresis band.
- `_should_notify()` — Only notify on ok→triggered transition, respecting cooldown.
- `_send_watch_notification()` — Dispatch via NotificationOrchestrator with dedupe key.

### State management
- `_load_prior_state()` — Read from `heartbeat_watch_state`.
- `_persist_state_and_event()` — Upsert state + insert audit event.

---

## watch_evaluators.py

### WatchEvaluator (abstract base)
`async evaluate(watch_id, target, threshold_numeric, threshold_text, execute_tool, user_id)` → `EvalResult`

### EvalResult
Dataclass: `watch_id`, `status` (ok/triggered/error), `observed_numeric`, `observed_text`, `reason`, `error_transient`.

### Evaluator subclasses

| Type | Trigger condition | Tool used |
|------|-------------------|-----------|
| **PriceBelowEvaluator** | price < threshold | search_web |
| **PriceAboveEvaluator** | price > threshold | search_web |
| **MetricDropPctEvaluator** | GA4 metric drops > threshold % vs prior period | gcloud_run_ga4_report |
| **CustomEvaluator** | Configurable: numeric_lt, numeric_gt, text_contains, llm_judge | Any allowed tool |

### Utilities
- `parse_price()` — Extract first price from text via regex.
- `parse_ga4_metric()` — Extract metric value from GA4 tool result (JSON or regex fallback).
- `get_evaluator()` — Registry lookup by watch_type.

---

## Database Tables

| Table | Purpose |
|-------|---------|
| `heartbeat_log` | Exactly-once execution log (unique on date+slot) |
| `heartbeat_watches` | Watch definitions (JSONB target, schedule_slots, thresholds) |
| `heartbeat_watch_state` | Current state per watch (last status, last notified) |
| `heartbeat_watch_events` | Audit trail of evaluations |

---

## Config

| Setting | Default | Purpose |
|---------|---------|---------|
| `heartbeat_enabled` | `False` | Enable/disable service |
| `heartbeat_user_id` | `c1d707fd-...` | Target user ID |

### Tool allowlists

**HEARTBEAT_ALLOWED_TOOLS**: search_web, gmail_search, calendar_list_events, ga4_report, search_console_query, github_list_pull_requests, send_notification

**WATCH_ALLOWED_TOOLS**: Same as above minus send_notification.
