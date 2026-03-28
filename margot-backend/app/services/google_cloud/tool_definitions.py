"""Google tool definitions for LLM consumption (DCR-002).

Imports tool schemas from tool_schemas.py (the single source of truth)
and formats them with the gcloud_ prefix and banned-tool filtering
for the LLM tool list.
"""

import logging

logger = logging.getLogger(__name__)

# Tools banned from LLM exposure (same list as chat_tools.py:461-471)
BANNED_TOOLS = {
    "find_ga4_property",
    "list_ga4_properties",
    "get_account_summaries",
    "run_report",
    "run_realtime_report",
}


def get_google_tool_definitions_for_llm() -> list[dict]:
    """Get tool definitions formatted for LLM consumption.

    Applies the gcloud_ prefix and banned-tools filtering that
    chat_tools.py currently does, so tool names match across runtimes.
    """
    from app.services.google_cloud.tool_schemas import TOOLS

    llm_tools = []
    for tool in TOOLS:
        name = tool["name"]
        if name in BANNED_TOOLS:
            continue
        llm_tools.append(
            {
                "type": "function",
                "function": {
                    "name": f"gcloud_{name}",
                    "description": tool.get("description", ""),
                    "parameters": tool.get("inputSchema", {}),
                },
            }
        )
    return llm_tools
