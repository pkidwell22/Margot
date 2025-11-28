"""
Tool Definitions Aggregator for Deep Research Subagents

Aggregates all tool definitions from various MCP servers into
OpenAI-compatible format for LLM tool calling.
"""

import logging
from typing import List, Dict, Any

logger = logging.getLogger(__name__)


def get_all_tool_definitions(
    include_web: bool = True,
    include_google_cloud: bool = True,
    include_github: bool = True,
    include_desktop_commander: bool = True,
    include_memory: bool = True,
) -> List[Dict[str, Any]]:
    """
    Get all tool definitions for research subagents.

    Args:
        include_web: Include web search/fetch tools
        include_google_cloud: Include Google Cloud tools (GA4, GSC, Gmail, Drive, etc.)
        include_github: Include GitHub tools
        include_desktop_commander: Include file operation tools
        include_memory: Include memory system tools

    Returns:
        List of OpenAI-compatible tool definitions
    """
    tools = []

    if include_web:
        tools.extend(get_web_tools())

    if include_google_cloud:
        try:
            tools.extend(get_google_cloud_tools())
        except Exception as e:
            logger.warning(f"Failed to load Google Cloud tools: {e}")

    if include_github:
        try:
            tools.extend(get_github_tools())
        except Exception as e:
            logger.warning(f"Failed to load GitHub tools: {e}")

    if include_desktop_commander:
        try:
            tools.extend(get_desktop_commander_tools())
        except Exception as e:
            logger.warning(f"Failed to load Desktop Commander tools: {e}")

    if include_memory:
        tools.extend(get_memory_tools())

    logger.debug(f"Loaded {len(tools)} tool definitions")
    return tools


def get_web_tools() -> List[Dict[str, Any]]:
    """Web search and fetch tool definitions"""
    return [
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": (
                    "Search the web for information. Returns top results with "
                    "titles, URLs, and snippets. Use for finding current information, "
                    "news, research papers, and general knowledge."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "The search query (3-10 words works best)"
                        },
                        "num_results": {
                            "type": "integer",
                            "description": "Number of results to return (default 10, max 20)",
                            "default": 10
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "web_fetch",
                "description": (
                    "Fetch the full content of a web page. Use after web_search "
                    "to get complete article text, detailed information, or verify "
                    "claims from a specific source."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {
                            "type": "string",
                            "description": "The full URL to fetch"
                        }
                    },
                    "required": ["url"]
                }
            }
        }
    ]


def get_google_cloud_tools() -> List[Dict[str, Any]]:
    """
    Get Google Cloud tool definitions.

    Imports from the MCP server if available, otherwise returns
    commonly used tools.
    """
    try:
        # Try to import from MCP server
        from app.mcp.google_cloud_client import get_tool_definitions
        return get_tool_definitions()
    except ImportError:
        pass

    # Fallback: define commonly used tools
    return [
        # Gmail tools
        {
            "type": "function",
            "function": {
                "name": "gmail_search",
                "description": "Search user's Gmail for emails matching a query",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Gmail search query (supports Gmail search operators)"
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum emails to return",
                            "default": 10
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "gmail_read",
                "description": "Read the full content of a specific email",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "message_id": {
                            "type": "string",
                            "description": "The Gmail message ID"
                        }
                    },
                    "required": ["message_id"]
                }
            }
        },
        # Drive tools
        {
            "type": "function",
            "function": {
                "name": "drive_search",
                "description": "Search user's Google Drive for files matching a query",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query for file names/content"
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum files to return",
                            "default": 10
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "drive_read",
                "description": "Read the content of a Google Drive document",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "file_id": {
                            "type": "string",
                            "description": "The Google Drive file ID"
                        }
                    },
                    "required": ["file_id"]
                }
            }
        },
        # GA4 tools
        {
            "type": "function",
            "function": {
                "name": "ga4_run_report",
                "description": "Run a Google Analytics 4 report",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "property_id": {
                            "type": "string",
                            "description": "GA4 property ID"
                        },
                        "metrics": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Metrics to include (e.g., sessions, users)"
                        },
                        "dimensions": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Dimensions to include (e.g., country, deviceCategory)"
                        },
                        "date_range": {
                            "type": "string",
                            "description": "Date range (e.g., '7daysAgo', '30daysAgo')"
                        }
                    },
                    "required": ["property_id", "metrics"]
                }
            }
        },
    ]


def get_github_tools() -> List[Dict[str, Any]]:
    """
    Get GitHub tool definitions.

    Imports from the MCP client if available.
    """
    try:
        from app.mcp.github_client import get_tool_definitions
        return get_tool_definitions()
    except ImportError:
        pass

    # Fallback: define commonly used tools
    return [
        {
            "type": "function",
            "function": {
                "name": "github_search_repos",
                "description": "Search GitHub repositories by topic, language, or query",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query for repositories"
                        },
                        "language": {
                            "type": "string",
                            "description": "Filter by programming language"
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "github_search_code",
                "description": "Search code across GitHub repositories",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Code search query"
                        },
                        "repo": {
                            "type": "string",
                            "description": "Optional: limit to specific repo (owner/repo)"
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "github_get_repo",
                "description": "Get information about a specific GitHub repository",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "owner": {
                            "type": "string",
                            "description": "Repository owner/organization"
                        },
                        "repo": {
                            "type": "string",
                            "description": "Repository name"
                        }
                    },
                    "required": ["owner", "repo"]
                }
            }
        },
    ]


def get_desktop_commander_tools() -> List[Dict[str, Any]]:
    """
    Get Desktop Commander file operation tool definitions.
    """
    try:
        from app.mcp.desktop_commander_client import get_tool_definitions
        return get_tool_definitions()
    except ImportError:
        pass

    # Fallback: define commonly used tools
    return [
        {
            "type": "function",
            "function": {
                "name": "dc_read_file",
                "description": "Read the contents of a local file",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path to the file to read"
                        }
                    },
                    "required": ["path"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "dc_list_directory",
                "description": "List contents of a directory",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path to the directory"
                        }
                    },
                    "required": ["path"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "dc_search_files",
                "description": "Search for files matching a pattern",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Directory to search in"
                        },
                        "pattern": {
                            "type": "string",
                            "description": "Glob pattern to match (e.g., '*.py')"
                        }
                    },
                    "required": ["path", "pattern"]
                }
            }
        },
    ]


def get_memory_tools() -> List[Dict[str, Any]]:
    """Memory system tool definitions"""
    return [
        {
            "type": "function",
            "function": {
                "name": "memory_search_semantic",
                "description": (
                    "Search user's semantic memory for relevant facts, preferences, "
                    "and stored knowledge. Use to recall what you know about the user "
                    "or topics they've discussed before."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Semantic search query"
                        },
                        "top_k": {
                            "type": "integer",
                            "description": "Number of results to return",
                            "default": 5
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "memory_search_episodic",
                "description": (
                    "Search user's episodic memory for past conversations and research. "
                    "Use to find previous discussions on a topic or recall past research."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query for past episodes"
                        },
                        "top_k": {
                            "type": "integer",
                            "description": "Number of results to return",
                            "default": 5
                        },
                        "days_ago": {
                            "type": "integer",
                            "description": "Limit search to last N days (optional)"
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "memory_get_context",
                "description": (
                    "Get relevant context from all memory layers for a query. "
                    "Combines semantic, episodic, and procedural memory."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Query to get context for"
                        }
                    },
                    "required": ["query"]
                }
            }
        },
    ]


def get_tool_count() -> Dict[str, int]:
    """Get count of tools by category"""
    return {
        "web": len(get_web_tools()),
        "google_cloud": len(get_google_cloud_tools()),
        "github": len(get_github_tools()),
        "desktop_commander": len(get_desktop_commander_tools()),
        "memory": len(get_memory_tools()),
        "total": len(get_all_tool_definitions()),
    }
