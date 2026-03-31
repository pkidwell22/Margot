"""
Desktop Commander MCP Client
Handles local file operations and terminal commands via MCP protocol.
Python 3.9+ compatible implementation using subprocess stdio communication.
"""

import asyncio
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional, TextIO, cast

from app.mcp.redact import redact_tool_args
from app.services.desktop_config import (
    load_allowed_directories,
    load_writable_directories,
)
import subprocess

logger = logging.getLogger(__name__)
NO_ACCESS_SENTINEL = str(Path.home() / ".margot" / "no_access")
WRITE_GUARDED_TOOLS = {
    "write_file",
    "edit_block",
    "create_directory",
    "move_file",
    "write_pdf",
}
WRITE_PATH_KEYS = (
    "path",
    "source",
    "destination",
    "file_path",
    "filePath",
    "sourcePath",
    "source_path",
    "destinationPath",
    "destination_path",
    "targetPath",
    "target_path",
    "newPath",
    "new_path",
    "oldPath",
    "old_path",
    "outputPath",
    "output_path",
)


def _normalize_path(value: str) -> Path:
    return Path(value).expanduser().resolve(strict=False)


def _is_within_directory(path_value: str, directory: str) -> bool:
    try:
        normalized_path = _normalize_path(path_value)
        normalized_directory = _normalize_path(directory)
        normalized_path.relative_to(normalized_directory)
        return True
    except Exception:
        return False


def _extract_write_paths(arguments: Dict[str, Any]) -> List[str]:
    paths: List[str] = []
    seen = set()

    for key in WRITE_PATH_KEYS:
        value = arguments.get(key)
        if not isinstance(value, str):
            continue
        candidate = value.strip()
        if not candidate or candidate in seen:
            continue
        seen.add(candidate)
        paths.append(candidate)

    return paths


class DesktopCommanderClient:
    """Client for Desktop Commander MCP server using stdio transport"""

    def __init__(self):
        self.process: Optional[subprocess.Popen] = None
        self.available_tools: List[Dict[str, Any]] = []
        self.message_id = 0
        self._initialized = False
        self._allowed_directories: List[str] = []
        self._writable_directories: List[str] = []
        # Lock to serialize MCP requests (stdio can't handle concurrent access)
        self._request_lock = asyncio.Lock()

    async def _sync_allowed_directories(self):
        dirs = load_allowed_directories()
        writable_dirs = load_writable_directories()
        if (
            dirs == self._allowed_directories
            and writable_dirs == self._writable_directories
        ):
            return

        runtime_dirs = dirs or [NO_ACCESS_SENTINEL]

        response = await self._send_request(
            {
                "jsonrpc": "2.0",
                "id": self._next_id(),
                "method": "tools/call",
                "params": {
                    "name": "set_config_value",
                    "arguments": {
                        "key": "allowedDirectories",
                        "value": runtime_dirs,
                    },
                },
            }
        )

        if "error" in response:
            raise RuntimeError(
                response["error"].get("message", "Failed to sync allowed directories")
            )

        self._allowed_directories = dirs
        self._writable_directories = writable_dirs
        logger.info(
            "Synchronized Desktop Commander allowed directories: %s", runtime_dirs
        )

    def _enforce_write_access(self, tool_name: str, arguments: Dict[str, Any]):
        if tool_name not in WRITE_GUARDED_TOOLS:
            return

        write_paths = _extract_write_paths(arguments)
        if not write_paths:
            return

        if not self._writable_directories:
            raise PermissionError(
                "This folder is read only. Enable read/write access in Configuration before editing files here."
            )

        blocked_paths = [
            path
            for path in write_paths
            if not any(
                _is_within_directory(path, directory)
                for directory in self._writable_directories
            )
        ]
        if blocked_paths:
            raise PermissionError(
                "Write access is not allowed for: " + ", ".join(blocked_paths)
            )

    async def initialize(self):
        """Connect to Desktop Commander MCP server via stdio"""
        if self._initialized:
            return

        try:
            logger.info("Initializing Desktop Commander MCP client...")

            # Start Desktop Commander MCP server process
            self.process = subprocess.Popen(
                ["npx", "-y", "@wonderwhy-er/desktop-commander"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )

            # Initialize MCP session
            init_response = await self._send_request(
                {
                    "jsonrpc": "2.0",
                    "id": self._next_id(),
                    "method": "initialize",
                    "params": {
                        "protocolVersion": "2024-11-05",
                        "capabilities": {
                            "roots": {"listChanged": True},
                            "sampling": {},
                        },
                        "clientInfo": {"name": "margot-backend", "version": "1.0.0"},
                    },
                }
            )

            logger.info(f"MCP initialized: {init_response}")

            # Notify initialized
            await self._send_notification(
                {"jsonrpc": "2.0", "method": "notifications/initialized"}
            )

            # Discover available tools
            tools_response = await self._send_request(
                {
                    "jsonrpc": "2.0",
                    "id": self._next_id(),
                    "method": "tools/list",
                    "params": {},
                }
            )

            if "result" in tools_response and "tools" in tools_response["result"]:
                # Convert MCP tool format to OpenAI function calling format
                self.available_tools = [
                    {
                        "type": "function",
                        "function": {
                            "name": tool["name"],
                            "description": tool.get("description", ""),
                            "parameters": tool.get(
                                "inputSchema", {"type": "object", "properties": {}}
                            ),
                        },
                    }
                    for tool in tools_response["result"]["tools"]
                ]

                logger.info(
                    f"Discovered {len(self.available_tools)} Desktop Commander tools"
                )
                for tool in self.available_tools:
                    logger.info(f"  - {tool['function']['name']}")

            await self._sync_allowed_directories()

            self._initialized = True

        except FileNotFoundError:
            logger.error(
                "Desktop Commander not found. Make sure npx is installed and @studioskylab/desktopcommander-mcp-server is available."
            )
            raise RuntimeError("Desktop Commander MCP server not available")
        except Exception as e:
            logger.error(f"Failed to initialize Desktop Commander: {e}")
            raise

    def _next_id(self) -> int:
        """Get next message ID"""
        self.message_id += 1
        return self.message_id

    async def _send_request(self, message: Dict[str, Any]) -> Dict[str, Any]:
        """Send JSON-RPC request and wait for response"""
        if not self.process:
            raise RuntimeError("Desktop Commander client not initialized")
        if self.process.stdin is None or self.process.stdout is None:
            raise RuntimeError("Desktop Commander stdio pipes not available")
        stdin = cast(TextIO, self.process.stdin)
        stdout = cast(TextIO, self.process.stdout)

        # Send request
        request_line = json.dumps(message) + "\n"
        stdin.write(request_line)
        stdin.flush()

        logger.debug(f"Sent request: {message.get('method', 'unknown')}")

        # Read responses until we get a matching response (not a notification)
        request_id = message.get("id")
        max_attempts = 50  # Prevent infinite loop

        for _ in range(max_attempts):
            response_line = stdout.readline()
            if not response_line:
                raise RuntimeError("No response from Desktop Commander")

            response = json.loads(response_line)

            # Check if this is a notification (no id field) or a response
            if "method" in response:
                # This is a notification, log it and continue reading
                logger.debug(
                    f"Received notification: {response.get('method', 'unknown')}"
                )
                continue

            # Check if this response matches our request ID
            if "id" in response and response["id"] == request_id:
                logger.debug(f"Received response for request {request_id}")
                return response

        raise RuntimeError(f"No matching response received for request {request_id}")

    async def _send_notification(self, message: Dict[str, Any]):
        """Send JSON-RPC notification (no response expected)"""
        if not self.process:
            raise RuntimeError("Desktop Commander client not initialized")
        if self.process.stdin is None:
            raise RuntimeError("Desktop Commander stdin pipe not available")
        stdin = cast(TextIO, self.process.stdin)

        notification_line = json.dumps(message) + "\n"
        stdin.write(notification_line)
        stdin.flush()

        logger.debug(f"Sent notification: {message.get('method', 'unknown')}")

    async def call_tool(
        self, tool_name: str, arguments: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Execute a Desktop Commander tool"""
        if not self._initialized:
            await self.initialize()

        logger.info(
            f"Calling Desktop Commander tool: {tool_name} with args: {redact_tool_args(arguments)}"
        )

        try:
            # Use lock to serialize MCP requests (stdio can't handle concurrent access)
            async with self._request_lock:
                await self._sync_allowed_directories()
                self._enforce_write_access(tool_name, arguments)
                response = await self._send_request(
                    {
                        "jsonrpc": "2.0",
                        "id": self._next_id(),
                        "method": "tools/call",
                        "params": {"name": tool_name, "arguments": arguments},
                    }
                )

            if "error" in response:
                logger.error(f"Tool call error: {response['error']}")
                return {
                    "success": False,
                    "error": response["error"].get("message", "Unknown error"),
                    "tool_name": tool_name,
                }

            if "result" in response:
                result = response["result"]

                # Extract content from MCP response format
                content = ""
                if "content" in result:
                    for item in result["content"]:
                        if item.get("type") == "text":
                            content += item.get("text", "")
                        elif item.get("type") == "image":
                            content += f"[Image: {item.get('data', '')[:50]}...]"
                        elif item.get("type") == "resource":
                            content += f"[Resource: {item.get('resource', {})}]"

                return {
                    "success": True,
                    "content": content,
                    "tool_name": tool_name,
                    "is_error": result.get("isError", False),
                }

            return {
                "success": False,
                "error": "No result in response",
                "tool_name": tool_name,
            }

        except Exception as e:
            logger.error(f"Tool call exception: {e}")
            return {"success": False, "error": str(e), "tool_name": tool_name}

    def get_tools_for_llm(self) -> List[Dict[str, Any]]:
        """Get tool definitions formatted for LLM (OpenAI function calling format)"""
        return self.available_tools

    async def close(self):
        """Close the Desktop Commander connection"""
        if self.process:
            logger.info("Closing Desktop Commander client...")
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.process = None
            self._initialized = False


# Singleton instance
_desktop_commander_client: Optional[DesktopCommanderClient] = None


async def get_desktop_commander_client() -> DesktopCommanderClient:
    """Get or create Desktop Commander client singleton"""
    global _desktop_commander_client
    if _desktop_commander_client is None:
        _desktop_commander_client = DesktopCommanderClient()
        await _desktop_commander_client.initialize()
    return _desktop_commander_client


async def close_desktop_commander_client():
    """Close Desktop Commander client singleton"""
    global _desktop_commander_client
    if _desktop_commander_client is not None:
        await _desktop_commander_client.close()
        _desktop_commander_client = None
