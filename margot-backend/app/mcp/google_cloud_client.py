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

from app.mcp.redact import redact_tool_args

logger = logging.getLogger(__name__)

# Tool-to-connection-type mapping
TOOL_CONNECTION_MAPPING = {
    # Gmail tools → productivity connection
    "gmail_send_message": "productivity",
    "gmail_create_draft": "productivity",
    "gmail_reply_to_message": "productivity",
    "gmail_list_messages": "productivity",
    "gmail_search_messages": "productivity",
    "gmail_get_message": "productivity",
    "gmail_get_thread": "productivity",
    "gmail_list_threads": "productivity",
    "gmail_get_attachment": "productivity",
    "gmail_modify_labels": "productivity",
    "gmail_list_labels": "productivity",
    "gmail_mark_as_read": "productivity",
    "gmail_mark_as_unread": "productivity",
    "gmail_batch_delete": "productivity",
    "gmail_batch_archive": "productivity",

    # Drive tools → productivity connection
    "drive_search_files": "productivity",
    "drive_list_files_in_folder": "productivity",
    "drive_list_recent_files": "productivity",
    "drive_get_file_metadata": "productivity",
    "drive_read_file_content": "productivity",
    "drive_export_google_doc": "productivity",
    "drive_download_file": "productivity",
    "drive_upload_file": "productivity",
    "drive_list_folders": "productivity",
    "drive_create_folder": "productivity",

    # Sheets tools → productivity connection
    "sheets_get_values": "productivity",
    "sheets_get_multiple_ranges": "productivity",
    "sheets_get_metadata": "productivity",
    "sheets_update_values": "productivity",
    "sheets_append_values": "productivity",
    "sheets_batch_update": "productivity",
    "sheets_spreadsheet_batch_update": "productivity",
    "sheets_clear_range": "productivity",
    "sheets_copy_paste": "productivity",

    # Calendar tools → productivity connection
    "gcal_list_calendars": "productivity",
    "gcal_get_primary_calendar": "productivity",
    "gcal_list_events": "productivity",
    "gcal_get_event": "productivity",
    "gcal_search_events": "productivity",
    "gcal_create_event": "productivity",
    "gcal_quick_add": "productivity",
    "gcal_update_event": "productivity",
    "gcal_delete_event": "productivity",
    "gcal_create_recurring_event": "productivity",
    "gcal_list_recurring_instances": "productivity",
    "gcal_check_freebusy": "productivity",
    "gcal_find_available_slots": "productivity",

    # PageSpeed Insights tools → productivity connection
    "pagespeed_run_analysis": "productivity",
    "pagespeed_compare_mobile_desktop": "productivity",

    # GA4 Account & Property tools → marketing connection
    "get_account_summaries": "marketing",
    "get_property_details": "marketing",
    "find_ga4_property": "marketing",
    "list_ga4_properties": "marketing",

    # GA4 Data Streams → marketing connection
    "list_data_streams": "marketing",
    "get_data_stream": "marketing",

    # GA4 Google Ads → marketing connection
    "list_google_ads_links": "marketing",
    "find_google_ads_link": "marketing",

    # GA4 Custom Dimensions & Metrics → marketing connection
    "get_custom_dimensions_and_metrics": "marketing",
    "list_custom_dimensions": "marketing",
    "list_custom_metrics": "marketing",
    "get_custom_dimension": "marketing",
    "get_custom_metric": "marketing",

    # GA4 Conversions & Key Events → marketing connection
    "list_conversion_events": "marketing",
    "get_conversion_event": "marketing",
    "list_key_events": "marketing",
    "get_key_event": "marketing",

    # GA4 Measurement Protocol → marketing connection
    "list_measurement_protocol_secrets": "marketing",
    "get_measurement_protocol_secret": "marketing",

    # GA4 Reporting → marketing connection
    "run_report": "marketing",
    "run_ga4_report": "marketing",
    "run_realtime_report": "marketing",
    "get_ga4_top_pages": "marketing",

    # GSC tools → marketing connection
    "query_gsc_analytics": "marketing",
    "gsc_search_analytics_query": "marketing",
    "gsc_sitemaps_list": "marketing",
    "list_gsc_sites": "marketing",
    "get_gsc_top_queries": "marketing",
    "find_gsc_site": "marketing",

    # GMC tools → marketing connection
    "gmc_products_list": "marketing",
    "gmc_products_get": "marketing",
    "gmc_accounts_list": "marketing",
    "gmc_accounts_get": "marketing",
    "gmc_accounts_issues_list": "marketing",
    "find_gmc_account": "marketing",

    # Helper → marketing connection
    "summary": "marketing",
}


class GoogleCloudMCPClient:
    """Client for custom Google Cloud MCP server (Python subprocess)"""

    def __init__(self):
        self.process: Optional[asyncio.subprocess.Process] = None
        self.stdin = None
        self.stdout = None
        self.available_tools: List[Dict] = []
        self.initialized = False
        self.request_id = 0
        # Lock to serialize MCP requests (stdio can't handle concurrent access)
        self._request_lock = asyncio.Lock()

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
                env=env,
                limit=10*1024*1024  # 10MB buffer limit for large GA4 responses (monthly reports can be 2-5MB)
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
                timeout=90.0  # Increased timeout for PageSpeed Insights (Lighthouse analysis can take 60+ seconds)
            )

            if not line:
                return None

            # Debug: Log raw output size (not full content for large responses)
            raw_output = line.decode().strip()
            if len(raw_output) > 1000:
                logger.debug(f"[MCP Server stdout]: Received {len(raw_output)} byte response")
            else:
                logger.debug(f"[MCP Server stdout]: {raw_output}")

            return json.loads(raw_output)

        except asyncio.TimeoutError:
            logger.error("Timeout reading from MCP server (90s limit)")
            return None
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON from MCP server: {e}")
            raw_preview = line.decode()[:500] + "..." if len(line.decode()) > 500 else line.decode()
            logger.error(f"Raw output (first 500 chars): {raw_preview}")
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

        # Auto-select connection based on tool type
        await self._auto_select_connection(tool_name, arguments)

        logger.info(f"Calling Google Cloud tool: {tool_name}")
        logger.info(f"Arguments: {json.dumps(redact_tool_args(arguments), indent=2)}")

        # Use lock to serialize MCP requests (stdio can't handle concurrent access)
        async with self._request_lock:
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

    async def _auto_select_connection(self, tool_name: str, arguments: Dict):
        """
        Automatically select the appropriate connection based on tool type.
        Modifies arguments dict in-place to add connection_id if needed.
        """
        # Skip if user explicitly provided a connection_id
        if "connection_id" in arguments:
            logger.info(f"Using user-specified connection_id: {arguments['connection_id']}")
            return

        # Check if this tool requires a specific connection type
        required_connection_type = TOOL_CONNECTION_MAPPING.get(tool_name)
        if not required_connection_type:
            logger.debug(f"Tool {tool_name} has no specific connection type mapping, will use default")
            return

        # Get user_id from arguments or use default
        user_id = arguments.get("user_id", "default-user")

        try:
            # Import here to avoid circular dependency
            from app.database import get_db
            from app.services.google_cloud.connection_manager import get_connection_manager

            # Get database session
            async for db in get_db():
                connection_manager = get_connection_manager()

                # Get all connections for this user
                connections = await connection_manager.list_connections(db, user_id, active_only=True)

                # Find connection matching required type
                matching_connection = None
                for conn in connections:
                    if conn["connection_type"] == required_connection_type:
                        matching_connection = conn
                        break

                if matching_connection:
                    arguments["connection_id"] = str(matching_connection["id"])
                    logger.info(
                        f"Auto-selected {required_connection_type} connection: "
                        f"{matching_connection['name']} ({matching_connection['google_email']})"
                    )
                else:
                    logger.warning(
                        f"No {required_connection_type} connection found for user {user_id}. "
                        f"Tool {tool_name} may fail due to insufficient scopes."
                    )

                break  # Exit after first iteration

        except Exception as e:
            logger.error(f"Failed to auto-select connection: {e}")
            # Continue without connection_id - will use default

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
