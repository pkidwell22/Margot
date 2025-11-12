# Backend Ticket 010: Desktop Commander Integration

**Status:** Ready for Implementation  
**Time Estimate:** 1-2 hours  
**Priority:** High (Tonight's Goal)  
**Tool:** Claude Code

---

## Objective
Integrate Desktop Commander MCP server to enable Margot to access local files, execute terminal commands, and perform system operations.

---

## What Desktop Commander Provides
**Capabilities:**
- 📁 File operations (read, write, search, edit)
- 💻 Terminal command execution
- 🔍 Semantic file search
- 📊 Process management
- ⚙️ System configuration

**Why This Matters:**
- "Analyze this CSV file" workflows
- "Read my project README" queries
- "Search for TODO comments in my code" tasks
- "Run tests and show results" automation

---

## Current Desktop Commander Setup
**Location:** Already running as MCP server!

Patrick already has Desktop Commander configured in his Claude Desktop config at:
```
~/Library/Application Support/Claude/claude_desktop_config.json
```

The server is available at runtime - we just need to connect to it.

---

## Architecture

### Current (Web Search Only):
```
User → Margot Frontend → Margot Backend → Firecrawl MCP → Web
```

### After This Ticket (Desktop Commander Added):
```
User → Margot Frontend → Margot Backend → Firecrawl MCP → Web
                                       → Desktop Commander MCP → Local Files
```

---

## Implementation Steps

### Step 1: Add Desktop Commander Client (Backend)
**File:** `app/mcp_clients/desktop_commander_client.py`

```python
"""
Desktop Commander MCP Client
Handles local file operations and terminal commands.
"""

import asyncio
import json
from typing import Dict, Any, List, Optional
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

class DesktopCommanderClient:
    """Client for Desktop Commander MCP server"""
    
    def __init__(self):
        self.session: Optional[ClientSession] = None
        self.available_tools: List[Dict[str, Any]] = []
    
    async def initialize(self):
        """Connect to Desktop Commander MCP server"""
        # Desktop Commander uses stdio transport
        server_params = StdioServerParameters(
            command="npx",
            args=[
                "-y",
                "@studioskylab/desktopcommander-mcp-server"
            ],
            env=None
        )
        
        async with stdio_client(server_params) as (read, write):
            async with ClientSession(read, write) as session:
                self.session = session
                await session.initialize()
                
                # Get available tools
                tools_result = await session.list_tools()
                self.available_tools = [
                    {
                        "type": "function",
                        "function": {
                            "name": tool.name,
                            "description": tool.description,
                            "parameters": tool.inputSchema
                        }
                    }
                    for tool in tools_result.tools
                ]
    
    async def call_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a Desktop Commander tool"""
        if not self.session:
            raise RuntimeError("Desktop Commander client not initialized")
        
        result = await self.session.call_tool(tool_name, arguments)
        
        return {
            "tool_name": tool_name,
            "result": result.content,
            "is_error": result.isError if hasattr(result, 'isError') else False
        }
    
    def get_tools_for_llm(self) -> List[Dict[str, Any]]:
        """Get tool definitions formatted for LLM"""
        return self.available_tools

# Singleton instance
_desktop_commander_client = None

async def get_desktop_commander_client() -> DesktopCommanderClient:
    """Get or create Desktop Commander client singleton"""
    global _desktop_commander_client
    if _desktop_commander_client is None:
        _desktop_commander_client = DesktopCommanderClient()
        await _desktop_commander_client.initialize()
    return _desktop_commander_client
```

---

### Step 2: Update Coordinator to Include Desktop Commander Tools
**File:** `app/services/coordinator.py`

**Changes:**

1. Import Desktop Commander client:
```python
from app.mcp_clients.desktop_commander_client import get_desktop_commander_client
```

2. Add Desktop Commander tools to available tools:
```python
async def get_available_tools() -> List[Dict[str, Any]]:
    """Get all available MCP tools"""
    tools = []
    
    # Firecrawl tools
    firecrawl_client = await get_firecrawl_client()
    tools.extend(firecrawl_client.get_tools_for_llm())
    
    # Desktop Commander tools
    desktop_commander_client = await get_desktop_commander_client()
    tools.extend(desktop_commander_client.get_tools_for_llm())
    
    return tools
```

3. Route tool calls to appropriate MCP server:
```python
async def execute_tool_call(tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Route tool call to appropriate MCP server"""
    
    # Firecrawl tools
    if tool_name in ["search", "scrape"]:
        firecrawl_client = await get_firecrawl_client()
        return await firecrawl_client.call_tool(tool_name, arguments)
    
    # Desktop Commander tools
    # (All other tools go to Desktop Commander)
    desktop_commander_client = await get_desktop_commander_client()
    return await desktop_commander_client.call_tool(tool_name, arguments)
```

---

### Step 3: Update System Prompt to Include Desktop Commander
**File:** `prompts/coordinator.txt`

**Add section:**
```
## LOCAL FILE ACCESS (Desktop Commander)

You have access to the user's local file system via Desktop Commander.

**Available Operations:**
- read_file: Read contents of any file
- write_file: Create or modify files
- list_directory: List files and folders
- search_files: Find files by name or content
- start_process: Run terminal commands
- interact_with_process: Send input to running processes

**Common Use Cases:**
- "Analyze this CSV file at /path/to/data.csv"
- "Read my project README"
- "Search for TODO comments in my code"
- "Run pytest and show results"
- "List files in my Downloads folder"

**Important Rules:**
1. ALWAYS ask for confirmation before:
   - Writing or modifying files
   - Deleting files
   - Running system commands
2. Use ABSOLUTE paths (not relative)
3. For data analysis, use start_process("python3 -i") then interact_with_process
4. Never assume file paths - ask user or search first

**File Path Examples:**
- User's home: /Users/patrickkidwell/
- Desktop: /Users/patrickkidwell/Desktop/
- Documents: /Users/patrickkidwell/Documents/
- Margot project: /Users/patrickkidwell/Desktop/Margot/
```

---

### Step 4: Add Desktop Commander Tests
**File:** `tests/test_desktop_commander.py`

```python
"""
Tests for Desktop Commander MCP integration
"""

import pytest
from app.mcp_clients.desktop_commander_client import get_desktop_commander_client

@pytest.mark.asyncio
async def test_list_directory():
    """Test listing a directory"""
    client = await get_desktop_commander_client()
    result = await client.call_tool(
        "list_directory",
        {"path": "/Users/patrickkidwell/Desktop"}
    )
    assert result["is_error"] is False
    assert "result" in result

@pytest.mark.asyncio
async def test_read_file():
    """Test reading a file"""
    client = await get_desktop_commander_client()
    result = await client.call_tool(
        "read_file",
        {"path": "/Users/patrickkidwell/Desktop/Margot/README.md"}
    )
    assert result["is_error"] is False
    assert "result" in result

@pytest.mark.asyncio
async def test_search_files():
    """Test searching for files"""
    client = await get_desktop_commander_client()
    result = await client.call_tool(
        "search_files",
        {
            "path": "/Users/patrickkidwell/Desktop/Margot",
            "pattern": "*.py"
        }
    )
    assert result["is_error"] is False
```

---

### Step 5: Update Tool Forcing Logic
**File:** `app/services/coordinator.py`

**Add patterns for local file operations:**
```python
def should_force_tool_use(query: str) -> bool:
    """Determine if query requires tool use"""
    
    # Time-sensitive patterns (web search)
    time_patterns = [
        "latest", "recent", "current", "2024", "2025",
        "today", "yesterday", "this week", "winner"
    ]
    
    # File operation patterns (Desktop Commander)
    file_patterns = [
        "file", "folder", "directory", "read", "write",
        "analyze csv", "my desktop", "my documents",
        "run", "execute", "terminal", "command"
    ]
    
    query_lower = query.lower()
    
    # Check for any pattern match
    return any(
        pattern in query_lower 
        for pattern in time_patterns + file_patterns
    )
```

---

## Testing Procedure

### Test 1: List Directory
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "List files on my Desktop"}
    ]
  }'
```

**Expected:** Should call Desktop Commander's `list_directory` tool

---

### Test 2: Read File
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "Read the Margot README file"}
    ]
  }'
```

**Expected:** Should search for README.md and read it

---

### Test 3: Search Files
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "Find all Python files in the Margot project"}
    ]
  }'
```

**Expected:** Should call `search_files` with pattern="*.py"

---

### Test 4: Combined (Web + Local)
```bash
curl -X POST http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "Search the web for FastAPI best practices, then list the files in my Margot backend"}
    ]
  }'
```

**Expected:** Should call BOTH Firecrawl (web search) AND Desktop Commander (list files)

---

## Success Criteria
✅ Desktop Commander client connects successfully  
✅ All Desktop Commander tools available to coordinator  
✅ Tool routing works (Firecrawl vs Desktop Commander)  
✅ File operations work (read, write, list, search)  
✅ Terminal commands work (start_process, interact_with_process)  
✅ System prompt includes Desktop Commander capabilities  
✅ Tool forcing logic catches file operation queries  
✅ All 4 test cases pass  

---

## Example Queries After Implementation
**User:** "List files in my Downloads folder"  
**Margot:** [calls Desktop Commander] "Here are the files in ~/Downloads/: ..."

**User:** "Read the first 10 lines of my project README"  
**Margot:** [calls read_file] "Here are the first 10 lines: ..."

**User:** "Find all TODO comments in my Python code"  
**Margot:** [calls search_files] "Found 5 TODO comments: ..."

**User:** "Run pytest and show me the results"  
**Margot:** [calls start_process] "Running tests... [output]"

---

## Security Notes
- Desktop Commander respects allowed_directories config
- No destructive operations without confirmation
- All file paths are validated
- Terminal commands are sandboxed

---

## Files to Create/Modify
- ✨ CREATE: `app/mcp_clients/desktop_commander_client.py`
- ✨ CREATE: `tests/test_desktop_commander.py`
- 📝 MODIFY: `app/services/coordinator.py` (add Desktop Commander routing)
- 📝 MODIFY: `prompts/coordinator.txt` (add Desktop Commander section)

---

## Time Budget
| Task | Time |
|------|------|
| Create Desktop Commander client | 20 min |
| Update coordinator routing | 15 min |
| Update system prompt | 10 min |
| Write tests | 20 min |
| Test all 4 scenarios | 20 min |
| Debug/fix issues | 15 min |
| **Total** | **~1.5-2 hours** |

---

## Next Steps After Implementation
Once Desktop Commander works, you can:
- Add GitHub MCP (code research)
- Add Google Cloud MCP (analytics)
- Build complex workflows (web research + local analysis)
- Enable "analyze this file" capabilities

🚀 This unlocks the full power of Margot as a desktop AI assistant!
