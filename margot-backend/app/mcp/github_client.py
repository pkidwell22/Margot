"""
GitHub MCP Client

Manages connection to GitHub MCP server for repository operations,
code search, and issue/PR access.
"""

import asyncio
import json
import logging

from app.mcp.redact import redact_tool_args
import os
from typing import Dict, List, Optional, Any
from app.config import settings

logger = logging.getLogger(__name__)


class GitHubMCPClient:
    """Client for GitHub MCP server using stdio transport"""

    def __init__(self):
        self.process = None
        self.stdin = None
        self.stdout = None
        self.available_tools = []
        self.initialized = False
        # Lock to serialize MCP requests (stdio can't handle concurrent access)
        self._request_lock = asyncio.Lock()

    async def connect(self):
        """Connect to GitHub MCP server via stdio"""
        try:
            logger.info("Initializing GitHub MCP client...")

            # Get GitHub token from settings
            github_token = settings.github_token
            if not github_token:
                raise RuntimeError("GITHUB_TOKEN environment variable not set")

            # Find npx - check common Homebrew locations
            npx_path = None
            if os.path.exists('/opt/homebrew/bin/npx'):
                npx_path = '/opt/homebrew/bin/npx'  # Apple Silicon
            elif os.path.exists('/usr/local/bin/npx'):
                npx_path = '/usr/local/bin/npx'  # Intel Mac
            else:
                # Fall back to PATH (might work in some environments)
                npx_path = 'npx'

            logger.info(f"Using npx at: {npx_path}")

            # Start GitHub MCP server process
            self.process = await asyncio.create_subprocess_exec(
                npx_path,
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
                logger.info("GitHub MCP server initialized")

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

        logger.info(f"Calling GitHub tool: {tool_name} with args: {redact_tool_args(arguments)}")

        # Use lock to serialize MCP requests (stdio can't handle concurrent access)
        async with self._request_lock:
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
