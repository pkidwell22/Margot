# LOBSTER-09: Coordinator Watch Tools & Pending Alert Injection

**Feature:** Proactive Behavior  
**Priority:** P2  
**Est. Time:** 5-7 hours  
**Dependencies:** LOBSTER-07 (schema + lifecycle), LOBSTER-08 (new evaluator types)  
**Replaces:** Old LOBSTER-10 (alert dispatcher) + Old LOBSTER-11 (monitor CRUD coordinator tools)

---

## Problem

The heartbeat/watch system is admin-API-only. Patrick has to use `curl` or a REST client to create, list, or manage watches. The coordinator has zero awareness that watches exist — it can't create them, it can't tell Patrick what's running, and it can't surface watch results in conversation.

This is the critical gap between "an ops tool" and "hey Margot, watch this price for me."

Additionally, when watches trigger between conversations, there's no mechanism to inject those findings into the next chat. Patrick has to manually check the admin API or rely on push notifications.

## Goal

1. **Coordinator tools:** `create_watch`, `list_watches`, `toggle_watch`, `delete_watch`, `acknowledge_watch` — so Patrick can manage watches through natural language
2. **Pending alert injection:** When Patrick starts a new conversation, any triggered watches since his last message get injected into the coordinator's context
3. **Schedule parsing:** Natural language → scheduling config ("every 30 minutes", "daily at 7am")

---

## Architecture Review — Tool Assembly Path (February 16, 2026)

### Concrete Injection Points

**Tool registration:** `chat.py:initialize_tools_cache()` (line 627). Append `WATCH_TOOL_DEFINITIONS` to `tools` list before `_TOOLS_CACHE = tools` at line 870, gated by `settings.heartbeat_coordinator_tools_enabled`.

**Tool dispatch:** `chat.py:execute_tool_call()` (line 1414). Add routing:
```python
WATCH_TOOL_NAMES = {"create_watch", "list_watches", "toggle_watch", "delete_watch", "acknowledge_watch"}
elif function_name in WATCH_TOOL_NAMES:
    return await execute_watch_tool(function_name, arguments, user_id)
```

**Display names:** Add entries to `TOOL_DISPLAY_NAMES` dict at `chat.py:386`.

### CRITICAL: Alert Injection Position (Prompt Cache Preservation)

The message structure at LLM call time is:
```
messages[0]: system prompt (static → cached by OpenRouter)
messages[1]: context (date + memory + skills → semi-static, cache invalidated if changed)
messages[2..N-1]: conversation history (dynamic)
messages[N]: user query (always unique)
```

**DO NOT inject alerts into `messages[1]`.** This would invalidate the prompt cache on every request that has pending alerts, significantly increasing token costs.

**Instead, inject as a new system message at `messages[N-1]`** (right before the user query). This keeps the cached prefix (messages[0] and [1]) stable:

```python
# In the chat handler, before the ReAct loop:
if settings.heartbeat_coordinator_tools_enabled:
    alert_context = await get_pending_alert_context(user_id)
    if alert_context:
        # Insert BEFORE the last message (user query), NOT into messages[1]
        messages.insert(-1, {"role": "system", "content": alert_context})
```

### Additional Fixes

**Watch name uniqueness:** Add a DB-level UNIQUE constraint on `(user_id, LOWER(name))` in the heartbeat_watches table to prevent race conditions on simultaneous creation. The check-then-insert in `_handle_create_watch` is a courtesy check; the DB constraint is the safety net.

**Schedule parsing disambiguation:** When the parser can't confidently determine intent (e.g., "monitor every day" — which slot?), default to the most conservative option (all 4 daily slots) and have the coordinator confirm: "I've set this to check at 9am, 12pm, 5pm, and 9pm ET. Want me to change the schedule?"

**Watch execution history (P2):** The `heartbeat_watch_events` table tracks triggers but not non-triggering evaluations. For debugging ("why didn't my watch fire?"), add a lightweight `evaluation_log` — even just the last 10 evaluations per watch stored in JSONB on `heartbeat_watch_state`.

**Watch editing (P2):** Consider adding an `edit_watch` coordinator tool that accepts partial updates (change threshold, schedule, or name). Currently users must delete and recreate.

---

## Implementation

### Step 1: Schedule Parser Utility

**New file:** `margot-backend/app/services/schedule_parser.py`

The coordinator will receive natural language like "every 30 minutes" or "daily at 7am" and needs to convert it to the scheduling fields from LOBSTER-07.

```python
"""Parse natural language schedules into watch scheduling config."""

import re
from typing import Dict, Any


def parse_schedule(text: str) -> Dict[str, Any]:
    """Parse a schedule description into heartbeat_watches scheduling fields.
    
    Returns dict with:
        schedule_mode: "slot" | "interval" | "cron"
        schedule_slots: list[str]  (for slot mode)
        interval_minutes: int  (for interval mode)
        cron_expression: str  (for cron mode)
    """
    text_lower = text.lower().strip()

    # --- Interval patterns ---
    # "every 30 minutes", "every 2 hours", "every 1 day"
    interval_match = re.search(
        r'every\s+(\d+)\s*(min(?:ute)?s?|hours?|hrs?|h|days?|d)',
        text_lower,
    )
    if interval_match:
        num = int(interval_match.group(1))
        unit = interval_match.group(2)
        if unit.startswith('h'):
            minutes = num * 60
        elif unit.startswith('d'):
            minutes = num * 1440
        else:
            minutes = num
        return {
            "schedule_mode": "interval",
            "interval_minutes": max(1, minutes),
        }

    # --- Simple interval keywords ---
    if "hourly" in text_lower:
        return {"schedule_mode": "interval", "interval_minutes": 60}

    # --- Daily with time ---
    # "daily at 7am", "daily at 9:30 PM", "every day at 14:00"
    if "daily" in text_lower or "every day" in text_lower:
        time_match = re.search(
            r'(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?',
            text_lower,
        )
        if time_match:
            hour = int(time_match.group(1))
            minute = int(time_match.group(2) or 0)
            ampm = time_match.group(3)
            if ampm == 'pm' and hour != 12:
                hour += 12
            elif ampm == 'am' and hour == 12:
                hour = 0
            return {
                "schedule_mode": "cron",
                "cron_expression": f"{minute} {hour} * * *",
            }
        return {"schedule_mode": "cron", "cron_expression": "0 9 * * *"}

    # --- Explicit slot selection ---
    # "morning and evening", "at 9am and 5pm"
    slot_map = {
        "morning": "09:00", "9am": "09:00", "9:00": "09:00",
        "noon": "12:00", "midday": "12:00", "12pm": "12:00", "12:00": "12:00",
        "afternoon": "17:00", "evening": "17:00", "5pm": "17:00", "17:00": "17:00",
        "night": "21:00", "9pm": "21:00", "21:00": "21:00",
    }
    matched_slots = []
    for keyword, slot in slot_map.items():
        if keyword in text_lower and slot not in matched_slots:
            matched_slots.append(slot)
    if matched_slots:
        return {
            "schedule_mode": "slot",
            "schedule_slots": sorted(matched_slots),
        }

    # --- Raw cron expression ---
    cron_match = re.match(
        r'^[\d*,/\-]+\s+[\d*,/\-]+\s+[\d*,/\-]+\s+[\d*,/\-]+\s+[\d*,/\-]+$',
        text_lower,
    )
    if cron_match:
        return {"schedule_mode": "cron", "cron_expression": text_lower}

    # --- Default: all 4 slots ---
    return {
        "schedule_mode": "slot",
        "schedule_slots": ["09:00", "12:00", "17:00", "21:00"],
    }


def describe_schedule(watch: dict) -> str:
    """Human-readable description of a watch's schedule."""
    mode = watch.get("schedule_mode", "slot")
    if mode == "interval":
        mins = watch.get("interval_minutes", 60)
        if mins >= 1440:
            return f"every {mins // 1440} day{'s' if mins >= 2880 else ''}"
        if mins >= 60:
            hours = mins // 60
            return f"every {hours} hour{'s' if hours > 1 else ''}"
        return f"every {mins} minute{'s' if mins > 1 else ''}"
    elif mode == "cron":
        return f"cron: {watch.get('cron_expression', '?')}"
    else:
        slots = watch.get("schedule_slots", [])
        if slots:
            return f"at {', '.join(slots)} ET"
        return "default schedule (4x daily)"
```

### Step 2: Watch Tool Definitions

**New file:** `margot-backend/app/services/watch_tools.py`

Define the tool schemas and execution handlers. These follow the same pattern as existing coordinator tools.

```python
"""Coordinator tools for managing heartbeat watches."""

import json
import logging
from typing import Any, Dict, Optional

from app.config import settings
from app.services.schedule_parser import parse_schedule, describe_schedule

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Tool Definitions (added to coordinator tool cache)
# ─────────────────────────────────────────────────────────────────────────────

WATCH_TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "create_watch",
            "description": (
                "Create a proactive watch that monitors a condition on a schedule and "
                "sends push notifications when triggered. "
                "Types: uptime_check (website up/down), price_below/price_above (price alerts), "
                "metric_drop_pct (GA4 traffic drops), github_pr_stale (stale PRs), "
                "content_change (page content changes), custom (flexible tool+comparison). "
                "Use when the user says 'alert me if...', 'watch for...', 'monitor...', 'let me know when...'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Short descriptive name, e.g. 'Gate Depot Uptime', 'BTC Price Alert'",
                    },
                    "watch_type": {
                        "type": "string",
                        "enum": [
                            "uptime_check", "content_change", "github_pr_stale",
                            "price_below", "price_above", "metric_drop_pct", "custom",
                        ],
                        "description": "Type of watch to create",
                    },
                    "schedule": {
                        "type": "string",
                        "description": (
                            "How often to check. Examples: 'every 30 minutes', 'hourly', "
                            "'daily at 7am', 'morning and evening', 'every 5 minutes'"
                        ),
                    },
                    "target": {
                        "type": "object",
                        "description": (
                            "Watch-specific config. "
                            "uptime_check: {url: '...'}. "
                            "content_change: {url: '...'}. "
                            "github_pr_stale: {owner: '...', repo: '...'}. "
                            "price_below/above: {query: 'search query for price'}. "
                            "metric_drop_pct: {metric: 'sessions', property_id: '...'}. "
                            "custom: {tool_name: '...', tool_args: {...}, comparison: 'numeric_lt|numeric_gt|text_contains|llm_judge'}."
                        ),
                    },
                    "threshold_numeric": {
                        "type": "number",
                        "description": "Numeric threshold (required for price and metric watches)",
                    },
                    "cooldown_minutes": {
                        "type": "integer",
                        "description": "Minutes between re-notifications for the same condition (default: 720 = 12 hours)",
                    },
                },
                "required": ["name", "watch_type", "schedule", "target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_watches",
            "description": "List all configured watches with their status, schedule, and last evaluation results.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "toggle_watch",
            "description": "Enable or disable a watch by name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Watch name"},
                    "enabled": {"type": "boolean", "description": "true to enable, false to disable"},
                },
                "required": ["name", "enabled"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_watch",
            "description": "Permanently delete a watch by name.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Watch name to delete"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "acknowledge_watch",
            "description": (
                "Acknowledge a triggered watch — suppresses re-notifications until the condition "
                "clears or you resolve it. Use when the user says 'I've seen it', 'got it', "
                "'acknowledge that', 'stop alerting me about X'."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Watch name to acknowledge"},
                },
                "required": ["name"],
            },
        },
    },
]


# ─────────────────────────────────────────────────────────────────────────────
# Tool Execution Handlers
# ─────────────────────────────────────────────────────────────────────────────

async def execute_watch_tool(tool_name: str, arguments: Dict[str, Any], user_id: str) -> dict:
    """Route watch tool calls to the appropriate handler."""
    handlers = {
        "create_watch": _handle_create_watch,
        "list_watches": _handle_list_watches,
        "toggle_watch": _handle_toggle_watch,
        "delete_watch": _handle_delete_watch,
        "acknowledge_watch": _handle_acknowledge_watch,
    }
    handler = handlers.get(tool_name)
    if not handler:
        return {"success": False, "content": f"Unknown watch tool: {tool_name}"}
    
    try:
        return await handler(arguments, user_id)
    except Exception as e:
        logger.exception("[WATCH_TOOLS] %s failed", tool_name)
        return {"success": False, "content": f"Error: {e}"}


async def _handle_create_watch(args: Dict[str, Any], user_id: str) -> dict:
    from app.services.watch_registry import create_watch, list_watches

    # Parse schedule
    schedule_config = parse_schedule(args.get("schedule", ""))

    # Build watch data matching create_watch()'s expected format
    watch_data = {
        "name": args["name"],
        "watch_type": args["watch_type"],
        "target": args.get("target", {}),
        "threshold_numeric": args.get("threshold_numeric"),
        "threshold_text": args.get("threshold_text"),
        "cooldown_minutes": args.get("cooldown_minutes", 720),
    }

    # Apply scheduling
    if schedule_config.get("schedule_mode") == "slot":
        watch_data["schedule_slots"] = schedule_config.get(
            "schedule_slots", ["09:00", "12:00", "17:00", "21:00"]
        )
    # For interval/cron, the fields are added to watch_data and 
    # create_watch() needs to persist them (LOBSTER-07 added these columns)
    if schedule_config.get("schedule_mode") in ("interval", "cron"):
        watch_data["schedule_mode"] = schedule_config["schedule_mode"]
        if "interval_minutes" in schedule_config:
            watch_data["interval_minutes"] = schedule_config["interval_minutes"]
        if "cron_expression" in schedule_config:
            watch_data["cron_expression"] = schedule_config["cron_expression"]

    # Check for duplicate name
    existing = await list_watches(user_id)
    for w in existing:
        if w["name"].lower() == args["name"].lower():
            return {
                "success": False,
                "content": f"Watch '{args['name']}' already exists. Delete it first or choose a different name.",
            }

    watch = await create_watch(watch_data, user_id)
    schedule_desc = describe_schedule({**watch, **schedule_config})

    return {
        "success": True,
        "content": (
            f"Watch '{watch['name']}' created and active.\n"
            f"Type: {watch['watch_type']}\n"
            f"Schedule: {schedule_desc}\n"
            f"Cooldown: {watch.get('cooldown_minutes', 720)} minutes between alerts\n"
            f"Alerts will be pushed to your phone and mentioned in chat."
        ),
    }


async def _handle_list_watches(args: Dict[str, Any], user_id: str) -> dict:
    from app.services.watch_registry import list_watches

    watches = await list_watches(user_id)
    if not watches:
        return {"success": True, "content": "No watches configured. Say 'alert me if...' to create one."}

    lines = []
    for w in watches:
        status_icon = {
            "ok": "OK", "triggered": "TRIGGERED", "error": "ERR",
            "skipped_cooldown": "COOLDOWN", "skipped_acknowledged": "ACKED",
        }.get(w.get("state", {}).get("last_status", ""), "—")

        enabled = "ON" if w["enabled"] else "OFF"
        schedule_desc = describe_schedule(w)
        last_eval = w.get("state", {}).get("last_evaluated_at", "never")

        lines.append(
            f"- {w['name']} [{enabled}] ({w['watch_type']})\n"
            f"  Schedule: {schedule_desc}\n"
            f"  Status: {status_icon}\n"
            f"  Last checked: {last_eval}"
        )

    return {"success": True, "content": "\n".join(lines)}


async def _handle_toggle_watch(args: Dict[str, Any], user_id: str) -> dict:
    from app.services.watch_registry import list_watches, update_watch

    name = args["name"]
    enabled = args["enabled"]

    watches = await list_watches(user_id)
    match = next((w for w in watches if w["name"].lower() == name.lower()), None)
    if not match:
        return {"success": False, "content": f"Watch '{name}' not found."}

    await update_watch(match["id"], user_id, {"enabled": enabled})
    status = "enabled" if enabled else "disabled"
    return {"success": True, "content": f"Watch '{match['name']}' {status}."}


async def _handle_delete_watch(args: Dict[str, Any], user_id: str) -> dict:
    from app.services.watch_registry import list_watches, delete_watch

    name = args["name"]
    watches = await list_watches(user_id)
    match = next((w for w in watches if w["name"].lower() == name.lower()), None)
    if not match:
        return {"success": False, "content": f"Watch '{name}' not found."}

    await delete_watch(match["id"], user_id)
    return {"success": True, "content": f"Watch '{match['name']}' deleted."}


async def _handle_acknowledge_watch(args: Dict[str, Any], user_id: str) -> dict:
    from app.services.watch_registry import list_watches, acknowledge_watch

    name = args["name"]
    watches = await list_watches(user_id)
    match = next((w for w in watches if w["name"].lower() == name.lower()), None)
    if not match:
        return {"success": False, "content": f"Watch '{name}' not found."}

    success = await acknowledge_watch(match["id"], user_id)
    if success:
        return {
            "success": True,
            "content": (
                f"Watch '{match['name']}' acknowledged. "
                f"You won't be re-notified until the condition clears or you resolve it."
            ),
        }
    return {"success": False, "content": f"Could not acknowledge watch '{name}' — it may not be in a triggered state."}
```

### Step 3: Register Watch Tools in Coordinator Tool Cache

**File:** `margot-backend/app/routers/chat.py`

Find where the tool cache is built (likely `initialize_tools_cache()` or equivalent). Add the watch tools conditionally:

```python
from app.services.watch_tools import WATCH_TOOL_DEFINITIONS, execute_watch_tool

async def initialize_tools_cache():
    global _TOOLS_CACHE
    tools = []
    # ... existing tool loading ...

    # Add watch management tools (gated by feature flag)
    if settings.heartbeat_coordinator_tools_enabled:
        tools.extend(WATCH_TOOL_DEFINITIONS)

    _TOOLS_CACHE = tools
```

Add routing in `execute_tool_call()`:

```python
WATCH_TOOL_NAMES = {"create_watch", "list_watches", "toggle_watch", "delete_watch", "acknowledge_watch"}

async def execute_tool_call(function_name, arguments, user_query, user_id):
    # ... existing routing ...

    if function_name in WATCH_TOOL_NAMES:
        return await execute_watch_tool(function_name, arguments, user_id)

    # ... rest of existing routing ...
```

### Step 4: Pending Alert Injection Into Coordinator Context

When Patrick sends a message, check for triggered watches since his last interaction and inject a summary into the coordinator's system context.

**New file:** `margot-backend/app/services/pending_alerts.py`

```python
"""Inject pending watch alerts into coordinator context."""

import logging
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import text
from app.database import get_db_session
from app.config import settings

logger = logging.getLogger(__name__)
ET = ZoneInfo("America/New_York")


async def get_pending_alert_context(user_id: str) -> Optional[str]:
    """Build a system message addendum with triggered watches not yet seen in chat.
    
    Returns None if no pending alerts, or a formatted string to inject as a system message.
    Marks alerts as "seen" after retrieving them.
    """
    async with get_db_session() as db:
        # Find watches that triggered since last chat interaction
        # Use heartbeat_watch_events joined with state to find recent triggers
        result = await db.execute(
            text("""
                SELECT 
                    w.name, w.watch_type, 
                    s.last_status, s.last_reason, s.last_observed_text,
                    s.last_evaluated_at, s.last_notified_at,
                    CAST(w.id AS text) as watch_id
                FROM heartbeat_watches w
                JOIN heartbeat_watch_state s ON s.watch_id = w.id
                WHERE w.user_id = :user_id
                  AND w.enabled = true
                  AND s.last_status = 'triggered'
                  AND s.acknowledged_at IS NULL
                  AND (s.last_notified_at IS NOT NULL)
                ORDER BY s.last_evaluated_at DESC
                LIMIT 5
            """),
            {"user_id": user_id},
        )
        rows = result.fetchall()

    if not rows:
        return None

    lines = []
    for row in rows:
        name, watch_type, status, reason, observed, evaluated_at, notified_at, watch_id = row
        time_str = evaluated_at.strftime("%I:%M %p ET") if evaluated_at else "recently"
        lines.append(f"- **{name}** ({watch_type}): {reason} [detected {time_str}]")

    alert_block = "\n".join(lines)

    return (
        f"PROACTIVE ALERTS — The following watches triggered since the user's last message:\n\n"
        f"{alert_block}\n\n"
        f"If any alert is relevant to the user's current question, address it naturally. "
        f"If the user's message is unrelated, briefly mention: 'By the way, I noticed [summary].' "
        f"Keep alert mentions concise — the user can ask for details. "
        f"The user can say 'acknowledge that' to suppress re-notifications, "
        f"or 'turn off [watch name]' to disable the watch."
    )
```

**File:** `margot-backend/app/routers/chat.py`

Find where the coordinator's message list is assembled before calling the LLM. Inject the pending alert context as a system message **before the user's query but after conversation history** to preserve prompt caching:

```python
from app.services.pending_alerts import get_pending_alert_context

# Inside the chat handler, before the ReAct loop (around line 4387 in chat.py):
if settings.heartbeat_coordinator_tools_enabled:
    alert_context = await get_pending_alert_context(user_id)
    if alert_context:
        # Insert right before the last message (user query) to preserve cache
        # messages[-1] is the user query; insert at -1 puts it just before
        messages.insert(-1, {"role": "system", "content": alert_context})
        logger.info("[CHAT] Injected %d pending watch alerts", alert_context.count("- **"))
```

**Why `insert(-1)` and not `insert(1)`?** The first two messages (system prompt + context) are cache-friendly — OpenRouter caches them across requests. Inserting alerts there would invalidate the cache every time alerts change, adding significant token cost. Inserting before the user query keeps the cached prefix stable.

### Step 5: Coordinator Prompt Update

**File:** `margot-backend/prompts/coordinator.txt`

Add a section about watch management. Place it near the existing tool usage guidance:

```markdown
## Proactive Watch Management

You can create and manage background watches that monitor conditions and alert Patrick automatically.

AVAILABLE WATCH TYPES:
- uptime_check: Check if a URL is responding. Target: {url: "https://..."}
- content_change: Alert when page content changes. Target: {url: "https://..."}  
- github_pr_stale: Alert on stale open PRs. Target: {owner: "...", repo: "..."}
- price_below / price_above: Price threshold alerts. Target: {query: "search query"}, threshold_numeric required
- metric_drop_pct: GA4 metric drop detection. Target: {metric: "sessions", property_id: "..."}, threshold_numeric = drop percentage
- custom: Flexible — any tool + comparison. Target: {tool_name, tool_args, comparison}

USE create_watch WHEN Patrick says:
- "Alert me if...", "Watch for...", "Monitor...", "Let me know when/if..."
- "Check [thing] every [interval]"
- "Keep an eye on...", "Notify me if..."

SCHEDULE EXAMPLES:
- "every 30 minutes", "hourly", "every 5 minutes"
- "daily at 7am", "daily at 9pm"  
- "morning and evening" (uses 09:00 and 17:00 slots)

After creating a watch, confirm what it monitors, how often, and that alerts go to his phone + chat.

USE acknowledge_watch WHEN Patrick says:
- "I've seen it", "Got it", "Acknowledge that"
- "Stop alerting me about [X]" (but don't disable — acknowledge suppresses until condition clears)

USE toggle_watch to DISABLE when Patrick says:
- "Turn off [watch]", "Disable [watch]", "Stop monitoring [X]"
```

### Step 6: Also Add Watch Tools to Heartbeat Allowlist

The heartbeat coordinator's own ReAct loop should be able to reference watches for context. Add `list_watches` to the heartbeat allowlist:

**File:** `app/services/heartbeat_service.py`

```python
HEARTBEAT_ALLOWED_TOOLS = {
    "search_web",
    "gcloud_gmail_search_messages",
    "gcloud_calendar_list_events",
    "gcloud_run_ga4_report",
    "gcloud_search_console_query",
    "github_list_pull_requests",
    "send_notification",
    "list_watches",  # NEW — so heartbeat can reference active watches
}
```

---

## Files Created

| File | Purpose |
|------|---------|
| `app/services/schedule_parser.py` | Natural language → scheduling config |
| `app/services/watch_tools.py` | Tool definitions + execution handlers |
| `app/services/pending_alerts.py` | Pending alert context builder |

## Files Modified

| File | Change |
|------|--------|
| `app/routers/chat.py` | Register watch tools in `initialize_tools_cache()` (~line 860), add routing in `execute_tool_call()` (~line 1414), add display names in `TOOL_DISPLAY_NAMES` (line 386), inject pending alert context before user query (~line 4387) |
| `prompts/coordinator.txt` | Add watch management guidance section |
| `app/services/heartbeat_service.py` | Add `list_watches` to allowlist |

## Testing

### Tool Tests

| Scenario | Expected Behavior |
|----------|-------------------|
| "Alert me if mountainmeadowsystems.com goes down" | Coordinator calls `create_watch` with `uptime_check` type, confirms creation |
| "Check Gate Depot traffic every hour, alert if it drops 30%" | Creates `metric_drop_pct` watch with `interval_minutes: 60` |
| "Watch for stale PRs on Margot repo" | Creates `github_pr_stale` watch |
| "What watches are running?" | Coordinator calls `list_watches`, formats nicely |
| "Turn off the uptime watch" | Coordinator calls `toggle_watch` with `enabled: false` |
| "Delete the traffic watch" | Coordinator calls `delete_watch` |
| "Got it, acknowledge the uptime alert" | Coordinator calls `acknowledge_watch` |

### Alert Injection Tests

| Scenario | Expected Behavior |
|----------|-------------------|
| Watch triggered, user sends unrelated message | Coordinator mentions: "By the way, I noticed [summary]" |
| Watch triggered, user asks about the same topic | Coordinator addresses it directly with watch data |
| No triggered watches | No injection, normal conversation |
| 5+ triggered watches | Only top 5 shown, most recent first |
| Watch triggered and already acknowledged | Not injected (filtered by `acknowledged_at IS NULL`) |

### Schedule Parser Tests

| Input | Expected Output |
|-------|----------------|
| "every 30 minutes" | `{schedule_mode: "interval", interval_minutes: 30}` |
| "hourly" | `{schedule_mode: "interval", interval_minutes: 60}` |
| "daily at 7am" | `{schedule_mode: "cron", cron_expression: "0 7 * * *"}` |
| "morning and evening" | `{schedule_mode: "slot", schedule_slots: ["09:00", "17:00"]}` |
| "every 2 hours" | `{schedule_mode: "interval", interval_minutes: 120}` |
| "*/15 * * * *" | `{schedule_mode: "cron", cron_expression: "*/15 * * * *"}` |
| (empty/garbage) | `{schedule_mode: "slot", schedule_slots: ["09:00", "12:00", "17:00", "21:00"]}` |

### End-to-End Test

1. Enable flags: `heartbeat_enabled=True`, `heartbeat_coordinator_tools_enabled=True`, `heartbeat_interval_watches_enabled=True`
2. Chat: "Alert me if mountainmeadowsystems.com goes down, check every 5 minutes"
3. Verify watch created in DB with `schedule_mode='interval'`, `interval_minutes=5`
4. Chat: "What watches are running?" — verify it shows up
5. Manually make the URL fail (or create a watch against a known-bad URL)
6. Wait for trigger
7. Start new chat with unrelated message — verify alert injection
8. Chat: "Acknowledge the uptime alert" — verify acknowledged
9. Start another chat — verify alert no longer injected

## Rollback

1. Remove watch tool definitions from tool cache (or set `heartbeat_coordinator_tools_enabled=False`)
2. Remove alert injection from chat handler
3. Delete the 3 new files
4. Revert `coordinator.txt` prompt changes
5. Revert heartbeat allowlist change

Feature flags make this instant — set `heartbeat_coordinator_tools_enabled=False` and all watch tools disappear from the coordinator, alert injection stops, and the system reverts to admin-API-only management.

## Success Criteria

- [ ] Coordinator can create watches through natural language
- [ ] All 7 watch types can be created via coordinator tools
- [ ] Schedule parsing handles common patterns correctly
- [ ] `list_watches` shows status, schedule, and last results
- [ ] `toggle_watch` and `delete_watch` work by name
- [ ] `acknowledge_watch` suppresses re-notifications
- [ ] Triggered watches appear in coordinator context on next message
- [ ] Alert injection is concise and non-disruptive
- [ ] Feature flag gates all new functionality
- [ ] Existing admin API continues to work independently
