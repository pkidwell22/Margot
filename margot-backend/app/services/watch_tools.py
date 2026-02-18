"""
Watch tools — coordinator-callable tools for managing watches.

LOBSTER-09: Defines tool schemas and execution handlers for
create_watch, list_watches, toggle_watch, delete_watch, acknowledge_watch, resolve_watch.
"""

import logging
from typing import Any, Dict, Optional

from app.config import settings
from app.services.schedule_parser import parse_schedule, describe_schedule
from app.services.watch_evaluators import VALID_WATCH_TYPES

logger = logging.getLogger(__name__)

WATCH_TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "create_watch",
            "description": (
                "Create a new proactive watch that monitors a condition and alerts the user. "
                "Supported types: uptime_check (URL availability), content_change (page content changes), "
                "github_pr_stale (stale PRs), price_below/price_above (price monitoring), "
                "metric_drop_pct (GA4 metric drops), custom (flexible tool-based)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Human-readable name for the watch (e.g., 'MMS uptime')",
                    },
                    "watch_type": {
                        "type": "string",
                        "enum": sorted(VALID_WATCH_TYPES),
                        "description": "Type of watch evaluator to use",
                    },
                    "target": {
                        "type": "object",
                        "description": (
                            "Target configuration. For uptime_check/content_change: {url}. "
                            "For github_pr_stale: {owner, repo}. For price_below/above: {query}. "
                            "For metric_drop_pct: {metric, property_id}. For custom: {tool_name, tool_args}."
                        ),
                    },
                    "schedule": {
                        "type": "string",
                        "description": (
                            "Schedule in natural language: 'every 5 minutes', 'hourly', "
                            "'daily at 9am', 'morning and evening', or a cron expression."
                        ),
                    },
                    "threshold_numeric": {
                        "type": "number",
                        "description": "Numeric threshold (required for price/metric watches)",
                    },
                },
                "required": ["name", "watch_type", "target"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_watches",
            "description": "List all active watches with their current status and schedule.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "toggle_watch",
            "description": "Enable or disable a watch by its ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "watch_id": {
                        "type": "string",
                        "description": "The watch UUID to toggle",
                    },
                    "enabled": {
                        "type": "boolean",
                        "description": "True to enable, False to disable",
                    },
                },
                "required": ["watch_id", "enabled"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_watch",
            "description": "Permanently delete a watch by its ID.",
            "parameters": {
                "type": "object",
                "properties": {
                    "watch_id": {
                        "type": "string",
                        "description": "The watch UUID to delete",
                    },
                },
                "required": ["watch_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "acknowledge_watch",
            "description": "Acknowledge a triggered watch alert, suppressing re-notifications until resolved.",
            "parameters": {
                "type": "object",
                "properties": {
                    "watch_id": {
                        "type": "string",
                        "description": "The watch UUID to acknowledge",
                    },
                },
                "required": ["watch_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "resolve_watch",
            "description": "Resolve a previously acknowledged watch alert and resume normal notifications.",
            "parameters": {
                "type": "object",
                "properties": {
                    "watch_id": {
                        "type": "string",
                        "description": "The watch UUID to resolve",
                    },
                },
                "required": ["watch_id"],
            },
        },
    },
]

WATCH_TOOL_NAMES = {t["function"]["name"] for t in WATCH_TOOL_DEFINITIONS}


async def execute_watch_tool(
    tool_name: str, arguments: Dict[str, Any], user_id: str
) -> Dict[str, Any]:
    """Execute a watch management tool and return result dict."""
    import json

    handler = _HANDLERS.get(tool_name)
    if not handler:
        return {"success": False, "content": f"Unknown watch tool: {tool_name}"}

    try:
        result = await handler(arguments, user_id)
        return {"success": True, "content": json.dumps(result, default=str)}
    except Exception as e:
        logger.error(f"[WATCH-TOOL] {tool_name} failed: {e}")
        return {"success": False, "content": f"Watch tool error: {e}"}


# ─────────────────────────────────────────────────────────────────────────────
# Individual handlers
# ─────────────────────────────────────────────────────────────────────────────


async def _handle_create_watch(arguments: Dict, user_id: str) -> Dict:
    from app.services.watch_registry import create_watch

    watch_data = {
        "name": arguments["name"],
        "watch_type": arguments["watch_type"],
        "target": arguments["target"],
        "threshold_numeric": arguments.get("threshold_numeric"),
        "threshold_text": arguments.get("threshold_text"),
        "cooldown_minutes": arguments.get("cooldown_minutes", 720),
    }

    # Parse schedule if provided
    schedule_text = arguments.get("schedule")
    if schedule_text:
        schedule_config = parse_schedule(schedule_text)
        watch_data.update(schedule_config)
    else:
        # Default 4-slot schedule
        watch_data["schedule_mode"] = "slot"
        watch_data["schedule_slots"] = ["09:00", "12:00", "17:00", "21:00"]

    watch = await create_watch(watch_data, user_id)
    schedule_desc = describe_schedule(watch)
    return {
        "watch_id": watch["id"],
        "name": watch["name"],
        "watch_type": watch["watch_type"],
        "schedule": schedule_desc,
        "message": f"Watch '{watch['name']}' created, checking {schedule_desc}.",
    }


async def _handle_list_watches(arguments: Dict, user_id: str) -> Dict:
    from app.services.watch_registry import list_watches

    watches = await list_watches(user_id)
    summaries = []
    for w in watches:
        schedule_desc = describe_schedule(w)
        state = w.get("state", {})
        summaries.append(
            {
                "id": w["id"],
                "name": w["name"],
                "type": w["watch_type"],
                "enabled": w["enabled"],
                "schedule": schedule_desc,
                "last_status": state.get("last_status"),
                "last_evaluated": state.get("last_evaluated_at"),
            }
        )
    return {"watches": summaries, "count": len(summaries)}


async def _handle_toggle_watch(arguments: Dict, user_id: str) -> Dict:
    from app.services.watch_registry import update_watch

    watch = await update_watch(
        arguments["watch_id"], user_id, {"enabled": arguments["enabled"]}
    )
    if not watch:
        return {"success": False, "message": "Watch not found"}
    action = "enabled" if arguments["enabled"] else "disabled"
    return {"success": True, "message": f"Watch '{watch['name']}' {action}."}


async def _handle_delete_watch(arguments: Dict, user_id: str) -> Dict:
    from app.services.watch_registry import delete_watch

    deleted = await delete_watch(arguments["watch_id"], user_id)
    if not deleted:
        return {"success": False, "message": "Watch not found"}
    return {"success": True, "message": "Watch deleted."}


async def _handle_acknowledge_watch(arguments: Dict, user_id: str) -> Dict:
    from app.services.watch_registry import acknowledge_watch

    acked = await acknowledge_watch(arguments["watch_id"], user_id)
    if not acked:
        return {"success": False, "message": "Watch not found or not triggered"}
    return {
        "success": True,
        "message": "Watch acknowledged. Notifications suppressed until resolved.",
    }


async def _handle_resolve_watch(arguments: Dict, user_id: str) -> Dict:
    from app.services.watch_registry import resolve_watch

    resolved = await resolve_watch(arguments["watch_id"], user_id)
    if not resolved:
        return {"success": False, "message": "Watch not found or not acknowledged"}
    return {"success": True, "message": "Watch resolved. Normal notifications resumed."}


_HANDLERS = {
    "create_watch": _handle_create_watch,
    "list_watches": _handle_list_watches,
    "toggle_watch": _handle_toggle_watch,
    "delete_watch": _handle_delete_watch,
    "acknowledge_watch": _handle_acknowledge_watch,
    "resolve_watch": _handle_resolve_watch,
}
