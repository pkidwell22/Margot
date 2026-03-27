"""Google tool runtime abstraction for DCR-002.

Defines the GoogleToolRuntime protocol and three implementations:
- SubprocessGoogleRuntime: wraps existing GoogleCloudMCPClient (current behavior)
- DirectGoogleRuntime: in-process execution via registered handlers
- ShadowGoogleRuntime: runs both, serves subprocess result, logs comparison

Usage:
    from app.services.google_cloud.runtime_selector import get_google_runtime
    runtime = get_google_runtime()
    result = await runtime.call_tool("gcloud_run_ga4_report", {...}, user_id="...")
"""

import asyncio
import json
import logging
import time
from enum import Enum
from typing import Optional, Protocol

logger = logging.getLogger(__name__)


class GoogleRuntimeMode(str, Enum):
    """Runtime execution modes."""

    SUBPROCESS = "subprocess"
    DIRECT = "direct"
    SHADOW = "shadow"


class GoogleToolRuntime(Protocol):
    """Protocol for Google tool execution backends."""

    async def list_tools_for_llm(self) -> list[dict]:
        """Return tool definitions formatted for LLM consumption."""
        ...

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict,
        user_id: str,
        connection_id: Optional[str] = None,
    ) -> dict:
        """Execute a tool and return its result.

        Returns:
            dict with at minimum {"success": bool, "content": str}
        """
        ...


# Tools that perform mutations — must be excluded from shadow dual-run
# and from automatic fallback to prevent duplicate side effects.
MUTATING_TOOLS: set[str] = {
    # Gmail
    "gmail_send_message",
    "gmail_create_draft",
    "gmail_reply_to_message",
    "gmail_modify_labels",
    "gmail_mark_as_read",
    "gmail_mark_as_unread",
    "gmail_batch_delete",
    "gmail_batch_archive",
    # Sheets
    "sheets_update_values",
    "sheets_append_values",
    "sheets_batch_update",
    "sheets_clear_range",
    "sheets_copy_paste",
    "sheets_spreadsheet_batch_update",
    # Drive
    "drive_upload_file",
    "drive_create_folder",
    # Calendar
    "gcal_create_event",
    "gcal_quick_add",
    "gcal_update_event",
    "gcal_delete_event",
    "gcal_create_recurring_event",
    # Docs
    "docs_create_document",
    "docs_replace_text",
    "docs_edit_block",
    "docs_insert_section_after_heading",
    "docs_replace_section_by_heading",
    "docs_format_text",
    "docs_format_paragraph",
    "docs_apply_list",
    "docs_format_markdown",
    "docs_insert_image",
    "docs_compose_report",
    "docs_append_to_section",
    "docs_insert_table",
    "docs_update_table_cells",
    "docs_share_document",
    # Slides
    "slides_replace_text",
    "slides_edit_shape_text",
    # Sheets Semantic
    "sheets_update_cell_by_lookup",
    "sheets_update_row_by_lookup",
}


def _strip_gcloud_prefix(tool_name: str) -> str:
    """Strip the gcloud_ prefix from a tool name."""
    return tool_name[7:] if tool_name.startswith("gcloud_") else tool_name


class SubprocessGoogleRuntime:
    """Wraps the existing GoogleCloudMCPClient as a GoogleToolRuntime."""

    async def list_tools_for_llm(self) -> list[dict]:
        from app.mcp.google_cloud_client import get_google_cloud_client
        from app.services.google_cloud.tool_definitions import BANNED_TOOLS

        client = await get_google_cloud_client()
        all_tools = client.get_tools_for_llm()
        return [
            t
            for t in all_tools
            if t["function"]["name"].removeprefix("gcloud_") not in BANNED_TOOLS
        ]

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict,
        user_id: str,
        connection_id: Optional[str] = None,
    ) -> dict:
        from app.mcp.google_cloud_client import get_google_cloud_client

        client = await get_google_cloud_client()
        enhanced_args = {**arguments}
        if user_id:
            enhanced_args["user_id"] = user_id
        if connection_id:
            enhanced_args["connection_id"] = connection_id
        return await client.call_tool(tool_name, enhanced_args)


class DirectGoogleRuntime:
    """In-process execution of Google tools.

    Initially a stub that raises NotImplementedError for all tools.
    DCR-003 and DCR-006 progressively fill in implementations via
    register_handler().
    """

    def __init__(self):
        self._handlers: dict[str, callable] = {}

    def register_handler(self, tool_name: str, handler: callable):
        """Register a direct-mode handler for a tool."""
        self._handlers[tool_name] = handler

    @property
    def registered_tools(self) -> set[str]:
        """Return set of tool names with registered handlers."""
        return set(self._handlers.keys())

    async def list_tools_for_llm(self) -> list[dict]:
        from app.services.google_cloud.tool_definitions import (
            get_google_tool_definitions_for_llm,
        )

        return get_google_tool_definitions_for_llm()

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict,
        user_id: str,
        connection_id: Optional[str] = None,
    ) -> dict:
        bare_name = _strip_gcloud_prefix(tool_name)

        if bare_name not in self._handlers:
            raise NotImplementedError(
                f"Tool {bare_name} not yet implemented in direct mode"
            )

        handler = self._handlers[bare_name]
        return await handler(
            arguments=arguments,
            user_id=user_id,
            connection_id=connection_id,
        )


class ShadowGoogleRuntime:
    """Runs both subprocess and direct, serves subprocess result, logs comparison.

    Safety: mutating tools are NOT dual-run — only subprocess executes.
    """

    def __init__(
        self,
        subprocess_rt: SubprocessGoogleRuntime,
        direct_rt: DirectGoogleRuntime,
    ):
        self._subprocess = subprocess_rt
        self._direct = direct_rt

    async def list_tools_for_llm(self) -> list[dict]:
        return await self._subprocess.list_tools_for_llm()

    async def call_tool(
        self,
        tool_name: str,
        arguments: dict,
        user_id: str,
        connection_id: Optional[str] = None,
    ) -> dict:
        bare_name = _strip_gcloud_prefix(tool_name)

        # Always run subprocess (source of truth)
        sub_start = time.monotonic()
        subprocess_result = await self._subprocess.call_tool(
            tool_name, arguments, user_id, connection_id
        )
        sub_ms = int((time.monotonic() - sub_start) * 1000)

        # Skip direct path for mutating tools (prevent duplicate side effects)
        if bare_name in MUTATING_TOOLS:
            logger.info(
                "[SHADOW_SKIP] tool=%s reason=mutating",
                tool_name,
                extra={"tool": tool_name, "mode": "shadow", "skip_reason": "mutating"},
            )
            return subprocess_result

        # Skip if tool not yet registered in direct mode
        if bare_name not in self._direct._handlers:
            return subprocess_result

        # Run direct path for comparison (fire-and-forget style with timeout)
        try:
            dir_start = time.monotonic()
            direct_result = await asyncio.wait_for(
                self._direct.call_tool(tool_name, arguments, user_id, connection_id),
                timeout=30.0,
            )
            dir_ms = int((time.monotonic() - dir_start) * 1000)
            self._log_comparison(
                tool_name, subprocess_result, direct_result, sub_ms, dir_ms
            )
        except asyncio.TimeoutError:
            logger.warning(
                "[SHADOW] direct mode timed out for %s",
                tool_name,
                extra={"tool": tool_name, "mode": "shadow", "error": "timeout"},
            )
        except Exception as e:
            logger.warning(
                "[SHADOW] direct mode failed for %s: %s",
                tool_name,
                e,
                extra={"tool": tool_name, "mode": "shadow", "error": str(e)},
            )

        return subprocess_result

    def _log_comparison(
        self,
        tool_name: str,
        sub_result: dict,
        dir_result: dict,
        sub_ms: int,
        dir_ms: int,
    ):
        """Log structured comparison between subprocess and direct results."""
        from app.services.google_cloud.shadow_comparator import compare_results

        compare_results(tool_name, sub_result, dir_result, sub_ms, dir_ms)
