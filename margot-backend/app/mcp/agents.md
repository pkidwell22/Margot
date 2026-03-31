# MCP Tools (`margot-backend/app/mcp/`)

> Legacy note: this directory-local context file is retained for compatibility,
> but it predates the current Google direct-runtime architecture and may overstate
> older MCP-client paths as canonical. Use
> `documentation/architecture/google-workspace-and-docs.md` and
> `documentation/architecture/backend-runtime.md` for current guidance.

Model Context Protocol (MCP) tool clients and integrations.

## Directory Structure

```
mcp/
├── desktop_commander_client.py  # File system & terminal tools
├── github_client.py             # GitHub repository tools
├── google_cloud_client.py       # Gmail, Calendar, Drive tools
├── google_cloud_mcp_server.py   # Google Cloud MCP server (121KB)
├── firecrawl_client.py          # Web scraping/search tools
├── tool_definitions.py          # Aggregated tool schemas
├── tool_router.py               # Routes tool calls to clients
└── tools/                       # Individual tool implementations
```

## MCP Clients

### Desktop Commander (`desktop_commander_client.py`)
File system and terminal operations:
- **read_file** - Read file contents
- **write_file** - Write/create files
- **list_directory** - List directory contents
- **execute_command** - Run terminal commands
- **search_files** - Search by pattern

### GitHub (`github_client.py`)
Repository operations:
- **search_repos** - Search repositories
- **get_file_contents** - Read repo files
- **create_issue** - Create issues
- **list_commits** - Commit history
- **get_pull_request** - PR details

### Google Cloud (`google_cloud_client.py`)
Gmail, Calendar, Drive integration (OAuth required):

**Gmail Tools:**
- **gmail_search** - Search emails
- **gmail_read** - Read email content
- **gmail_send** - Send emails
- **gmail_reply** - Reply to threads

**Calendar Tools:**
- **calendar_list_events** - List events
- **calendar_create_event** - Create events
- **calendar_update_event** - Modify events
- **calendar_delete_event** - Delete events

**Drive Tools:**
- **drive_search** - Search files
- **drive_read** - Read documents
- **drive_create** - Create documents

### Firecrawl (`firecrawl_client.py`)
Web scraping and search:
- **web_search** - Search the web (returns markdown)
- **scrape_url** - Scrape specific URLs

Key features:
- Rate limiting with asyncio.Semaphore (max 1 concurrent)
- Retry logic with exponential backoff
- 429 handling with automatic retries

## Tool Router (`tool_router.py`)

Routes tool calls to appropriate MCP client:

```python
async def route_tool_call(tool_name: str, arguments: dict) -> ToolResult:
    if tool_name.startswith("dc_"):
        return await desktop_commander.call(tool_name, arguments)
    elif tool_name.startswith("github_"):
        return await github_client.call(tool_name, arguments)
    elif tool_name.startswith("gmail_") or tool_name.startswith("calendar_"):
        return await google_cloud_client.call(tool_name, arguments)
    elif tool_name == "web_search":
        return await firecrawl_client.search(arguments["query"])
```

## Tool Definitions (`tool_definitions.py`)

Aggregates all tool schemas into OpenAI function calling format:

```python
def get_all_tool_schemas() -> list[dict]:
    """Returns combined schemas from all MCP clients"""
    return [
        *desktop_commander_schemas,
        *github_schemas,
        *google_cloud_schemas,
        *firecrawl_schemas,
    ]
```

## Research Tool Access

Research agents (Light/Deep) have restricted tool access:

```python
ALLOWED_TOOLS = ["web_search", "scrape_url"]
BLOCKED_TOOLS = ["write_file", "execute_command", "gmail_send", ...]
```

See `services/deep_research_v2/tool_access.py` for full configuration.
