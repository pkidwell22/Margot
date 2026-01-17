"""
Playwright MCP Client

Manages connection to Playwright MCP server for browser automation.
Provides tools for web navigation, clicking, typing, and page observation.

Supports two modes:
1. Standalone Chromium (default) - launches new browser instance
2. CDP Connection - connects to user's Chrome via DevTools Protocol
"""

import asyncio
import json
import logging
import os
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)

# CDP configuration
CDP_PORT = 9222
CDP_ENDPOINT = f"http://localhost:{CDP_PORT}"


class PlaywrightMCPClient:
    """Client for Playwright MCP server using stdio transport"""

    def __init__(
        self,
        headed: bool = True,
        user_data_dir: str = None,
        cdp_endpoint: str = None,
    ):
        """
        Initialize Playwright MCP client.

        Args:
            headed: Show browser window (default True for user visibility)
            user_data_dir: Path to Chrome profile for persistent logins
            cdp_endpoint: Chrome DevTools Protocol endpoint (e.g., http://localhost:9222)
                         If provided, connects to existing Chrome instead of launching new browser
        """
        self.process = None
        self.stdin = None
        self.stdout = None
        self.available_tools = []
        self.initialized = False
        self.headed = headed
        self.user_data_dir = user_data_dir
        self.cdp_endpoint = cdp_endpoint
        # Lock to serialize MCP requests (stdio can't handle concurrent access)
        self._request_lock = asyncio.Lock()
        self._request_id = 0

    def _next_id(self) -> int:
        """Get next request ID"""
        self._request_id += 1
        return self._request_id

    async def connect(self):
        """Connect to Playwright MCP server via stdio"""
        try:
            logger.info("Initializing Playwright MCP client...")

            # Find npx - check common Homebrew locations
            npx_path = None
            if os.path.exists('/opt/homebrew/bin/npx'):
                npx_path = '/opt/homebrew/bin/npx'  # Apple Silicon
            elif os.path.exists('/usr/local/bin/npx'):
                npx_path = '/usr/local/bin/npx'  # Intel Mac
            else:
                npx_path = 'npx'

            logger.info(f"Using npx at: {npx_path}")

            # Build command args
            args = ['-y', '@playwright/mcp@latest']

            # CDP mode: connect to user's Chrome
            if self.cdp_endpoint:
                args.extend(['--cdp-endpoint', self.cdp_endpoint])
                logger.info(f"Connecting to Chrome via CDP: {self.cdp_endpoint}")
            else:
                # Standalone mode: launch new browser
                # Default is headed mode, use --headless for headless
                if not self.headed:
                    args.append('--headless')
                if self.user_data_dir:
                    args.extend(['--user-data-dir', self.user_data_dir])

            logger.info(f"Starting Playwright MCP with args: {args}")

            # Start Playwright MCP server process
            # Increase buffer limit to handle large snapshots (default is 64KB, we use 10MB)
            self.process = await asyncio.create_subprocess_exec(
                npx_path,
                *args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ},
                limit=10 * 1024 * 1024  # 10MB buffer
            )

            self.stdin = self.process.stdin
            self.stdout = self.process.stdout
            self.stderr = self.process.stderr

            # Wait for server to start
            logger.info("Waiting for Playwright MCP server to start...")
            await asyncio.sleep(3)  # Give server time to initialize

            # Initialize connection
            init_request = {
                "jsonrpc": "2.0",
                "id": self._next_id(),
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
                logger.info("Playwright MCP server initialized")

                # List available tools
                tools_request = {
                    "jsonrpc": "2.0",
                    "id": self._next_id(),
                    "method": "tools/list"
                }

                await self._send_request(tools_request)
                tools_response = await self._read_response()

                if tools_response.get("result"):
                    self.available_tools = tools_response["result"].get("tools", [])
                    logger.info(f"Discovered {len(self.available_tools)} Playwright tools")

                    # Log tool names
                    for tool in self.available_tools:
                        logger.info(f"  - {tool.get('name')}")

                self.initialized = True
                return True
            else:
                logger.error("Playwright MCP initialization failed")
                return False

        except FileNotFoundError:
            logger.error("Playwright MCP server not found. Make sure npx and @playwright/mcp are available.")
            raise RuntimeError("Playwright MCP server not available")
        except Exception as e:
            logger.error(f"Failed to initialize Playwright MCP: {e}")
            raise

    async def _send_request(self, request: Dict):
        """Send JSON-RPC request to server"""
        if not self.stdin:
            raise RuntimeError("Playwright MCP client not initialized")

        message = json.dumps(request) + "\n"
        self.stdin.write(message.encode())
        await self.stdin.drain()

    async def _read_response(self, timeout: float = 30.0) -> Dict:
        """Read JSON-RPC response from server with timeout"""
        if not self.stdout:
            raise RuntimeError("Playwright MCP client not initialized")

        try:
            line = await asyncio.wait_for(
                self.stdout.readline(),
                timeout=timeout
            )
            if not line:
                # Check stderr for error messages
                if self.stderr:
                    stderr_data = await asyncio.wait_for(
                        self.stderr.read(1024),
                        timeout=1.0
                    )
                    if stderr_data:
                        logger.error(f"Playwright stderr: {stderr_data.decode()}")
                raise RuntimeError("No response from Playwright MCP (empty line)")

            return json.loads(line.decode())
        except asyncio.TimeoutError:
            # Try to read stderr for debugging
            if self.stderr:
                try:
                    stderr_data = await asyncio.wait_for(
                        self.stderr.read(1024),
                        timeout=1.0
                    )
                    if stderr_data:
                        logger.error(f"Playwright stderr: {stderr_data.decode()}")
                except:
                    pass
            raise RuntimeError(f"Timeout waiting for Playwright MCP response ({timeout}s)")

    def get_tools_for_llm(self) -> List[Dict]:
        """Get tool definitions in LLM-compatible format"""
        if not self.initialized:
            raise RuntimeError("Playwright MCP client not initialized")

        # Convert MCP tool format to OpenAI function calling format
        llm_tools = []
        for tool in self.available_tools:
            llm_tool = {
                "type": "function",
                "function": {
                    "name": f"browser_{tool['name']}",  # Prefix with browser_
                    "description": tool.get("description", ""),
                    "parameters": tool.get("inputSchema", {})
                }
            }
            llm_tools.append(llm_tool)

        return llm_tools

    async def call_tool(self, tool_name: str, arguments: Dict) -> Dict:
        """Execute a Playwright tool"""
        if not self.initialized:
            raise RuntimeError("Playwright MCP client not initialized")

        # Playwright MCP tools are already named with browser_ prefix
        # e.g., browser_navigate, browser_click, browser_snapshot
        logger.info(f"Calling Playwright tool: {tool_name} with args: {arguments}")

        # Use lock to serialize MCP requests (stdio can't handle concurrent access)
        async with self._request_lock:
            request = {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "tools/call",
                "params": {
                    "name": tool_name,
                    "arguments": arguments
                }
            }

            await self._send_request(request)
            response = await self._read_response()

        if response.get("result"):
            # Playwright returns content array
            content = response["result"].get("content", [])
            if content:
                # Extract text content
                text_content = "\n".join(
                    item.get("text", "") for item in content
                    if item.get("type") == "text"
                )
                result_content = text_content or json.dumps(content, indent=2)

                # Check if the result contains an error message
                # Playwright MCP returns validation errors in the result content
                if '"code":' in result_content and (
                    '"invalid_type"' in result_content or
                    '"message": "Required"' in result_content or
                    'error' in result_content.lower()
                ):
                    logger.warning(f"Playwright tool returned error in result: {result_content[:200]}")
                    return {
                        "success": False,
                        "error": f"Validation error: {result_content}",
                        "content": result_content
                    }

                return {
                    "success": True,
                    "content": result_content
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
        """Close the Playwright MCP connection"""
        if self.process:
            logger.info("Closing Playwright MCP client...")
            self.process.terminate()
            await self.process.wait()
            self.initialized = False


# Singleton pattern for Playwright MCP client
_playwright_client = None
_playwright_cdp_client = None  # Separate client for CDP mode


async def get_playwright_client(
    headed: bool = True,
    use_cdp: bool = False,
) -> PlaywrightMCPClient:
    """
    Get or create Playwright MCP client singleton.

    Args:
        headed: Show browser window (only for standalone mode)
        use_cdp: If True, connect to user's Chrome via CDP instead of launching new browser

    Returns:
        PlaywrightMCPClient instance
    """
    global _playwright_client, _playwright_cdp_client

    if use_cdp:
        # CDP mode - connect to user's Chrome
        if _playwright_cdp_client is None:
            _playwright_cdp_client = PlaywrightMCPClient(cdp_endpoint=CDP_ENDPOINT)
            await _playwright_cdp_client.connect()
        return _playwright_cdp_client
    else:
        # Standalone mode - launch new Chromium
        if _playwright_client is None:
            _playwright_client = PlaywrightMCPClient(headed=headed)
            await _playwright_client.connect()
        return _playwright_client


async def close_playwright_client():
    """Close all Playwright MCP client singletons"""
    global _playwright_client, _playwright_cdp_client

    if _playwright_client:
        await _playwright_client.disconnect()
        _playwright_client = None

    if _playwright_cdp_client:
        await _playwright_cdp_client.disconnect()
        _playwright_cdp_client = None


def get_tool_definitions() -> List[Dict]:
    """
    Get Playwright tool definitions for LLM.

    Note: This returns static definitions since the client may not be initialized.
    The actual available tools are discovered at runtime.
    """
    return [
        # Navigation
        {
            "type": "function",
            "function": {
                "name": "browser_navigate",
                "description": "Navigate to a URL in the browser. Use this to open websites.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {
                            "type": "string",
                            "description": "The URL to navigate to"
                        }
                    },
                    "required": ["url"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "browser_navigate_back",
                "description": "Go back to the previous page in browser history.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "browser_navigate_forward",
                "description": "Go forward in browser history.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        },
        # Observation
        {
            "type": "function",
            "function": {
                "name": "browser_snapshot",
                "description": "Get the current page's accessibility tree. Returns structured content of the page including text, links, buttons, and form elements. Use this to understand what's on the page.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "browser_take_screenshot",
                "description": "Take a screenshot of the current page. Returns base64 encoded image.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        },
        # Interaction
        {
            "type": "function",
            "function": {
                "name": "browser_click",
                "description": "Click on an element on the page. Can target by text content, CSS selector, or accessibility reference.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "element": {
                            "type": "string",
                            "description": "Element to click - can be text content (e.g., 'Sign In'), CSS selector (e.g., '#submit-btn'), or ref from snapshot"
                        },
                        "ref": {
                            "type": "string",
                            "description": "Reference ID from browser_snapshot accessibility tree"
                        }
                    },
                    "required": []
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "browser_type",
                "description": "Type text into an input field. First click on the field or specify it.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "text": {
                            "type": "string",
                            "description": "Text to type"
                        },
                        "element": {
                            "type": "string",
                            "description": "Element to type into (text, selector, or ref)"
                        },
                        "ref": {
                            "type": "string",
                            "description": "Reference ID from browser_snapshot"
                        },
                        "submit": {
                            "type": "boolean",
                            "description": "Press Enter after typing",
                            "default": False
                        }
                    },
                    "required": ["text"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "browser_select_option",
                "description": "Select an option from a dropdown/select element.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "element": {
                            "type": "string",
                            "description": "The select element"
                        },
                        "ref": {
                            "type": "string",
                            "description": "Reference ID from browser_snapshot"
                        },
                        "values": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Values to select"
                        }
                    },
                    "required": ["values"]
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "browser_press_key",
                "description": "Press a keyboard key. Use for Enter, Escape, Tab, Arrow keys, etc.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "key": {
                            "type": "string",
                            "description": "Key to press (e.g., 'Enter', 'Escape', 'Tab', 'ArrowDown')"
                        }
                    },
                    "required": ["key"]
                }
            }
        },
        # Waiting
        {
            "type": "function",
            "function": {
                "name": "browser_wait_for",
                "description": "Wait for an element or text to appear on the page.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "text": {
                            "type": "string",
                            "description": "Text to wait for"
                        },
                        "selector": {
                            "type": "string",
                            "description": "CSS selector to wait for"
                        },
                        "timeout": {
                            "type": "integer",
                            "description": "Timeout in milliseconds (default 30000)",
                            "default": 30000
                        }
                    },
                    "required": []
                }
            }
        },
        # Tab Management
        {
            "type": "function",
            "function": {
                "name": "browser_tab_new",
                "description": "Open a new browser tab.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "url": {
                            "type": "string",
                            "description": "Optional URL to open in new tab"
                        }
                    },
                    "required": []
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "browser_tab_close",
                "description": "Close the current browser tab.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "browser_tab_list",
                "description": "List all open browser tabs.",
                "parameters": {
                    "type": "object",
                    "properties": {},
                    "required": []
                }
            }
        },
        {
            "type": "function",
            "function": {
                "name": "browser_tab_select",
                "description": "Switch to a specific browser tab.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "index": {
                            "type": "integer",
                            "description": "Tab index (0-based)"
                        }
                    },
                    "required": ["index"]
                }
            }
        },
    ]
