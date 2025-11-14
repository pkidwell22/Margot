# Backend-028a: Manual JSON-RPC Google Cloud MCP Server (No FastMCP)

**Status:** READY  
**Priority:** HIGH  
**Estimated Time:** 1-2 hours  
**Dependencies:** Backend-026 (OAuth implemented)

## Context

Backend-028 attempted to use FastMCP 2.0, but hit a blocker:
- ❌ FastMCP requires Python 3.10+
- ✅ Your Python: 3.9
- ❌ Upgrading Python would take 30-60 minutes

**Solution:** Implement the MCP protocol manually. It's just JSON-RPC 2.0 over stdin/stdout - simpler than it sounds!

## What This Fixes

**Current State:**
```
User: "Show me my GA4 revenue"
  ↓
Meta-router: Selects GOOGLE_CLOUD ✅
  ↓
Google Cloud MCP: Fails to start ❌
  ↓
Tools loaded: 0 ❌
  ↓
Margot: Hallucinates $64,387.42 ❌ (actual: $89,787.16)
```

**After This:**
```
User: "Show me my GA4 revenue"
  ↓
Meta-router: Selects GOOGLE_CLOUD ✅
  ↓
Google Cloud MCP: Starts successfully ✅
  ↓
Tools loaded: 6 ✅
  ↓
Margot: Returns $89,787.16 (real data!) ✅
```

## Architecture

The MCP protocol is surprisingly simple:

```
Request (from client):
{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}

Response (from server):
{"jsonrpc": "2.0", "id": 1, "result": {"tools": [...]}}

Request (tool call):
{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "run_ga4_report", "arguments": {...}}}

Response (tool result):
{"jsonrpc": "2.0", "id": 2, "result": {"content": [{"type": "text", "text": "..."}]}}
```

All communication happens over:
- **stdin** (client → server requests)
- **stdout** (server → client responses)
- **stderr** (server logs for debugging)

## Implementation Steps

### 1. Create Manual JSON-RPC Google Cloud MCP Server

**File:** `/app/mcp/google_cloud_mcp_server.py`

```python
#!/usr/bin/env python3
"""
Google Cloud MCP Server - Manual JSON-RPC Implementation
No FastMCP dependency - works with Python 3.9+
"""

import sys
import json
import logging
from typing import Dict, List, Any, Optional
from datetime import datetime
import keyring

# Google API imports
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    RunReportRequest,
    DateRange,
    Dimension,
    Metric,
)
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

# Configure logging to stderr (not stdout!)
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] [MCP-Server] %(levelname)s - %(message)s',
    stream=sys.stderr  # CRITICAL: Don't pollute stdout with logs
)
logger = logging.getLogger(__name__)


class GoogleCloudMCPServer:
    """Manual JSON-RPC implementation of MCP protocol"""
    
    def __init__(self):
        self.request_id = 0
        self.credentials: Optional[Credentials] = None
        self.ga_client: Optional[BetaAnalyticsDataClient] = None
        self.gsc_service = None
        
        # Load credentials from Keychain
        self._load_credentials()
    
    def _load_credentials(self):
        """Load OAuth credentials from macOS Keychain"""
        try:
            refresh_token = keyring.get_password("margot-google-oauth", "refresh_token")
            if not refresh_token:
                logger.error("No OAuth token found in Keychain")
                sys.exit(1)
            
            # Reconstruct credentials
            client_id = os.getenv("GOOGLE_CLIENT_ID")
            client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
            
            self.credentials = Credentials(
                None,  # No access token yet
                refresh_token=refresh_token,
                token_uri="https://oauth2.googleapis.com/token",
                client_id=client_id,
                client_secret=client_secret,
            )
            
            # Refresh access token
            self.credentials.refresh(Request())
            logger.info("✅ OAuth credentials loaded and refreshed")
            
            # Initialize API clients
            self.ga_client = BetaAnalyticsDataClient(credentials=self.credentials)
            self.gsc_service = build('searchconsole', 'v1', credentials=self.credentials)
            logger.info("✅ Google API clients initialized")
            
        except Exception as e:
            logger.error(f"Failed to load credentials: {e}")
            sys.exit(1)
    
    def list_tools(self) -> List[Dict[str, Any]]:
        """Return list of available tools"""
        return [
            {
                "name": "run_ga4_report",
                "description": "Run a custom Google Analytics 4 report with specified dimensions and metrics",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "property_id": {
                            "type": "string",
                            "description": "GA4 property ID (e.g., '341922028')"
                        },
                        "start_date": {
                            "type": "string",
                            "description": "Start date in YYYY-MM-DD format (e.g., '2025-10-25')"
                        },
                        "end_date": {
                            "type": "string",
                            "description": "End date in YYYY-MM-DD format (e.g., '2025-11-12')"
                        },
                        "metrics": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of metrics (e.g., ['totalRevenue', 'ecommercePurchases'])"
                        },
                        "dimensions": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "List of dimensions (e.g., ['sessionDefaultChannelGroup'])",
                            "default": []
                        }
                    },
                    "required": ["property_id", "start_date", "end_date", "metrics"]
                }
            },
            {
                "name": "list_ga4_properties",
                "description": "List all accessible Google Analytics 4 properties",
                "inputSchema": {
                    "type": "object",
                    "properties": {}
                }
            },
            {
                "name": "get_ga4_top_pages",
                "description": "Get top pages by pageviews for a GA4 property",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "property_id": {"type": "string"},
                        "start_date": {"type": "string"},
                        "end_date": {"type": "string"},
                        "limit": {"type": "integer", "default": 10}
                    },
                    "required": ["property_id", "start_date", "end_date"]
                }
            },
            {
                "name": "query_gsc_analytics",
                "description": "Query Google Search Console analytics data",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "site_url": {"type": "string", "description": "Site URL (e.g., 'https://www.gatedepot.com/')"},
                        "start_date": {"type": "string"},
                        "end_date": {"type": "string"},
                        "dimensions": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "Dimensions like 'query', 'page', 'country', 'device'"
                        },
                        "limit": {"type": "integer", "default": 100}
                    },
                    "required": ["site_url", "start_date", "end_date"]
                }
            },
            {
                "name": "list_gsc_sites",
                "description": "List all verified Google Search Console sites",
                "inputSchema": {
                    "type": "object",
                    "properties": {}
                }
            },
            {
                "name": "get_gsc_top_queries",
                "description": "Get top search queries from Google Search Console",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "site_url": {"type": "string"},
                        "start_date": {"type": "string"},
                        "end_date": {"type": "string"},
                        "limit": {"type": "integer", "default": 100}
                    },
                    "required": ["site_url", "start_date", "end_date"]
                }
            }
        ]
    
    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool and return results"""
        try:
            if name == "run_ga4_report":
                return self._run_ga4_report(**arguments)
            elif name == "list_ga4_properties":
                return self._list_ga4_properties()
            elif name == "get_ga4_top_pages":
                return self._get_ga4_top_pages(**arguments)
            elif name == "query_gsc_analytics":
                return self._query_gsc_analytics(**arguments)
            elif name == "list_gsc_sites":
                return self._list_gsc_sites()
            elif name == "get_gsc_top_queries":
                return self._get_gsc_top_queries(**arguments)
            else:
                return {"error": f"Unknown tool: {name}"}
        except Exception as e:
            logger.error(f"Tool execution error [{name}]: {e}")
            return {"error": str(e)}
    
    def _run_ga4_report(self, property_id: str, start_date: str, end_date: str,
                       metrics: List[str], dimensions: List[str] = None) -> Dict[str, Any]:
        """Run custom GA4 report"""
        try:
            request = RunReportRequest(
                property=f"properties/{property_id}",
                date_ranges=[DateRange(start_date=start_date, end_date=end_date)],
                metrics=[Metric(name=m) for m in metrics],
                dimensions=[Dimension(name=d) for d in (dimensions or [])]
            )
            
            response = self.ga_client.run_report(request)
            
            # Format results
            results = []
            for row in response.rows:
                result = {}
                if dimensions:
                    result["dimensions"] = {
                        d: v.value for d, v in zip(dimensions, row.dimension_values)
                    }
                result["metrics"] = {
                    m: v.value for m, v in zip(metrics, row.metric_values)
                }
                results.append(result)
            
            return {
                "success": True,
                "property_id": property_id,
                "date_range": f"{start_date} to {end_date}",
                "row_count": len(results),
                "results": results
            }
        except Exception as e:
            logger.error(f"GA4 report error: {e}")
            return {"success": False, "error": str(e)}
    
    def _list_ga4_properties(self) -> Dict[str, Any]:
        """List all GA4 properties"""
        try:
            admin_service = build('analyticsadmin', 'v1beta', credentials=self.credentials)
            accounts = admin_service.accounts().list().execute()
            
            properties = []
            for account in accounts.get('accounts', []):
                props = admin_service.properties().list(
                    filter=f"parent:{account['name']}"
                ).execute()
                
                for prop in props.get('properties', []):
                    properties.append({
                        "property_id": prop['name'].split('/')[-1],
                        "display_name": prop.get('displayName'),
                        "account_name": account.get('displayName'),
                    })
            
            return {
                "success": True,
                "count": len(properties),
                "properties": properties
            }
        except Exception as e:
            logger.error(f"List properties error: {e}")
            return {"success": False, "error": str(e)}
    
    def _get_ga4_top_pages(self, property_id: str, start_date: str,
                          end_date: str, limit: int = 10) -> Dict[str, Any]:
        """Get top pages by pageviews"""
        return self._run_ga4_report(
            property_id=property_id,
            start_date=start_date,
            end_date=end_date,
            metrics=["screenPageViews", "activeUsers", "sessions"],
            dimensions=["pagePath"]
        )
    
    def _query_gsc_analytics(self, site_url: str, start_date: str,
                            end_date: str, dimensions: List[str] = None,
                            limit: int = 100) -> Dict[str, Any]:
        """Query GSC analytics"""
        try:
            request_body = {
                'startDate': start_date,
                'endDate': end_date,
                'dimensions': dimensions or ['query'],
                'rowLimit': limit
            }
            
            response = self.gsc_service.searchanalytics().query(
                siteUrl=site_url,
                body=request_body
            ).execute()
            
            return {
                "success": True,
                "site_url": site_url,
                "date_range": f"{start_date} to {end_date}",
                "rows": response.get('rows', [])
            }
        except Exception as e:
            logger.error(f"GSC query error: {e}")
            return {"success": False, "error": str(e)}
    
    def _list_gsc_sites(self) -> Dict[str, Any]:
        """List all GSC sites"""
        try:
            response = self.gsc_service.sites().list().execute()
            sites = response.get('siteEntry', [])
            
            return {
                "success": True,
                "count": len(sites),
                "sites": [{"url": s['siteUrl'], "permission": s['permissionLevel']} for s in sites]
            }
        except Exception as e:
            logger.error(f"List sites error: {e}")
            return {"success": False, "error": str(e)}
    
    def _get_gsc_top_queries(self, site_url: str, start_date: str,
                            end_date: str, limit: int = 100) -> Dict[str, Any]:
        """Get top search queries"""
        return self._query_gsc_analytics(
            site_url=site_url,
            start_date=start_date,
            end_date=end_date,
            dimensions=['query'],
            limit=limit
        )
    
    def handle_request(self, request: Dict[str, Any]) -> Dict[str, Any]:
        """Handle a JSON-RPC request"""
        method = request.get("method")
        params = request.get("params", {})
        request_id = request.get("id")
        
        logger.info(f"Handling request: {method}")
        
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {
                        "name": "google-cloud-mcp",
                        "version": "1.0.0"
                    },
                    "capabilities": {
                        "tools": {}
                    }
                }
            }
        
        elif method == "tools/list":
            tools = self.list_tools()
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "tools": tools
                }
            }
        
        elif method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments", {})
            result = self.call_tool(tool_name, arguments)
            
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result, indent=2)
                        }
                    ]
                }
            }
        
        else:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32601,
                    "message": f"Method not found: {method}"
                }
            }
    
    def run(self):
        """Main server loop - read from stdin, write to stdout"""
        logger.info("🚀 Google Cloud MCP Server starting...")
        logger.info(f"✅ Credentials loaded: {bool(self.credentials)}")
        logger.info(f"✅ GA4 client: {bool(self.ga_client)}")
        logger.info(f"✅ GSC service: {bool(self.gsc_service)}")
        logger.info("📡 Listening for JSON-RPC requests on stdin...")
        
        try:
            while True:
                # Read line from stdin
                line = sys.stdin.readline()
                if not line:
                    logger.info("EOF received, shutting down")
                    break
                
                line = line.strip()
                if not line:
                    continue
                
                try:
                    # Parse JSON-RPC request
                    request = json.loads(line)
                    
                    # Handle request
                    response = self.handle_request(request)
                    
                    # Write JSON-RPC response to stdout
                    sys.stdout.write(json.dumps(response) + "\n")
                    sys.stdout.flush()
                    
                except json.JSONDecodeError as e:
                    logger.error(f"Invalid JSON: {e}")
                    error_response = {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {
                            "code": -32700,
                            "message": "Parse error"
                        }
                    }
                    sys.stdout.write(json.dumps(error_response) + "\n")
                    sys.stdout.flush()
                    
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received, shutting down")
        except Exception as e:
            logger.error(f"Fatal error: {e}", exc_info=True)
            sys.exit(1)


if __name__ == "__main__":
    import os
    server = GoogleCloudMCPServer()
    server.run()
```

### 2. Update Google Cloud MCP Client

**File:** `/app/mcp/google_cloud_client.py`

```python
"""Google Cloud MCP Client - Manages subprocess communication"""

import asyncio
import json
import logging
import sys
import os
from pathlib import Path
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)


class GoogleCloudMCPClient:
    """Client for Google Cloud MCP Server using stdio transport"""
    
    def __init__(self):
        self.process: Optional[asyncio.subprocess.Process] = None
        self.request_id = 0
        self.tools: List[Dict[str, Any]] = []
        self.initialized = False
    
    async def start(self) -> bool:
        """Start the MCP server as a subprocess"""
        try:
            # Get path to server script
            server_path = Path(__file__).parent / "google_cloud_mcp_server.py"
            
            if not server_path.exists():
                logger.error(f"Server script not found: {server_path}")
                return False
            
            # Start subprocess
            logger.info(f"Starting Google Cloud MCP server: {server_path}")
            self.process = await asyncio.create_subprocess_exec(
                sys.executable,  # Use same Python interpreter
                str(server_path),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=os.environ.copy()  # Pass environment vars
            )
            
            # Read stderr in background (for server logs)
            asyncio.create_task(self._log_stderr())
            
            # Initialize server
            init_response = await self._send_request("initialize", {
                "protocolVersion": "2024-11-05",
                "clientInfo": {
                    "name": "margot-backend",
                    "version": "1.0.0"
                }
            })
            
            if "result" not in init_response:
                logger.error(f"Initialization failed: {init_response}")
                return False
            
            # List available tools
            tools_response = await self._send_request("tools/list", {})
            
            if "result" in tools_response:
                self.tools = tools_response["result"].get("tools", [])
                logger.info(f"✅ Google Cloud MCP initialized ({len(self.tools)} tools)")
                for tool in self.tools:
                    logger.info(f"  - {tool['name']}")
                self.initialized = True
                return True
            else:
                logger.error(f"Failed to list tools: {tools_response}")
                return False
                
        except Exception as e:
            logger.error(f"Failed to start Google Cloud MCP: {e}", exc_info=True)
            return False
    
    async def _log_stderr(self):
        """Log stderr output from server (for debugging)"""
        if not self.process or not self.process.stderr:
            return
        
        while True:
            try:
                line = await self.process.stderr.readline()
                if not line:
                    break
                logger.debug(f"[MCP-Server] {line.decode().strip()}")
            except Exception as e:
                logger.error(f"Error reading stderr: {e}")
                break
    
    async def _send_request(self, method: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """Send JSON-RPC request to server"""
        if not self.process or not self.process.stdin or not self.process.stdout:
            raise RuntimeError("Server not started")
        
        self.request_id += 1
        request = {
            "jsonrpc": "2.0",
            "id": self.request_id,
            "method": method,
            "params": params
        }
        
        # Send request
        request_json = json.dumps(request) + "\n"
        self.process.stdin.write(request_json.encode())
        await self.process.stdin.drain()
        
        # Read response
        response_line = await self.process.stdout.readline()
        response = json.loads(response_line.decode())
        
        return response
    
    async def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Call a tool on the MCP server"""
        if not self.initialized:
            raise RuntimeError("Client not initialized")
        
        response = await self._send_request("tools/call", {
            "name": name,
            "arguments": arguments
        })
        
        if "result" in response:
            # Extract text content from MCP response
            content = response["result"].get("content", [])
            if content and content[0].get("type") == "text":
                result_text = content[0].get("text", "")
                return json.loads(result_text)
            return response["result"]
        else:
            error = response.get("error", {})
            raise RuntimeError(f"Tool call failed: {error.get('message', 'Unknown error')}")
    
    def get_tools_for_llm(self) -> List[Dict[str, Any]]:
        """Format tools for LLM consumption"""
        return [
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool["inputSchema"]
                }
            }
            for tool in self.tools
        ]
    
    async def stop(self):
        """Stop the MCP server"""
        if self.process:
            self.process.terminate()
            await self.process.wait()
            logger.info("Google Cloud MCP server stopped")


# Singleton instance
_client: Optional[GoogleCloudMCPClient] = None


async def get_google_cloud_client() -> GoogleCloudMCPClient:
    """Get or create the Google Cloud MCP client"""
    global _client
    
    if _client is None:
        _client = GoogleCloudMCPClient()
        success = await _client.start()
        if not success:
            raise RuntimeError("Failed to start Google Cloud MCP client")
    
    return _client
```

### 3. Update Requirements (Remove FastMCP)

**File:** `/requirements.txt`

```txt
# Core dependencies
fastapi==0.109.0
uvicorn[standard]==0.27.0
openai==1.10.0
python-dotenv==1.0.0
pydantic==2.5.0
pydantic-settings==2.1.0
httpx==0.27.0
tenacity==8.2.3
python-dateutil==2.9.0
aiohttp==3.9.1
keyring==24.3.0

# Google API dependencies (NO FastMCP!)
google-auth==2.29.0
google-auth-oauthlib==1.2.0
google-api-python-client==2.122.0
```

## Testing Steps

### 1. Test Server Standalone
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend

# Test server directly
python3 -m app.mcp.google_cloud_mcp_server

# You should see:
# 🚀 Google Cloud MCP Server starting...
# ✅ Credentials loaded: True
# ✅ GA4 client: True
# ✅ GSC service: True
# 📡 Listening for JSON-RPC requests on stdin...

# Test with manual JSON-RPC (Ctrl+C to exit):
{"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
```

### 2. Install Dependencies
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
source venv/bin/activate
pip install google-auth==2.29.0 google-auth-oauthlib==1.2.0 google-api-python-client==2.122.0
```

### 3. Restart Backend
```bash
python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Expected logs:**
```
[MCP] Initializing MCP clients...
[MCP] Desktop Commander initialized (25 tools)
[MCP] GitHub MCP initialized (26 tools)
[MCP] Google Cloud initialized (6 tools)
  - run_ga4_report
  - list_ga4_properties
  - get_ga4_top_pages
  - query_gsc_analytics
  - list_gsc_sites
  - get_gsc_top_queries
```

### 4. Test with Margot

```
User: "Show me revenue for GA4 property 341922028 from October 25 to November 12"

Expected: $89,787.16 (REAL data, not hallucinated)
```

## Success Criteria

✅ Google Cloud MCP server starts without errors  
✅ 6 tools loaded successfully  
✅ Margot uses REAL data from Google APIs  
✅ No more hallucinations  
✅ Meta-router correctly selects GOOGLE_CLOUD  
✅ Tools execute and return actual results  

## Dependencies Installed

```bash
google-auth==2.29.0              # OAuth credential handling
google-auth-oauthlib==1.2.0      # OAuth flow helpers
google-api-python-client==2.122.0 # Google API client libraries
```

**Total size:** ~5 MB (much smaller than FastMCP + dependencies)

## Notes

- **No FastMCP required:** Manual JSON-RPC implementation
- **Python 3.9 compatible:** Works with your existing environment
- **Same pattern as Desktop Commander:** Proven subprocess architecture
- **Simple protocol:** JSON-RPC over stdin/stdout
- **Full OAuth support:** Loads tokens from Keychain
- **Real API calls:** No mock data, no hallucinations

## Implementation Checklist

1. [ ] Create `google_cloud_mcp_server.py` with manual JSON-RPC
2. [ ] Update `google_cloud_client.py` to match
3. [ ] Remove FastMCP from requirements.txt
4. [ ] Install Google API dependencies
5. [ ] Test server standalone
6. [ ] Test integration with backend
7. [ ] Verify Margot uses real data
8. [ ] Verify no hallucinations

Estimated time: **1-2 hours**
