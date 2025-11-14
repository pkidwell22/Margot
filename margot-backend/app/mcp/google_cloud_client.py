"""
Google Cloud MCP Client

Manages subprocess connection to custom FastMCP server.
"""

import asyncio
import json
import logging
import sys
from typing import Dict, List, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class GoogleCloudMCPClient:
    """Client for custom Google Cloud MCP server (Python subprocess)"""

    def __init__(self):
        self.process: Optional[asyncio.subprocess.Process] = None
        self.stdin = None
        self.stdout = None
        self.available_tools: List[Dict] = []
        self.initialized = False
        self.request_id = 0

    async def connect(self):
        """Start the custom FastMCP server as subprocess"""
        try:
            logger.info("Initializing custom Google Cloud MCP server...")

            # Find the server script
            server_path = Path(__file__).parent / "google_cloud_mcp_server.py"

            if not server_path.exists():
                raise RuntimeError(f"Server script not found: {server_path}")

            # Start FastMCP server as subprocess with warning suppression
            import os
            env = os.environ.copy()
            env['PYTHONWARNINGS'] = 'ignore'  # Suppress all Python warnings
            
            self.process = await asyncio.create_subprocess_exec(
                sys.executable,  # Use same Python interpreter
                '-W', 'ignore',  # Suppress warnings at Python level
                str(server_path),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env
            )

            self.stdin = self.process.stdin
            self.stdout = self.process.stdout
            
            # Start background task to consume stderr (prevents blocking)
            asyncio.create_task(self._consume_stderr())

            # Wait for server to start
            await asyncio.sleep(0.5)

            # Initialize MCP connection
            self.request_id += 1
            init_request = {
                "jsonrpc": "2.0",
                "id": self.request_id,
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

            if not init_response or "error" in init_response:
                raise RuntimeError(f"MCP initialization failed: {init_response}")

            logger.info("Custom Google Cloud MCP server initialized")

            # List available tools
            self.request_id += 1
            tools_request = {
                "jsonrpc": "2.0",
                "id": self.request_id,
                "method": "tools/list"
            }

            await self._send_request(tools_request)
            tools_response = await self._read_response()

            if tools_response and tools_response.get("result"):
                self.available_tools = tools_response["result"].get("tools", [])
                logger.info(f"Discovered {len(self.available_tools)} Google Cloud tools")

                # Log tool names
                for tool in self.available_tools:
                    logger.info(f"  - {tool['name']}")

            self.initialized = True
            return True

        except Exception as e:
            logger.error(f"Failed to initialize custom Google Cloud MCP: {e}")
            if self.process:
                self.process.terminate()
            raise

    async def _consume_stderr(self):
        """Consume stderr output to prevent blocking (run as background task)"""
        if not self.process or not self.process.stderr:
            return
        
        try:
            while True:
                line = await self.process.stderr.readline()
                if not line:
                    break
                # Log stderr for debugging (but don't let it block)
                logger.debug(f"[MCP Server stderr]: {line.decode().strip()}")
        except Exception as e:
            logger.debug(f"Error consuming stderr: {e}")

    async def _send_request(self, request: Dict):
        """Send JSON-RPC request to server"""
        if not self.stdin:
            raise RuntimeError("Client not initialized")

        message = json.dumps(request) + "\n"
        self.stdin.write(message.encode())
        await self.stdin.drain()

    async def _read_response(self) -> Optional[Dict]:
        """Read JSON-RPC response from server"""
        if not self.stdout:
            raise RuntimeError("Client not initialized")

        try:
            line = await asyncio.wait_for(
                self.stdout.readline(),
                timeout=5.0
            )

            if not line:
                return None

            # Debug: Log raw output
            raw_output = line.decode().strip()
            logger.debug(f"[MCP Server stdout]: {raw_output}")
            
            return json.loads(raw_output)

        except asyncio.TimeoutError:
            logger.error("Timeout reading from MCP server")
            return None
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON from MCP server: {e}")
            logger.error(f"Raw output: {line.decode()}")
            return None
        except Exception as e:
            logger.error(f"Error reading from MCP server: {e}")
            return None

    def get_tools_for_llm(self) -> List[Dict]:
        """Get tool definitions formatted for LLM"""
        if not self.initialized:
            raise RuntimeError("Client not initialized")

        llm_tools = []
        for tool in self.available_tools:
            llm_tool = {
                "type": "function",
                "function": {
                    "name": f"gcloud_{tool['name']}",
                    "description": tool.get("description", ""),
                    "parameters": tool.get("inputSchema", {})
                }
            }
            llm_tools.append(llm_tool)

        return llm_tools

    async def call_tool(self, tool_name: str, arguments: Dict) -> Dict:
        """Execute a Google Cloud tool"""
        if not self.initialized:
            raise RuntimeError("Client not initialized")

        # Remove gcloud_ prefix if present
        if tool_name.startswith("gcloud_"):
            tool_name = tool_name[7:]

        logger.info(f"Calling Google Cloud tool: {tool_name}")
        logger.info(f"Arguments: {json.dumps(arguments, indent=2)}")

        self.request_id += 1
        request = {
            "jsonrpc": "2.0",
            "id": self.request_id,
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments
            }
        }

        await self._send_request(request)
        response = await self._read_response()

        if not response:
            return {
                "success": False,
                "error": "No response from server"
            }

        if response.get("result"):
            # FastMCP returns tool results in content array
            content = response["result"].get("content", [])
            if content and len(content) > 0:
                return {
                    "success": True,
                    "content": content[0].get("text", "")
                }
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
        """Close connection to server"""
        if self.process:
            logger.info("Closing custom Google Cloud MCP client...")
            self.process.terminate()
            await self.process.wait()
            self.initialized = False


# Singleton
_gcloud_client: Optional[GoogleCloudMCPClient] = None


async def get_google_cloud_client() -> GoogleCloudMCPClient:
    """Get or create client singleton"""
    global _gcloud_client

    if _gcloud_client is None:
        _gcloud_client = GoogleCloudMCPClient()
        await _gcloud_client.connect()

    return _gcloud_client


async def close_google_cloud_client():
    """Close client singleton"""
    global _gcloud_client

    if _gcloud_client:
        await _gcloud_client.disconnect()
        _gcloud_client = None
