"""Chat completion endpoints with tool calling support."""

from dataclasses import dataclass, field
from datetime import datetime
from fastapi import APIRouter, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any, AsyncGenerator, cast
from app.services.llm_service import get_llm_service
from app.services.firecrawl_service import FirecrawlService
from app.services.memory import MemoryManager
from app.services.context_manager import get_context_manager
from app.utils.sse_helpers import safe_queue_put
from app.services.tool_summarizer import get_tool_summarizer
from app.services.coordinator_prompts import build_system_prompt
from app.database import get_db_session
from app.mcp.desktop_commander_client import get_desktop_commander_client
from app.services.shell_safety import (
    check_command_safety,
    check_applescript_safety,
    SafetyLevel,
)
from app.services.image_service import get_image_service, ImageGenerationError
from app.services.video_service import get_video_service, VideoGenerationError
from app.services.sora_service import get_sora_service, SoraGenerationError
from app.services.title_generator import maybe_generate_title
from app.services.conversation_service import (
    get_conversation_message_count,
    get_conversation_messages_for_title,
)
from app.config import settings
import asyncio
import json
import logging
import re
import time
import uuid
from uuid import UUID

# Skills V2 imports
from app.services.skills import AgentType
from app.services.skills_selector import execute_partitioned_selection
from app.services.skills.prompt_builder import (
    build_skill_context,
    format_loaded_skill_for_injection,
    build_skill_summary,
)
from app.services.skills_manager import get_skills_manager
from app.services.skills.policy import (
    build_active_skill_capabilities,
    evaluate_tool_policy,
    log_policy_violation,
)
from app.mcp.tool_definitions import get_read_skill_tool

logger = logging.getLogger(__name__)


def debug_print(msg: str) -> None:
    """Print only if verbose debug mode is enabled (reduces I/O in production)."""
    if settings.debug_verbose:
        print(msg)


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
# Skills V2: Request Context for Skill Management
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class ChatRequestContext:
    """
    Request-scoped context for Skills V2 integration.

    Tracks available skills and skills read during the request to enable
    secure read_skill tool validation and skill injection.
    """

    available_skills: List[str] = field(default_factory=list)
    skills_read: List[str] = field(default_factory=list)
    partitioned_skills: Optional[Any] = None  # PartitionedSkills when Skills V2 enabled
    skill_context: str = ""


async def prepare_skills_for_request(
    task: str,
    user_id: Optional[str] = None,
) -> tuple[str, ChatRequestContext]:
    """
    Prepare skills for a chat request using Skills V2 partitioning.

    Args:
        task: The user's current query/task
        user_id: Optional user ID for logging

    Returns:
        Tuple of (skill_context string, ChatRequestContext)
    """
    if not settings.enable_skills_v2:
        logger.info("[SKILLS_V2] Skipping skill preparation (disabled)")
        return "", ChatRequestContext()

    task_preview = (task[:120] + "...") if len(task) > 120 else task
    logger.info(
        "[SKILLS_V2] Preparing skills | user_id=%s | task_len=%d | task_preview=%r",
        user_id,
        len(task),
        task_preview,
    )

    try:
        skills_manager = get_skills_manager()

        if getattr(settings, "enable_unified_skill_runtime", False):
            from app.services.skill_inventory import list_canonical_skills

            canonical = list_canonical_skills(include_legacy_aliases=False)
            if canonical:
                logger.debug(
                    "[SKILLS_V2] Canonical inventory: version=%d hash=%s count=%d",
                    canonical[0].get("inventory_version", 0),
                    canonical[0].get("inventory_hash", "")[:12],
                    len(canonical),
                )

        # Score and partition skills via shared helper
        partitioned = execute_partitioned_selection(
            task=task,
            url=None,
            agent_type=AgentType.COORDINATOR,
            budget_tokens=settings.skill_inject_budget_tokens,
            high_threshold=settings.skill_coordinator_high_threshold,
            low_threshold=settings.skill_coordinator_low_threshold,
            skills_manager=skills_manager,
            runtime="coordinator",
        )

        # Build context string for injection
        skill_context = build_skill_context(partitioned)

        # Create request context
        context = ChatRequestContext(
            available_skills=partitioned.available_names,
            skills_read=[],
            partitioned_skills=partitioned,
            skill_context=skill_context,
        )

        # Log skill selection
        summary = build_skill_summary(partitioned)
        logger.info(f"[SKILLS_V2] Prepared skills for request: {summary}")

        # LOBSTER2-012: Log runtime context when browser skills are present
        if (
            any(
                getattr(s, "agent_types", None)
                and "browser" in (getattr(s, "agent_types", None) or [])
                for s in partitioned.inject
            )
            or "browser" in task.lower()
        ):
            logger.info(
                "[LOBSTER2] runtime_context domain=browser mode=%s", _lobster2_mode()
            )

        return skill_context, context

    except Exception as e:
        logger.error(f"[SKILLS_V2] Error preparing skills: {e}")
        return "", ChatRequestContext()


def _lobster2_mode() -> str:
    """Derive LOBSTER2 rollout mode from feature flags."""
    unified = getattr(settings, "enable_unified_skill_runtime", False)
    healing = getattr(settings, "enable_browser_self_healing", False)
    upwork = getattr(settings, "enable_upwork_adapter", False)
    if not unified and not healing and not upwork:
        return "baseline"
    if unified and not healing and not upwork:
        return "staging"
    if unified and healing and not upwork:
        return "canary"
    if unified and healing and upwork:
        return "full"
    return "custom"


async def handle_read_skill(
    skill_name: str,
    request_context: ChatRequestContext,
) -> Dict[str, Any]:
    """
    Handle the read_skill tool call.

    Validates that the requested skill is in the available list, loads its
    full content, and returns it for injection into the conversation.

    Args:
        skill_name: Name of the skill to load
        request_context: Current request's ChatRequestContext

    Returns:
        Dict with success status and skill content or error message
    """
    if not settings.enable_skills_v2:
        return {
            "success": False,
            "content": "Skills V2 is not enabled. The read_skill tool is unavailable.",
        }

    logger.info(f"[TOOL_CALL] read_skill | skill_name={skill_name!r}")

    # Validate skill is in available list
    if skill_name not in request_context.available_skills:
        available = (
            ", ".join(request_context.available_skills)
            if request_context.available_skills
            else "none"
        )
        return {
            "success": False,
            "content": f"Skill '{skill_name}' is not available for this request. Available skills: {available}",
        }

    # Check if already read
    if skill_name in request_context.skills_read:
        return {
            "success": True,
            "content": f"Skill '{skill_name}' was already loaded earlier in this conversation.",
        }

    try:
        skills_manager = get_skills_manager()
        skill_data = skills_manager.get_skill_with_content(skill_name)

        if not skill_data:
            return {
                "success": False,
                "content": f"Skill '{skill_name}' could not be loaded.",
            }

        # Format skill for injection
        content = format_loaded_skill_for_injection(
            skill_name=skill_name,
            content=skill_data.get("content", ""),
            description=skill_data.get("description", ""),
        )

        # Track that we read this skill
        request_context.skills_read.append(skill_name)

        logger.info(f"[SKILLS_V2] Loaded skill '{skill_name}' via read_skill tool")

        return {"success": True, "content": content}

    except Exception as e:
        logger.error(f"[SKILLS_V2] Error loading skill '{skill_name}': {e}")
        return {"success": False, "content": f"Error loading skill: {str(e)}"}


# Global cache for tool schemas (loaded once at startup)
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


# LOBSTER-06: Register generated-skills prompt section before building prompt
if settings.enable_generated_skills:
    try:
        from app.services.skill_registry import register_prompt_section

        register_prompt_section()
    except Exception as e:
        logger.warning(f"Could not register generated-skills prompt section: {e}")

# Load prompt once at startup
SYSTEM_PROMPT = build_system_prompt()
logger.info(f"System prompt ready: {len(SYSTEM_PROMPT)} characters")


def get_static_system_prompt() -> str:
    """
    Get the static system prompt (cacheable by OpenRouter).

    Returns:
        System prompt without any dynamic content for optimal caching.
    """
    return SYSTEM_PROMPT


def get_date_context() -> str:
    """
    Get the current date as a separate context string.

    This is kept separate from the main system prompt to enable
    OpenRouter prompt caching (system prompt stays byte-for-byte stable).

    Returns:
        Current date string for injection into context message.
    """
    from datetime import datetime

    current_date = datetime.now().strftime("%A, %B %d, %Y")
    return f"Today's date is {current_date}."


# Backward compatibility alias (deprecated)
def get_system_prompt_with_date() -> str:
    """Deprecated: Use get_static_system_prompt() + get_date_context() instead."""
    return get_static_system_prompt()


router = APIRouter(prefix="/chat", tags=["chat"])
llm_service = get_llm_service()
search_service = FirecrawlService()


async def _background_title_update(conversation_id: str):
    """
    Background task to potentially update conversation title.

    Triggers title generation at:
    - 2 messages: Initial title after first user/assistant exchange
    - 10 messages: Refined title with fuller context
    """
    try:
        logger.info(f"[TITLE] Starting title check for conversation {conversation_id}")
        async with get_db_session() as db:
            # Get message count
            message_count = await get_conversation_message_count(db, conversation_id)
            logger.info(
                f"[TITLE] Conversation {conversation_id} has {message_count} messages"
            )

            # Only trigger at 2 or 10 messages
            if message_count not in [2, 10]:
                logger.info(
                    f"[TITLE] Skipping - message count {message_count} not in [2, 10]"
                )
                return

            # Get recent messages for context
            messages = await get_conversation_messages_for_title(
                db, conversation_id, limit=10
            )
            logger.info(
                f"[TITLE] Retrieved {len(messages)} messages for title generation"
            )

            # Generate and update title
            new_title = await maybe_generate_title(
                conversation_id=conversation_id,
                message_count=message_count,
                messages=messages,
            )

            if new_title:
                logger.info(
                    f"[TITLE] Updated conversation {conversation_id}: {new_title}"
                )
            else:
                logger.warning(
                    f"[TITLE] Title generation returned None for conversation {conversation_id}"
                )

    except Exception as e:
        logger.exception(f"[TITLE] Background title generation failed: {e}")


# Tool display names for user-friendly status messages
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


def emit_status(status: str, detail: str = "") -> str:
    """
    Create a status event SSE message for the frontend.

    Status types:
    - analyzing: Understanding the query
    - tool_call: Executing a tool
    - processing: Analyzing results
    - thinking: Deciding next steps
    - generating: Writing final response

    Args:
        status: The status type
        detail: Optional detail message

    Returns:
        SSE-formatted status event string
    """
    from datetime import datetime, timezone

    event_data = {
        "type": "status",
        "status": status,
        "detail": detail,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    return f"data: {json.dumps(event_data)}\n\n"


# Context management and summarization services
context_manager = get_context_manager()
tool_summarizer = get_tool_summarizer(llm_service)

# ReAct loop configuration
from app.config import settings as _settings
MAX_TOOL_ITERATIONS = _settings.coordinator_max_tool_iterations  # Pattern: N tool calls + 1 text response
# Simple: 1-2 tools + response = 2-3 iterations
# Medium: 3-5 tools + response = 4-6 iterations
# Complex: 6-10 tools + response = 7-11 iterations
# Very Complex: 15-29 tools + response = 16-30 iterations
# Prevents infinite loops while allowing very complex workflows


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

    debug_print("[CACHE] Initializing tool schemas cache...")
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
    debug_print(msg)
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


class Message(BaseModel):
    """Chat message model."""

    role: str
    content: str


class ChatRequest(BaseModel):
    """Chat completion request."""

    messages: list[Message]
    model: Optional[str] = None
    temperature: float = 0.3  # Lower for deterministic tool calling
    max_tokens: int = 4096
    stream: bool = True
    user_id: Optional[str] = None  # User ID for memory personalization
    conversation_id: Optional[str] = (
        None  # Existing conversation ID (creates new if None)
    )
    enable_memory: bool = True  # Enable memory context and extraction
    connection_id: Optional[str] = (
        None  # Google Cloud connection ID (uses default if None)
    )
    enable_reasoning: bool = (
        False  # Enable reasoning mode for Grok (shows chain-of-thought)
    )
    # Freya coding subagent
    use_freya: bool = False  # When true, route to Freya coding agent instead of Grok
    language: Optional[str] = None  # Target programming language for Freya
    framework: Optional[str] = None  # Target framework for Freya
    # Nano Banana image generation
    use_nano_banana: bool = False  # When true, route to ImageService instead of Grok
    image_resolution: Optional[str] = "2K"  # 1080p, 2K, or 4K
    image_aspect_ratio: Optional[str] = "16:9"  # 1:1, 16:9, 9:16, 4:3, 3:4
    num_images: int = 1  # Number of images to generate (1-4)
    attached_images: Optional[List[str]] = (
        None  # Base64-encoded images for editing (Nano Banana)
    )
    # Research modes (mutually exclusive)
    use_light_research: bool = False  # Fast 4-agent research (~45s, ~$0.01)
    use_deep_research: bool = False  # Backward compat: maps to light_research
    use_deep_research_v2: bool = (
        False  # Premium deep research with 4 agents + cross-pollination
    )
    # Veo 3.1 video generation
    use_veo: bool = False  # When true, route to VideoService instead of Grok
    video_resolution: Optional[str] = (
        "1080p"  # 720p or 1080p (1080p is highest quality)
    )
    video_aspect_ratio: Optional[str] = "16:9"  # 16:9 or 9:16
    video_duration: int = 8  # 4, 6, or 8 seconds
    video_negative_prompt: Optional[str] = None  # What not to include
    use_fast_video_model: bool = False  # Use Veo 3.1 Fast for quicker generation
    # Sora 2 video generation
    use_sora2: bool = False  # Route to Sora 2 video generation
    sora_size: Optional[str] = "1920x1080"  # Best quality: 1920x1080 (1080p)
    sora_seconds: int = 10  # Video length in seconds
    sora_use_pro: bool = False  # Use sora-2 (faster, ~$3/video vs $5 for pro)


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
    import re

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
    request_context: Optional[ChatRequestContext] = None,
    # --- Trace parameters (LOBSTER3-001) ---
    source: str = "coordinator",
    conversation_id: Optional["UUID"] = None,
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
    request_context: Optional[ChatRequestContext] = None,
    # --- Trace parameters (LOBSTER3-001) ---
    source: str = "coordinator",
    conversation_id: Optional["UUID"] = None,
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
        result = {"success": False, "content": f"Unexpected error: {type(e).__name__}: {e}"}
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
    request_context: Optional[ChatRequestContext] = None,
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


async def stream_with_tool_calling(
    messages: list[dict],
    model: Optional[str],
    temperature: float,
    max_tokens: int,
    memory_manager=None,
    conv_id=None,
    user_id: Optional[str] = None,
    connection_id: Optional[str] = None,
    enable_reasoning: bool = False,
    request_context: Optional[ChatRequestContext] = None,
    # --- LOBSTER3-002: per-turn trace linkage ---
    user_message_id: Optional[str] = None,
):
    """Stream response with intelligent tool routing via meta-router and ReAct loop."""
    # Track complete assistant response for saving to database
    complete_assistant_response = ""
    # Track search images for saving to database
    collected_search_images = []
    # Track token usage across all iterations
    total_prompt_tokens = 0
    total_completion_tokens = 0
    iteration = -1

    try:
        # PERFORMANCE: Start timing
        request_start = time.time()

        def log_timing(step: str):
            elapsed = time.time() - request_start
            msg = f"[TIMER] [{elapsed:.3f}s] {step}"
            debug_print(msg)  # Only print if debug_verbose enabled
            logger.info(msg)

        log_timing("Request received")

        # Get current query and conversation history
        user_query = messages[-1]["content"] if messages else ""
        user_query_lower = user_query.lower()
        conversation_history = messages[:-1]  # All messages except current query
        browser_control_requested = "[browser control mode]" in user_query_lower
        browser_control_executed = False
        last_browser_evidence: Optional[Dict[str, Any]] = None
        last_tool_result_preview = ""

        log_timing("Starting tool preparation")

        # Use meta-router to intelligently select tools (NOW CACHED!)
        tools_to_use, tool_choice_param = await get_tools_for_query(
            user_query, conversation_history
        )

        log_timing(f"Tools loaded ({len(tools_to_use)} tools) - CACHED")

        # Log which tools are available
        debug_print(f"\n{'=' * 80}")
        debug_print(f"[TOOLS] AVAILABLE FOR THIS QUERY:")
        debug_print(f"{'=' * 80}")
        if tools_to_use:
            for i, tool in enumerate(tools_to_use, 1):
                tool_name = tool.get("function", {}).get("name", "Unknown")
                debug_print(f"   {i}. {tool_name}")
        else:
            debug_print("   [WARNING] NO TOOLS AVAILABLE")
        debug_print(f"{'=' * 80}\n")

        logger.info(
            f"[START] Starting ReAct loop | Tools: {len(tools_to_use)} | tool_choice: {tool_choice_param}"
        )

        # Emit initial status
        yield emit_status("analyzing", "Understanding your request...")

        # ReAct loop: Allow multiple rounds of tool calling
        iteration = -1
        for iteration in range(MAX_TOOL_ITERATIONS):
            debug_print(f"\n{'=' * 80}")
            debug_print(f"[REACT] ITERATION {iteration + 1}/{MAX_TOOL_ITERATIONS}")
            debug_print(f"{'=' * 80}")
            logger.info(f"[REACT] Iteration {iteration + 1}/{MAX_TOOL_ITERATIONS}")

            # Track tool calls for this iteration
            tool_call_buffer = {}
            chunk_count = 0
            content_count = 0

            # Determine tool_choice for this iteration
            if iteration == 0:
                # First iteration: Use meta-router decision
                current_tool_choice = tool_choice_param
                debug_print(
                    f"[CONFIG] Using meta-router decision: tool_choice={current_tool_choice}"
                )
            else:
                # Subsequent iterations: Let LLM decide
                current_tool_choice = "auto"
                debug_print(
                    f"[CONFIG] Letting LLM decide: tool_choice={current_tool_choice}"
                )
                # Emit thinking status for subsequent iterations
                yield emit_status("thinking", "Considering next steps...")

            debug_print(f"[CONFIG] Available tools: {len(tools_to_use)}")
            logger.info(
                f"[REACT] Streaming with tools={len(tools_to_use)}, tool_choice={current_tool_choice}"
            )

            log_timing("Starting LLM request to OpenRouter")

            # Apply context window management BEFORE sending to LLM
            if context_manager.should_prune(messages):
                before_stats = context_manager.get_context_stats(messages)
                messages = context_manager.apply_sliding_window(messages)
                after_stats = context_manager.get_context_stats(messages)

                tokens_saved_this_prune = (
                    before_stats["total_tokens"] - after_stats["total_tokens"]
                )

                logger.info(
                    f"[CONTEXT] Pruned: {before_stats['message_count']} → {after_stats['message_count']} messages, "
                    f"{before_stats['total_tokens']} → {after_stats['total_tokens']} tokens "
                    f"({tokens_saved_this_prune} tokens saved)"
                )
                debug_print(
                    f"[CONTEXT] Context pruned: {before_stats['message_count']} → {after_stats['message_count']} messages"
                )

                # Update conversation metrics in database
                if conv_id and user_id:
                    try:
                        async with get_db_session() as db:
                            from sqlalchemy import update
                            from app.models.memory import Conversation
                            import uuid

                            stmt = (
                                update(Conversation)
                                .where(
                                    Conversation.id == uuid.UUID(conv_id),
                                    Conversation.user_id == user_id,
                                )
                                .values(
                                    tokens_saved=Conversation.tokens_saved
                                    + tokens_saved_this_prune,
                                    context_pruned_count=Conversation.context_pruned_count
                                    + 1,
                                )
                            )
                            await db.execute(stmt)
                            await db.commit()
                            logger.info(
                                f"[CONTEXT] Updated conversation {conv_id}: +{tokens_saved_this_prune} tokens saved"
                            )
                    except Exception as e:
                        logger.error(
                            f"[CONTEXT] Failed to update conversation metrics: {e}"
                        )

            # Stream LLM completion
            finish_reason = None
            first_chunk_received = False
            async for chunk in llm_service.stream_completion_with_tools(
                messages=messages,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
                tools=tools_to_use if tools_to_use else None,
                tool_choice=current_tool_choice,
                reasoning_enabled=enable_reasoning,
            ):
                chunk_count += 1

                # Log first token time (CRITICAL METRIC)
                if not first_chunk_received:
                    log_timing("[FIRST_TOKEN] RECEIVED from OpenRouter")
                    first_chunk_received = True

                if chunk_count <= 3:
                    logger.info(
                        f"[CHUNK] Chunk #{chunk_count} received from OpenRouter"
                    )

                delta = chunk.choices[0].delta
                finish_reason = chunk.choices[0].finish_reason

                # Capture usage from final chunk (with stream_options.include_usage)
                # Debug: Log chunk structure on final chunks
                if finish_reason:
                    logger.debug(f"[CHUNK_DEBUG] Final chunk: {chunk}")
                    logger.debug(
                        f"[CHUNK_DEBUG] Final chunk attrs: {[a for a in dir(chunk) if not a.startswith('_')]}"
                    )
                    logger.debug(
                        f"[CHUNK_DEBUG] Has usage attr: {hasattr(chunk, 'usage')}"
                    )
                    if hasattr(chunk, "usage"):
                        logger.debug(f"[CHUNK_DEBUG] Usage value: {chunk.usage}")
                    # Check for x_openrouter field (OpenRouter-specific)
                    if hasattr(chunk, "x_openrouter"):
                        logger.debug(
                            f"[CHUNK_DEBUG] x_openrouter: {chunk.x_openrouter}"
                        )

                if hasattr(chunk, "usage") and chunk.usage:
                    total_prompt_tokens += chunk.usage.prompt_tokens or 0
                    total_completion_tokens += chunk.usage.completion_tokens or 0
                    logger.info(
                        f"[USAGE] Captured: prompt={chunk.usage.prompt_tokens}, completion={chunk.usage.completion_tokens}"
                    )

                # Handle tool calls (accumulate in buffer)
                if delta.tool_calls:
                    for tool_call in delta.tool_calls:
                        index = tool_call.index
                        if index not in tool_call_buffer:
                            tool_call_buffer[index] = {
                                "id": "",
                                "function": {"name": "", "arguments": ""},
                            }

                        # Accumulate tool call data
                        if tool_call.id:
                            tool_call_buffer[index]["id"] = tool_call.id
                        if tool_call.function:
                            if tool_call.function.name:
                                tool_call_buffer[index]["function"]["name"] = (
                                    tool_call.function.name
                                )
                            if tool_call.function.arguments:
                                tool_call_buffer[index]["function"]["arguments"] += (
                                    tool_call.function.arguments
                                )

                # Handle regular content (stream to user)
                elif delta.content:
                    content_count += 1
                    if content_count == 1:
                        debug_print(f"\n[RESPONSE] MODEL GENERATING RESPONSE...")
                        # Emit generating status on first content chunk
                        yield emit_status("generating", "Writing response...")
                    if content_count <= 5:
                        logger.info(
                            f"[CONTENT] Content #{content_count}: {delta.content[:30]}..."
                        )
                    # Accumulate complete response
                    complete_assistant_response += delta.content
                    yield f"data: {json.dumps({'content': delta.content})}\n\n"

                # Check finish reason
                if finish_reason == "tool_calls":
                    debug_print(f"\n{'=' * 80}")
                    debug_print(
                        f"[TOOL_CALL] MODEL REQUESTED {len(tool_call_buffer)} TOOL CALL(S)"
                    )
                    debug_print(f"{'=' * 80}")
                    logger.info(
                        f"[REACT] Tool calls requested: {len(tool_call_buffer)} tools"
                    )

                    # Convert buffer to list of tool calls (sorted by index)
                    tool_calls_list = [
                        tool_call_buffer[i] for i in sorted(tool_call_buffer.keys())
                    ]

                    # Log all tool calls first
                    for index, tool_call in enumerate(tool_calls_list):
                        function_name = tool_call["function"]["name"]
                        arguments_str = tool_call["function"]["arguments"]

                        debug_print(f"\n[TOOL_CALL] #{index + 1}:")
                        debug_print(f"   Function: {function_name}")
                        try:
                            args_dict = json.loads(arguments_str)
                            debug_print(f"   Arguments:")
                            for key, value in args_dict.items():
                                val_str = str(value)
                                if len(val_str) > 100:
                                    val_str = val_str[:100] + "..."
                                debug_print(f"      {key}: {val_str}")
                        except (json.JSONDecodeError, ValueError):
                            debug_print(f"   Arguments: {arguments_str[:200]}")

                    # Analyze dependencies for parallel execution
                    dependencies = analyze_tool_dependencies(tool_calls_list)

                    # Emit tool_call status with tool names
                    if len(tool_calls_list) == 1:
                        tool_name = tool_calls_list[0]["function"]["name"]
                        display_name = get_tool_display_name(tool_name)
                        yield emit_status("tool_call", f"Using {display_name}...")
                    else:
                        tool_names = [
                            get_tool_display_name(tc["function"]["name"])
                            for tc in tool_calls_list
                        ]
                        yield emit_status(
                            "tool_call",
                            f"Using {len(tool_names)} tools: {', '.join(tool_names[:3])}{'...' if len(tool_names) > 3 else ''}",
                        )

                    # Execute tools (parallel if safe, sequential otherwise)
                    execution_start = time.time()

                    if len(tool_calls_list) > 1 and dependencies["parallel_safe"]:
                        debug_print(
                            f"\n[PARALLEL] Executing {len(tool_calls_list)} tools in PARALLEL"
                        )
                        logger.info(
                            f"[PARALLEL] Parallel execution of {len(tool_calls_list)} tools"
                        )

                        # Execute all tools in parallel
                        _trace_conv_id = UUID(conv_id) if conv_id else None
                        results = await execute_tools_parallel(
                            tool_calls_list,
                            user_query=user_query,
                            user_id=user_id,
                            connection_id=connection_id,
                            request_context=request_context,
                            source="coordinator",
                            conversation_id=_trace_conv_id,
                            iteration=iteration,
                            user_message_id=user_message_id,
                        )
                    else:
                        if len(tool_calls_list) > 1:
                            debug_print(
                                f"\n[SEQUENTIAL] Executing {len(tool_calls_list)} tools SEQUENTIALLY (dependencies detected)"
                            )
                            logger.info(
                                f"[SEQUENTIAL] Sequential execution due to dependencies"
                            )
                        else:
                            debug_print(f"\n[SEQUENTIAL] Executing single tool")

                        # Execute tools sequentially
                        results = []
                        for tool_call in tool_calls_list:
                            function_name = tool_call["function"]["name"]
                            try:
                                arguments = json.loads(
                                    tool_call["function"]["arguments"]
                                )

                                # Skills V2: Intercept read_skill tool
                                if function_name == "read_skill" and request_context:
                                    skill_name = arguments.get("skill_name", "")
                                    result = await handle_read_skill(
                                        skill_name, request_context
                                    )
                                else:
                                    _trace_conv_id = UUID(conv_id) if conv_id else None
                                    result = await execute_tool_call(
                                        function_name,
                                        arguments,
                                        user_query=user_query,
                                        user_id=user_id,
                                        connection_id=connection_id,
                                        request_context=request_context,
                                        source="coordinator",
                                        conversation_id=_trace_conv_id,
                                        iteration=iteration,
                                        tool_call_id=tool_call.get("id"),
                                        user_message_id=user_message_id,
                                    )
                                results.append(result)
                            except json.JSONDecodeError as e:
                                logger.error(
                                    f"[REACT] Failed to parse tool arguments: {e}"
                                )
                                results.append(
                                    {
                                        "success": False,
                                        "content": f"JSON parsing error: {str(e)}",
                                    }
                                )
                            except Exception as e:
                                logger.error(f"[REACT] Tool execution error: {e}")
                                results.append(
                                    {
                                        "success": False,
                                        "content": f"Error executing {function_name}: {str(e)}",
                                    }
                                )

                    execution_duration = time.time() - execution_start

                    yield emit_status("processing", "Analyzing results...")

                    # Log execution metrics
                    execution_mode = (
                        "PARALLEL"
                        if (len(tool_calls_list) > 1 and dependencies["parallel_safe"])
                        else "SEQUENTIAL"
                    )
                    debug_print(
                        f"\n[METRICS] {execution_mode} execution completed in {execution_duration:.2f}s"
                    )
                    logger.info(
                        f"[METRICS] {execution_mode}: {len(tool_calls_list)} tools in {execution_duration:.2f}s"
                    )

                    # Record metrics for monitoring
                    is_parallel = (
                        len(tool_calls_list) > 1 and dependencies["parallel_safe"]
                    )
                    tool_metrics.log_execution(
                        tool_count=len(tool_calls_list),
                        is_parallel=is_parallel,
                        duration=execution_duration,
                    )

                    # Add tool calls and results to messages
                    for index, (tool_call, result) in enumerate(
                        zip(tool_calls_list, results)
                    ):
                        function_name = tool_call["function"]["name"]
                        arguments_str = tool_call["function"]["arguments"]

                        if function_name == "browser_control":
                            browser_control_executed = True
                            parsed_browser_evidence = _parse_browser_control_evidence(
                                result.get("content", "")
                            )
                            if parsed_browser_evidence:
                                last_browser_evidence = parsed_browser_evidence

                        # Log result
                        result_preview = (
                            result["content"][:200]
                            if len(result["content"]) > 200
                            else result["content"]
                        )
                        if result_preview:
                            last_tool_result_preview = result_preview
                        debug_print(f"\n[RESULT] Tool #{index + 1}: {result_preview}")
                        if len(result["content"]) > 200:
                            debug_print(
                                f"      ... (truncated, total length: {len(result['content'])} chars)"
                            )

                        # Emit search images via SSE if available (for frontend display)
                        if (
                            result.get("searchImages")
                            and len(result["searchImages"]) >= 2
                        ):
                            yield f"data: {json.dumps({'type': 'searchImages', 'searchImages': result['searchImages']})}\n\n"
                            logger.info(
                                f"[SSE] Emitted {len(result['searchImages'])} search images"
                            )
                            # Collect for saving to database
                            collected_search_images.extend(result["searchImages"])

                        # Add assistant message with tool call
                        messages.append(
                            {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": tool_call["id"],
                                        "type": "function",
                                        "function": {
                                            "name": function_name,
                                            "arguments": arguments_str,
                                        },
                                    }
                                ],
                            }
                        )

                        # Summarize large tool results to reduce context bloat
                        tool_content = result["content"]
                        _was_summarized = False
                        if isinstance(result, dict) and result.get("success"):
                            # Try to parse as JSON and summarize if needed
                            try:
                                result_data = (
                                    json.loads(tool_content)
                                    if isinstance(tool_content, str)
                                    else result
                                )
                                tool_content = (
                                    await tool_summarizer.summarize_if_needed(
                                        function_name, result_data
                                    )
                                )
                                _was_summarized = tool_content != result["content"]
                            except (json.JSONDecodeError, TypeError):
                                # Not JSON or already a string - use as-is
                                pass

                        # LOBSTER3-001: Update trace with summarizer info
                        if _was_summarized and tool_call.get("id"):
                            try:
                                from app.services.learning.trace_emitter import (
                                    get_trace_id,
                                    update_trace_summarizer_fields,
                                )
                                _tid = get_trace_id(tool_call["id"])
                                if _tid:
                                    await update_trace_summarizer_fields(
                                        _tid, was_summarized=True
                                    )
                            except Exception:
                                pass  # best-effort

                        # Add tool result message
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tool_call["id"],
                                "content": tool_content,
                            }
                        )

                        logger.info(f"[REACT] Tool executed: {function_name}")

                    # Break inner loop to start next ReAct iteration
                    break

                elif finish_reason == "stop":
                    debug_print(f"\n[COMPLETE] MODEL FINISHED - Providing final answer")
                    logger.info(f"[REACT] LLM finished (no more tools needed)")
                    # LLM is done, will exit ReAct loop below
                    break
                elif finish_reason == "length":
                    debug_print(f"\n[WARNING] MODEL HIT TOKEN LIMIT")
                    logger.warning(f"[REACT] LLM hit max_tokens limit")
                    break

            # Check if we should exit ReAct loop
            if finish_reason == "stop":
                debug_print(f"\n{'=' * 80}")
                debug_print(f"[SUCCESS] TASK COMPLETED in {iteration + 1} iteration(s)")
                debug_print(f"{'=' * 80}\n")
                logger.info(
                    f"[REACT] Task completed successfully in {iteration + 1} iterations"
                )
                break
            elif finish_reason == "length":
                logger.warning(f"[REACT] Exiting loop: Hit token limit")
                break
            elif finish_reason != "tool_calls":
                logger.info(f"[REACT] Exiting loop: finish_reason={finish_reason}")
                break

            # More tools needed, continue to next iteration
            debug_print(f"\n{'=' * 80}")
            debug_print(
                f"[CONTINUE] ITERATION {iteration + 1} COMPLETE - Continuing to iteration {iteration + 2}"
            )
            debug_print(f"{'=' * 80}\n")

        # Postcondition guardrail: explicit [BROWSER CONTROL MODE] requests must execute browser_control.
        if browser_control_requested and not browser_control_executed:
            logger.warning(
                "[REACT] Browser control requested but not executed; forcing browser_control handoff"
            )
            yield emit_status("tool_call", "Using Browser Control...")
            _trace_conv_id = UUID(conv_id) if conv_id else None
            forced_browser_result = await execute_tool_call(
                "browser_control",
                {"task": user_query, "max_steps": 75},
                user_query=user_query,
                user_id=user_id,
                connection_id=connection_id,
                request_context=request_context,
                source="coordinator",
                conversation_id=_trace_conv_id,
                iteration=iteration + 1 if iteration >= 0 else 0,
                user_message_id=user_message_id,
            )
            yield emit_status("processing", "Analyzing results...")
            forced_content_raw = forced_browser_result.get("content", "")
            parsed_browser_evidence = _parse_browser_control_evidence(
                forced_content_raw
            )
            if parsed_browser_evidence:
                last_browser_evidence = parsed_browser_evidence
                forced_content = _build_browser_evidence_report(parsed_browser_evidence)
            else:
                forced_content = forced_content_raw

            if not forced_content:
                forced_content = (
                    f"Browser task returned no content. "
                    f"Result: {forced_browser_result.get('error') or forced_browser_result.get('message') or forced_browser_result}"
                )
            if forced_content:
                had_existing_content = bool(complete_assistant_response)
                complete_assistant_response += (
                    "\n\n" if had_existing_content else ""
                ) + forced_content
                streamed_content = (
                    "\n\n" + forced_content if had_existing_content else forced_content
                )
                yield f"data: {json.dumps({'content': streamed_content})}\n\n"
            browser_control_executed = True

        # Check if we hit max iterations
        if iteration + 1 >= MAX_TOOL_ITERATIONS:
            debug_print(f"\n[WARNING] REACHED MAX ITERATIONS ({MAX_TOOL_ITERATIONS})")
            logger.warning(
                f"[REACT] Reached MAX_TOOL_ITERATIONS ({MAX_TOOL_ITERATIONS})"
            )
            # Send informative warning to user
            warning_msg = (
                f"Note: Used all {MAX_TOOL_ITERATIONS} available tool iterations. "
                f"Task may be complete, but I couldn't provide my usual summary. "
                f"Please verify the results."
            )
            yield f"data: {json.dumps({'warning': warning_msg})}\n\n"
        else:
            logger.info(f"[REACT] Stream complete after {iteration + 1} iteration(s)")

        # Ensure the user always gets a textual outcome, even if the model only
        # emitted tool calls and never produced a final narrative response.
        if not complete_assistant_response:
            fallback_message = (
                "I completed tool execution but did not receive a final model summary."
            )
            if iteration + 1 >= MAX_TOOL_ITERATIONS:
                fallback_message += (
                    f" Reached max tool iterations ({MAX_TOOL_ITERATIONS})."
                )
            if last_tool_result_preview:
                fallback_message += f" Last tool output: {last_tool_result_preview}"

            complete_assistant_response = fallback_message
            yield f"data: {json.dumps({'content': fallback_message})}\n\n"

        if browser_control_executed and last_browser_evidence:
            evidence_line = _build_browser_evidence_report(last_browser_evidence)
            if evidence_line not in complete_assistant_response:
                evidence_chunk = "\n\n" + evidence_line
                complete_assistant_response = (
                    complete_assistant_response.rstrip() + evidence_chunk
                )
                yield f"data: {json.dumps({'content': evidence_chunk})}\n\n"

        # Save assistant's response to database (if memory enabled)
        if memory_manager and conv_id and complete_assistant_response:
            try:
                async with get_db_session() as db:
                    # Build metadata with search images if collected
                    message_metadata = None
                    if collected_search_images:
                        message_metadata = {"searchImages": collected_search_images}
                        logger.info(
                            f"[MEMORY] Saving {len(collected_search_images)} search images with response"
                        )

                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=complete_assistant_response,
                        metadata=message_metadata,
                    )
                    logger.info(
                        f"[MEMORY] Stored assistant response ({len(complete_assistant_response)} chars)"
                    )

                    # Generate title synchronously (before [DONE]) so we can send SSE event
                    # This adds minimal latency (~200ms) using fast Gemini Flash model
                    try:
                        message_count = await get_conversation_message_count(
                            db, conv_id
                        )
                        logger.info(
                            f"[TITLE] Conversation {conv_id} has {message_count} messages"
                        )

                        if message_count in [2, 10]:
                            messages_for_title = (
                                await get_conversation_messages_for_title(
                                    db, conv_id, limit=10
                                )
                            )
                            logger.info(
                                f"[TITLE] Generating title for {message_count} messages"
                            )

                            new_title = await maybe_generate_title(
                                conversation_id=conv_id,
                                message_count=message_count,
                                messages=messages_for_title,
                            )

                            if new_title:
                                logger.info(f"[TITLE] Generated title: {new_title}")
                                # Send title update event to client BEFORE [DONE]
                                title_event = json.dumps(
                                    {
                                        "type": "title_update",
                                        "conversation_id": conv_id,
                                        "title": new_title,
                                    }
                                )
                                yield f"data: {title_event}\n\n"
                        else:
                            logger.debug(
                                f"[TITLE] Skipping - message count {message_count} not in [2, 10]"
                            )
                    except Exception as title_error:
                        logger.error(f"[TITLE] Title generation failed: {title_error}")
                        # Don't fail the whole response if title generation fails

            except Exception as e:
                logger.error(f"[MEMORY] Failed to store assistant message: {e}")

        # Send completion signal with usage stats
        done_event: Dict[str, Any] = {"type": "done"}
        if total_prompt_tokens > 0 or total_completion_tokens > 0:
            done_event["usage"] = {
                "prompt_tokens": total_prompt_tokens,
                "completion_tokens": total_completion_tokens,
            }
            logger.info(
                f"[DONE] Sending usage: prompt={total_prompt_tokens}, completion={total_completion_tokens}"
            )
        yield f"data: {json.dumps(done_event)}\n\n"

    except Exception as e:
        logger.exception(f"[ERROR] Error in streaming: {e}")
        error_data = json.dumps({"error": str(e)})
        yield f"data: {error_data}\n\n"
    finally:
        # LOBSTER3-001/007: Flush buffered traces, notify worker, clear correlation
        try:
            from app.services.learning.trace_emitter import flush_traces, clear_correlation
            from app.services.learning.worker import diagnosis_worker
            flushed_ids = await flush_traces()
            for cid in flushed_ids:
                if cid is not None:
                    diagnosis_worker.notify(cid)
            if conv_id:
                clear_correlation(UUID(conv_id) if isinstance(conv_id, str) else conv_id)
        except Exception:
            logger.exception("[TRACE] Error in conversation-end trace flush")


async def stream_sse_response(
    messages: list[dict],
    model: Optional[str],
    temperature: float,
    max_tokens: int,
):
    """Convert LLM stream to SSE format (legacy, without tool calling)."""
    try:
        async for chunk in llm_service.stream_completion(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
        ):
            # SSE format with JSON payload
            data = json.dumps({"content": chunk})
            yield f"data: {data}\n\n"

        # Send completion signal
        yield "data: [DONE]\n\n"

    except Exception as e:
        # Send error in SSE format
        error_data = json.dumps({"error": str(e)})
        yield f"data: {error_data}\n\n"


async def inject_memory_context(
    memory_manager: MemoryManager,
    conversation_id: str,
    current_query: str,
    messages: List[Dict[str, Any]],
    skill_context: str = "",
    user_message_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Inject memory context and skill context into conversation messages.

    Args:
        memory_manager: MemoryManager instance
        conversation_id: Current conversation ID
        current_query: User's current query
        messages: Existing messages list
        skill_context: Optional skill context from Skills V2 (active/available skills)
        user_message_id: Optional user message ID for persisting consulted_procedure_ids (LOBSTER3-002)

    Returns:
        Updated messages list with memory and skill context in system prompt
    """
    async with get_db_session() as db:
        # Get comprehensive context from all memory layers
        context = await memory_manager.get_context(
            db=db,
            conversation_id=conversation_id,
            query=current_query,
            max_messages=20,  # Last 20 messages for context
        )

        # LOBSTER3-002: Persist consulted procedure IDs on the triggering user message.
        # Stored per-message (not per-conversation) so 007 can map traces to the
        # correct consulted set deterministically, even across multi-turn backlogs.
        # Schema v1: {consulted_procedure_ids, consulted_at, consulted_schema_version}
        consulted_ids = [p["id"] for p in context.get("procedural", [])]
        if user_message_id:
            try:
                from datetime import datetime, timezone
                from sqlalchemy import text

                await db.execute(
                    text(
                        "UPDATE messages "
                        "SET metadata = COALESCE(metadata, '{}'::jsonb) "
                        "|| :new_meta::jsonb "
                        "WHERE id = :msg_id"
                    ),
                    {
                        "msg_id": user_message_id,
                        "new_meta": json.dumps({
                            "consulted_procedure_ids": consulted_ids,
                            "consulted_at": datetime.now(timezone.utc).isoformat(),
                            "consulted_schema_version": 1,
                        }),
                    },
                )
                await db.commit()
                logger.info(
                    f"[MEMORY] Persisted {len(consulted_ids)} consulted procedure IDs "
                    f"on message {user_message_id}"
                )
            except Exception as e:
                await db.rollback()
                logger.warning(
                    f"[MEMORY] Failed to persist consulted_procedure_ids: {e}"
                )

        # Format context for LLM
        memory_context = await memory_manager.format_context_for_llm(
            context,
            include_metadata=False,  # Don't clutter with metadata
        )

        # OPTIMIZATION: Add memory context as SEPARATE system message for better caching
        # (keeping system prompt static maximizes OpenRouter's automatic cache hits)
        has_memory = (
            memory_context and memory_context.strip() and len(memory_context) > 50
        )
        has_skills = skill_context and skill_context.strip()

        if has_memory or has_skills:
            # Find system prompt message index
            system_idx = next(
                (i for i, msg in enumerate(messages) if msg["role"] == "system"), None
            )

            # Build context message with date (date is dynamic, so it goes here not in system prompt)
            date_context = get_date_context()
            context_parts = [f"## Session Info\n{date_context}"]

            if has_memory:
                context_parts.append(f"## User Context\n{memory_context}")

            if has_skills:
                context_parts.append(skill_context)

            context_content = "\n\n".join(context_parts)

            if system_idx is not None:
                # Insert memory context as separate system message AFTER main system prompt
                messages.insert(
                    system_idx + 1, {"role": "system", "content": context_content}
                )
                logger.info(
                    f"[MEMORY] Added separate context message: {context.get('total_items', 0)} items, skills={has_skills}"
                )
            else:
                # No system prompt exists, create both (static prompt for caching + dynamic context)
                messages.insert(
                    0, {"role": "system", "content": get_static_system_prompt()}
                )
                messages.insert(1, {"role": "system", "content": context_content})
                logger.info(
                    f"[MEMORY] Created system prompt with separate context: {context.get('total_items', 0)} items, skills={has_skills}"
                )
        else:
            logger.info("[MEMORY] No significant memory context to inject")

    return messages


async def generate_image_stream(
    request: "ChatRequest",
    memory_manager: Optional[MemoryManager] = None,
    conv_id: Optional[str] = None,
):
    """
    Stream image generation response (Nano Banana route).

    This generator yields SSE events for:
    - status: Progress updates
    - images: Generated image data
    - content: Completion message
    - done: End of stream
    - error: Error messages

    Behavior:
    - If attached_images provided: Edit the first image using the prompt
    - If no attached_images: Generate new image(s) from prompt

    Args:
        request: ChatRequest with user message and image options
        memory_manager: Optional memory manager for conversation persistence
        conv_id: Optional conversation ID for existing conversations
    """
    try:
        # Get user prompt from last message
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        if not user_prompt:
            yield f"data: {json.dumps({'type': 'error', 'error': 'No user message found'})}\n\n"
            return

        # Get ImageService
        try:
            image_service = get_image_service()
        except ValueError as e:
            logger.error(f"ImageService not configured: {e}")
            yield f"data: {json.dumps({'type': 'error', 'error': 'Image generation not configured. Please set GOOGLE_AI_STUDIO_API_KEY.'})}\n\n"
            return

        # Check if this is an edit operation (images attached) or generation
        attached_images = request.attached_images or []
        has_attached_images = len(attached_images) > 0

        result: Optional[Dict[str, Any]] = None
        completion_msg = ""

        if has_attached_images:
            # EDIT MODE: Use first image as base, prompt as edit instructions
            num_attached = len(attached_images)
            logger.info(f"[NANO_BANANA] EDIT MODE: {num_attached} image(s) attached")

            # Send status update for editing
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Editing image with Nano Banana Pro...'})}\n\n"

            if num_attached == 1:
                # Single image: Edit it
                logger.info(
                    f"[NANO_BANANA] Editing single image with prompt: {user_prompt[:100]}..."
                )

                result = await image_service.edit_image(
                    base_image=attached_images[0],
                    edit_prompt=user_prompt,
                    resolution=request.image_resolution or "2K",
                )
                results = [result]
                completion_msg = (
                    f"Edited image at {request.image_resolution} resolution."
                )

            else:
                # Multiple images: Blend them
                logger.info(
                    f"[NANO_BANANA] Blending {num_attached} images with prompt: {user_prompt[:100]}..."
                )

                result = await image_service.blend_images(
                    images=attached_images,
                    blend_prompt=user_prompt,
                    resolution=request.image_resolution or "2K",
                )
                results = [result]
                completion_msg = f"Blended {num_attached} images at {request.image_resolution} resolution."

        else:
            # GENERATE MODE: Create new image(s) from prompt
            # Send status update for generation
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating image with Nano Banana Pro...'})}\n\n"

            logger.info(
                f"[NANO_BANANA] GENERATE MODE: {request.num_images} image(s) at {request.image_resolution}"
            )
            logger.info(f"[NANO_BANANA] Prompt: {user_prompt[:100]}...")

            results = await image_service.generate_image(
                prompt=user_prompt,
                resolution=request.image_resolution or "2K",
                aspect_ratio=request.image_aspect_ratio or "16:9",
                num_images=request.num_images,
            )
            completion_msg = f"Generated {len(results)} image(s) at {request.image_resolution} resolution."

        # Send images
        yield f"data: {json.dumps({'type': 'images', 'images': results})}\n\n"

        # Add cost to completion message
        total_cost = 0.0
        if len(results) > 0:
            total_cost = sum(r["cost_estimate"] for r in results)
            completion_msg += f" Estimated cost: ${total_cost:.3f}"

        yield f"data: {json.dumps({'type': 'content', 'content': completion_msg})}\n\n"

        # Save assistant response to conversation (if memory enabled)
        if memory_manager and conv_id:
            try:
                async with get_db_session() as db:
                    # Build metadata with image info INCLUDING the base64 image data
                    # so images can be restored when conversation is loaded
                    image_metadata = {
                        "image_count": len(results),
                        "resolution": request.image_resolution or "2K",
                        "aspect_ratio": request.image_aspect_ratio or "16:9",
                        "mode": "edit" if has_attached_images else "generate",
                        "total_cost": total_cost if results else 0,
                        # Store the full image results including base64 data
                        "images": results,
                    }

                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=completion_msg,
                        metadata=image_metadata,
                    )
                    logger.info(
                        f"[NANO_BANANA] Saved assistant response with {len(results)} image(s) to conversation {conv_id}"
                    )
            except Exception as e:
                logger.error(f"[NANO_BANANA] Failed to save assistant response: {e}")

        # Send done signal
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

        logger.info(f"[NANO_BANANA] Successfully processed {len(results)} image(s)")

    except ImageGenerationError as e:
        logger.error(f"[NANO_BANANA] Image operation failed: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    except Exception as e:
        logger.error(f"[NANO_BANANA] Unexpected error: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': 'Image operation failed. Please try again.'})}\n\n"


async def generate_video_stream(
    request: "ChatRequest",
    memory_manager: Optional[MemoryManager] = None,
    conv_id: Optional[str] = None,
):
    """
    Stream video generation response (Veo 3.1 route).

    This generator yields SSE events for:
    - status: Progress updates (including polling status)
    - video: Generated video data
    - content: Completion message
    - done: End of stream
    - error: Error messages

    Args:
        request: ChatRequest with user message and video options
        memory_manager: Optional memory manager for conversation persistence
        conv_id: Optional conversation ID for existing conversations
    """
    try:
        # Get user prompt from last message
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        if not user_prompt:
            yield f"data: {json.dumps({'type': 'error', 'error': 'No user message found'})}\n\n"
            return

        # Get VideoService
        try:
            video_service = get_video_service()
        except ValueError as e:
            logger.error(f"VideoService not configured: {e}")
            yield f"data: {json.dumps({'type': 'error', 'error': 'Video generation not configured. Please set GOOGLE_AI_STUDIO_API_KEY.'})}\n\n"
            return

        # Check if this is an image-to-video operation (images attached)
        attached_images = request.attached_images or []
        has_attached_images = len(attached_images) > 0

        if has_attached_images:
            # IMAGE-TO-VIDEO MODE
            num_attached = len(attached_images)
            logger.info(f"[VEO] IMAGE-TO-VIDEO MODE: {num_attached} image(s) attached")

            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating video from image with Veo 3.1... This may take 1-3 minutes.'})}\n\n"

            # Use first image as start frame, second (if present) as end frame for interpolation
            first_image = attached_images[0]
            last_image = attached_images[1] if num_attached > 1 else None

            result = await video_service.generate_video_from_image(
                prompt=user_prompt,
                image_base64=first_image,
                resolution=request.video_resolution or "1080p",
                aspect_ratio=request.video_aspect_ratio or "16:9",
                duration_seconds=request.video_duration or 8,
                last_frame_base64=last_image,
                negative_prompt=request.video_negative_prompt,
                use_fast_model=request.use_fast_video_model,
            )

            mode_desc = "interpolation" if last_image else "image-to-video"
            completion_msg = f"Generated {result['duration']}s video from image ({mode_desc}) at {result['resolution']}."

        else:
            # TEXT-TO-VIDEO MODE
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating video with Veo 3.1... This may take 1-3 minutes.'})}\n\n"

            logger.info(
                f"[VEO] TEXT-TO-VIDEO MODE: {request.video_duration}s at {request.video_resolution}"
            )
            logger.info(f"[VEO] Prompt: {user_prompt[:100]}...")

            result = await video_service.generate_video(
                prompt=user_prompt,
                resolution=request.video_resolution or "1080p",
                aspect_ratio=request.video_aspect_ratio or "16:9",
                duration_seconds=request.video_duration or 8,
                negative_prompt=request.video_negative_prompt,
                use_fast_model=request.use_fast_video_model,
            )

            completion_msg = f"Generated {result['duration']}s video at {result['resolution']} with audio."

        if not result:
            raise VideoGenerationError("Video generation returned no result")

        # Send video data
        yield f"data: {json.dumps({'type': 'video', 'video': result})}\n\n"

        # Add cost to completion message
        completion_msg += f" Estimated cost: ${result['cost_estimate']:.3f}"

        yield f"data: {json.dumps({'type': 'content', 'content': completion_msg})}\n\n"

        # Save assistant response to conversation (if memory enabled)
        if memory_manager and conv_id:
            try:
                async with get_db_session() as db:
                    # Build metadata with video info INCLUDING the base64 video data
                    video_metadata = {
                        "video_duration": result["duration"],
                        "resolution": result["resolution"],
                        "aspect_ratio": result["aspect_ratio"],
                        "has_audio": result["has_audio"],
                        "mode": "image_to_video"
                        if has_attached_images
                        else "text_to_video",
                        "cost": result["cost_estimate"],
                        # Store the full video result including base64 data
                        "video": result,
                    }

                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=completion_msg,
                        metadata=video_metadata,
                    )
                    logger.info(
                        f"[VEO] Saved assistant response with video to conversation {conv_id}"
                    )
            except Exception as e:
                logger.error(f"[VEO] Failed to save assistant response: {e}")

        # Send done signal
        yield f"data: {json.dumps({'type': 'done'})}\n\n"

        logger.info(f"[VEO] Successfully generated video")

    except VideoGenerationError as e:
        logger.error(f"[VEO] Video generation failed: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    except Exception as e:
        logger.error(f"[VEO] Unexpected error: {str(e)}")
        yield f"data: {json.dumps({'type': 'error', 'error': 'Video generation failed. Please try again.'})}\n\n"


async def generate_sora_stream(
    request: "ChatRequest", conv_id: Optional[str] = None
) -> AsyncGenerator[str, None]:
    """
    Stream handler for Sora 2 video generation.

    This bypasses the coordinator and directly generates video via Sora.
    """
    try:
        sora_service = get_sora_service()

        # Extract user prompt
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        if not user_prompt:
            yield f"data: {json.dumps({'type': 'error', 'error': 'No prompt provided'})}\n\n"
            return

        logger.info(f"[SORA] Starting video generation: {user_prompt[:50]}...")

        # Send initial status
        yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Starting Sora 2 video generation...'})}\n\n"

        # Check if we have attached images for image-to-video
        attached_images = request.attached_images or []
        has_attached_images = len(attached_images) > 0

        if has_attached_images:
            # Image-to-video mode
            logger.info(
                f"[SORA] Image-to-video mode with {len(attached_images)} image(s)"
            )
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating video from image...'})}\n\n"

            result = await sora_service.generate_video_from_image(
                prompt=user_prompt,
                image_base64=attached_images[0],
                size=request.sora_size or "1280x720",
                duration_seconds=request.sora_seconds or 8,
                use_pro_model=request.sora_use_pro,
            )
        else:
            # Text-to-video mode
            logger.info(f"[SORA] Text-to-video mode")
            yield f"data: {json.dumps({'type': 'status', 'status': 'generating', 'detail': 'Creating video from prompt...'})}\n\n"

            result = await sora_service.generate_video(
                prompt=user_prompt,
                size=request.sora_size or "1280x720",
                duration_seconds=request.sora_seconds or 8,
                use_pro_model=request.sora_use_pro,
            )

        if not result:
            raise ValueError("Sora returned no result")

        # Extract response data (service returns base64 directly)
        video_base64 = result["video_data"]
        duration = result["duration"]
        resolution = result["size"]
        cost = result["cost_estimate"]
        video_id = result.get("video_id", "")
        metadata = result.get("metadata") or {}
        model = metadata.get("model", "unknown")
        mode = metadata.get("mode", "text_to_video")

        mode_str = "from your image" if mode == "image_to_video" else "from prompt"
        completion_msg = (
            f"Generated {duration}s video {mode_str} at {resolution} using {model}."
        )

        # Parse resolution for aspect ratio
        width, height = resolution.split("x") if "x" in resolution else ("1280", "720")
        aspect_ratio = "16:9" if int(width) > int(height) else "9:16"

        # Send video result in same format as Veo (base64 encoded)
        video_response = {
            "type": "video",
            "video": {
                "video_data": video_base64,
                "mime_type": "video/mp4",
                "duration": duration,
                "resolution": resolution,
                "aspect_ratio": aspect_ratio,
                "has_audio": False,  # Sora videos don't have audio
                "cost_estimate": cost,
                "metadata": {"model": model, "mode": mode, "video_id": video_id},
            },
        }
        yield f"data: {json.dumps(video_response)}\n\n"

        # Send completion message as text
        yield f"data: {json.dumps({'type': 'content', 'content': completion_msg})}\n\n"

        # Save to conversation if enabled
        if request.enable_memory and conv_id and request.user_id:
            try:
                async with get_db_session() as db:
                    # Save video metadata in format frontend expects for restoration
                    video_metadata = {
                        "video": {
                            "video_data": video_base64,
                            "mime_type": "video/mp4",
                            "duration": duration,
                            "resolution": resolution,
                            "aspect_ratio": aspect_ratio,
                            "has_audio": False,
                            "cost_estimate": cost,
                            "metadata": {
                                "model": model,
                                "mode": mode,
                                "video_id": video_id,
                            },
                        }
                    }
                    memory_manager = MemoryManager(request.user_id)
                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=completion_msg,
                        metadata=video_metadata,
                    )
                    logger.info(f"[SORA] Saved video to conversation {conv_id}")
            except Exception as e:
                logger.error(f"[SORA] Failed to save to conversation: {e}")

        # Send done signal
        yield f"data: {json.dumps({'type': 'done'})}\n\n"
        logger.info(f"[SORA] Video generation complete: {video_id}")

    except SoraGenerationError as e:
        logger.error(f"[SORA] Generation error: {e}")
        yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

    except Exception as e:
        logger.error(f"[SORA] Unexpected error: {e}")
        yield f"data: {json.dumps({'type': 'error', 'error': 'Video generation failed. Please try again.'})}\n\n"


@router.post("/completions")
async def create_completion(request: ChatRequest, background_tasks: BackgroundTasks):
    """Create a chat completion with autonomous tool calling support and memory integration."""
    logger.info(
        f"[TARGET] POST handler called in chat.py with {len(request.messages)} messages"
    )
    logger.info(
        f"[REASONING] Reasoning mode: {'ENABLED' if request.enable_reasoning else 'DISABLED'}"
    )

    # ROUTE 1: Nano Banana Image Generation (bypass Grok entirely)
    if request.use_nano_banana:
        logger.info(
            f"[NANO_BANANA] Routing to image generation (resolution: {request.image_resolution}, aspect: {request.image_aspect_ratio})"
        )

        # Get user prompt for conversation title
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        # Persistence for Nano Banana (ALWAYS persist when user_id provided)
        nb_memory_manager = None
        nb_conv_id = None

        if request.user_id:
            try:
                nb_memory_manager = MemoryManager(user_id=request.user_id)
                logger.info(
                    f"[NANO_BANANA] Persistence initialized for user {request.user_id}"
                )

                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Image: {user_prompt[:40]}..."
                                if len(user_prompt) > 40
                                else f"Image: {user_prompt}"
                            )
                            nb_conv_id = await nb_memory_manager.create_conversation(
                                db,
                                title=title,
                                conversation_type="image",
                                conversation_id=request.conversation_id,
                            )
                            logger.info(
                                f"[NANO_BANANA] Created conversation with client ID {nb_conv_id}"
                            )
                        except Exception:
                            nb_conv_id = request.conversation_id
                            logger.info(
                                f"[NANO_BANANA] Using existing conversation {nb_conv_id}"
                            )
                    else:
                        # Create new image conversation
                        title = (
                            f"Image: {user_prompt[:40]}..."
                            if len(user_prompt) > 40
                            else f"Image: {user_prompt}"
                        )
                        nb_conv_id = await nb_memory_manager.create_conversation(
                            db, title=title, conversation_type="image"
                        )
                        logger.info(
                            f"[NANO_BANANA] Created new image conversation {nb_conv_id}"
                        )

                    # Store user message (ALWAYS persist)
                    await nb_memory_manager.add_message(
                        db,
                        nb_conv_id,
                        role="user",
                        content=user_prompt,
                        metadata={
                            "has_attached_images": bool(request.attached_images),
                            "num_attached_images": len(request.attached_images)
                            if request.attached_images
                            else 0,
                        },
                    )
                    logger.info(f"[NANO_BANANA] Stored user message")

            except Exception as e:
                logger.error(f"[NANO_BANANA] Persistence error: {e}")
                # Continue without persistence if it fails

        # Build response headers
        response_headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }

        # Add conversation_id to response headers if persistence enabled
        if nb_conv_id:
            response_headers["X-Conversation-ID"] = str(nb_conv_id)
            logger.info(f"[NANO_BANANA] Adding X-Conversation-ID header: {nb_conv_id}")

        return StreamingResponse(
            generate_image_stream(request, nb_memory_manager, nb_conv_id),
            media_type="text/event-stream",
            headers=response_headers,
        )

    # ROUTE: Sora 2 Video Generation (bypass coordinator)
    if request.use_sora2:
        logger.info("[ROUTE] Sora 2 video generation activated")

        # Get user prompt for conversation title
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        # Get/create conversation for Sora (ALWAYS persist when user_id provided)
        sora_conv_id = None
        if request.user_id:
            try:
                sora_memory_manager = MemoryManager(user_id=request.user_id)
                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Sora: {user_prompt[:40]}..."
                                if len(user_prompt) > 40
                                else f"Sora: {user_prompt}"
                            )
                            sora_conv_id = (
                                await sora_memory_manager.create_conversation(
                                    db,
                                    title=title,
                                    conversation_type="video",
                                    conversation_id=request.conversation_id,
                                )
                            )
                            logger.info(
                                f"[SORA] Created conversation with client ID {sora_conv_id}"
                            )
                        except Exception:
                            sora_conv_id = request.conversation_id
                            logger.info(
                                f"[SORA] Using existing conversation {sora_conv_id}"
                            )
                    else:
                        # Create new conversation
                        title = (
                            f"Sora: {user_prompt[:40]}..."
                            if len(user_prompt) > 40
                            else f"Sora: {user_prompt}"
                        )
                        sora_conv_id = await sora_memory_manager.create_conversation(
                            db, title=title, conversation_type="video"
                        )
                        logger.info(
                            f"[SORA] Created new video conversation {sora_conv_id}"
                        )

                    # Save user message (ALWAYS persist)
                    await sora_memory_manager.add_message(
                        db, sora_conv_id, role="user", content=user_prompt
                    )
                    logger.info(f"[SORA] Stored user message")
            except Exception as e:
                logger.error(f"[SORA] Failed to setup conversation: {e}")

        # Build response headers for Sora
        sora_response_headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
        if sora_conv_id:
            sora_response_headers["X-Conversation-ID"] = str(sora_conv_id)

        return StreamingResponse(
            generate_sora_stream(request, sora_conv_id),
            media_type="text/event-stream",
            headers=sora_response_headers,
        )

    # ROUTE 2: Veo 3.1 Video Generation (bypass Grok entirely)
    if request.use_veo:
        logger.info(
            f"[VEO] Routing to video generation (resolution: {request.video_resolution}, duration: {request.video_duration}s)"
        )

        # Get user prompt for conversation title
        user_prompt = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_prompt = msg.content
                break

        # Persistence for Veo (ALWAYS persist when user_id provided)
        veo_memory_manager = None
        veo_conv_id = None

        if request.user_id:
            try:
                veo_memory_manager = MemoryManager(user_id=request.user_id)
                logger.info(f"[VEO] Persistence initialized for user {request.user_id}")

                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Video: {user_prompt[:40]}..."
                                if len(user_prompt) > 40
                                else f"Video: {user_prompt}"
                            )
                            veo_conv_id = await veo_memory_manager.create_conversation(
                                db,
                                title=title,
                                conversation_type="video",
                                conversation_id=request.conversation_id,
                            )
                            logger.info(
                                f"[VEO] Created conversation with client ID {veo_conv_id}"
                            )
                        except Exception:
                            veo_conv_id = request.conversation_id
                            logger.info(
                                f"[VEO] Using existing conversation {veo_conv_id}"
                            )
                    else:
                        # Create new video conversation
                        title = (
                            f"Video: {user_prompt[:40]}..."
                            if len(user_prompt) > 40
                            else f"Video: {user_prompt}"
                        )
                        veo_conv_id = await veo_memory_manager.create_conversation(
                            db, title=title, conversation_type="video"
                        )
                        logger.info(
                            f"[VEO] Created new video conversation {veo_conv_id}"
                        )

                    # Store user message (ALWAYS persist)
                    await veo_memory_manager.add_message(
                        db,
                        veo_conv_id,
                        role="user",
                        content=user_prompt,
                        metadata={
                            "has_attached_images": bool(request.attached_images),
                            "num_attached_images": len(request.attached_images)
                            if request.attached_images
                            else 0,
                            "video_resolution": request.video_resolution,
                            "video_duration": request.video_duration,
                        },
                    )
                    logger.info(f"[VEO] Stored user message")

            except Exception as e:
                logger.error(f"[VEO] Persistence error: {e}")
                # Continue without persistence if it fails

        # Build response headers
        response_headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }

        # Add conversation_id to response headers if persistence enabled
        if veo_conv_id:
            response_headers["X-Conversation-ID"] = str(veo_conv_id)
            logger.info(f"[VEO] Adding X-Conversation-ID header: {veo_conv_id}")

        return StreamingResponse(
            generate_video_stream(request, veo_memory_manager, veo_conv_id),
            media_type="text/event-stream",
            headers=response_headers,
        )

    # ROUTE 3: Freya Coding Subagent (user-selected)
    if request.use_freya:
        logger.info(
            f"[FREYA] Routing to coding subagent (language: {request.language}, framework: {request.framework})"
        )

        # Get user message
        user_message = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_message = msg.content
                break

        if not user_message:
            return StreamingResponse(
                iter(
                    [
                        f"data: {json.dumps({'type': 'error', 'error': 'No user message found'})}\n\n"
                    ]
                ),
                media_type="text/event-stream",
            )

        # Import here to avoid circular imports
        from app.services.coding_chat_service import get_coding_chat_service

        async def freya_stream():
            async with get_db_session() as db:
                coding_chat = get_coding_chat_service()
                async for event in coding_chat.stream_response(
                    db=db,
                    message=user_message,
                    user_id=request.user_id or "anonymous",
                    conversation_id=request.conversation_id,
                    language=request.language,
                    framework=request.framework,
                ):
                    yield event

        return StreamingResponse(
            freya_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # ROUTE 4: Deep Research V2 (Premium 4-agent research with cross-pollination)
    if request.use_deep_research_v2:
        logger.info(f"[DEEP_RESEARCH_V2] Routing to premium deep research")

        # Get user message (the research query)
        user_query = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_query = msg.content
                break

        if not user_query:
            return StreamingResponse(
                iter(
                    [
                        f"data: {json.dumps({'type': 'error', 'error': 'No research query found'})}\n\n"
                    ]
                ),
                media_type="text/event-stream",
            )

        # Import Deep Research V2 system
        from app.services.deep_research_v2.main_orchestrator import (
            get_main_orchestrator,
            start_deep_research,
        )

        # Persistence for deep research V2 conversations (ALWAYS persist when user_id provided)
        drv2_memory_manager = None
        drv2_conv_id = None

        if request.user_id:
            try:
                drv2_memory_manager = MemoryManager(user_id=request.user_id)
                logger.info(
                    f"[DEEP_RESEARCH_V2] Persistence initialized for user {request.user_id}"
                )

                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Deep Research: {user_query[:35]}..."
                                if len(user_query) > 35
                                else f"Deep Research: {user_query}"
                            )
                            drv2_conv_id = (
                                await drv2_memory_manager.create_conversation(
                                    db,
                                    title=title,
                                    conversation_type="deep_research_v2",
                                    conversation_id=request.conversation_id,
                                )
                            )
                            logger.info(
                                f"[DEEP_RESEARCH_V2] Created conversation with client ID {drv2_conv_id}"
                            )
                        except Exception:
                            drv2_conv_id = request.conversation_id
                            logger.info(
                                f"[DEEP_RESEARCH_V2] Using existing conversation {drv2_conv_id}"
                            )
                    else:
                        # Create new research conversation
                        title = (
                            f"Deep Research: {user_query[:35]}..."
                            if len(user_query) > 35
                            else f"Deep Research: {user_query}"
                        )
                        drv2_conv_id = await drv2_memory_manager.create_conversation(
                            db, title=title, conversation_type="deep_research_v2"
                        )
                        logger.info(
                            f"[DEEP_RESEARCH_V2] Created new conversation {drv2_conv_id}"
                        )

                    # Store user message (ALWAYS persist)
                    await drv2_memory_manager.add_message(
                        db,
                        drv2_conv_id,
                        role="user",
                        content=user_query,
                        metadata={"research_mode": "deep_research_v2"},
                    )
                    logger.info(f"[DEEP_RESEARCH_V2] Stored user message")

            except Exception as e:
                logger.error(f"[DEEP_RESEARCH_V2] Persistence error: {e}")
                # Continue without persistence if it fails

        async def deep_research_v2_stream():
            """Stream Deep Research V2 with real-time updates"""
            nonlocal drv2_memory_manager, drv2_conv_id
            synthesis_content = ""  # Track synthesis for saving
            agent_reports = {}  # Track agent reports for essay generation
            complete_event_data = None  # Store the complete event for essay context

            try:
                # CRITICAL: Set up emit_event BEFORE calling start_deep_research()
                # The orchestrator emits events DURING start_deep_research(), not just after.
                # We need to capture events from the very beginning.
                orchestrator = get_main_orchestrator()
                event_queue = asyncio.Queue(maxsize=settings.sse_queue_maxsize)
                research_id_holder: Dict[str, Optional[str]] = {
                    "id": None
                }  # Will be set after start_deep_research returns

                async def event_handler(event: dict):
                    # Accept events that:
                    # 1. We don't have research_id yet (before start_deep_research returns)
                    # 2. Event has matching research_id
                    # 3. Event has no research_id (agent events don't know the research_id)
                    rid = research_id_holder.get("id")
                    event_rid = event.get("research_id")
                    if rid is None or event_rid is None or event_rid == rid:
                        await safe_queue_put(event_queue, event, "chat_deep_v2")
                        logger.debug(
                            f"[DEEP_V2_STREAM] Event queued: {event.get('type')}"
                        )
                    else:
                        logger.debug(
                            f"[DEEP_V2_STREAM] Event filtered: {event.get('type')} (rid={event_rid} != {rid})"
                        )

                # Register handler BEFORE starting research
                original_emit = orchestrator.emit_event

                async def wrapped_emit(event: dict):
                    await event_handler(event)
                    if original_emit:
                        await original_emit(event)

                orchestrator.emit_event = wrapped_emit

                # NOW start research - events will be captured
                result = await start_deep_research(
                    query=user_query,
                    user_id=request.user_id or "anonymous",
                    skip_clarification=False,  # Always ask clarifying questions
                )

                # Store the research_id for filtering
                research_id_holder["id"] = str(result.research_id)

                # Send initial status
                logger.info(
                    f"[DEEP_RESEARCH_V2] Sending qualifying event for {result.research_id}"
                )
                yield f"data: {json.dumps({'type': 'deep_v2_qualifying', 'research_id': result.research_id, 'query': user_query})}\n\n"

                # If clarification needed, send questions
                if result.needs_clarification and result.questions:
                    logger.info(
                        f"[DEEP_RESEARCH_V2] Sending clarification with {len(result.questions)} questions"
                    )
                    clarification_event = {
                        "type": "deep_v2_clarification",
                        "research_id": result.research_id,
                        "questions": result.questions,
                        "message": result.message
                        or "I'd like to understand your research needs better before starting.",
                    }
                    yield f"data: {json.dumps(clarification_event)}\n\n"
                    logger.info(
                        f"[DEEP_RESEARCH_V2] Clarification event yielded, ending stream"
                    )
                    # Note: Client should use /api/deep-research-v2/continue to respond
                    # Restore emit before returning
                    orchestrator.emit_event = original_emit
                    return

                # Send angles
                if result.angles:
                    angles_data = [
                        {
                            "angle_id": a.angle_id,
                            "title": a.title,
                            "description": a.description,
                            "assigned_agent": a.assigned_agent,
                        }
                        for a in result.angles
                    ]
                    yield f"data: {json.dumps({'type': 'deep_v2_angles_generated', 'research_id': result.research_id, 'angles': angles_data, 'reasoning': result.reasoning})}\n\n"

                try:
                    # Stream events until complete
                    while True:
                        try:
                            event = await asyncio.wait_for(
                                event_queue.get(), timeout=120.0
                            )
                            yield f"data: {json.dumps(event)}\n\n"

                            # Capture synthesis and agent reports from complete event
                            if event.get("type") == "deep_v2_complete":
                                synthesis_content = event.get("synthesis", "")
                                agent_reports = event.get("agent_reports", {})
                                complete_event_data = event
                                break
                            elif event.get("type") == "deep_v2_error":
                                break
                        except asyncio.TimeoutError:
                            # Send keepalive
                            yield f"data: {json.dumps({'type': 'keepalive'})}\n\n"
                finally:
                    # Restore original emit
                    orchestrator.emit_event = original_emit

                    # Save synthesis to conversation if memory enabled
                    if drv2_memory_manager and drv2_conv_id and synthesis_content:
                        try:
                            async with get_db_session() as db:
                                await drv2_memory_manager.add_message(
                                    db,
                                    drv2_conv_id,
                                    role="assistant",
                                    content=synthesis_content,
                                    metadata={
                                        "research_mode": "deep_research_v2",
                                        "type": "synthesis",
                                    },
                                )
                                logger.info(
                                    f"[DEEP_RESEARCH_V2] Saved synthesis to conversation {drv2_conv_id}"
                                )
                        except Exception as save_err:
                            logger.error(
                                f"[DEEP_RESEARCH_V2] Failed to save synthesis: {save_err}"
                            )

                # =========================================================
                # GENERATE STRUCTURED ESSAY WITH IMAGES
                # =========================================================
                # After dashboard is complete, stream a comprehensive essay
                # with headers, structure, and embedded images
                if complete_event_data and agent_reports:
                    logger.info(
                        f"[DEEP_RESEARCH_V2] Generating structured essay response"
                    )

                    # Signal that essay is starting
                    yield f"data: {json.dumps({'type': 'deep_v2_essay_start'})}\n\n"

                    # Format agent reports for the essay prompt
                    formatted_reports = []
                    for agent_key, report_data in agent_reports.items():
                        angle_title = report_data.get("angle_title", "Unknown Angle")
                        model = report_data.get("model", "Unknown")
                        report_content = report_data.get("report", "")
                        word_count = report_data.get("word_count", 0)
                        searches = report_data.get("searches_completed", 0)
                        sources = report_data.get("sources_found", 0)

                        formatted_reports.append(
                            f"**{angle_title}** (Model: {model})\n"
                            f"Searches: {searches}, Sources: {sources}, Words: {word_count}\n\n"
                            f"{report_content}"
                        )

                    compiled_reports = "\n\n---\n\n".join(formatted_reports)

                    # Get collected images from complete event
                    collected_images = complete_event_data.get("collected_images", [])
                    image_list = ""
                    if collected_images:
                        image_list = "\n".join(
                            [
                                f"- {img.get('url')} (alt: {img.get('alt', 'No description')[:50]})"
                                for img in collected_images[:8]
                            ]
                        )
                        logger.info(
                            f"[DEEP_RESEARCH_V2] Including {len(collected_images[:8])} images in essay prompt"
                        )

                    # Build the structured essay prompt
                    essay_prompt = f"""You completed deep research on this query. Write a comprehensive, visually-structured essay as your response.

## Original Query
{user_query}

## Agent Research Reports
{compiled_reports}

## Your Synthesis Dashboard
{synthesis_content}

## Available Images
{"These images were collected during research. Embed 3-5 of them at natural break points between sections:" if image_list else "No images available for this research."}
{image_list}

## Essay Structure Requirements

**Title**: Start with a compelling # H1 title (not just restating the query)

**Length**: 1200-1800 words total

**Sections**: Use 3-5 ## H2 headers to organize major themes. Headers should be descriptive, not generic like "Introduction" or "Conclusion"

**Images**: {"Embed 3-5 images using markdown format: ![Brief descriptive alt text](url). Place images between sections as visual breaks, not mid-paragraph." if image_list else "Skip images since none are available."}

**Lists**: Use bullet points sparingly (1-2 lists max) for:
- Comparing multiple options/approaches
- Key factors or considerations
- Specific data points that benefit from scanning

**Paragraphs**: Most content should be flowing prose paragraphs, not lists.

**Content Requirements**:
- Weave together findings from all research angles
- Address key tensions and disagreements
- Include specific evidence and data
- Acknowledge uncertainty where appropriate
- End with implications and forward-looking insights

**Do NOT**:
- Use ### H3 headers (only H1 title and H2 sections)
- Create more than 2 bullet lists
- Put images inside paragraphs
- Use generic headers like "Introduction", "Body", "Conclusion"
- Reference agents by name ("Agent Alpha found...")
- Use "In conclusion" or "To summarize" phrases

Write the essay:"""

                    try:
                        # Get LLM service and stream the essay
                        llm = get_llm_service()
                        essay_content = ""

                        async for chunk in llm.stream_completion(
                            messages=[{"role": "user", "content": essay_prompt}],
                            model="x-ai/grok-4.1-fast",
                            temperature=0.7,
                            max_tokens=4000,  # Increased for structured essay with images
                        ):
                            essay_content += chunk
                            # Stream as normal content chunks (matches existing frontend handler)
                            yield f"data: {json.dumps({'type': 'content', 'content': chunk})}\n\n"

                        # Signal essay complete
                        yield f"data: {json.dumps({'type': 'deep_v2_essay_complete', 'word_count': len(essay_content.split())})}\n\n"

                        logger.info(
                            f"[DEEP_RESEARCH_V2] Essay complete: {len(essay_content.split())} words"
                        )

                        # Save essay to conversation if memory enabled
                        if drv2_memory_manager and drv2_conv_id and essay_content:
                            try:
                                async with get_db_session() as db:
                                    await drv2_memory_manager.add_message(
                                        db,
                                        drv2_conv_id,
                                        role="assistant",
                                        content=essay_content,
                                        metadata={
                                            "research_mode": "deep_research_v2",
                                            "type": "essay",
                                        },
                                    )
                                    logger.info(
                                        f"[DEEP_RESEARCH_V2] Saved essay to conversation {drv2_conv_id}"
                                    )
                            except Exception as save_err:
                                logger.error(
                                    f"[DEEP_RESEARCH_V2] Failed to save essay: {save_err}"
                                )

                    except Exception as essay_err:
                        logger.error(
                            f"[DEEP_RESEARCH_V2] Essay generation error: {essay_err}",
                            exc_info=True,
                        )
                        yield f"data: {json.dumps({'type': 'deep_v2_essay_error', 'error': str(essay_err)})}\n\n"

            except Exception as e:
                logger.error(f"[DEEP_RESEARCH_V2] Stream error: {e}", exc_info=True)
                yield f"data: {json.dumps({'type': 'deep_v2_error', 'error': str(e)})}\n\n"

        # Build headers with conversation ID if available
        drv2_headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
        if drv2_conv_id:
            drv2_headers["X-Conversation-ID"] = drv2_conv_id

        return StreamingResponse(
            deep_research_v2_stream(),
            media_type="text/event-stream",
            headers=drv2_headers,
        )

    # ROUTE 5: Light Research (4 specialized agents - fast, cheap)
    # Supports both use_light_research and use_deep_research (backward compat)
    if request.use_light_research or request.use_deep_research:
        logger.info(f"[LIGHT_RESEARCH] Routing to 4-agent light research")

        # Get user message (the research query)
        user_query = ""
        for msg in reversed(request.messages):
            if msg.role == "user":
                user_query = msg.content
                break

        if not user_query:
            return StreamingResponse(
                iter(
                    [
                        f"data: {json.dumps({'type': 'error', 'error': 'No research query found'})}\n\n"
                    ]
                ),
                media_type="text/event-stream",
            )

        # Import Light Research V2 system
        from app.services.light_research.orchestrator_v2 import (
            LightResearchOrchestrator,
        )
        from app.services.light_research.models_v2 import OrchestrationResult

        # Persistence for light research conversations (ALWAYS persist when user_id provided)
        lr_memory_manager = None
        lr_conv_id = None

        if request.user_id:
            try:
                lr_memory_manager = MemoryManager(user_id=request.user_id)
                logger.info(
                    f"[LIGHT_RESEARCH] Persistence initialized for user {request.user_id}"
                )

                async with get_db_session() as db:
                    if request.conversation_id:
                        # Use client-provided conversation ID
                        try:
                            title = (
                                f"Research: {user_query[:40]}..."
                                if len(user_query) > 40
                                else f"Research: {user_query}"
                            )
                            lr_conv_id = await lr_memory_manager.create_conversation(
                                db,
                                title=title,
                                conversation_type="research",
                                conversation_id=request.conversation_id,
                            )
                            logger.info(
                                f"[LIGHT_RESEARCH] Created conversation with client ID {lr_conv_id}"
                            )
                        except Exception:
                            lr_conv_id = request.conversation_id
                            logger.info(
                                f"[LIGHT_RESEARCH] Using existing conversation {lr_conv_id}"
                            )
                    else:
                        # Create new research conversation
                        title = (
                            f"Research: {user_query[:40]}..."
                            if len(user_query) > 40
                            else f"Research: {user_query}"
                        )
                        lr_conv_id = await lr_memory_manager.create_conversation(
                            db, title=title, conversation_type="research"
                        )
                        logger.info(
                            f"[LIGHT_RESEARCH] Created new research conversation {lr_conv_id}"
                        )

                    # Store user message (ALWAYS persist)
                    await lr_memory_manager.add_message(
                        db,
                        lr_conv_id,
                        role="user",
                        content=user_query,
                        metadata={"research_mode": "light_v2"},
                    )
                    logger.info(f"[LIGHT_RESEARCH] Stored user message")

            except Exception as e:
                logger.error(f"[LIGHT_RESEARCH] Persistence error: {e}")
                # Continue without persistence if it fails

        async def light_research_stream():
            """Stream V2 light research with real-time subtopic updates"""
            import asyncio

            nonlocal lr_memory_manager, lr_conv_id

            # Event queue for SSE streaming
            event_queue: asyncio.Queue = asyncio.Queue(
                maxsize=settings.sse_queue_maxsize
            )

            # Create event emitter for progress updates
            async def emit_event(event: dict) -> None:
                await safe_queue_put(event_queue, event, "chat_light_research")

            # Initialize V2 orchestrator
            orchestrator = LightResearchOrchestrator(
                user_id=request.user_id or "anonymous",
                connection_id=request.connection_id,
                emit_event=emit_event,
            )

            # Send initial status
            yield f"data: {json.dumps({'type': 'status', 'status': 'initializing', 'detail': 'Starting light research...'})}\n\n"

            # Start research in background task
            research_task = asyncio.create_task(orchestrator.run_parallel(user_query))

            # Stream progress events while research runs
            while not research_task.done():
                try:
                    event = await asyncio.wait_for(event_queue.get(), timeout=0.5)

                    if event.get("type") == "research_progress":
                        data = event.get("data", {})
                        # Forward progress event with correct type for frontend handler
                        progress_event = {
                            "type": "research_progress",  # Keep original type for frontend
                            "data": data,  # Forward the data payload as-is
                        }
                        yield f"data: {json.dumps(progress_event)}\n\n"
                    else:
                        # Forward other events
                        yield f"data: {json.dumps(event)}\n\n"

                except asyncio.TimeoutError:
                    # Send keepalive
                    continue

            # Get orchestration result
            orchestration_result = await research_task

            # V2 includes synthesis - use built-in to_markdown()
            report = orchestration_result.report
            if report:
                report_content = report.to_markdown()
                # Add timing footer
                duration = (
                    orchestration_result.state.duration_seconds
                    if orchestration_result.state
                    else 0
                )
                report_content += f"---\n*Research completed in {duration:.1f} seconds*"
            else:
                # Handle case where report generation failed
                report_content = "# Research Failed\n\nUnable to generate research report. Please try again."

            # Save assistant message to conversation
            if lr_memory_manager and lr_conv_id:
                try:
                    async with get_db_session() as db:
                        duration = (
                            orchestration_result.state.duration_seconds
                            if orchestration_result.state
                            else 0
                        )
                        await lr_memory_manager.add_message(
                            db,
                            lr_conv_id,
                            role="assistant",
                            content=report_content,
                            metadata={
                                "research_mode": "light_v2",
                                "sources_count": len(orchestration_result.all_sources),
                                "facts_count": len(orchestration_result.all_facts),
                                "execution_time": duration,
                            },
                        )
                        logger.info(f"[LIGHT_RESEARCH] Stored assistant response")
                except Exception as e:
                    logger.error(
                        f"[LIGHT_RESEARCH] Failed to save assistant message: {e}"
                    )

            # Send the final report as content
            yield f"data: {json.dumps({'type': 'content', 'content': report_content})}\n\n"

            # Send completion event
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            yield "data: [DONE]\n\n"

        # Build response headers
        response_headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }

        # Add conversation ID to headers
        if lr_conv_id:
            response_headers["X-Conversation-ID"] = str(lr_conv_id)
            logger.info(
                f"[LIGHT_RESEARCH] Adding X-Conversation-ID header: {lr_conv_id}"
            )
        elif request.conversation_id:
            response_headers["X-Conversation-ID"] = str(request.conversation_id)

        return StreamingResponse(
            light_research_stream(),
            media_type="text/event-stream",
            headers=response_headers,
        )

    # ROUTE 5: Standard Grok 4.1 Chat (existing flow)
    # Convert Pydantic models to dicts
    messages = [msg.model_dump() for msg in request.messages]

    # Persistence and memory integration
    # - Persistence (conversation/message storage) happens when user_id is provided
    # - Memory context injection only happens when enable_memory is also true
    memory_manager = None
    conv_id = None
    user_message_content = (
        messages[-1]["content"] if messages and messages[-1]["role"] == "user" else ""
    )

    # Skills V2: Prepare skills context for this request
    skill_context = ""
    request_context = ChatRequestContext()
    if settings.enable_skills_v2 and user_message_content:
        skill_context, request_context = await prepare_skills_for_request(
            task=user_message_content,
            user_id=request.user_id,
        )

    user_msg_id = None  # LOBSTER3-002: captured for consulted_procedure_ids persistence
    if request.user_id:
        try:
            # Initialize memory manager for user (handles persistence)
            memory_manager = MemoryManager(user_id=request.user_id)
            logger.info(f"[PERSISTENCE] Initialized for user {request.user_id}")

            # Get or create conversation (ALWAYS persist when user_id provided)
            async with get_db_session() as db:
                if request.conversation_id:
                    # Use client-provided conversation ID
                    # Check if it already exists or create with this ID
                    try:
                        # Try to create with client-provided ID
                        conv_id = await memory_manager.create_conversation(
                            db,
                            title=user_message_content[:50] + "..."
                            if len(user_message_content) > 50
                            else user_message_content,
                            conversation_id=request.conversation_id,
                        )
                        logger.info(
                            f"[PERSISTENCE] Created conversation with client ID {conv_id}"
                        )
                    except Exception:
                        # If creation fails (duplicate), use existing
                        conv_id = request.conversation_id
                        logger.info(
                            f"[PERSISTENCE] Using existing conversation {conv_id}"
                        )
                else:
                    conv_id = await memory_manager.create_conversation(
                        db,
                        title=user_message_content[:50] + "..."
                        if len(user_message_content) > 50
                        else user_message_content,
                    )
                    logger.info(f"[PERSISTENCE] Created new conversation {conv_id}")

                # Store user message (ALWAYS persist when user_id provided)
                user_msg_id = await memory_manager.add_message(
                    db, conv_id, role="user", content=user_message_content
                )
                logger.info(f"[PERSISTENCE] Stored user message {user_msg_id}")

            # Only inject memory context if memory is enabled
            if request.enable_memory:
                messages = await inject_memory_context(
                    memory_manager,
                    conv_id,
                    user_message_content,
                    messages,
                    skill_context=skill_context,
                    user_message_id=user_msg_id,
                )
                logger.info(f"[MEMORY] Injected memory context")
            else:
                logger.info(f"[MEMORY] Memory disabled, skipping context injection")

            # LOBSTER-09: Inject pending watch alerts
            if settings.heartbeat_coordinator_tools_enabled and user_id:
                try:
                    from app.services.pending_alerts import get_pending_alert_context

                    alert_context = await get_pending_alert_context(user_id)
                    if alert_context:
                        # Insert before user query (last message) to preserve prompt cache
                        messages.insert(
                            -1, {"role": "system", "content": alert_context}
                        )
                        logger.info("[ALERTS] Injected pending watch alerts")
                except Exception as e:
                    logger.warning(f"[ALERTS] Failed to inject pending alerts: {e}")

        except Exception as e:
            logger.error(
                f"[PERSISTENCE] Error during persistence/memory integration: {e}"
            )
            # Continue without memory if it fails
            # BUT: preserve conv_id if it was created (needed for response header)
            logger.warning(
                f"[PERSISTENCE] Preserving conversation ID {conv_id} despite error"
            )
            memory_manager = None
            # Don't reset conv_id - we need it for the response header!

    # Fast-path: Teach Margot recording commands (bypass coordinator/tool routing)
    recording_match = re.match(
        r"^\s*(?:\[BROWSER CONTROL MODE\]\s*)?(start recording(?:\s+.*)?|stop recording)\s*$",
        user_message_content.strip(),
        flags=re.IGNORECASE,
    )
    if recording_match:
        from app.mcp.tools.browser_control import handle_browser_control

        async def recording_stream():
            result = await handle_browser_control(
                task=user_message_content,
                user_id=request.user_id,
                connection_id=request.connection_id,
            )
            response_text = (
                result.get("message")
                or result.get("error")
                or "Recording command completed."
            )
            if memory_manager and conv_id:
                try:
                    async with get_db_session() as db:
                        await memory_manager.add_message(
                            db, conv_id, role="assistant", content=response_text
                        )
                except Exception as e:
                    logger.error(
                        f"[PERSISTENCE] Failed to store recording response: {e}"
                    )
            yield f"data: {json.dumps({'content': response_text})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            yield "data: [DONE]\n\n"

        if request.stream:
            response_headers = {
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            }
            if conv_id:
                response_headers["X-Conversation-ID"] = str(conv_id)
            return StreamingResponse(
                recording_stream(),
                media_type="text/event-stream",
                headers=response_headers,
            )

        result = await handle_browser_control(
            task=user_message_content,
            user_id=request.user_id,
            connection_id=request.connection_id,
        )
        response_text = (
            result.get("message")
            or result.get("error")
            or "Recording command completed."
        )
        if memory_manager and conv_id:
            try:
                async with get_db_session() as db:
                    await memory_manager.add_message(
                        db, conv_id, role="assistant", content=response_text
                    )
            except Exception as e:
                logger.error(f"[PERSISTENCE] Failed to store recording response: {e}")
        response_payload = {"content": response_text}
        if conv_id:
            response_payload["conversation_id"] = str(conv_id)
        return response_payload

    # Fast-path: deterministic backend-only PageSpeed -> Sheets workflow.
    # This bypasses the coordinator/tool ReAct loop entirely unless explicit
    # [BROWSER CONTROL MODE] is requested.
    from app.mcp.tools.browser_control import (
        should_run_pagespeed_sheets_backend_workflow,
        run_pagespeed_sheets_backend_workflow,
    )

    if should_run_pagespeed_sheets_backend_workflow(user_message_content):

        async def backend_pagespeed_stream():
            yield emit_status("analyzing", "Running backend PageSpeed workflow...")
            workflow_result = await run_pagespeed_sheets_backend_workflow(
                task=user_message_content,
                user_id=request.user_id,
                connection_id=request.connection_id,
            )
            response_text = workflow_result.get("content", "") or (
                "FAIL_AT_STEP 1: backend workflow returned no content. "
                "Last successful step: none."
            )

            if memory_manager and conv_id:
                try:
                    async with get_db_session() as db:
                        await memory_manager.add_message(
                            db,
                            conv_id,
                            role="assistant",
                            content=response_text,
                        )
                except Exception as e:
                    logger.error(
                        f"[PERSISTENCE] Failed to store backend workflow response: {e}"
                    )

            yield f"data: {json.dumps({'content': response_text})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
            yield "data: [DONE]\n\n"

        if request.stream:
            response_headers = {
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            }
            if conv_id:
                response_headers["X-Conversation-ID"] = str(conv_id)
            return StreamingResponse(
                backend_pagespeed_stream(),
                media_type="text/event-stream",
                headers=response_headers,
            )

        workflow_result = await run_pagespeed_sheets_backend_workflow(
            task=user_message_content,
            user_id=request.user_id,
            connection_id=request.connection_id,
        )
        response_text = workflow_result.get("content", "") or (
            "FAIL_AT_STEP 1: backend workflow returned no content. "
            "Last successful step: none."
        )

        if memory_manager and conv_id:
            try:
                async with get_db_session() as db:
                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=response_text,
                    )
            except Exception as e:
                logger.error(
                    f"[PERSISTENCE] Failed to store backend workflow response: {e}"
                )

        response_payload = {"content": response_text}
        if conv_id:
            response_payload["conversation_id"] = str(conv_id)
        return response_payload

    # Add system prompt if not present (and memory didn't add it)
    if not messages or messages[0]["role"] != "system":
        # Use static system prompt for optimal caching, add date as separate message
        messages.insert(0, {"role": "system", "content": get_static_system_prompt()})
        # Build context message with date and optional skill context
        context_parts = [f"## Session Info\n{get_date_context()}"]
        if skill_context:
            context_parts.append(skill_context)
        messages.insert(1, {"role": "system", "content": "\n\n".join(context_parts)})

    if request.stream:
        # Schedule background memory extraction (only if memory enabled AND we have persistence)
        # Note: memory_manager is initialized when user_id provided, but extraction only when enable_memory
        if memory_manager and conv_id and request.enable_memory:

            async def extract_memories_after_response():
                """Extract memories from conversation after response completes."""
                try:
                    # Wait a bit for streaming to complete and messages to be stored
                    import asyncio

                    await asyncio.sleep(2)

                    async with get_db_session() as db:
                        stats = await memory_manager.extract_and_store_memories(
                            db, conv_id
                        )
                        logger.info(
                            f"[MEMORY] Background extraction complete for {conv_id}: "
                            f"{stats['semantic_memories']} semantic, "
                            f"{stats['episodic_created']} episodic, "
                            f"{stats['procedural_created']} procedural"
                        )
                except Exception as e:
                    logger.error(f"[MEMORY] Background extraction failed: {e}")

            background_tasks.add_task(extract_memories_after_response)
            logger.info(
                f"[MEMORY] Scheduled background extraction for conversation {conv_id}"
            )
        elif memory_manager and conv_id:
            logger.info(
                f"[PERSISTENCE] Memory extraction skipped (memory disabled), conversation {conv_id} persisted"
            )

            # Note: Title generation is now triggered inside stream_with_tool_calling
            # after the assistant message is saved, ensuring accurate message count

        # Build response headers
        response_headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }

        # Add conversation_id to response headers if persistence is enabled (user_id provided)
        if conv_id:
            response_headers["X-Conversation-ID"] = str(conv_id)
            logger.info(f"[PERSISTENCE] Adding X-Conversation-ID header: {conv_id}")

        # Use tool-enabled streaming
        response = StreamingResponse(
            stream_with_tool_calling(
                messages=messages,
                model=request.model,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                memory_manager=memory_manager,
                conv_id=conv_id,
                user_id=request.user_id,
                connection_id=request.connection_id,
                enable_reasoning=request.enable_reasoning,
                request_context=request_context,
                user_message_id=user_msg_id,
            ),
            media_type="text/event-stream",
            headers=response_headers,
        )

        return response
    else:
        # Non-streaming path - use meta-router for tool selection
        user_query = messages[-1]["content"] if messages else ""
        conversation_history = messages[:-1]

        # Use meta-router to select tools
        tools_to_use, tool_choice_param = await get_tools_for_query(
            user_query, conversation_history
        )

        logger.info(
            f"Available tools: {len(tools_to_use)} tools | tool_choice: {tool_choice_param}"
        )
        logger.info(
            f"Available tools: {len(tools_to_use)} tools | tool_choice: {tool_choice_param}"
        )

        # Non-streaming response with tool support
        result = await llm_service.get_completion(
            messages=messages,
            model=request.model,
            temperature=request.temperature,
            max_tokens=request.max_tokens,
            tools=tools_to_use if tools_to_use else None,
            tool_choice=tool_choice_param,
        )

        # Handle tool calls in non-streaming mode
        last_browser_evidence: Optional[Dict[str, Any]] = None
        if "tool_calls" in result and result["tool_calls"]:
            for tool_call in result["tool_calls"]:
                function_name = tool_call.function.name
                arguments = json.loads(tool_call.function.arguments)

                # Skills V2: Intercept read_skill tool
                if function_name == "read_skill" and request_context:
                    skill_name = arguments.get("skill_name", "")
                    tool_result = await handle_read_skill(skill_name, request_context)
                else:
                    _trace_conv_id = UUID(conv_id) if conv_id else None
                    tool_result = await execute_tool_call(
                        function_name,
                        arguments,
                        user_query=user_query,
                        user_id=request.user_id,
                        connection_id=request.connection_id,
                        request_context=request_context,
                        source="coordinator",
                        conversation_id=_trace_conv_id,
                        tool_call_id=tool_call.id,
                        user_message_id=user_msg_id,
                    )

                if function_name == "browser_control":
                    parsed_browser_evidence = _parse_browser_control_evidence(
                        tool_result.get("content", "")
                    )
                    if parsed_browser_evidence:
                        last_browser_evidence = parsed_browser_evidence

                # Add assistant message with tool call
                messages.append(
                    {
                        "role": "assistant",
                        "content": "",  # Empty string for Kimi API compatibility
                        "tool_calls": [
                            {
                                "id": tool_call.id,
                                "type": "function",
                                "function": {
                                    "name": function_name,
                                    "arguments": tool_call.function.arguments,
                                },
                            }
                        ],
                    }
                )

                # Add tool response
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": tool_result["content"],
                    }
                )

            # Get final response with tool results
            # Use "auto" after tool execution - we already have fresh data
            result = await llm_service.get_completion(
                messages=messages,
                model=request.model,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                tools=[SEARCH_TOOL],
                tool_choice="auto",
            )

        if last_browser_evidence:
            evidence_line = _build_browser_evidence_report(last_browser_evidence)
            model_content = result.get("content", "") or ""
            if evidence_line not in model_content:
                result["content"] = (
                    model_content.rstrip() + "\n\n" + evidence_line
                ).strip()

        # Store assistant response (ALWAYS persist when user_id provided)
        if memory_manager and conv_id:
            try:
                async with get_db_session() as db:
                    await memory_manager.add_message(
                        db,
                        conv_id,
                        role="assistant",
                        content=result.get("content", ""),
                        metadata={
                            "model": result.get("model", request.model),
                            "tokens": result.get("usage", {}),
                        },
                    )
                    logger.info(f"[PERSISTENCE] Stored assistant response")

                # Schedule background memory extraction (only if memory enabled)
                if request.enable_memory:

                    async def process_conversation_background(
                        conversation_id: str,
                    ) -> None:
                        async with get_db_session() as db:
                            await memory_manager.process_conversation(
                                db=db,
                                conversation_id=conversation_id,
                            )

                    background_tasks.add_task(process_conversation_background, conv_id)
                    logger.info(
                        f"[MEMORY] Scheduled background extraction for conversation {conv_id}"
                    )
                else:
                    logger.info(
                        f"[PERSISTENCE] Memory extraction skipped (memory disabled)"
                    )

            except Exception as e:
                logger.error(f"[PERSISTENCE] Failed to store assistant response: {e}")

        # LOBSTER3-001/007: Flush traces, notify worker, clear correlation
        try:
            from app.services.learning.trace_emitter import flush_traces, clear_correlation
            from app.services.learning.worker import diagnosis_worker
            flushed_ids = await flush_traces()
            for cid in flushed_ids:
                if cid is not None:
                    diagnosis_worker.notify(cid)
            if conv_id:
                clear_correlation(UUID(conv_id) if isinstance(conv_id, str) else conv_id)
        except Exception:
            logger.exception("[TRACE] Error in non-streaming trace flush")

        # Add conversation_id to result if persistence is enabled (user_id provided)
        if conv_id:
            result["conversation_id"] = str(conv_id)

        return result


# === Conversation Management Endpoints ===


@router.get("/conversations")
async def list_conversations(user_id: str, limit: int = 50):
    """
    List user's conversations.

    Args:
        user_id: User ID
        limit: Maximum number of conversations to return

    Returns:
        List of conversation summaries
    """
    try:
        memory_manager = MemoryManager(user_id=user_id)

        async with get_db_session() as db:
            # Get user's conversations from database
            from sqlalchemy import select, desc
            from app.models.memory import Conversation

            stmt = (
                select(Conversation)
                .where(Conversation.user_id == user_id)
                .order_by(desc(Conversation.created_at))
                .limit(limit)
            )

            result = await db.execute(stmt)
            conversations = result.scalars().all()

            # Format response
            conversation_items = []
            for conv in conversations:
                created_at = cast(Optional[datetime], getattr(conv, "created_at", None))
                updated_at = cast(Optional[datetime], getattr(conv, "updated_at", None))
                conversation_items.append(
                    {
                        "id": str(conv.id),
                        "title": conv.title,
                        "created_at": created_at.isoformat()
                        if created_at is not None
                        else None,
                        "updated_at": updated_at.isoformat()
                        if updated_at is not None
                        else None,
                        "metadata": conv.meta,
                    }
                )

            return {
                "conversations": conversation_items,
                "total": len(conversations),
            }

    except Exception as e:
        logger.error(f"Error listing conversations: {e}")
        return {"error": str(e), "conversations": [], "total": 0}


@router.get("/conversations/{conversation_id}")
async def get_conversation(conversation_id: str, user_id: str):
    """
    Get conversation details and messages.

    Args:
        conversation_id: Conversation ID
        user_id: User ID

    Returns:
        Conversation details with messages
    """
    try:
        memory_manager = MemoryManager(user_id=user_id)

        async with get_db_session() as db:
            # Get conversation summary
            from sqlalchemy import select
            from app.models.memory import Conversation

            stmt = select(Conversation).where(
                Conversation.id == uuid.UUID(conversation_id),
                Conversation.user_id == user_id,
            )
            result = await db.execute(stmt)
            conversation = result.scalar_one_or_none()

            if not conversation:
                return {"error": "Conversation not found"}

            # Get messages
            messages = await memory_manager.short_term.get_recent_messages(
                db, conversation_id, limit=100
            )

            created_at = cast(
                Optional[datetime], getattr(conversation, "created_at", None)
            )
            updated_at = cast(
                Optional[datetime], getattr(conversation, "updated_at", None)
            )

            return {
                "conversation": {
                    "id": str(conversation.id),
                    "title": conversation.title,
                    "created_at": created_at.isoformat()
                    if created_at is not None
                    else None,
                    "updated_at": updated_at.isoformat()
                    if updated_at is not None
                    else None,
                    "metadata": conversation.meta,
                },
                "messages": messages,
                "message_count": len(messages),
            }

    except Exception as e:
        logger.error(f"Error getting conversation: {e}")
        return {"error": str(e)}


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str, user_id: str):
    """
    Delete a conversation.

    Args:
        conversation_id: Conversation ID
        user_id: User ID

    Returns:
        Deletion status
    """
    try:
        async with get_db_session() as db:
            from sqlalchemy import delete
            from app.models.memory import Conversation, Message

            # Delete messages first (foreign key constraint)
            stmt = delete(Message).where(
                Message.conversation_id == uuid.UUID(conversation_id)
            )
            await db.execute(stmt)

            # Delete conversation
            stmt = delete(Conversation).where(
                Conversation.id == uuid.UUID(conversation_id),
                Conversation.user_id == user_id,
            )
            result = await db.execute(stmt)
            await db.commit()

            deleted = result.rowcount > 0

            return {"deleted": deleted, "conversation_id": conversation_id}

    except Exception as e:
        logger.error(f"Error deleting conversation: {e}")
        return {"error": str(e), "deleted": False}


# === Memory Management Endpoints ===


@router.get("/memory/stats")
async def get_memory_stats(user_id: str):
    """
    Get memory statistics for user.

    Args:
        user_id: User ID

    Returns:
        Memory statistics
    """
    try:
        memory_manager = MemoryManager(user_id=user_id)

        async with get_db_session() as db:
            stats = await memory_manager.get_memory_stats(db)
            return stats

    except Exception as e:
        logger.error(f"Error getting memory stats: {e}")
        return {"error": str(e)}


@router.get("/memory/semantic")
async def get_semantic_memories(
    user_id: str, category: Optional[str] = None, limit: int = 50
):
    """
    Get user's semantic memories.

    Args:
        user_id: User ID
        category: Optional category filter
        limit: Maximum number of memories to return

    Returns:
        List of semantic memories
    """
    try:
        memory_manager = MemoryManager(user_id=user_id)

        async with get_db_session() as db:
            from sqlalchemy import select, desc
            from app.models.memory import SemanticMemory as SemanticMemoryModel
            from app.services.memory.types import MemoryCategory

            stmt = (
                select(SemanticMemoryModel)
                .where(SemanticMemoryModel.user_id == user_id)
                .order_by(desc(SemanticMemoryModel.created_at))
                .limit(limit)
            )

            # Add category filter if specified
            if category:
                try:
                    cat_enum = MemoryCategory[category.upper()]
                    stmt = stmt.where(SemanticMemoryModel.category == cat_enum)
                except KeyError:
                    return {"error": f"Invalid category: {category}"}

            result = await db.execute(stmt)
            memories = result.scalars().all()

            memory_items = []
            for mem in memories:
                created_at = cast(Optional[datetime], getattr(mem, "created_at", None))
                memory_items.append(
                    {
                        "id": str(mem.id),
                        "content": mem.content,
                        "category": mem.category.value
                        if hasattr(mem.category, "value")
                        else str(mem.category),
                        "confidence": mem.confidence,
                        "created_at": created_at.isoformat()
                        if created_at is not None
                        else None,
                        "metadata": mem.meta,
                    }
                )

            return {
                "memories": memory_items,
                "total": len(memories),
            }

    except Exception as e:
        logger.error(f"Error getting semantic memories: {e}")
        return {"error": str(e), "memories": [], "total": 0}


@router.delete("/memory/semantic/{memory_id}")
async def delete_semantic_memory(memory_id: str, user_id: str):
    """
    Delete a specific semantic memory.

    Args:
        memory_id: Memory ID
        user_id: User ID

    Returns:
        Deletion status
    """
    try:
        async with get_db_session() as db:
            from sqlalchemy import delete
            from app.models.memory import SemanticMemory as SemanticMemoryModel

            stmt = delete(SemanticMemoryModel).where(
                SemanticMemoryModel.id == uuid.UUID(memory_id),
                SemanticMemoryModel.user_id == user_id,
            )
            result = await db.execute(stmt)
            await db.commit()

            deleted = result.rowcount > 0

            return {"deleted": deleted, "memory_id": memory_id}

    except Exception as e:
        logger.error(f"Error deleting semantic memory: {e}")
        return {"error": str(e), "deleted": False}


# =============================================================================
# Coding Chat Endpoint (Freya - MiniMax-M2)
# =============================================================================

from app.services.coding_chat_service import get_coding_chat_service


class CodingChatRequest(BaseModel):
    """Request model for coding chat."""

    message: str
    user_id: str
    conversation_id: Optional[str] = None
    language: Optional[str] = None
    framework: Optional[str] = None


@router.post("/coding")
async def coding_chat_endpoint(request: CodingChatRequest):
    """
    Direct chat with Freya coding subagent (MiniMax-M2).

    Returns SSE stream with:
    - status: Agent status updates
    - reasoning: Thinking process (visible)
    - content: Code/text response
    - tool_call: Tool being executed
    - tool_result: Tool output
    - done: Completion metadata

    This endpoint bypasses the Grok coordinator for focused coding tasks.
    """

    async def generate():
        async with get_db_session() as db:
            coding_chat = get_coding_chat_service()
            async for event in coding_chat.stream_response(
                db=db,
                message=request.message,
                user_id=request.user_id,
                conversation_id=request.conversation_id,
                language=request.language,
                framework=request.framework,
            ):
                yield event

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
