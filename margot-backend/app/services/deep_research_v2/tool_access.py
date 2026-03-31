"""
Deep Research V2 - Read-Only Tool Access Layer

Filters available tools for research agents, allowing only READ operations
and blocking all WRITE operations to prevent side effects during research.
"""

import logging
from datetime import datetime
from typing import Dict, List, Optional, Set, Any, Callable, Awaitable
from pydantic import BaseModel

logger = logging.getLogger(__name__)


# =============================================================================
# TOOL ACCESS CONFIGURATION
# =============================================================================

TOOL_ACCESS_CONFIG: Dict[str, Dict[str, Any]] = {
    # =========================================================================
    # WEB TOOLS - FULL ACCESS
    # =========================================================================
    "web_search": {"allowed": True, "access": "full", "category": "web"},
    "web_fetch": {"allowed": True, "access": "full", "category": "web"},
    # =========================================================================
    # GOOGLE CLOUD - READ ONLY
    # =========================================================================
    # GA4 Analytics
    "gcloud_run_ga4_report": {
        "allowed": True,
        "access": "read",
        "category": "analytics",
    },
    "gcloud_run_realtime_report": {
        "allowed": True,
        "access": "read",
        "category": "analytics",
    },
    "gcloud_list_properties": {
        "allowed": True,
        "access": "read",
        "category": "analytics",
    },
    "gcloud_get_property_details": {
        "allowed": True,
        "access": "read",
        "category": "analytics",
    },
    # Google Search Console
    "gcloud_query_gsc_analytics": {
        "allowed": True,
        "access": "read",
        "category": "analytics",
    },
    "gcloud_list_gsc_sites": {
        "allowed": True,
        "access": "read",
        "category": "analytics",
    },
    # Google Merchant Center
    "gcloud_list_gmc_products": {
        "allowed": True,
        "access": "read",
        "category": "analytics",
    },
    "gcloud_get_gmc_product": {
        "allowed": True,
        "access": "read",
        "category": "analytics",
    },
    # =========================================================================
    # GMAIL - READ ONLY
    # =========================================================================
    "gmail_search_messages": {"allowed": True, "access": "read", "category": "gmail"},
    "gmail_list_messages": {"allowed": True, "access": "read", "category": "gmail"},
    "gmail_get_message": {"allowed": True, "access": "read", "category": "gmail"},
    "gmail_get_thread": {"allowed": True, "access": "read", "category": "gmail"},
    "gmail_list_labels": {"allowed": True, "access": "read", "category": "gmail"},
    # BLOCKED
    "gmail_send_message": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "gmail",
    },
    "gmail_reply_to_message": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "gmail",
    },
    "gmail_create_draft": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "gmail",
    },
    # =========================================================================
    # GOOGLE DRIVE - READ ONLY
    # =========================================================================
    "drive_search_files": {"allowed": True, "access": "read", "category": "drive"},
    "drive_list_files": {"allowed": True, "access": "read", "category": "drive"},
    "drive_get_file_metadata": {"allowed": True, "access": "read", "category": "drive"},
    "drive_read_file_content": {"allowed": True, "access": "read", "category": "drive"},
    "drive_download_file": {"allowed": True, "access": "read", "category": "drive"},
    # BLOCKED
    "drive_upload_file": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "drive",
    },
    "drive_create_folder": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "drive",
    },
    "drive_delete_file": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "drive",
    },
    "drive_move_file": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "drive",
    },
    # =========================================================================
    # GOOGLE SHEETS - READ ONLY
    # =========================================================================
    "sheets_get_values": {"allowed": True, "access": "read", "category": "sheets"},
    "sheets_get_multiple_ranges": {
        "allowed": True,
        "access": "read",
        "category": "sheets",
    },
    "sheets_get_metadata": {"allowed": True, "access": "read", "category": "sheets"},
    # BLOCKED
    "sheets_update_values": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "sheets",
    },
    "sheets_append_values": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "sheets",
    },
    "sheets_clear_range": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "sheets",
    },
    "sheets_create_spreadsheet": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "sheets",
    },
    # =========================================================================
    # GOOGLE CALENDAR - READ ONLY
    # =========================================================================
    "gcal_list_calendars": {"allowed": True, "access": "read", "category": "calendar"},
    "gcal_list_events": {"allowed": True, "access": "read", "category": "calendar"},
    "gcal_get_event": {"allowed": True, "access": "read", "category": "calendar"},
    "gcal_search_events": {"allowed": True, "access": "read", "category": "calendar"},
    "gcal_check_freebusy": {"allowed": True, "access": "read", "category": "calendar"},
    # BLOCKED
    "gcal_create_event": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "calendar",
    },
    "gcal_update_event": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "calendar",
    },
    "gcal_delete_event": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "calendar",
    },
    "gcal_quick_add_event": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "calendar",
    },
    # =========================================================================
    # DESKTOP COMMANDER / FILESYSTEM - READ ONLY
    # =========================================================================
    "read_file": {"allowed": True, "access": "read", "category": "filesystem"},
    "list_directory": {"allowed": True, "access": "read", "category": "filesystem"},
    "search_files": {"allowed": True, "access": "read", "category": "filesystem"},
    "get_file_info": {"allowed": True, "access": "read", "category": "filesystem"},
    "directory_tree": {"allowed": True, "access": "read", "category": "filesystem"},
    # BLOCKED
    "write_file": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "filesystem",
    },
    "create_directory": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "filesystem",
    },
    "move_file": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "filesystem",
    },
    "delete_file": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "filesystem",
    },
    "start_process": {
        "allowed": False,
        "access": "blocked",
        "reason": "Command execution",
        "category": "filesystem",
    },
    "execute_command": {
        "allowed": False,
        "access": "blocked",
        "reason": "Command execution",
        "category": "filesystem",
    },
    "run_command": {
        "allowed": False,
        "access": "blocked",
        "reason": "Command execution",
        "category": "filesystem",
    },
    # =========================================================================
    # GITHUB - READ ONLY
    # =========================================================================
    "github_search_repositories": {
        "allowed": True,
        "access": "read",
        "category": "github",
    },
    "github_search_code": {"allowed": True, "access": "read", "category": "github"},
    "github_get_file_contents": {
        "allowed": True,
        "access": "read",
        "category": "github",
    },
    "github_get_repository": {"allowed": True, "access": "read", "category": "github"},
    "github_list_commits": {"allowed": True, "access": "read", "category": "github"},
    "github_list_branches": {"allowed": True, "access": "read", "category": "github"},
    "github_get_commit": {"allowed": True, "access": "read", "category": "github"},
    "github_list_issues": {"allowed": True, "access": "read", "category": "github"},
    "github_get_issue": {"allowed": True, "access": "read", "category": "github"},
    "github_list_pull_requests": {
        "allowed": True,
        "access": "read",
        "category": "github",
    },
    "github_get_pull_request": {
        "allowed": True,
        "access": "read",
        "category": "github",
    },
    # BLOCKED
    "github_create_issue": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "github",
    },
    "github_create_pull_request": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "github",
    },
    "github_create_comment": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "github",
    },
    "github_create_file": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "github",
    },
    "github_update_file": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "github",
    },
    # =========================================================================
    # MEMORY / CONTEXT - READ ONLY
    # =========================================================================
    "memory_search": {"allowed": True, "access": "read", "category": "memory"},
    "memory_get": {"allowed": True, "access": "read", "category": "memory"},
    "memory_list": {"allowed": True, "access": "read", "category": "memory"},
    # BLOCKED
    "memory_store": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "memory",
    },
    "memory_delete": {
        "allowed": False,
        "access": "blocked",
        "reason": "Write operation",
        "category": "memory",
    },
    # =========================================================================
    # KNOWLEDGE SOURCES - FULL ACCESS (Read-only APIs)
    # =========================================================================
    # These are external read-only knowledge APIs - agents choose which to use
    # NO routing logic - Grok decides based on research context
    "lookup_wikipedia": {"allowed": True, "access": "full", "category": "knowledge"},
    "search_arxiv": {"allowed": True, "access": "full", "category": "knowledge"},
    "search_pubmed": {"allowed": True, "access": "full", "category": "knowledge"},
    "search_stackexchange": {
        "allowed": True,
        "access": "full",
        "category": "knowledge",
    },
}


# =============================================================================
# DATA MODELS
# =============================================================================


class BlockedAttempt(BaseModel):
    """Record of a blocked tool execution attempt."""

    tool_name: str
    reason: str
    timestamp: datetime
    arguments: Optional[Dict[str, Any]] = None


class ToolResult(BaseModel):
    """Result of a tool execution (or blocked attempt)."""

    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None


# =============================================================================
# READ-ONLY TOOL FILTER
# =============================================================================


class ReadOnlyToolFilter:
    """
    Filters tools to only allow read operations for research agents.

    Uses an allowlist approach - tools not explicitly allowed are blocked.
    """

    def __init__(self, config: Dict[str, Dict[str, Any]] | None = None):
        """
        Initialize the filter with tool access configuration.

        Args:
            config: Tool access config dict. Defaults to TOOL_ACCESS_CONFIG.
        """
        self.config = config or TOOL_ACCESS_CONFIG
        self.allowed_tools: Set[str] = set()
        self.blocked_tools: Dict[str, str] = {}  # tool_name -> reason

        for tool_name, settings in self.config.items():
            if settings.get("allowed", False):
                self.allowed_tools.add(tool_name)
            else:
                self.blocked_tools[tool_name] = settings.get("reason", "Not allowed")

        logger.info(
            f"[TOOL_FILTER] Initialized with {len(self.allowed_tools)} allowed, "
            f"{len(self.blocked_tools)} blocked tools"
        )

    def filter_tools(self, all_tools: List[Dict]) -> List[Dict]:
        """
        Filter tool list to only include allowed read-only tools.

        Args:
            all_tools: Complete list of available tools (OpenAI format)

        Returns:
            Filtered list with only read-only tools
        """
        filtered = []

        for tool in all_tools:
            # Handle both OpenAI format and simple format
            if isinstance(tool, dict):
                if "function" in tool:
                    tool_name = tool["function"].get("name", "")
                else:
                    tool_name = tool.get("name", "")
            else:
                tool_name = getattr(tool, "name", str(tool))

            if tool_name in self.allowed_tools:
                filtered.append(tool)
            else:
                reason = self.blocked_tools.get(tool_name, "Not in allowlist")
                logger.debug(f"[TOOL_FILTER] Blocked tool '{tool_name}': {reason}")

        logger.info(
            f"[TOOL_FILTER] Filtered {len(all_tools)} tools to {len(filtered)} allowed"
        )
        return filtered

    def is_allowed(self, tool_name: str) -> bool:
        """Check if a specific tool is allowed."""
        return tool_name in self.allowed_tools

    def get_blocked_reason(self, tool_name: str) -> Optional[str]:
        """Get reason why a tool is blocked."""
        if tool_name in self.blocked_tools:
            return self.blocked_tools[tool_name]
        if tool_name not in self.allowed_tools:
            return "Not in allowlist"
        return None

    def get_allowed_tools_by_category(self) -> Dict[str, List[str]]:
        """Get allowed tools grouped by category."""
        categories: Dict[str, List[str]] = {}

        for tool_name in self.allowed_tools:
            settings = self.config.get(tool_name, {})
            category = settings.get("category", "other")

            if category not in categories:
                categories[category] = []
            categories[category].append(tool_name)

        return categories

    def get_statistics(self) -> Dict[str, Any]:
        """Get statistics about tool access."""
        by_category = self.get_allowed_tools_by_category()
        return {
            "total_allowed": len(self.allowed_tools),
            "total_blocked": len(self.blocked_tools),
            "allowed_by_category": {k: len(v) for k, v in by_category.items()},
            "allowed_tools": sorted(self.allowed_tools),
            "blocked_tools": sorted(self.blocked_tools.keys()),
        }


# =============================================================================
# TOOL EXECUTION GUARD
# =============================================================================


class ToolExecutionGuard:
    """
    Runtime guard that prevents execution of blocked tools even if they
    somehow make it through the filter. Provides defense-in-depth.
    """

    def __init__(self, filter: ReadOnlyToolFilter):
        """
        Initialize the guard with a tool filter.

        Args:
            filter: ReadOnlyToolFilter instance
        """
        self.filter = filter
        self.blocked_attempts: List[BlockedAttempt] = []

    async def execute_if_allowed(
        self,
        tool_name: str,
        tool_func: Callable[..., Awaitable[Any]],
        arguments: Dict[str, Any] | None = None,
    ) -> ToolResult:
        """
        Execute tool only if allowed, otherwise return error.

        Args:
            tool_name: Name of the tool to execute
            tool_func: Async function to execute
            arguments: Arguments to pass to the tool

        Returns:
            ToolResult with success status and data/error
        """
        arguments = arguments or {}

        if not self.filter.is_allowed(tool_name):
            reason = self.filter.get_blocked_reason(tool_name) or "Not allowed"

            self.blocked_attempts.append(
                BlockedAttempt(
                    tool_name=tool_name,
                    reason=reason,
                    timestamp=datetime.utcnow(),
                    arguments=arguments,
                )
            )

            logger.warning(f"[TOOL_GUARD] Blocked execution of '{tool_name}': {reason}")

            return ToolResult(
                success=False,
                error=f"Tool '{tool_name}' is not available for research agents. Reason: {reason}",
            )

        # Tool is allowed, execute it
        try:
            result = await tool_func(**arguments)
            return ToolResult(success=True, data=result)
        except Exception as e:
            logger.error(f"[TOOL_GUARD] Error executing '{tool_name}': {e}")
            return ToolResult(success=False, error=str(e))

    def get_blocked_attempts(self) -> List[BlockedAttempt]:
        """Get list of blocked tool execution attempts."""
        return self.blocked_attempts.copy()

    def clear_blocked_attempts(self) -> None:
        """Clear the blocked attempts log."""
        self.blocked_attempts.clear()


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================


def get_read_only_filter() -> ReadOnlyToolFilter:
    """Get a new ReadOnlyToolFilter instance."""
    return ReadOnlyToolFilter()


def get_allowed_tool_names() -> List[str]:
    """Get list of all allowed tool names."""
    filter = ReadOnlyToolFilter()
    return sorted(filter.allowed_tools)


def get_blocked_tool_names() -> List[str]:
    """Get list of all blocked tool names."""
    filter = ReadOnlyToolFilter()
    return sorted(filter.blocked_tools.keys())
