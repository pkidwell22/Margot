# 00-mcp-001: Desktop Commander MCP Integration

**Status:** 🟡 READY  
**Priority:** HIGH  
**Effort:** 6-8 hours  
**Dependencies:** 00-backend-001 (FastAPI), 00-backend-002 (OpenRouter)

---

## Overview

Integrate Desktop Commander MCP server to give Margot access to local file system operations, advanced search, process management, and code editing capabilities. This enables Margot to work with local data, analyze codebases, run scripts, and automate development workflows.

---

## Why Desktop Commander?

**What Tauri Alone Provides:**
- Basic file read/write (with security scopes)
- Simple shell commands (pre-approved)
- Directory listing

**What Desktop Commander Adds:**
- ✅ Interactive process management (Python REPLs, Node REPL)
- ✅ Advanced file search (content search, regex, semantic)
- ✅ Surgical code editing (edit_block with surgical replacements)
- ✅ Real-time process output streaming
- ✅ Multi-file operations

**This enables Margot to:**
1. Analyze local data files (CSV, JSON) using pandas/numpy
2. Search and edit her own codebase
3. Run development workflows (tests, builds, analysis)
4. Execute Python/Node scripts and capture results

---

## Key Use Cases

### 1. Local Data Analysis
```
User: "Analyze this Q3 sales CSV and identify trends"

Margot workflow:
├─ Desktop Commander: start_process("python3 -i")
├─ interact_with_process("import pandas as pd, numpy as np")
├─ interact_with_process("df = pd.read_csv('/path/to/q3_sales.csv')")
├─ interact_with_process("df.describe()")
├─ interact_with_process("df.groupby('region')['revenue'].sum()")
├─ Parse results with gpt-oss-120b
└─ Generate narrative analysis with Claude
```

### 2. Codebase Operations
```
User: "Find all components using deprecated API and update them"

Margot workflow:
├─ Desktop Commander: search_files(
│   path="/Users/patrick/projects/margot",
│   pattern="oldAPI",
│   searchType="content"
│  )
├─ read_file for each match
├─ gpt-oss-120b analyzes context and plans changes
├─ Desktop Commander: edit_block for surgical updates
└─ Report changes made
```

### 3. Development Workflow Automation
```
User: "Run my tests and analyze any failures"

Margot workflow:
├─ Desktop Commander: start_process("npm test", timeout=60000)
├─ read_process_output() → stream test results
├─ Parse failures with regex
├─ gpt-oss-120b analyzes error messages
├─ Suggest fixes or search GitHub for solutions
└─ Optionally apply fixes with edit_block
```

### 4. Self-Improvement (Meta!)
```
User: "Review your own OpenRouter integration and suggest improvements"

Margot workflow:
├─ Desktop Commander: search_files("openrouter", "*.py")
├─ read_multiple_files for all matches
├─ gpt-oss-120b analyzes code quality
├─ Identifies refactoring opportunities
├─ Desktop Commander: edit_block to apply changes
└─ Run tests to verify
```

---

## Architecture

### Connection Pattern
```
┌─────────────────────────────────────┐
│   Margot Backend (FastAPI)          │
│   - MCP Manager                     │
│   - Tool Registry                   │
└─────────────────────────────────────┘
            │
            │ stdio (JSON-RPC)
            ▼
┌─────────────────────────────────────┐
│   Desktop Commander MCP Server      │
│   - Running as child process        │
│   - Already installed & available   │
└─────────────────────────────────────┘
```

### Tool Categories Available

**File Operations:**
- `read_file` - Read file with offset/length support
- `write_file` - Write/append with chunking
- `read_multiple_files` - Batch file reading
- `edit_block` - Surgical text replacement
- `create_directory` - Directory creation
- `move_file` - File/directory moving

**Search & Discovery:**
- `search_files` - Name-based search
- `start_search` - Content search with streaming
- `get_more_search_results` - Paginated results
- `list_directory` - Directory listing with depth

**Process Management:**
- `start_process` - Spawn with smart detection
- `read_process_output` - Streaming output
- `interact_with_process` - REPL interaction
- `force_terminate` - Process termination
- `list_sessions` - Active process list

**System Info:**
- `get_file_info` - File metadata
- `list_allowed_directories` - Access control info
- `get_config` - Server configuration

---

## Implementation

### 1. MCP Client Setup

```python
# app/services/mcp_manager.py
import asyncio
import json
from typing import Dict, Any, List

class MCPManager:
    def __init__(self):
        self.servers: Dict[str, MCPServer] = {}
        
    async def connect_desktop_commander(self):
        """Connect to Desktop Commander MCP server via stdio"""
        
        # Desktop Commander is already running as MCP server
        # Just need to connect to it
        process = await asyncio.create_subprocess_exec(
            'node',
            '/path/to/desktop-commander/mcp-server',  # Adjust path
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        
        server = MCPServer(
            name="desktop_commander",
            process=process,
            transport="stdio"
        )
        
        self.servers["desktop_commander"] = server
        
        # Initialize and list available tools
        await self._initialize_server(server)
        return server
    
    async def _initialize_server(self, server: MCPServer):
        """Initialize MCP server and discover tools"""
        
        # Send initialize request
        init_request = {
            "jsonrpc": "2.0",
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {
                    "name": "Margot",
                    "version": "0.1.0"
                }
            },
            "id": 1
        }
        
        await self._send_request(server, init_request)
        response = await self._read_response(server)
        
        # List available tools
        list_tools_request = {
            "jsonrpc": "2.0",
            "method": "tools/list",
            "params": {},
            "id": 2
        }
        
        await self._send_request(server, list_tools_request)
        tools_response = await self._read_response(server)
        
        # Store tools in registry
        server.tools = tools_response.get("result", {}).get("tools", [])
        
    async def call_tool(
        self, 
        server_name: str, 
        tool_name: str, 
        arguments: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a tool on an MCP server"""
        
        server = self.servers.get(server_name)
        if not server:
            raise ValueError(f"Server {server_name} not connected")
        
        request = {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments
            },
            "id": self._next_request_id()
        }
        
        await self._send_request(server, request)
        response = await self._read_response(server)
        
        if "error" in response:
            raise MCPError(response["error"])
        
        return response.get("result", {})
    
    async def _send_request(self, server: MCPServer, request: dict):
        """Send JSON-RPC request to server"""
        data = json.dumps(request) + "\n"
        server.process.stdin.write(data.encode())
        await server.process.stdin.drain()
    
    async def _read_response(self, server: MCPServer) -> dict:
        """Read JSON-RPC response from server"""
        line = await server.process.stdout.readline()
        return json.loads(line.decode())
```

### 2. Tool Registry Integration

```python
# app/services/tool_registry.py
from typing import List, Dict, Any

class ToolRegistry:
    def __init__(self, mcp_manager: MCPManager):
        self.mcp_manager = mcp_manager
        self.tools: Dict[str, ToolDefinition] = {}
    
    async def register_mcp_tools(self, server_name: str):
        """Register all tools from an MCP server"""
        
        server = self.mcp_manager.servers[server_name]
        
        for mcp_tool in server.tools:
            # Convert MCP tool to OpenAI function format
            openai_tool = {
                "type": "function",
                "function": {
                    "name": f"{server_name}_{mcp_tool['name']}",
                    "description": mcp_tool.get("description", ""),
                    "parameters": mcp_tool.get("inputSchema", {})
                }
            }
            
            self.tools[openai_tool["function"]["name"]] = ToolDefinition(
                server=server_name,
                mcp_tool_name=mcp_tool["name"],
                openai_format=openai_tool
            )
    
    def get_openai_tools(self) -> List[Dict[str, Any]]:
        """Get all tools in OpenAI function calling format"""
        return [tool.openai_format for tool in self.tools.values()]
    
    async def execute_tool(
        self, 
        tool_name: str, 
        arguments: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a tool by name"""
        
        tool_def = self.tools.get(tool_name)
        if not tool_def:
            raise ValueError(f"Tool {tool_name} not found")
        
        # Call via MCP manager
        return await self.mcp_manager.call_tool(
            server_name=tool_def.server,
            tool_name=tool_def.mcp_tool_name,
            arguments=arguments
        )
```

### 3. Integration with LLM Service

```python
# app/services/llm_service.py
from openai import AsyncOpenAI

class LLMService:
    def __init__(self, tool_registry: ToolRegistry):
        self.client = AsyncOpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=os.getenv("OPENROUTER_API_KEY")
        )
        self.tool_registry = tool_registry
    
    async def complete_with_tools(
        self,
        messages: List[Dict],
        model: str = "openai/gpt-oss-120b"
    ):
        """Complete with tool calling support"""
        
        # Get available tools
        tools = self.tool_registry.get_openai_tools()
        
        # Make LLM call
        response = await self.client.chat.completions.create(
            model=model,
            messages=messages,
            tools=tools,
            tool_choice="auto"
        )
        
        message = response.choices[0].message
        
        # Handle tool calls
        if message.tool_calls:
            results = []
            for tool_call in message.tool_calls:
                result = await self.tool_registry.execute_tool(
                    tool_name=tool_call.function.name,
                    arguments=json.loads(tool_call.function.arguments)
                )
                results.append({
                    "tool_call_id": tool_call.id,
                    "result": result
                })
            
            return {
                "type": "tool_calls",
                "tool_calls": message.tool_calls,
                "results": results
            }
        
        return {
            "type": "message",
            "content": message.content
        }
```

### 4. Example Workflow Implementation

```python
# app/workflows/data_analysis.py

async def analyze_local_csv(file_path: str, query: str):
    """Analyze a local CSV file using Desktop Commander + Python"""
    
    # 1. Start Python REPL
    process_result = await tool_registry.execute_tool(
        "desktop_commander_start_process",
        {
            "command": "python3 -i",
            "timeout_ms": 5000
        }
    )
    pid = process_result["pid"]
    
    try:
        # 2. Load pandas
        await tool_registry.execute_tool(
            "desktop_commander_interact_with_process",
            {
                "pid": pid,
                "input": "import pandas as pd, numpy as np",
                "timeout_ms": 3000
            }
        )
        
        # 3. Read CSV
        await tool_registry.execute_tool(
            "desktop_commander_interact_with_process",
            {
                "pid": pid,
                "input": f"df = pd.read_csv('{file_path}')",
                "timeout_ms": 5000
            }
        )
        
        # 4. Get basic info
        describe_result = await tool_registry.execute_tool(
            "desktop_commander_interact_with_process",
            {
                "pid": pid,
                "input": "print(df.describe())",
                "timeout_ms": 3000
            }
        )
        
        # 5. Let LLM decide what analysis to run based on user query
        analysis_plan = await llm_service.complete_with_tools(
            messages=[
                {
                    "role": "system",
                    "content": "You are a data analyst. Plan pandas operations to answer the user's question."
                },
                {
                    "role": "user",
                    "content": f"Dataset info:\n{describe_result['output']}\n\nQuestion: {query}"
                }
            ]
        )
        
        # 6. Execute planned analysis
        for operation in analysis_plan["operations"]:
            result = await tool_registry.execute_tool(
                "desktop_commander_interact_with_process",
                {
                    "pid": pid,
                    "input": operation,
                    "timeout_ms": 5000
                }
            )
        
        # 7. Generate narrative with Claude
        narrative = await llm_service.complete(
            model="anthropic/claude-3-5-sonnet",
            messages=[
                {
                    "role": "system",
                    "content": "Generate a clear, narrative analysis of this data."
                },
                {
                    "role": "user",
                    "content": f"Results:\n{result['output']}"
                }
            ]
        )
        
        return narrative
        
    finally:
        # Cleanup: terminate Python process
        await tool_registry.execute_tool(
            "desktop_commander_force_terminate",
            {"pid": pid}
        )
```

---

## Testing Strategy

### Unit Tests
```python
# tests/test_mcp_integration.py

@pytest.mark.asyncio
async def test_desktop_commander_connection():
    """Test connecting to Desktop Commander MCP"""
    manager = MCPManager()
    server = await manager.connect_desktop_commander()
    
    assert server.name == "desktop_commander"
    assert len(server.tools) > 0

@pytest.mark.asyncio
async def test_file_read():
    """Test reading a file via Desktop Commander"""
    result = await mcp_manager.call_tool(
        "desktop_commander",
        "read_file",
        {"path": "/tmp/test.txt"}
    )
    
    assert "content" in result
    assert result["success"] == True

@pytest.mark.asyncio
async def test_search_files():
    """Test file search"""
    result = await mcp_manager.call_tool(
        "desktop_commander",
        "search_files",
        {
            "path": "/Users/patrick/projects",
            "pattern": "*.py",
            "searchType": "files"
        }
    )
    
    assert "results" in result
    assert len(result["results"]) > 0
```

### Integration Tests
```python
@pytest.mark.asyncio
async def test_python_repl_workflow():
    """Test full Python REPL workflow"""
    
    # Start process
    start_result = await tool_registry.execute_tool(
        "desktop_commander_start_process",
        {"command": "python3 -i", "timeout_ms": 5000}
    )
    pid = start_result["pid"]
    
    try:
        # Execute code
        result = await tool_registry.execute_tool(
            "desktop_commander_interact_with_process",
            {
                "pid": pid,
                "input": "print(2 + 2)",
                "timeout_ms": 2000
            }
        )
        
        assert "4" in result["output"]
    finally:
        await tool_registry.execute_tool(
            "desktop_commander_force_terminate",
            {"pid": pid}
        )
```

---

## Success Criteria

- [ ] Desktop Commander MCP server connects successfully
- [ ] All tool categories registered (files, search, process)
- [ ] Can read/write local files
- [ ] Can search files by name and content
- [ ] Can spawn and interact with Python REPL
- [ ] Can make surgical code edits with edit_block
- [ ] Tools available to LLM via function calling
- [ ] End-to-end workflow: CSV analysis works
- [ ] End-to-end workflow: Codebase search works
- [ ] Process cleanup on errors (no zombie processes)

---

## Security Considerations

1. **File Access Control**
   - Desktop Commander has configurable allowed directories
   - Review and restrict as needed
   - Never expose to untrusted input without validation

2. **Process Execution**
   - Limit timeout values to prevent runaway processes
   - Always cleanup processes in finally blocks
   - Monitor for zombie processes

3. **Code Injection**
   - Validate all file paths (no path traversal)
   - Be cautious with interact_with_process (can execute arbitrary code)
   - Consider sandboxing for user-provided scripts

---

## Future Enhancements

- [ ] File operation batching for performance
- [ ] Semantic file search integration
- [ ] Git operations via Desktop Commander
- [ ] Terminal multiplexing (multiple sessions)
- [ ] Code execution sandboxing
- [ ] Real-time file watching for live updates

---

## References

- Desktop Commander MCP Documentation
- MCP Protocol Specification: https://spec.modelcontextprotocol.io/
- FastMCP GitHub: https://github.com/jlowin/fastmcp
