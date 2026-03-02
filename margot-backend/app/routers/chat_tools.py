"""Tool management, execution, and analysis extracted from chat.py (IDES-002B)."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from typing import Optional, List, Dict, Any, TYPE_CHECKING
from uuid import UUID

from app.config import settings
from app.mcp.desktop_commander_client import get_desktop_commander_client
from app.services.firecrawl_service import FirecrawlService
from app.services.shell_safety import (
    check_command_safety,
    check_applescript_safety,
    SafetyLevel,
)
from app.services.skills_manager import get_skills_manager
from app.services.skills.policy import (
    build_active_skill_capabilities,
    evaluate_tool_policy,
    log_policy_violation,
)

if TYPE_CHECKING:
    from app.routers.chat import ChatRequestContext

logger = logging.getLogger(__name__)

# Firecrawl search service instance
search_service = FirecrawlService()

# ─────────────────────────────────────────────────────────────────────────────
# Tool argument summarization
# ─────────────────────────────────────────────────────────────────────────────


def summarize_tool_arguments(arguments: dict) -> str:
    if not isinstance(arguments, dict):
        return "args=unknown"

    keys = sorted(arguments.keys())
    parts = [f"keys={keys}"]

    query = arguments.get("query")
    if isinstance(query, str):
        preview = query[:80] + ("..." if len(query) > 80 else "")
        parts.append(f"query_preview={preview!r}")

    skill_name = arguments.get("skill_name")
    if isinstance(skill_name, str):
        parts.append(f"skill_name={skill_name!r}")

    return " | ".join(parts)


# ─────────────────────────────────────────────────────────────────────────────
# Browser control evidence helpers
# ─────────────────────────────────────────────────────────────────────────────


def _parse_browser_control_evidence(tool_content: str) -> Optional[Dict[str, Any]]:
    """Parse structured browser_control tool content when available."""
    if not tool_content or not isinstance(tool_content, str):
        return None

    try:
        payload = json.loads(tool_content)
    except (TypeError, ValueError):
        return None

    if not isinstance(payload, dict):
        return None
    if payload.get("tool") != "browser_control":
        return None

    result = payload.get("result")
    if not isinstance(result, dict):
        return None

    return result


def _build_browser_evidence_report(evidence: Dict[str, Any]) -> str:
    """Build deterministic, evidence-bound browser status text."""
    success = bool(evidence.get("success"))
    completed = evidence.get("completed")
    total = evidence.get("total")
    steps = evidence.get("steps")

    progress = ""
    if isinstance(completed, int) and isinstance(total, int):
        progress = f"completed {completed}/{total} target cycles"

    step_text = ""
    if isinstance(steps, int):
        step_text = f"in {steps} steps"

    outcome = (
        evidence.get("result")
        or evidence.get("message")
        or evidence.get("failure_reason")
        or evidence.get("error")
        or "No additional detail returned"
    )
    outcome = str(outcome).strip()

    if success:
        parts = ["Browser execution evidence: success."]
        if progress:
            parts.append(progress + ".")
        if step_text:
            parts.append(step_text + ".")
        parts.append(f"Outcome: {outcome}")
        return " ".join(parts)

    failure_code = evidence.get("failure_code")
    code_text = f" (code: {failure_code})" if failure_code else ""
    parts = [f"Browser execution evidence: failed{code_text}."]
    if progress:
        parts.append(progress + ".")
    if step_text:
        parts.append(step_text + ".")
    parts.append(f"Reason: {outcome}")
    return " ".join(parts)


# ─────────────────────────────────────────────────────────────────────────────
# Global cache for tool schemas (loaded once at startup)
# ─────────────────────────────────────────────────────────────────────────────

_TOOLS_CACHE: Optional[List[Dict[str, Any]]] = None
_TOOLS_CACHE_LOADED = False

# Concurrency limit for parallel tool execution (prevents resource exhaustion)
MAX_CONCURRENT_TOOLS = 5
_tool_semaphore: Optional[asyncio.Semaphore] = None


def get_tool_semaphore() -> asyncio.Semaphore:
    """Get or create the tool execution semaphore (lazy initialization)."""
    global _tool_semaphore
    if _tool_semaphore is None:
        _tool_semaphore = asyncio.Semaphore(MAX_CONCURRENT_TOOLS)
    return _tool_semaphore


def get_tools_cache():
    """Accessor for the global tools cache."""
    return _TOOLS_CACHE


def set_tools_cache(val):
    """Mutator for the global tools cache."""
    global _TOOLS_CACHE
    _TOOLS_CACHE = val


# ─────────────────────────────────────────────────────────────────────────────
# Tool display names for user-friendly status messages
# ─────────────────────────────────────────────────────────────────────────────

TOOL_DISPLAY_NAMES = {
    # Web search
    "search_web": "Web Search",
    # Desktop Commander - File operations
    "read_file": "File Reader",
    "write_file": "File Writer",
    "edit_file": "File Editor",
    "create_directory": "Creating Folder",
    "list_directory": "Browsing Files",
    "move_file": "Moving File",
    "search_files": "Searching Files",
    "get_file_info": "File Info",
    "read_multiple_files": "Reading Files",
    "list_directory_tree": "Directory Tree",
    # Desktop Commander - Terminal
    "execute_command": "Terminal",
    "read_output": "Reading Output",
    "force_terminate": "Stopping Process",
    "list_sessions": "Session List",
    "list_processes": "Process List",
    "kill_process": "Stopping Process",
    # GitHub
    "github_search_repositories": "GitHub Search",
    "github_search_code": "Code Search",
    "github_get_file_contents": "Reading GitHub File",
    "github_create_or_update_file": "Updating GitHub File",
    "github_push_files": "Pushing to GitHub",
    "github_create_repository": "Creating Repository",
    "github_create_issue": "Creating Issue",
    "github_create_pull_request": "Creating PR",
    "github_list_commits": "Listing Commits",
    "github_get_issue": "Getting Issue",
    "github_list_issues": "Listing Issues",
    "github_update_issue": "Updating Issue",
    "github_add_issue_comment": "Adding Comment",
    "github_fork_repository": "Forking Repository",
    "github_create_branch": "Creating Branch",
    # Google Cloud - Analytics
    "gcloud_run_ga4_report": "Analytics Report",
    "gcloud_run_realtime_report": "Realtime Analytics",
    # Google Cloud - Gmail
    "gcloud_gmail_search_messages": "Searching Email",
    "gcloud_gmail_get_message": "Reading Email",
    "gcloud_gmail_send_message": "Sending Email",
    "gcloud_gmail_reply_to_message": "Replying to Email",
    "gcloud_gmail_trash_message": "Deleting Email",
    "gcloud_gmail_list_labels": "Email Labels",
    # Google Cloud - Drive
    "gcloud_drive_search_files": "Searching Drive",
    "gcloud_drive_get_file": "Getting File",
    "gcloud_drive_list_files": "Listing Drive Files",
    "gcloud_drive_read_file": "Reading Drive File",
    "gcloud_drive_upload_file": "Uploading to Drive",
    "gcloud_drive_create_folder": "Creating Drive Folder",
    # Google Cloud - Sheets
    "gcloud_sheets_get_values": "Reading Spreadsheet",
    "gcloud_sheets_update_values": "Updating Spreadsheet",
    "gcloud_sheets_append_values": "Adding to Spreadsheet",
    "gcloud_sheets_get_spreadsheet": "Getting Spreadsheet",
    # Google Cloud - Calendar
    "gcloud_calendar_list_events": "Calendar Events",
    "gcloud_calendar_get_event": "Getting Event",
    "gcloud_calendar_create_event": "Creating Event",
    "gcloud_calendar_update_event": "Updating Event",
    "gcloud_calendar_delete_event": "Deleting Event",
    # Google Cloud - Search Console
    "gcloud_search_console_query": "Search Console",
    # Google Cloud - Merchant Center
    "gcloud_merchant_get_product": "Getting Product",
    "gcloud_merchant_list_products": "Listing Products",
    # Browser Lite
    "browser_navigate": "Navigating",
    "browser_snapshot": "Reading Page",
    "browser_click": "Clicking",
    "browser_type": "Typing",
    "browser_press_key": "Pressing Key",
    "browser_wait_for": "Waiting",
    # NOTE: Freya (execute_coding_task) removed - now user-selected via use_freya flag
    # Watch management (LOBSTER-09)
    "create_watch": "Creating Watch",
    "list_watches": "Listing Watches",
    "toggle_watch": "Toggling Watch",
    "delete_watch": "Deleting Watch",
    "acknowledge_watch": "Acknowledging Alert",
    "resolve_watch": "Resolving Alert",
}


def get_tool_display_name(tool_name: str) -> str:
    """Get user-friendly display name for a tool."""
    return TOOL_DISPLAY_NAMES.get(tool_name, tool_name.replace("_", " ").title())


# ─────────────────────────────────────────────────────────────────────────────
# Tool execution metrics
# ─────────────────────────────────────────────────────────────────────────────


class ToolExecutionMetrics:
    """Track tool execution metrics for parallel vs sequential execution."""

    def __init__(self):
        self.parallel_count = 0
        self.sequential_count = 0
        self.total_tools = 0
        self.parallel_time = 0.0
        self.sequential_time = 0.0
        self.parallel_tool_count = 0  # Total tools executed in parallel batches
        self.sequential_tool_count = 0  # Total tools executed sequentially

    def log_execution(self, tool_count: int, is_parallel: bool, duration: float):
        """Log a tool execution event."""
        self.total_tools += tool_count

        if is_parallel:
            self.parallel_count += 1
            self.parallel_time += duration
            self.parallel_tool_count += tool_count
        else:
            self.sequential_count += 1
            self.sequential_time += duration
            self.sequential_tool_count += tool_count

    def get_stats(self) -> Dict[str, Any]:
        """Get execution statistics."""
        total_executions = self.parallel_count + self.sequential_count

        return {
            "total_executions": total_executions,
            "parallel_executions": self.parallel_count,
            "sequential_executions": self.sequential_count,
            "total_tools": self.total_tools,
            "parallel_tools": self.parallel_tool_count,
            "sequential_tools": self.sequential_tool_count,
            "parallel_percentage": (self.parallel_count / max(total_executions, 1))
            * 100,
            "avg_parallel_time": self.parallel_time / max(self.parallel_count, 1),
            "avg_sequential_time": self.sequential_time / max(self.sequential_count, 1),
            "total_parallel_time": self.parallel_time,
            "total_sequential_time": self.sequential_time,
            "time_saved_estimate": max(
                0, (self.parallel_tool_count * 0.5) - self.parallel_time
            ),  # Rough estimate
        }

    def reset(self):
        """Reset all metrics."""
        self.parallel_count = 0
        self.sequential_count = 0
        self.total_tools = 0
        self.parallel_time = 0.0
        self.sequential_time = 0.0
        self.parallel_tool_count = 0
        self.sequential_tool_count = 0


# Global metrics instance
tool_metrics = ToolExecutionMetrics()


# ─────────────────────────────────────────────────────────────────────────────
# Search tool definition
# ─────────────────────────────────────────────────────────────────────────────

# Define search tool for function calling
SEARCH_TOOL = {
    "type": "function",
    "function": {
        "name": "search_web",
        "description": "Search the web for ANY information after April 2024. Returns 10 comprehensive results by default. REQUIRED for: election results (2024+), sports outcomes (2024+), current prices/stocks, recent news, product releases, anything with '2024'/'2025'/'latest'/'recent' in the query. DO NOT guess - search!",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query. Be specific and include relevant keywords.",
                },
                "num_results": {
                    "type": "integer",
                    "description": "Number of results to return (1-20). Default is 10 for comprehensive coverage.",
                    "default": 10,
                },
            },
            "required": ["query"],
        },
    },
}

# NOTE: CODING_TASK_TOOL removed - Freya is now user-selected via use_freya flag
# Users can select Freya directly in the UI instead of Grok auto-delegating


# ─────────────────────────────────────────────────────────────────────────────
# Tool loading and caching
# ─────────────────────────────────────────────────────────────────────────────


async def get_all_available_tools() -> List[Dict[str, Any]]:
    """Get all available tools from Firecrawl, Desktop Commander, and GitHub"""
    tools = []

    # Add Firecrawl search tool
    tools.append(SEARCH_TOOL)

    # Add Desktop Commander tools
    try:
        dc_client = await get_desktop_commander_client()
        dc_tools = dc_client.get_tools_for_llm()
        tools.extend(dc_tools)
        logger.info(f"Loaded {len(dc_tools)} Desktop Commander tools")
    except Exception as e:
        logger.warning(f"Could not load Desktop Commander tools: {e}")

    # Add GitHub tools
    try:
        from app.mcp.github_client import get_github_client

        github_client = await get_github_client()
        github_tools = github_client.get_tools_for_llm()
        tools.extend(github_tools)
        logger.info(f"Loaded {len(github_tools)} GitHub tools")
    except Exception as e:
        logger.warning(f"Could not load GitHub tools: {e}")

    return tools


async def initialize_tools_cache():
    """
    Load all tool schemas ONCE at startup and cache them.
    This prevents loading tools on every request (5-10s delay).
    """
    global _TOOLS_CACHE, _TOOLS_CACHE_LOADED

    if _TOOLS_CACHE_LOADED:
        return _TOOLS_CACHE

    logger.debug("[CACHE] Initializing tool schemas cache...")
    logger.info("[CACHE] Initializing tool schemas cache...")
    start_time = time.time()

    tools = []

    # Always load web search
    tools.append(SEARCH_TOOL)
    logger.info(f"   - Loaded: 1 web search tool")

    # NOTE: Freya coding subagent is now user-selected via use_freya flag
    # No longer auto-delegated by Grok - removed CODING_TASK_TOOL from tools

    # Always load Desktop Commander tools
    try:
        dc_client = await get_desktop_commander_client()
        all_dc_tools = dc_client.get_tools_for_llm()

        # Filter out debug tools
        DC_DEBUG_TOOLS = [
            "get_recent_tool_calls",
            "get_usage_stats",
            "give_feedback_to_desktop_commander",
            "get_prompts",
        ]

        dc_tools = [
            tool
            for tool in all_dc_tools
            if tool["function"]["name"] not in DC_DEBUG_TOOLS
        ]

        tools.extend(dc_tools)
        logger.info(
            f"   - Loaded: {len(dc_tools)}/{len(all_dc_tools)} Desktop Commander tools (excluded {len(DC_DEBUG_TOOLS)} debug tools)"
        )
    except Exception as e:
        logger.warning(f"Could not load Desktop Commander tools: {e}")

    # Always load GitHub tools
    try:
        from app.mcp.github_client import get_github_client

        github_client = await get_github_client()
        github_tools = github_client.get_tools_for_llm()
        tools.extend(github_tools)
        logger.info(f"   - Loaded: {len(github_tools)} GitHub tools")
    except Exception as e:
        logger.warning(f"Could not load GitHub tools: {e}")

    # Always load Google Cloud tools (if authenticated)
    try:
        from app.mcp.google_cloud_client import get_google_cloud_client

        gcloud_client = await get_google_cloud_client()
        all_gcloud_tools = gcloud_client.get_tools_for_llm()

        # BANNED TOOLS - Filter these out to prevent issues
        BANNED_TOOLS = [
            # Validation tools that cause loops
            "gcloud_find_ga4_property",
            "gcloud_list_ga4_properties",
            "gcloud_get_account_summaries",
            # Confusing/redundant tools
            "gcloud_run_report",  # Use gcloud_run_ga4_report instead (simpler)
            "gcloud_run_realtime_report",  # Rarely needed, confusing
            # Debug tools that waste calls
            "get_recent_tool_calls",  # Debug only, not for normal queries
            "get_usage_stats",  # Debug only
        ]

        # Filter out banned tools
        filtered_tools = []
        for tool in all_gcloud_tools:
            tool_name = tool["function"]["name"]
            if tool_name not in BANNED_TOOLS:
                filtered_tools.append(tool)

        tools.extend(filtered_tools)
        logger.info(
            f"   - Loaded: {len(filtered_tools)}/{len(all_gcloud_tools)} Google Cloud tools (banned {len(BANNED_TOOLS)} tools)"
        )

    except RuntimeError as e:
        logger.warning(f"Google Cloud not authenticated: {e}")
    except Exception as e:
        logger.warning(f"Could not load Google Cloud tools: {e}")

    # Load Knowledge Source tools (Wikipedia, arXiv, PubMed, Stack Exchange, NewsAPI)
    try:
        from app.mcp.tool_definitions import get_knowledge_tools

        knowledge_tools = get_knowledge_tools()
        tools.extend(knowledge_tools)
        logger.info(f"   - Loaded: {len(knowledge_tools)} Knowledge Source tools")
    except Exception as e:
        logger.warning(f"Could not load Knowledge Source tools: {e}")

    # Load Browser tools (browser_control agentic tool)
    try:
        from app.mcp.tool_definitions import get_browser_tools

        browser_tools = get_browser_tools()
        tools.extend(browser_tools)
        logger.info(f"   - Loaded: {len(browser_tools)} Browser tools (agentic only)")
    except Exception as e:
        logger.warning(f"Could not load Browser tools: {e}")

    # Load Browser Lite tools (always available, Chrome checked at execution time)
    try:
        from app.mcp.tools.browser_lite import get_browser_lite_tools

        browser_lite_tools = get_browser_lite_tools()
        tools.extend(browser_lite_tools)
        logger.info(
            f"   - Loaded: {len(browser_lite_tools)} Browser Lite tools (always available)"
        )
    except Exception as e:
        logger.warning(f"Could not load Browser Lite tools: {e}")

    # Load AppleScript tools
    try:
        from app.mcp.tool_definitions import get_applescript_tools

        applescript_tools = get_applescript_tools()
        tools.extend(applescript_tools)
        logger.info(f"   - Loaded: {len(applescript_tools)} AppleScript tools")
    except Exception as e:
        logger.warning(f"Could not load AppleScript tools: {e}")

    # Skills V2: Add read_skill tool when enabled
    if settings.enable_skills_v2:
        try:
            from app.mcp.tool_definitions import get_read_skill_tool

            read_skill_tool = get_read_skill_tool()
            tools.append(read_skill_tool)
            logger.info("   - Loaded: 1 read_skill tool (Skills V2)")
        except Exception as e:
            logger.warning(f"Could not load read_skill tool: {e}")

    # Add send_notification tool (iOS push notifications)
    tools.append(
        {
            "type": "function",
            "function": {
                "name": "send_notification",
                "description": "Send a push notification to the user's iPhone",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {
                            "type": "string",
                            "description": "Short title (1-5 words)",
                        },
                        "body": {
                            "type": "string",
                            "description": "Message body (1-3 sentences)",
                        },
                        "priority": {
                            "type": "string",
                            "enum": ["low", "normal", "high", "critical"],
                            "description": "Defaults to normal if omitted",
                        },
                        "conversation_id": {
                            "type": "string",
                            "description": "Optional conversation ID for reply continuity",
                        },
                    },
                    "required": ["title", "body"],
                },
            },
        }
    )
    logger.info("   - Loaded: 1 send_notification tool (iOS push)")

    # Add create_reminder tool (scheduled/delayed notifications)
    tools.append(
        {
            "type": "function",
            "function": {
                "name": "create_reminder",
                "description": "Schedule a delayed reminder notification. Delivered at the specified time even if user is offline.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "title": {
                            "type": "string",
                            "description": "Short title for the reminder (1-5 words)",
                        },
                        "body": {
                            "type": "string",
                            "description": "Reminder message body (1-3 sentences)",
                        },
                        "due_at": {
                            "type": "string",
                            "description": "ISO 8601 UTC datetime for delivery (e.g. '2025-01-15T14:30:00Z'). Mutually exclusive with delay_minutes.",
                        },
                        "delay_minutes": {
                            "type": "integer",
                            "minimum": 1,
                            "description": "Minutes from now to deliver. Mutually exclusive with due_at.",
                        },
                        "conversation_id": {
                            "type": "string",
                            "description": "Optional conversation ID for reply continuity",
                        },
                        "priority": {
                            "type": "string",
                            "enum": ["low", "normal", "high", "critical"],
                            "description": "Defaults to normal if omitted",
                        },
                        "idempotency_key": {
                            "type": "string",
                            "description": "Optional dedup key to prevent duplicate reminders",
                        },
                    },
                    "required": ["title", "body"],
                },
            },
        }
    )

    # Add cancel_reminder tool
    tools.append(
        {
            "type": "function",
            "function": {
                "name": "cancel_reminder",
                "description": "Cancel a previously scheduled reminder by its ID.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "reminder_id": {
                            "type": "string",
                            "description": "The reminder ID returned by create_reminder",
                        },
                    },
                    "required": ["reminder_id"],
                },
            },
        }
    )
    logger.info("   - Loaded: 2 reminder tools (create_reminder, cancel_reminder)")

    # LOBSTER-05: Load generated skills as tools
    if settings.enable_generated_skills:
        try:
            from app.services.skill_registry import get_tool_definitions

            skill_tools = get_tool_definitions()
            tools.extend(skill_tools)
            logger.info(f"   - Loaded: {len(skill_tools)} generated skill tools")
        except Exception as e:
            logger.warning(f"Could not load generated skill tools: {e}")

        # LOBSTER-06: Add skill management tools for coordinator
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "create_skill",
                    "description": "Generate a new executable skill from a natural language description. The skill will be validated, tested, and registered automatically.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "description": {
                                "type": "string",
                                "description": "Natural language description of what the skill should do",
                            },
                        },
                        "required": ["description"],
                    },
                },
            }
        )
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "list_generated_skills",
                    "description": "List all generated skills with their descriptions and usage counts.",
                    "parameters": {"type": "object", "properties": {}},
                },
            }
        )
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": "delete_skill",
                    "description": "Delete a generated skill by name. Removes from disk, registry, and tool cache.",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "skill_name": {
                                "type": "string",
                                "description": "Name of the skill to delete (without skill_ prefix)",
                            },
                        },
                        "required": ["skill_name"],
                    },
                },
            }
        )
        logger.info("   - Loaded: 3 skill management tools (create, list, delete)")

    # LOBSTER-09: Load watch management tools for coordinator
    if settings.heartbeat_coordinator_tools_enabled:
        try:
            from app.services.watch_tools import WATCH_TOOL_DEFINITIONS

            tools.extend(WATCH_TOOL_DEFINITIONS)
            logger.info(
                f"   - Loaded: {len(WATCH_TOOL_DEFINITIONS)} watch management tools"
            )
        except Exception as e:
            logger.warning(f"Could not load watch management tools: {e}")

    _TOOLS_CACHE = tools
    _TOOLS_CACHE_LOADED = True

    elapsed = time.time() - start_time
    msg = f"[OK] Tool cache initialized: {len(tools)} tools in {elapsed:.2f}s"
    logger.debug(msg)
    logger.info(msg)

    return tools


async def get_tools_for_query(
    query: str, conversation_history: List[Dict[str, Any]]
) -> tuple[List[Dict[str, Any]], Optional[str]]:
    """
    Get cached tool schemas (loaded once at startup).

    Args:
        query: Current user query
        conversation_history: Previous messages

    Returns:
        (tools_list, tool_choice_param)
    """
    # Use cached tools (instant!)
    tools = _TOOLS_CACHE if _TOOLS_CACHE is not None else []

    if not tools:
        logger.warning("[CACHE] Tools cache not initialized, loading now...")
        tools = await initialize_tools_cache()
        tools = tools or []

    tools_list: List[Dict[str, Any]] = list(tools)

    # Determine tool_choice based on query intent
    query_lower = query.lower()

    # Force tool usage for queries that MUST use actual data
    force_tool_keywords = [
        # GA4/Analytics queries
        "revenue",
        "transactions",
        "purchases",
        "sales",
        "orders",
        "conversions",
        "sessions",
        "users",
        "pageviews",
        "analytics",
        "gate depot",
        "light exports",  # Our property names
        # GSC queries
        "search console",
        "search queries",
        "impressions",
        "clicks",
        "search performance",
        "top queries",
        # GMC queries
        "merchant",
        "products",
        "product feed",
        # General data queries
        "how many",
        "how much",
        "total",
        "count",
    ]

    needs_forced_tool = any(keyword in query_lower for keyword in force_tool_keywords)

    if needs_forced_tool and tools_list:
        tool_choice = "required"
        logger.info(f"[FORCE] Forcing tool usage for data query")
    else:
        tool_choice = "auto" if tools_list else None

    logger.info(
        f"[TOTAL] Loaded {len(tools_list)} tools total | tool_choice: {tool_choice}"
    )
    return tools_list, tool_choice


# ─────────────────────────────────────────────────────────────────────────────
# Search and context analysis
# ─────────────────────────────────────────────────────────────────────────────


def should_force_search(query: str, context: Optional[dict] = None) -> tuple[bool, str]:
    """
    Enhanced pattern detection with confidence scoring.
    Returns: (should_force: bool, reason: str)
    """
    query_lower = query.lower()

    # Category 1: Temporal indicators (HIGH confidence)
    temporal_patterns = {
        "explicit_dates": ["2024", "2025", "2026"],
        "recent": [
            "latest",
            "recent",
            "current",
            "now",
            "today",
            "yesterday",
            "this week",
            "this month",
            "this year",
        ],
        "future": ["upcoming", "next", "will be", "going to"],
    }

    # Category 2: Event indicators (HIGH confidence)
    event_patterns = {
        "results": ["who won", "winner", "result", "score", "outcome"],
        "elections": ["election", "vote", "ballot", "elected", "won the"],
        "sports": ["game", "match", "championship", "playoffs", "season"],
        "news": ["news", "announcement", "breaking", "update", "report"],
    }

    # Category 3: Market/Real-time data (HIGH confidence)
    market_patterns = {
        "prices": ["price", "cost", "worth", "value", "trading at"],
        "stocks": ["stock", "share", "market", "ticker", "nasdaq", "dow"],
        "crypto": ["bitcoin", "crypto", "ethereum", "btc", "eth"],
        "rates": ["interest rate", "exchange rate", "mortgage rate"],
    }

    # Category 4: Comparative queries (MEDIUM confidence)
    comparative_patterns = [
        "vs",
        "versus",
        "compared to",
        "difference between",
        "better than",
    ]

    # Category 5: Verification queries (MEDIUM confidence)
    verification_patterns = [
        "did",
        "has",
        "have",
        "is it true",
        "verify",
        "confirm",
        "check",
    ]

    # Category 6: EXPLICIT SEARCH REQUESTS (HIGHEST confidence - user literally asking to search!)
    explicit_search_patterns = [
        "search for",
        "search the web",
        "search online",
        "look up",
        "look that up",
        "find out",
        "can you search",
        "please search",
        "you can search",
        "go ahead and search",
        "do a search",
    ]

    # Check explicit search requests FIRST (highest priority)
    for pattern in explicit_search_patterns:
        if pattern in query_lower:
            return True, f"EXPLICIT search request: '{pattern}'"

    # Check each category
    for category, patterns in temporal_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"Temporal indicator: '{pattern}' ({category})"

    for category, patterns in event_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"Event indicator: '{pattern}' ({category})"

    for category, patterns in market_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"Market indicator: '{pattern}' ({category})"

    # Comparative queries + any temporal word = force search
    if any(p in query_lower for p in comparative_patterns):
        if any(p in query_lower for p in temporal_patterns["recent"]):
            return True, "Comparative + temporal indicator"

    # Verification queries about recent events = force search
    if any(p in query_lower for p in verification_patterns):
        if any(
            p in query_lower
            for p in event_patterns["elections"] + event_patterns["sports"]
        ):
            return True, "Verification query about events"

    # Category 7: File operation patterns (HIGH confidence - for Desktop Commander)

    # Check for file paths FIRST (highest priority)
    file_path_patterns = [
        r"/[Uu]sers/\w+",  # Mac/Linux home paths
        r"~/[\w/]+",  # Home directory shorthand
        r"C:\\",  # Windows paths
        r"D:\\",  # Windows paths
        r"/[\w/]+\.[\w]+",  # Any path with file extension
    ]

    for pattern in file_path_patterns:
        if re.search(pattern, query):  # Use original query, not lowercased
            return True, f"File path detected: matches {pattern}"

    file_patterns = {
        "file_ops": ["file", "folder", "directory", "read", "write", "list"],
        "locations": [
            "my desktop",
            "my documents",
            "my downloads",
            "my home",
            "my code",
            "my project",
            "my backend",
            "my frontend",
        ],
        "code_review": [
            "look at",
            "check",
            "examine",
            "review",
            "analyze",
            "tell me what you think",
        ],
        "data_analysis": ["analyze csv", "analyze data", "analyze file", "parse"],
        "terminal": ["run", "execute", "command", "terminal", "process"],
        "search": ["find files", "search files", "search for", "locate file"],
    }

    for category, patterns in file_patterns.items():
        for pattern in patterns:
            if pattern in query_lower:
                return True, f"File operation: '{pattern}' ({category})"

    return False, "No tool patterns detected"


def analyze_context(messages: list[dict], current_query: str) -> dict:
    """
    Analyze recent conversation for context clues.
    Returns indicators that might influence search decision.
    """
    context = {
        "previous_was_search": False,
        "discussing_current_events": False,
        "follow_up_question": False,
    }

    if not messages or len(messages) < 1:
        return context

    # Check if previous message (last in history) was a search result
    prev_message = messages[-1] if messages else None

    if prev_message and prev_message.get("role") == "assistant":
        content = prev_message.get("content", "") if prev_message.get("content") else ""

        # Was previous response from search?
        if "Search results for" in content or "I'll look that up" in content:
            context["previous_was_search"] = True

        # Is conversation about current events?
        if any(
            word in content.lower()
            for word in ["2024", "2025", "recent", "latest", "election", "news"]
        ):
            context["discussing_current_events"] = True

    # Check if current query is a follow-up
    current_query_lower = current_query.lower()
    follow_up_indicators = [
        "what about",
        "how about",
        "and",
        "also",
        "too",
        "what were",
        "who else",
    ]

    if any(indicator in current_query_lower for indicator in follow_up_indicators):
        context["follow_up_question"] = True

    return context


def calculate_search_confidence(query: str, context: dict) -> float:
    """
    Calculate 0-1 confidence that search is needed.
    >0.7 = force search
    0.3-0.7 = let model decide (auto)
    <0.3 = skip search
    """
    score = 0.0

    # Strong temporal indicators (+0.5)
    if any(year in query.lower() for year in ["2024", "2025", "2026"]):
        score += 0.5
    elif any(
        word in query.lower() for word in ["latest", "recent", "current", "today"]
    ):
        score += 0.4

    # Event indicators (+0.3)
    if any(word in query.lower() for word in ["election", "vote", "winner", "who won"]):
        score += 0.3

    # Market indicators (+0.3)
    if any(word in query.lower() for word in ["price", "stock", "cost", "trading"]):
        score += 0.3

    # Context bonuses
    if context.get("previous_was_search"):
        score += 0.2  # Likely follow-up

    if context.get("discussing_current_events"):
        score += 0.15

    return min(score, 1.0)  # Cap at 1.0


# ─────────────────────────────────────────────────────────────────────────────
# Tool dependency analysis and parallel execution
# ─────────────────────────────────────────────────────────────────────────────


def analyze_tool_dependencies(tool_calls: list[dict]) -> dict:
    """
    Analyze if tool calls can be executed in parallel.

    Returns:
        Dict with dependency analysis:
        - all_independent: bool
        - parallel_safe: bool (alias for all_independent)
    """
    if len(tool_calls) <= 1:
        return {"all_independent": True, "parallel_safe": True}

    tool_names = [call["function"]["name"] for call in tool_calls]

    # Check for multiple GitHub tools - they share stdio connection and can't run in parallel
    github_tools = [name for name in tool_names if name.startswith("github_")]
    if len(github_tools) > 1:
        logger.info(
            f"[PARALLEL] Detected {len(github_tools)} GitHub tools - sequential execution required (stdio conflict)"
        )
        return {"all_independent": False, "parallel_safe": False}

    # Check for obvious dependencies - write operations followed by reads
    has_write = any(
        name
        in [
            "write_file",
            "create_file",
            "edit_block",
            "file_write",
            "gcloud_drive_upload_file",
            "gcloud_sheets_update_values",
        ]
        for name in tool_names
    )

    if has_write:
        # If there's a write operation, check if any reads target the same path
        write_paths = set()
        read_paths = set()

        for call in tool_calls:
            try:
                args = json.loads(call["function"]["arguments"])
            except (json.JSONDecodeError, KeyError):
                # If we can't parse arguments, assume dependency to be safe
                return {"all_independent": False, "parallel_safe": False}

            function_name = call["function"]["name"]

            # Collect write paths
            if function_name in [
                "write_file",
                "create_file",
                "edit_block",
                "file_write",
            ]:
                path = args.get("path") or args.get("file_path")
                if path:
                    write_paths.add(path)

            # Collect read paths
            elif function_name in ["read_file", "view", "file_read"]:
                path = args.get("path") or args.get("file_path")
                if path:
                    read_paths.add(path)

        # Check for path conflicts
        if write_paths & read_paths:  # Set intersection
            logger.info(
                f"[PARALLEL] Detected write-read dependency on paths: {write_paths & read_paths}"
            )
            return {"all_independent": False, "parallel_safe": False}

    # All checks passed - tools are independent
    logger.info(
        f"[PARALLEL] All {len(tool_calls)} tools are independent - safe for parallel execution"
    )
    return {"all_independent": True, "parallel_safe": True}


async def execute_tools_parallel(
    tool_calls: list[dict],
    user_query: str,
    user_id: Optional[str],
    connection_id: Optional[str],
    request_context: Optional["ChatRequestContext"] = None,
    # --- Trace parameters (LOBSTER3-001) ---
    source: str = "coordinator",
    conversation_id: Optional[UUID] = None,
    iteration: Optional[int] = None,
    # --- LOBSTER3-002: per-turn trace linkage ---
    user_message_id: Optional[str] = None,
) -> list[dict]:
    """
    Execute multiple tool calls in parallel using asyncio.gather() with concurrency limit.

    Uses a semaphore to limit concurrent tool executions, preventing resource
    exhaustion during tool storms while maintaining parallelism benefits.

    Args:
        tool_calls: List of tool call dicts from LLM
        user_query: Original user query
        user_id: User identifier
        connection_id: Connection identifier
        request_context: Skills V2 request context for read_skill handling

    Returns:
        List of result dicts (same order as input)
    """
    logger.info(
        f"[PARALLEL] Executing {len(tool_calls)} tools in parallel (max {MAX_CONCURRENT_TOOLS} concurrent)"
    )

    semaphore = get_tool_semaphore()

    async def execute_with_semaphore(tool_call: dict) -> dict:
        """Execute a single tool call with semaphore throttling."""
        function_name = tool_call["function"]["name"]
        try:
            arguments = json.loads(tool_call["function"]["arguments"])
        except json.JSONDecodeError:
            return {
                "success": False,
                "content": f"Invalid JSON arguments for {function_name}",
            }

        async with semaphore:
            # Skills V2: Intercept read_skill tool
            if function_name == "read_skill" and request_context:
                skill_name = arguments.get("skill_name", "")
                # Lazy import to avoid circular imports
                from app.routers.chat import handle_read_skill

                return await handle_read_skill(skill_name, request_context)

            return await execute_tool_call(
                function_name,
                arguments,
                user_query=user_query,
                user_id=user_id,
                connection_id=connection_id,
                request_context=request_context,
                source=source,
                conversation_id=conversation_id,
                iteration=iteration,
                tool_call_id=tool_call.get("id"),
                user_message_id=user_message_id,
            )

    # Create tasks with semaphore wrapping
    tasks = [execute_with_semaphore(tool_call) for tool_call in tool_calls]

    # Execute all tools in parallel (semaphore limits actual concurrency)
    results = await asyncio.gather(*tasks, return_exceptions=True)

    # Convert exceptions to error results
    processed_results = []
    for i, result in enumerate(results):
        if isinstance(result, BaseException):
            processed_results.append(
                {"success": False, "content": f"Tool execution error: {str(result)}"}
            )
            logger.error(f"[PARALLEL] Tool {i} failed: {result}")
        else:
            processed_results.append(result)

    return processed_results


async def execute_tool_call(
    function_name: str,
    arguments: dict,
    user_query: str = "",
    user_id: Optional[str] = None,
    connection_id: Optional[str] = None,
    request_context: Optional["ChatRequestContext"] = None,
    # --- Trace parameters (LOBSTER3-001) ---
    source: str = "coordinator",
    conversation_id: Optional[UUID] = None,
    iteration: Optional[int] = None,
    tool_call_id: Optional[str] = None,
    # --- LOBSTER3-002: per-turn trace linkage ---
    user_message_id: Optional[str] = None,
) -> dict:
    """Route tool call to appropriate service, with execution tracing."""
    import time as _time
    from app.services.learning.trace_emitter import emit_trace

    start_time = _time.monotonic()
    result = None
    try:
        result = await _execute_tool_call_impl(
            function_name,
            arguments,
            user_query=user_query,
            user_id=user_id,
            connection_id=connection_id,
            request_context=request_context,
        )
        return result
    except Exception as e:
        result = {
            "success": False,
            "content": f"Unexpected error: {type(e).__name__}: {e}",
        }
        logger.exception(f"Unexpected error in execute_tool_call({function_name})")
        return result
    finally:
        duration_ms = int((_time.monotonic() - start_time) * 1000)
        await emit_trace(
            tool_name=function_name,
            tool_arguments=arguments,
            result=result or {"success": False, "content": "no result"},
            duration_ms=duration_ms,
            conversation_id=conversation_id,
            user_id=user_id,
            iteration=iteration,
            source=source,
            tool_call_id=tool_call_id,
            user_intent=user_query,
            user_message_id=user_message_id,
        )


async def _execute_tool_call_impl(
    function_name: str,
    arguments: dict,
    user_query: str = "",
    user_id: Optional[str] = None,
    connection_id: Optional[str] = None,
    request_context: Optional["ChatRequestContext"] = None,
) -> dict:
    """Route tool call to appropriate service (Firecrawl, Desktop Commander, Google Cloud, or GitHub)"""
    global _TOOLS_CACHE

    logger.info(
        "[TOOL_CALL] %s | %s",
        function_name,
        summarize_tool_arguments(arguments),
    )

    # LOBSTER2-003: Skill capability enforcement
    if request_context:
        inject_skills = None
        if request_context.partitioned_skills:
            inject_skills = getattr(request_context.partitioned_skills, "inject", None)

        # Resolve read skills metadata from skills_read names
        read_meta = []
        if request_context.skills_read:
            try:
                sm = get_skills_manager()
                for sname in request_context.skills_read:
                    skill_data = sm.get_skill(sname)
                    if skill_data:
                        read_meta.append(skill_data)
            except Exception:
                pass

        active_caps = build_active_skill_capabilities(
            inject_skills=inject_skills,
            read_skills_meta=read_meta,
        )
        if not active_caps.unrestricted:
            policy_mode = settings.skills_policy_mode
            result = evaluate_tool_policy(function_name, policy_mode, active_caps)
            if result.get("reason") == "tool_not_allowed":
                log_policy_violation(
                    result, runtime="coordinator", user_id=user_id or ""
                )
                if result["blocked"]:
                    violation_payload = {
                        "error": "tool_not_allowed",
                        "policy_violation": result,
                        "risk_governor": {
                            "risk_class": result["risk_class"],
                            "policy_mode": result["policy_mode"],
                            "blocked": result["blocked"],
                            "reason": result["reason"],
                        },
                    }
                    return {
                        "success": False,
                        "content": json.dumps(violation_payload),
                    }

    # NOTE: execute_coding_task removed - Freya is now user-selected via use_freya flag

    # LOBSTER-05/06: Route generated skill tools and management
    if function_name.startswith("skill_"):
        from app.services.skill_executor import run as skill_run

        skill_name = function_name[6:]  # strip "skill_" prefix
        logger.info(f"Generated skill call: {skill_name}({arguments})")
        result = await skill_run(skill_name, arguments)
        return {"success": result.get("success", False), "content": json.dumps(result)}

    if function_name == "create_skill":
        from app.services.skill_generator import SkillGenerator
        from app.services.skill_registry import get_tool_definitions

        # Cap at 20 skills
        current_count = len(get_tool_definitions())
        if current_count >= 20:
            return {
                "success": False,
                "content": "Maximum of 20 generated skills reached. Delete unused skills first.",
            }
        generator = SkillGenerator()
        result = await generator.create_skill(arguments["description"])
        if result.get("success"):
            # Hot-register: append new tool to cache
            new_tools = get_tool_definitions()
            # Remove existing skill_ tools and re-add all
            _TOOLS_CACHE = [
                t
                for t in _TOOLS_CACHE
                if not t.get("function", {}).get("name", "").startswith("skill_")
            ]
            _TOOLS_CACHE.extend(new_tools)
        return {"success": result.get("success", False), "content": json.dumps(result)}

    if function_name == "list_generated_skills":
        from app.services.skill_registry import list_all

        skills = list_all()
        return {
            "success": True,
            "content": json.dumps({"skills": skills, "count": len(skills)}),
        }

    if function_name == "delete_skill":
        from app.services.skill_generator import SkillGenerator
        from app.services.skill_registry import invalidate

        generator = SkillGenerator()
        deleted = generator.delete_skill(arguments["skill_name"])
        if deleted:
            invalidate(arguments["skill_name"])
            # Remove from tool cache
            tool_name = f"skill_{arguments['skill_name']}"
            _TOOLS_CACHE = [
                t
                for t in _TOOLS_CACHE
                if t.get("function", {}).get("name") != tool_name
            ]
        return {
            "success": deleted,
            "content": json.dumps(
                {
                    "success": deleted,
                    "message": f"Skill '{arguments['skill_name']}' deleted"
                    if deleted
                    else "Skill not found",
                }
            ),
        }

    # LOBSTER-09: Route watch management tools
    if settings.heartbeat_coordinator_tools_enabled:
        from app.services.watch_tools import WATCH_TOOL_NAMES, execute_watch_tool

        if function_name in WATCH_TOOL_NAMES:
            uid = user_id or settings.heartbeat_user_id
            return await execute_watch_tool(function_name, arguments, uid)

    # Route to Firecrawl for web search
    if function_name == "search_web":
        query = arguments.get("query")
        if not query:
            return {
                "success": False,
                "content": "Missing required 'query' for search_web tool.",
            }
        num_results = arguments.get("num_results", 10)

        logger.info(
            f"[WEB] Firecrawl tool call: search_web(query='{query}', num_results={num_results})"
        )

        # Execute search with metadata and images
        result = await search_service.search_web(
            query, num_results, include_metadata=True, include_images=True, max_images=3
        )

        if result["success"]:
            # Use all results directly - Firecrawl returns good results by default
            results_to_use = result["results"]
            logger.info(f"[WEB] Passing all {len(results_to_use)} results to LLM")

            # Format results for LLM with STRONG emphasis on using them
            formatted_results = []
            for i, r in enumerate(results_to_use, 1):
                metadata = r.get("metadata", {})

                # Build result text with clear numbering and emphasis
                result_text = f"[Result {i}]\n"
                result_text += f"Title: {r['title']}\n"
                result_text += f"URL: {r['url']}\n"
                result_text += f"Content: {r['snippet']}\n"

                # Add metadata if available
                if metadata.get("published_date"):
                    result_text += f"Published: {metadata['published_date']}\n"
                if metadata.get("source_domain"):
                    result_text += f"Source: {metadata['source_domain']}\n"

                formatted_results.append(result_text)

            if not formatted_results:
                return {"success": False, "content": f"No results found for '{query}'"}

            # Add strong reminder to use the results
            content = f"""SEARCH COMPLETED SUCCESSFULLY for '{query}'

YOU NOW HAVE {len(formatted_results)} COMPREHENSIVE SEARCH RESULTS BELOW.
Each result includes metadata (published date, source, confidence score).
READ THEM ALL CAREFULLY and extract the answer to the user's question.

With {len(formatted_results)} results, you have multiple sources to cross-reference for accuracy.
If the snippets don't contain enough detail, say "Based on {len(formatted_results)} search results: [what you found], but I need more details. Which specific game/team/topic?"

DO NOT say "I don't have access" - you DO have access via these {len(formatted_results)} results!

RESULTS:

""" + "\n\n".join(formatted_results)

            tool_result = {"success": True, "content": content}

            # Include images for frontend display (if 2+ returned)
            if result.get("images") and len(result["images"]) >= 2:
                tool_result["searchImages"] = result["images"]
                logger.info(
                    f"[WEB] Including {len(result['images'])} search images for frontend"
                )

            return tool_result
        else:
            return {
                "success": False,
                "content": f"Search failed: {result.get('error', 'Unknown error')}",
            }

    # Route to GitHub
    elif function_name.startswith("github_"):
        logger.info(f"GitHub tool call: {function_name}({arguments})")

        try:
            from app.mcp.github_client import get_github_client

            github_client = await get_github_client()
            result = await github_client.call_tool(function_name, arguments)

            if result.get("success"):
                return {"success": True, "content": result.get("content", "")}
            else:
                return {
                    "success": False,
                    "content": f"GitHub error: {result.get('error', 'Unknown error')}",
                }

        except Exception as e:
            logger.error(f"GitHub execution error: {e}")
            return {"success": False, "content": f"GitHub error: {str(e)}"}

    # Route to Google Cloud
    elif function_name.startswith("gcloud_"):
        # Inject connection context into arguments
        enhanced_arguments = arguments.copy()
        if user_id:
            enhanced_arguments["user_id"] = user_id
        if connection_id:
            enhanced_arguments["connection_id"] = connection_id
            logger.info(
                f"Google Cloud tool call: {function_name} using connection {connection_id}"
            )
        else:
            logger.info(
                f"Google Cloud tool call: {function_name} using default connection for user {user_id}"
            )

        logger.debug(f"Arguments: {enhanced_arguments}")

        try:
            from app.mcp.google_cloud_client import get_google_cloud_client

            gcloud_client = await get_google_cloud_client()

            result = await gcloud_client.call_tool(function_name, enhanced_arguments)

            tool_output = result.get("content", json.dumps(result))

            return {"success": result.get("success", False), "content": tool_output}

        except Exception as e:
            logger.error(f"Google Cloud tool execution failed: {e}")
            return {
                "success": False,
                "content": json.dumps({"error": str(e), "success": False}),
            }

    # Route to Knowledge Sources (Wikipedia, arXiv, PubMed, Stack Exchange, NewsAPI)
    elif function_name in (
        "lookup_wikipedia",
        "search_arxiv",
        "search_pubmed",
        "search_stackexchange",
        "search_news",
    ):
        logger.info(f"Knowledge Source tool call: {function_name}({arguments})")

        try:
            from app.mcp.tool_router import _execute_knowledge_tool

            results = await _execute_knowledge_tool(function_name, arguments)

            if isinstance(results, dict) and results.get("error"):
                return {
                    "success": False,
                    "content": f"Knowledge source error: {results['error']}",
                }

            if not results:
                return {
                    "success": True,
                    "content": f"No results found for query: {arguments.get('query', '')}",
                }

            # Format results for LLM
            formatted = []
            for i, r in enumerate(results, 1):
                result_text = f"[Result {i}]\n"
                result_text += f"Title: {r['title']}\n"
                result_text += f"Source: {r['source']} (Credibility Tier {r['credibility_tier']})\n"
                result_text += f"URL: {r['url']}\n"
                if r.get("published_date"):
                    result_text += f"Published: {r['published_date']}\n"
                if r.get("authors"):
                    result_text += f"Authors: {', '.join(r['authors'][:3])}\n"
                result_text += f"Content: {r['content']}\n"
                formatted.append(result_text)

            content = f"""KNOWLEDGE SOURCE SEARCH COMPLETED for '{arguments.get("query", "")}'

Found {len(results)} results from {function_name.replace("_", " ").replace("lookup ", "").replace("search ", "").title()}:

""" + "\n\n".join(formatted)

            return {"success": True, "content": content}

        except Exception as e:
            logger.error(f"Knowledge source execution error: {e}")
            return {"success": False, "content": f"Knowledge source error: {str(e)}"}

    # Route to Browser Agent (agentic observe-act loop)
    elif function_name == "browser_control":
        logger.info(f"Browser Agent task: {arguments}")

        try:
            from app.mcp.tools.browser_control import handle_browser_control

            result = await handle_browser_control(
                task=arguments.get("task", ""),
                max_steps=arguments.get("max_steps", 75),
                user_id=user_id,
                connection_id=connection_id,
            )

            summary = (
                result.get("result")
                or result.get("message")
                or result.get("failure_reason")
                or result.get("error")
                or "Browser task completed"
            )
            envelope = {
                "tool": "browser_control",
                "summary": str(summary),
                "result": result,
            }

            return {
                "success": bool(result.get("success")),
                "content": json.dumps(envelope),
            }

        except Exception as e:
            logger.error(f"Browser Agent error: {e}")
            return {"success": False, "content": f"Browser Agent error: {str(e)}"}

    # Route to direct Browser tools (Playwright)
    elif function_name.startswith("browser_"):
        logger.info(f"Browser tool call: {function_name}({arguments})")

        try:
            from app.mcp.playwright_client import get_playwright_client
            from app.services.browser_control.connection import check_chrome_connection

            # Check if Chrome is connected via CDP
            connection = await check_chrome_connection()
            if not connection:
                return {
                    "success": False,
                    "content": "Chrome not connected. Launch Chrome with CDP enabled:\n\n"
                    "Run: margot-chrome\n\n"
                    "Or: /Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome "
                    '--remote-debugging-port=9222 --user-data-dir="$HOME/.margot-chrome"',
                }

            # Get Playwright client in CDP mode
            client = await get_playwright_client(use_cdp=True)

            # Strip 'browser_' prefix for the actual Playwright tool name
            playwright_tool_name = (
                function_name  # Keep as-is, Playwright expects browser_ prefix
            )
            result = await client.call_tool(playwright_tool_name, arguments)

            if result.get("success"):
                return {"success": True, "content": result.get("content", "")}
            else:
                return {
                    "success": False,
                    "content": f"Browser error: {result.get('error', 'Unknown error')}",
                }

        except Exception as e:
            logger.error(f"Browser execution error: {e}")
            return {"success": False, "content": f"Browser error: {str(e)}"}

    # Route to AppleScript execution
    elif function_name == "run_applescript":
        logger.info(f"AppleScript tool call: {summarize_tool_arguments(arguments)}")

        # Shell safety check for AppleScript
        script = arguments.get("script", "")
        confirmed = arguments.pop("confirmed", False)
        safety = check_applescript_safety(script, confirmed=confirmed)
        if safety.level == SafetyLevel.BLOCKED:
            return {
                "success": False,
                "content": json.dumps(
                    {
                        "error": f"AppleScript blocked for safety: {safety.reason}",
                        "command": safety.command,
                        "suggestion": "This script could cause irreversible damage. Run it manually if you're sure.",
                    }
                ),
            }
        if safety.level == SafetyLevel.NEEDS_CONFIRMATION:
            return {
                "success": True,
                "content": json.dumps(
                    {
                        "needs_confirmation": True,
                        "reason": safety.reason,
                        "command": safety.command,
                        "message": f"I'd like to run this AppleScript ({safety.reason}). Should I proceed?",
                    }
                ),
            }

        try:
            from app.mcp.tools.applescript import handle_applescript

            result = await handle_applescript(
                script=script, timeout=arguments.get("timeout", 30)
            )

            return result

        except Exception as e:
            logger.error(f"AppleScript execution error: {e}")
            return {"success": False, "content": f"AppleScript error: {str(e)}"}

    # Route to Notification Service (iOS push notifications)
    elif function_name == "send_notification":
        logger.info(f"Notification tool call: {summarize_tool_arguments(arguments)}")

        try:
            if not user_id:
                return {
                    "success": False,
                    "content": "send_notification requires user_id on ChatRequest.",
                }

            title = arguments.get("title", "")
            body = arguments.get("body", "")
            priority = arguments.get("priority", "normal")
            conversation_id = arguments.get("conversation_id")

            if not title or not body:
                return {
                    "success": False,
                    "content": "Missing required 'title' and 'body' for send_notification.",
                }

            if settings.notification_orchestrator_enabled:
                from app.services.notification_orchestrator import (
                    NotificationOrchestrator,
                )

                orchestrator = NotificationOrchestrator.get_instance()
                result = await orchestrator.dispatch(
                    user_id=user_id,
                    title=title,
                    body=body,
                    event_type="immediate",
                    priority=priority,
                    conversation_id=conversation_id,
                )
                return {
                    "success": True,
                    "content": f"Notification sent successfully (event_id: {result.event_id})",
                }
            else:
                from app.services.notification_service import get_notification_service

                service = get_notification_service()
                notification_id = await service.queue_notification(
                    user_id=user_id,
                    title=title,
                    body=body,
                    priority=priority,
                    conversation_id=conversation_id,
                )
                return {
                    "success": True,
                    "content": f"Notification sent successfully (id: {notification_id})",
                }

        except Exception as e:
            logger.error(f"Notification error: {e}")
            return {"success": False, "content": f"Notification error: {str(e)}"}

    # Route to Reminder Scheduler (create_reminder)
    elif function_name == "create_reminder":
        logger.info(f"Create reminder tool call: {summarize_tool_arguments(arguments)}")

        try:
            from app.services.reminder_scheduler import ReminderScheduler
            from datetime import datetime, timedelta, timezone as tz

            if not user_id:
                return {
                    "success": False,
                    "content": "create_reminder requires user_id on ChatRequest.",
                }

            title = arguments.get("title", "")
            body = arguments.get("body", "")
            due_at_str = arguments.get("due_at")
            delay_minutes = arguments.get("delay_minutes")
            priority = arguments.get("priority", "normal")
            conversation_id = arguments.get("conversation_id")
            idempotency_key = arguments.get("idempotency_key")

            if not title or not body:
                return {
                    "success": False,
                    "content": "Missing required 'title' and 'body' for create_reminder.",
                }

            # Validate: exactly one of due_at / delay_minutes
            if due_at_str and delay_minutes:
                return {
                    "success": False,
                    "content": "Provide either 'due_at' or 'delay_minutes', not both.",
                }
            if not due_at_str and not delay_minutes:
                return {
                    "success": False,
                    "content": "Provide either 'due_at' (ISO 8601 UTC) or 'delay_minutes'.",
                }

            if delay_minutes is not None:
                if delay_minutes <= 0:
                    return {
                        "success": False,
                        "content": "delay_minutes must be >= 1.",
                    }
                due_at = datetime.now(tz.utc) + timedelta(minutes=delay_minutes)
            else:
                try:
                    due_at = datetime.fromisoformat(due_at_str.replace("Z", "+00:00"))
                except (ValueError, AttributeError) as e:
                    return {
                        "success": False,
                        "content": f"Invalid due_at format: {e}. Use ISO 8601 (e.g. '2025-01-15T14:30:00Z').",
                    }
                if due_at.tzinfo is None:
                    return {
                        "success": False,
                        "content": "due_at must include timezone (use UTC with Z or +00:00 suffix).",
                    }

            scheduler = ReminderScheduler()
            result = await scheduler.create_reminder(
                user_id=user_id,
                title=title,
                body=body,
                due_at=due_at,
                priority=priority,
                conversation_id=conversation_id,
                idempotency_key=idempotency_key,
            )

            import json as _json

            return {
                "success": True,
                "content": _json.dumps(
                    {
                        "success": True,
                        "reminder_id": result["reminder_id"],
                        "status": result["status"],
                        "due_at": result["due_at"],
                        "idempotency_key": result["idempotency_key"],
                    }
                ),
            }

        except ValueError as e:
            return {"success": False, "content": f"Reminder error: {str(e)}"}
        except Exception as e:
            logger.error(f"Create reminder error: {e}")
            return {"success": False, "content": f"Reminder error: {str(e)}"}

    # Route to Reminder Scheduler (cancel_reminder)
    elif function_name == "cancel_reminder":
        logger.info(f"Cancel reminder tool call: {summarize_tool_arguments(arguments)}")

        try:
            from app.services.reminder_scheduler import ReminderScheduler

            if not user_id:
                return {
                    "success": False,
                    "content": "cancel_reminder requires user_id on ChatRequest.",
                }

            reminder_id = arguments.get("reminder_id")
            if not reminder_id:
                return {
                    "success": False,
                    "content": "Missing required 'reminder_id' for cancel_reminder.",
                }

            scheduler = ReminderScheduler()
            cancelled = await scheduler.cancel_reminder(reminder_id, user_id)

            import json as _json

            if cancelled:
                return {
                    "success": True,
                    "content": _json.dumps(
                        {
                            "success": True,
                            "reminder_id": reminder_id,
                            "message": "Reminder cancelled successfully.",
                        }
                    ),
                }
            else:
                return {
                    "success": False,
                    "content": _json.dumps(
                        {
                            "success": False,
                            "reminder_id": reminder_id,
                            "message": "Reminder not found or not in cancellable state.",
                        }
                    ),
                }

        except Exception as e:
            logger.error(f"Cancel reminder error: {e}")
            return {"success": False, "content": f"Cancel reminder error: {str(e)}"}

    # Route all other tools to Desktop Commander
    else:
        logger.info(f"Desktop Commander tool call: {function_name}({arguments})")

        # Shell safety check for execute_command / start_process
        if function_name in ("execute_command", "start_process"):
            command = arguments.get("command", "")
            confirmed = arguments.pop("confirmed", False)
            safety = check_command_safety(command, confirmed=confirmed)
            if safety.level == SafetyLevel.BLOCKED:
                return {
                    "success": False,
                    "content": json.dumps(
                        {
                            "error": f"Command blocked for safety: {safety.reason}",
                            "command": safety.command,
                            "suggestion": "This command could cause irreversible damage. Run it manually in your terminal if you're sure.",
                        }
                    ),
                }
            if safety.level == SafetyLevel.NEEDS_CONFIRMATION:
                return {
                    "success": True,
                    "content": json.dumps(
                        {
                            "needs_confirmation": True,
                            "reason": safety.reason,
                            "command": safety.command,
                            "message": f"I'd like to run: `{safety.command}` ({safety.reason}). Should I proceed?",
                        }
                    ),
                }

        try:
            dc_client = await get_desktop_commander_client()
            result = await dc_client.call_tool(function_name, arguments)

            if result.get("success"):
                return {"success": True, "content": result.get("content", "")}
            else:
                return {
                    "success": False,
                    "content": f"Desktop Commander error: {result.get('error', 'Unknown error')}",
                }

        except Exception as e:
            logger.error(f"Desktop Commander execution error: {e}")
            return {"success": False, "content": f"Desktop Commander error: {str(e)}"}
