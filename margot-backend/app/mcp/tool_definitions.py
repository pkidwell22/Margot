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
    include_knowledge: bool = True,
    include_skills: bool = True,
    include_mac_control: bool = True,
    include_browser: bool = True,
    include_applescript: bool = True,
) -> List[Dict[str, Any]]:
    """
    Get all tool definitions for research subagents.

    Args:
        include_web: Include web search/fetch tools
        include_google_cloud: Include Google Cloud tools (GA4, GSC, Gmail, Drive, etc.)
        include_github: Include GitHub tools
        include_desktop_commander: Include file operation tools
        include_memory: Include memory system tools
        include_knowledge: Include knowledge source tools (Wikipedia, arXiv, PubMed, etc.)
        include_skills: Include skill loading tools
        include_mac_control: Include Mac control tools (screen capture, mouse/keyboard)
        include_browser: Include browser automation tools (Playwright)
        include_applescript: Include AppleScript execution tool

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

    if include_knowledge:
        tools.extend(get_knowledge_tools())

    if include_skills:
        tools.extend(get_skill_tools())

    if include_mac_control:
        tools.extend(get_mac_control_tools())

    if include_browser:
        tools.extend(get_browser_tools())

    if include_applescript:
        tools.extend(get_applescript_tools())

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
    Google Cloud tool definitions for Deep Research subagents.

    Returns a curated fallback subset. Dynamic MCP tool discovery
    (get_tools_for_llm) uses gcloud_ prefixed names incompatible with
    tool_access.py allowlist conventions. See CLEANUP-07 notes.
    """
    return [
        # Gmail tools
        {
            "type": "function",
            "function": {
                "name": "gmail_search_messages",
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
                "name": "gmail_get_message",
                "description": "Read the full content of a specific email by message ID",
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
                "name": "drive_search_files",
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
                "name": "drive_read_file_content",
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
                "name": "gcloud_run_ga4_report",
                "description": "Run a Google Analytics 4 report with metrics and dimensions",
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
                            "description": "Metrics to include (e.g., sessions, activeUsers)"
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
    GitHub tool definitions for Deep Research subagents.

    Returns a curated fallback subset. The MCP client's get_tools_for_llm()
    adds github_ prefix which matches tool_access.py conventions, but the
    MCP client may not be initialized when subagents load tool definitions.
    """
    return [
        {
            "type": "function",
            "function": {
                "name": "github_search_repositories",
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
                "name": "github_get_repository",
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
    Desktop Commander fallback definitions.

    Uses unprefixed names matching the DC MCP server's native naming
    convention and the tool_access.py allowlist. tool_router.py handles
    routing both unprefixed and dc_-prefixed names to the DC client.
    """
    # Fallback: define commonly used read-only tools (matches tool_access.py allowlist)
    return [
        {
            "type": "function",
            "function": {
                "name": "read_file",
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
                "name": "list_directory",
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
                "name": "search_files",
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
        {
            "type": "function",
            "function": {
                "name": "get_file_info",
                "description": "Get metadata about a file (size, permissions, timestamps)",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path to the file"
                        }
                    },
                    "required": ["path"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "directory_tree",
                "description": "Get a tree view of directory structure",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "path": {
                            "type": "string",
                            "description": "Path to the root directory"
                        },
                        "depth": {
                            "type": "integer",
                            "description": "Maximum depth to traverse (default: 3)",
                            "default": 3
                        }
                    },
                    "required": ["path"]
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


def get_knowledge_tools() -> List[Dict[str, Any]]:
    """
    Knowledge source tool definitions for academic, medical, and general research.

    NO routing logic - agents choose which sources to use based on research context.
    Includes: Wikipedia, arXiv, PubMed, Stack Exchange, NewsAPI
    """
    return [
        # Wikipedia - encyclopedic knowledge
        {
            "type": "function",
            "function": {
                "name": "lookup_wikipedia",
                "description": (
                    "Search Wikipedia for encyclopedic background, definitions, and established facts. "
                    "Returns article summaries with source URLs. Good for establishing baseline understanding "
                    "of topics, historical context, and widely-accepted information. "
                    "Credibility: Tier 2 (reputable secondary source)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query or article title"
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum results to return (1-5)",
                            "default": 3
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        # arXiv - academic preprints
        {
            "type": "function",
            "function": {
                "name": "search_arxiv",
                "description": (
                    "Search arXiv for academic preprints in computer science, physics, mathematics, "
                    "and quantitative sciences. Best for cutting-edge research, technical papers, "
                    "and academic rigor. Returns paper titles, abstracts, and PDF links. "
                    "Credibility: Tier 1 (primary research). Note: 3-second rate limit between requests."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query"
                        },
                        "category": {
                            "type": "string",
                            "description": "Optional arXiv category filter (e.g., cs.AI, cs.LG, cs.CL, physics.gen-ph, math.CO)"
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum results (1-10)",
                            "default": 5
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        # PubMed - medical/biomedical research
        {
            "type": "function",
            "function": {
                "name": "search_pubmed",
                "description": (
                    "Search PubMed for peer-reviewed medical and biomedical research. Best for "
                    "health topics, clinical studies, drug research, disease information, and biology. "
                    "Returns citations with abstracts from MEDLINE database. "
                    "Credibility: Tier 1 (peer-reviewed primary source)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query"
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum results (1-10)",
                            "default": 5
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        # Stack Exchange - technical Q&A
        {
            "type": "function",
            "function": {
                "name": "search_stackexchange",
                "description": (
                    "Search Stack Exchange network for technical Q&A and programming solutions. "
                    "Best for code examples, debugging help, best practices, and practical implementation. "
                    "Includes Stack Overflow (programming), Server Fault (sysadmin), and specialized sites. "
                    "Credibility: Tier 3 (community source with voting system)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query"
                        },
                        "site": {
                            "type": "string",
                            "description": "Stack Exchange site: stackoverflow, serverfault, superuser, dba.stackexchange, security.stackexchange, stats.stackexchange",
                            "default": "stackoverflow"
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum results (1-10)",
                            "default": 5
                        }
                    },
                    "required": ["query"]
                }
            }
        },
        # NewsAPI - current events
        {
            "type": "function",
            "function": {
                "name": "search_news",
                "description": (
                    "Search NewsAPI for current events and recent news articles. Best for "
                    "breaking news, recent developments, company announcements, and contemporary topics. "
                    "Supports AND/OR/NOT operators and phrase search with quotes. "
                    "Credibility: Tier 2 (reputable news, varies by source)."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "query": {
                            "type": "string",
                            "description": "Search query (supports AND/OR/NOT, phrases in quotes)"
                        },
                        "days_back": {
                            "type": "integer",
                            "description": "How many days back to search (max 30)",
                            "default": 7
                        },
                        "max_results": {
                            "type": "integer",
                            "description": "Maximum results (1-10)",
                            "default": 5
                        }
                    },
                    "required": ["query"]
                }
            }
        },
    ]


def get_skill_tools() -> List[Dict[str, Any]]:
    """Skill loading tools for runtime behavior configuration."""
    return [
        {
            "type": "function",
            "function": {
                "name": "load_skill",
                "description": (
                    "Load a skill's full instructions. Skills provide workflows, "
                    "mappings, and configurations. Check <available_skills> in system "
                    "prompt for options. Load when: starting audit workflow, needing "
                    "client config, or requiring task-specific instructions."
                ),
                "parameters": {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "Skill name (e.g., 'my-skill', 'workflow-config')"
                        },
                        "include_resources": {
                            "type": "boolean",
                            "description": "Include scripts and reference files",
                            "default": False
                        }
                    },
                    "required": ["name"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "list_skills",
                "description": "List all available skills with descriptions.",
                "parameters": {"type": "object", "properties": {}, "required": []}
            }
        }
    ]


def get_read_skill_tool() -> Dict[str, Any]:
    """
    Get the read_skill tool definition for Skills V2.

    This tool is dynamically added to the coordinator when Skills V2 is enabled.
    It allows loading skills from the available tier on demand.
    """
    return {
        "type": "function",
        "function": {
            "name": "read_skill",
            "description": (
                "Load the full content of an available skill. Use when you need detailed "
                "guidelines for a task. Only skills listed in <available_skills> can be loaded. "
                "The skill content will be injected into the conversation context."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {
                        "type": "string",
                        "description": "Name of the skill from <available_skills> section"
                    }
                },
                "required": ["skill_name"]
            }
        }
    }


def get_mac_control_tools() -> List[Dict[str, Any]]:
    """
    Get Mac control tool definitions.

    Enables controlling the user's Mac through screen capture and mouse/keyboard.
    Uses Claude Computer Use for vision understanding.
    """
    from app.mcp.tools.mac_control import get_mac_control_tool_definition

    return [get_mac_control_tool_definition()]


def get_browser_tools() -> List[Dict[str, Any]]:
    """
    Get browser automation tool definitions for the coordinator.

    Only exposes the high-level browser_control agentic tool.
    Direct browser_* tools (navigate, click, type, etc.) are hidden from
    the coordinator and used internally by BrowserAgent.

    This prevents the coordinator from using low-level tools directly
    and quitting after a single action instead of completing multi-step tasks.
    """
    tools = []

    # Only expose the agentic browser_control tool to coordinator
    # Direct Playwright tools are used internally by BrowserAgent
    try:
        from app.mcp.tools.browser_control import get_browser_control_tool_definition
        tools.append(get_browser_control_tool_definition())
    except ImportError as e:
        logger.warning(f"Failed to load browser_control tool: {e}")

    return tools


def get_applescript_tools() -> List[Dict[str, Any]]:
    """
    Get AppleScript execution tool definition.

    Enables executing AppleScript to automate macOS apps and system tasks.
    """
    from app.mcp.tools.applescript import get_applescript_tool_definition

    return [get_applescript_tool_definition()]


def get_tool_count() -> Dict[str, int]:
    """Get count of tools by category"""
    return {
        "web": len(get_web_tools()),
        "google_cloud": len(get_google_cloud_tools()),
        "github": len(get_github_tools()),
        "desktop_commander": len(get_desktop_commander_tools()),
        "memory": len(get_memory_tools()),
        "knowledge": len(get_knowledge_tools()),
        "skills": len(get_skill_tools()),
        "mac_control": len(get_mac_control_tools()),
        "browser": len(get_browser_tools()),
        "applescript": len(get_applescript_tools()),
        "total": len(get_all_tool_definitions()),
    }
