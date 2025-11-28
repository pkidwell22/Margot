"""
Tool Router for Deep Research Subagents

Routes tool calls to appropriate MCP clients based on tool prefix.
Handles authorization and connection management.
"""

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

# Tool prefix mappings to client types
TOOL_PREFIXES = {
    # Web tools
    "web_search": "firecrawl",
    "web_fetch": "firecrawl",
    # Google Cloud tools
    "gcloud_": "google_cloud",
    "gmail_": "google_cloud",
    "drive_": "google_cloud",
    "sheets_": "google_cloud",
    "gcal_": "google_cloud",
    "ga4_": "google_cloud",
    "gsc_": "google_cloud",
    "pagespeed_": "google_cloud",
    # GitHub tools
    "github_": "github",
    # Desktop Commander tools
    "dc_": "desktop_commander",
    # Memory tools
    "memory_": "memory",
}


async def execute_tool(
    tool_name: str,
    arguments: dict,
    user_id: str,
    connection_id: Optional[str] = None,
) -> Any:
    """
    Execute a tool call by routing to the appropriate service.

    Args:
        tool_name: Name of the tool to execute
        arguments: Tool arguments
        user_id: User ID for authorization
        connection_id: Optional Google Cloud connection ID

    Returns:
        Tool execution result

    Raises:
        ValueError: If tool is unknown or unhandled
    """
    # Determine client type from tool name
    client_type = None

    # Check exact matches first
    if tool_name in TOOL_PREFIXES:
        client_type = TOOL_PREFIXES[tool_name]
    else:
        # Check prefix matches
        for prefix, client in TOOL_PREFIXES.items():
            if prefix.endswith("_") and tool_name.startswith(prefix):
                client_type = client
                break

    if not client_type:
        raise ValueError(f"Unknown tool: {tool_name}")

    logger.debug(f"Routing tool {tool_name} to {client_type}")

    # Route to appropriate client
    if client_type == "firecrawl":
        return await _execute_firecrawl_tool(tool_name, arguments)

    elif client_type == "google_cloud":
        return await _execute_google_cloud_tool(
            tool_name, arguments, user_id, connection_id
        )

    elif client_type == "github":
        return await _execute_github_tool(tool_name, arguments)

    elif client_type == "desktop_commander":
        return await _execute_desktop_commander_tool(tool_name, arguments)

    elif client_type == "memory":
        return await _execute_memory_tool(tool_name, arguments, user_id)

    raise ValueError(f"Unhandled client type for tool: {tool_name}")


async def _execute_firecrawl_tool(tool_name: str, arguments: dict) -> Any:
    """Execute Firecrawl web search/fetch tools"""
    from app.services.firecrawl_service import FirecrawlService

    service = FirecrawlService()

    if tool_name == "web_search":
        return await service.search_web(
            query=arguments.get("query", ""),
            num_results=arguments.get("num_results", 10),
        )

    elif tool_name == "web_fetch":
        return await service.fetch_page(
            url=arguments.get("url", ""),
        )

    raise ValueError(f"Unknown Firecrawl tool: {tool_name}")


async def _execute_google_cloud_tool(
    tool_name: str,
    arguments: dict,
    user_id: str,
    connection_id: Optional[str]
) -> Any:
    """Execute Google Cloud tools via MCP client"""
    from app.mcp.google_cloud_client import GoogleCloudMCPClient

    client = GoogleCloudMCPClient()

    return await client.call_tool(
        tool_name=tool_name,
        arguments=arguments,
        user_id=user_id,
        connection_id=connection_id,
    )


async def _execute_github_tool(tool_name: str, arguments: dict) -> Any:
    """Execute GitHub tools via MCP client"""
    from app.mcp.github_client import GitHubMCPClient

    client = GitHubMCPClient()

    return await client.call_tool(
        tool_name=tool_name,
        arguments=arguments,
    )


async def _execute_desktop_commander_tool(tool_name: str, arguments: dict) -> Any:
    """Execute Desktop Commander file operations"""
    from app.mcp.desktop_commander_client import DesktopCommanderClient

    client = DesktopCommanderClient()

    return await client.call_tool(
        tool_name=tool_name,
        arguments=arguments,
    )


async def _execute_memory_tool(
    tool_name: str,
    arguments: dict,
    user_id: str
) -> Any:
    """Execute memory system tools"""
    from app.services.memory.manager import MemoryManager

    manager = MemoryManager(user_id=user_id)

    if tool_name == "memory_search_semantic":
        return await manager.semantic.retrieve(
            query=arguments.get("query", ""),
            top_k=arguments.get("top_k", 5),
        )

    elif tool_name == "memory_search_episodic":
        return await manager.episodic.retrieve(
            query=arguments.get("query", ""),
            top_k=arguments.get("top_k", 5),
        )

    elif tool_name == "memory_get_context":
        return await manager.get_context(
            query=arguments.get("query", ""),
        )

    raise ValueError(f"Unknown memory tool: {tool_name}")


def get_supported_tools() -> list[str]:
    """Get list of all supported tool prefixes"""
    return list(TOOL_PREFIXES.keys())
