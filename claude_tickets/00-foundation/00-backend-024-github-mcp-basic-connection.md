# Backend-024: GitHub MCP Server - Basic Connection Setup

**Status**: Ready for Implementation  
**Priority**: High  
**Estimated Time**: 1-2 hours  
**Dependencies**: Desktop Commander MCP working (✅ confirmed)

## Goal

Get GitHub MCP server connected to Margot backend so we can test basic communication. This is the foundation for all GitHub integration features.

## What We're Building

```
Margot Backend (FastAPI)
    ↓ stdio (JSON-RPC)
GitHub MCP Server (Node.js)
    ↓ HTTPS (REST)
GitHub API
```

## Step 1: Install GitHub MCP Server

```bash
# Install globally
npm install -g @modelcontextprotocol/server-github

# Verify installation
npx @modelcontextprotocol/server-github --version
```

**Expected**: Should see version number (e.g., 0.1.0)

## Step 2: Set Up GitHub Token

### Create Personal Access Token

1. Go to: https://github.com/settings/tokens
2. Click "Generate new token (classic)"
3. Name: "Margot GitHub MCP"
4. Scopes to enable:
   - ✅ `repo` (full control of private repositories)
   - ✅ `public_repo` (access to public repositories)
   - ✅ `read:user` (read user profile data)
5. Click "Generate token"
6. Copy token (starts with `ghp_...`)

### Store Token Securely

**Add to `.env` file**:
```bash
# /Users/patrickkidwell/Desktop/Margot/margot-backend/.env

# Existing vars...
GITHUB_TOKEN=ghp_YOUR_TOKEN_HERE
```

**Verify**:
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
grep GITHUB_TOKEN .env
```

## Step 3: Create GitHub MCP Client

Create new file: `/app/mcp/github_client.py`

```python
"""
GitHub MCP Client

Manages connection to GitHub MCP server for repository operations,
code search, and issue/PR access.
"""

import asyncio
import json
import logging
import os
from typing import Dict, List, Optional, Any

logger = logging.getLogger(__name__)


class GitHubMCPClient:
    """Client for GitHub MCP server using stdio transport"""
    
    def __init__(self):
        self.process = None
        self.stdin = None
        self.stdout = None
        self.available_tools = []
        self.initialized = False
    
    async def connect(self):
        """Connect to GitHub MCP server via stdio"""
        try:
            logger.info("Initializing GitHub MCP client...")
            
            # Get GitHub token from environment
            github_token = os.getenv("GITHUB_TOKEN")
            if not github_token:
                raise RuntimeError("GITHUB_TOKEN environment variable not set")
            
            # Start GitHub MCP server process
            self.process = await asyncio.create_subprocess_exec(
                'npx',
                '-y',
                '@modelcontextprotocol/server-github',
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={
                    **os.environ,
                    'GITHUB_PERSONAL_ACCESS_TOKEN': github_token
                }
            )
            
            self.stdin = self.process.stdin
            self.stdout = self.process.stdout
            
            # Initialize connection
            init_request = {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {
                        "name": "margot",
                        "version": "0.1.0"
                    }
                }
            }
            
            await self._send_request(init_request)
            init_response = await self._read_response()
            
            if init_response.get("result"):
                logger.info("✅ GitHub MCP server initialized")
                
                # List available tools
                tools_request = {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/list"
                }
                
                await self._send_request(tools_request)
                tools_response = await self._read_response()
                
                if tools_response.get("result"):
                    self.available_tools = tools_response["result"].get("tools", [])
                    logger.info(f"Discovered {len(self.available_tools)} GitHub tools")
                    
                    # Log tool names
                    for tool in self.available_tools:
                        logger.info(f"  - {tool.get('name')}")
                    
                self.initialized = True
                return True
            else:
                logger.error("GitHub MCP initialization failed")
                return False
                
        except FileNotFoundError:
            logger.error("GitHub MCP server not found. Make sure npx and @modelcontextprotocol/server-github are installed.")
            raise RuntimeError("GitHub MCP server not available")
        except Exception as e:
            logger.error(f"Failed to initialize GitHub MCP: {e}")
            raise
    
    async def _send_request(self, request: Dict):
        """Send JSON-RPC request to server"""
        if not self.stdin:
            raise RuntimeError("GitHub MCP client not initialized")
        
        message = json.dumps(request) + "\n"
        self.stdin.write(message.encode())
        await self.stdin.drain()
    
    async def _read_response(self) -> Dict:
        """Read JSON-RPC response from server"""
        if not self.stdout:
            raise RuntimeError("GitHub MCP client not initialized")
        
        line = await self.stdout.readline()
        if not line:
            raise RuntimeError("No response from GitHub MCP")
        
        return json.loads(line.decode())
    
    def get_tools_for_llm(self) -> List[Dict]:
        """Get tool definitions in LLM-compatible format"""
        if not self.initialized:
            raise RuntimeError("GitHub MCP client not initialized")
        
        # Convert MCP tool format to OpenAI function calling format
        llm_tools = []
        for tool in self.available_tools:
            llm_tool = {
                "type": "function",
                "function": {
                    "name": f"github_{tool['name']}",  # Prefix to avoid name collisions
                    "description": tool.get("description", ""),
                    "parameters": tool.get("inputSchema", {})
                }
            }
            llm_tools.append(llm_tool)
        
        return llm_tools
    
    async def call_tool(self, tool_name: str, arguments: Dict) -> Dict:
        """Execute a GitHub tool"""
        if not self.initialized:
            raise RuntimeError("GitHub MCP client not initialized")
        
        # Remove 'github_' prefix if present
        if tool_name.startswith("github_"):
            tool_name = tool_name[7:]
        
        logger.info(f"Calling GitHub tool: {tool_name} with args: {arguments}")
        
        request = {
            "jsonrpc": "2.0",
            "id": 3,  # Should increment in production
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments
            }
        }
        
        await self._send_request(request)
        response = await self._read_response()
        
        if response.get("result"):
            return {
                "success": True,
                "content": json.dumps(response["result"], indent=2)
            }
        elif response.get("error"):
            return {
                "success": False,
                "error": response["error"].get("message", "Unknown error")
            }
        else:
            return {
                "success": False,
                "error": "Unexpected response format"
            }
    
    async def disconnect(self):
        """Close the GitHub MCP connection"""
        if self.process:
            logger.info("Closing GitHub MCP client...")
            self.process.terminate()
            await self.process.wait()
            self.initialized = False


# Singleton pattern for GitHub MCP client
_github_client = None

async def get_github_client() -> GitHubMCPClient:
    """Get or create GitHub MCP client singleton"""
    global _github_client
    
    if _github_client is None:
        _github_client = GitHubMCPClient()
        await _github_client.connect()
    
    return _github_client

async def close_github_client():
    """Close GitHub MCP client singleton"""
    global _github_client
    
    if _github_client:
        await _github_client.disconnect()
        _github_client = None
```

## Step 4: Integrate with Tool Loading

Update `/app/routers/chat.py` to load GitHub tools:

**Find** the `get_all_available_tools()` function (around line 90):

```python
async def get_all_available_tools() -> List[Dict[str, Any]]:
    """Get all available tools from both Firecrawl and Desktop Commander"""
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

    return tools
```

**Replace with**:

```python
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
```

## Step 5: Add GitHub Tool Routing

Update `execute_tool_call()` function in `/app/routers/chat.py`:

**Find** the tool routing section (around line 370):

```python
async def execute_tool_call(
    function_name: str,
    arguments: dict,
    user_query: str = ""
) -> dict:
    """Route tool call to appropriate service (Firecrawl or Desktop Commander)"""
    
    # Route to search service
    if function_name == "search_web":
        # ... existing code ...
    
    # Route all other tools to Desktop Commander
    else:
        logger.info(f"💻 Desktop Commander tool call: {function_name}({arguments})")
        # ... existing code ...
```

**Replace with**:

```python
async def execute_tool_call(
    function_name: str,
    arguments: dict,
    user_query: str = ""
) -> dict:
    """Route tool call to appropriate service (Firecrawl, Desktop Commander, or GitHub)"""
    
    # Route to search service
    if function_name == "search_web":
        # ... existing code ...
    
    # Route to GitHub
    elif function_name.startswith("github_"):
        logger.info(f"🐙 GitHub tool call: {function_name}({arguments})")
        
        try:
            from app.mcp.github_client import get_github_client
            github_client = await get_github_client()
            result = await github_client.call_tool(function_name, arguments)
            
            if result.get("success"):
                return {
                    "success": True,
                    "content": result.get("content", "")
                }
            else:
                return {
                    "success": False,
                    "content": f"GitHub error: {result.get('error', 'Unknown error')}"
                }
        
        except Exception as e:
            logger.error(f"GitHub execution error: {e}")
            return {
                "success": False,
                "content": f"GitHub error: {str(e)}"
            }
    
    # Route all other tools to Desktop Commander
    else:
        logger.info(f"💻 Desktop Commander tool call: {function_name}({arguments})")
        # ... existing code ...
```

## Step 6: Testing

### Test 1: Manual Connection Test

Create test file: `/tests/test_github_mcp.py`

```python
"""
Tests for GitHub MCP integration
"""

import pytest
import asyncio
from app.mcp.github_client import GitHubMCPClient


@pytest.mark.asyncio
async def test_github_connection():
    """Test that GitHub MCP client initializes successfully"""
    client = GitHubMCPClient()
    
    success = await client.connect()
    assert success is True
    assert client.initialized is True
    assert len(client.available_tools) > 0
    
    print(f"✅ GitHub MCP initialized with {len(client.available_tools)} tools")
    print(f"Available tools:")
    for tool in client.available_tools:
        print(f"  - {tool.get('name')}")
    
    await client.disconnect()


if __name__ == "__main__":
    asyncio.run(test_github_connection())
```

**Run test**:
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
python -m pytest tests/test_github_mcp.py -v -s
```

**Expected output**:
```
✅ GitHub MCP initialized with 12 tools
Available tools:
  - create_or_update_file
  - search_repositories
  - create_repository
  - get_file_contents
  - push_files
  - search_code
  - search_issues
  - search_users
  - list_commits
  - create_issue
  - create_pull_request
  - fork_repository
```

### Test 2: Search Repositories via Margot

Restart backend and ask Margot:

```
"Search GitHub for FastAPI examples"
```

**Expected flow**:
1. Meta-router detects GitHub query
2. Offers `github_search_repositories` tool
3. LLM calls tool with query="fastapi examples"
4. GitHub MCP executes search
5. Returns list of repos
6. LLM summarizes results

**Backend logs should show**:
```
[META] Meta-router decision: ['GITHUB'] | Confidence: 0.95
   Loaded: 12 GitHub tools
🐙 GitHub tool call: github_search_repositories({"query": "fastapi examples"})
[REACT] Tool executed: github_search_repositories
```

## Success Criteria

- ✅ GitHub token stored securely in `.env`
- ✅ GitHub MCP server installs successfully
- ✅ `GitHubMCPClient` connects and initializes
- ✅ At least 10 GitHub tools discovered
- ✅ Tools appear in `get_all_available_tools()`
- ✅ Tool routing recognizes `github_` prefix
- ✅ Basic test passes (connection + tool list)
- ✅ Backend starts without errors
- ✅ Logs show "Loaded N GitHub tools"

## Troubleshooting

### Issue: "GitHub MCP server not found"
```bash
# Install globally
npm install -g @modelcontextprotocol/server-github

# Verify
which npx
npx @modelcontextprotocol/server-github --version
```

### Issue: "GITHUB_TOKEN environment variable not set"
```bash
# Check .env file
cat /Users/patrickkidwell/Desktop/Margot/margot-backend/.env | grep GITHUB

# Make sure it's loaded
python -c "import os; print(os.getenv('GITHUB_TOKEN'))"
```

### Issue: "Permission denied" on GitHub API
- Check token has correct scopes
- Regenerate token if needed
- Verify token is active (not revoked)

## Next Steps (Out of Scope)

After this ticket:
- Backend-025: Implement high-level GitHub service wrappers
- Backend-026: Add GitHub query detection to meta-router
- Backend-027: Build research workflows (find implementations, compare code)
- Backend-028: Rate limiting and caching strategies

## Notes

- This ticket focuses ONLY on getting the connection working
- No high-level abstractions yet (that's next ticket)
- No UI changes needed (tools auto-appear to LLM)
- Similar pattern to Desktop Commander (proven to work)
- GitHub MCP server handles all API complexity
- We just manage the stdio connection
