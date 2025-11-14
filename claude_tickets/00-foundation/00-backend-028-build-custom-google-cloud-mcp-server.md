# Backend-028: Build Custom Google Cloud MCP Server with FastMCP

## Status
- **Status**: Ready for Implementation
- **Priority**: **CRITICAL** - Fixes Google Cloud integration
- **Estimated Time**: 2-3 hours
- **Assignee**: Claude Code
- **Depends On**: Backend-026a (OAuth fix)
- **Replaces**: Backend-026 client implementation (incorrect approach)

## Problem

Claude Code implemented Backend-026 incorrectly by trying to connect to a **non-existent npm package**:

```python
# What Claude Code did (WRONG):
npx_path, '-y', '@modelcontextprotocol/server-google-cloud'  # ❌ 404 Not Found
```

**Error in logs:**
```
[ERROR] Failed to initialize Google Cloud MCP: No response from server
npm error 404 '@modelcontextprotocol/server-google-cloud@*' is not in this registry
```

**Result:**
- Meta-router selects GOOGLE_CLOUD ✅
- 0 tools loaded ❌
- LLM hallucinates fake data ❌

## Solution

Implement Backend-026's **original plan**: Build a **custom FastMCP server in Python** that makes direct Google API calls using OAuth tokens.

### Architecture

```
User Query: "Show me my GA4 revenue"
  ↓
Margot Backend (FastAPI)
  ↓
Chat Router selects GOOGLE_CLOUD
  ↓
Google Cloud MCP Client (Python subprocess manager)
  ↓
Custom FastMCP Server (Python subprocess)
  ├─ Loads OAuth tokens from Keychain
  ├─ Exposes GA4/GSC/GMC tools
  └─ Makes direct API calls to Google
  ↓
Returns real data to Margot
```

## Technical Implementation

### 1. Create Custom FastMCP Server

**File**: `/app/mcp/google_cloud_mcp_server.py`

```python
"""
Custom Google Cloud MCP Server

Makes direct API calls to Google services using OAuth credentials.
Built with FastMCP for easy integration with Margot.
"""

import logging
import sys
from typing import Dict, List
from datetime import datetime
from fastmcp import FastMCP
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
import keyring

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr  # MCP uses stdout for protocol
)
logger = logging.getLogger(__name__)

# Initialize FastMCP server
mcp = FastMCP("Google Cloud")

# OAuth configuration
KEYCHAIN_SERVICE = "margot-google-oauth"
CLIENT_ID = None
CLIENT_SECRET = None
TOKEN_URI = "https://oauth2.googleapis.com/token"
SCOPES = [
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/webmasters.readonly",
    "https://www.googleapis.com/auth/content",
]


def load_credentials() -> Credentials:
    """Load OAuth credentials from macOS Keychain"""
    try:
        # Load refresh token from keychain
        refresh_token = keyring.get_password(KEYCHAIN_SERVICE, "refresh_token")
        
        if not refresh_token:
            raise RuntimeError("Not authenticated. No refresh token found.")
        
        # Load client credentials from environment or keychain
        import json
        import os
        
        # Try to load from client secret file
        client_secret_path = os.getenv("GOOGLE_CLIENT_SECRET_PATH", "./secrets/google-client-secret.json")
        
        with open(client_secret_path, 'r') as f:
            client_config = json.load(f)
            client_id = client_config["installed"]["client_id"]
            client_secret = client_config["installed"]["client_secret"]
        
        # Create credentials object
        credentials = Credentials(
            token=None,  # Will be refreshed
            refresh_token=refresh_token,
            token_uri=TOKEN_URI,
            client_id=client_id,
            client_secret=client_secret,
            scopes=SCOPES
        )
        
        # Refresh to get access token
        from google.auth.transport.requests import Request
        credentials.refresh(Request())
        
        logger.info("OAuth credentials loaded and refreshed successfully")
        return credentials
        
    except Exception as e:
        logger.error(f"Failed to load credentials: {e}")
        raise


# ============================================================================
# GA4 Tools
# ============================================================================

@mcp.tool()
async def run_ga4_report(
    property_id: str,
    start_date: str,
    end_date: str,
    dimensions: List[str],
    metrics: List[str]
) -> Dict:
    """
    Run a Google Analytics 4 report.
    
    Args:
        property_id: GA4 property ID (e.g., "341922028")
        start_date: Start date in YYYY-MM-DD format
        end_date: End date in YYYY-MM-DD format
        dimensions: List of dimension names (e.g., ["date", "country", "sessionDefaultChannelGroup"])
        metrics: List of metric names (e.g., ["totalRevenue", "ecommercePurchases", "activeUsers"])
    
    Common dimensions:
        - date, country, city, region
        - sessionDefaultChannelGroup, sessionSource, sessionMedium, sessionCampaignName
        - deviceCategory, browser, operatingSystem
        - pagePath, pageTitle
        - eventName
    
    Common metrics:
        - totalRevenue, ecommercePurchases, purchaseRevenue
        - activeUsers, newUsers, sessions, screenPageViews
        - averageSessionDuration, bounceRate
        - conversions, eventCount
    
    Returns:
        Report data with rows and metadata
    """
    try:
        credentials = load_credentials()
        
        # Build GA4 API client
        analytics = build('analyticsdata', 'v1beta', credentials=credentials)
        
        # Construct request
        request_body = {
            "dateRanges": [{"startDate": start_date, "endDate": end_date}],
            "dimensions": [{"name": dim} for dim in dimensions],
            "metrics": [{"name": metric} for metric in metrics],
        }
        
        # Execute request
        response = analytics.properties().runReport(
            property=f"properties/{property_id}",
            body=request_body
        ).execute()
        
        logger.info(f"GA4 report executed: {len(response.get('rows', []))} rows")
        
        return {
            "success": True,
            "data": response,
            "row_count": len(response.get('rows', []))
        }
        
    except Exception as e:
        logger.error(f"GA4 report failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@mcp.tool()
async def list_ga4_properties() -> Dict:
    """
    List all accessible GA4 properties.
    
    Returns:
        List of properties with IDs and display names
    """
    try:
        credentials = load_credentials()
        
        # Build GA4 Admin API client
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)
        
        # List account summaries
        response = admin.accountSummaries().list().execute()
        
        properties = []
        for account in response.get('accountSummaries', []):
            for prop in account.get('propertySummaries', []):
                properties.append({
                    "property_id": prop['property'].split('/')[-1],
                    "display_name": prop['displayName'],
                    "account": account.get('displayName', '')
                })
        
        logger.info(f"Found {len(properties)} GA4 properties")
        
        return {
            "success": True,
            "properties": properties,
            "count": len(properties)
        }
        
    except Exception as e:
        logger.error(f"List properties failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@mcp.tool()
async def get_ga4_top_pages(
    property_id: str,
    start_date: str,
    end_date: str,
    limit: int = 10
) -> Dict:
    """
    Get top-performing pages from GA4.
    
    Args:
        property_id: GA4 property ID
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        limit: Maximum number of pages to return (default: 10)
    
    Returns:
        Top pages with views and engagement metrics
    """
    try:
        credentials = load_credentials()
        
        analytics = build('analyticsdata', 'v1beta', credentials=credentials)
        
        request_body = {
            "dateRanges": [{"startDate": start_date, "endDate": end_date}],
            "dimensions": [{"name": "pagePath"}],
            "metrics": [
                {"name": "screenPageViews"},
                {"name": "sessions"},
                {"name": "activeUsers"}
            ],
            "orderBys": [{"metric": {"metricName": "screenPageViews"}, "desc": True}],
            "limit": limit
        }
        
        response = analytics.properties().runReport(
            property=f"properties/{property_id}",
            body=request_body
        ).execute()
        
        pages = []
        for row in response.get('rows', []):
            pages.append({
                "page": row['dimensionValues'][0]['value'],
                "views": row['metricValues'][0]['value'],
                "sessions": row['metricValues'][1]['value'],
                "users": row['metricValues'][2]['value']
            })
        
        return {
            "success": True,
            "pages": pages,
            "count": len(pages)
        }
        
    except Exception as e:
        logger.error(f"Get top pages failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


# ============================================================================
# GSC Tools
# ============================================================================

@mcp.tool()
async def query_gsc_analytics(
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: List[str] = None
) -> Dict:
    """
    Query Google Search Console analytics.
    
    Args:
        site_url: Site URL (e.g., "https://www.gatedepot.com/" or "sc-domain:gatedepot.com")
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        dimensions: Dimensions to group by (default: ["query"])
                   Options: query, page, country, device, searchAppearance
    
    Returns:
        Search performance data with clicks, impressions, CTR, position
    """
    try:
        credentials = load_credentials()
        
        searchconsole = build('searchconsole', 'v1', credentials=credentials)
        
        if dimensions is None:
            dimensions = ["query"]
        
        request_body = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": dimensions,
            "rowLimit": 1000
        }
        
        response = searchconsole.searchanalytics().query(
            siteUrl=site_url,
            body=request_body
        ).execute()
        
        logger.info(f"GSC query executed: {len(response.get('rows', []))} rows")
        
        return {
            "success": True,
            "data": response.get('rows', []),
            "row_count": len(response.get('rows', []))
        }
        
    except Exception as e:
        logger.error(f"GSC query failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@mcp.tool()
async def list_gsc_sites() -> Dict:
    """
    List all verified GSC sites.
    
    Returns:
        List of sites with URLs and permission levels
    """
    try:
        credentials = load_credentials()
        
        searchconsole = build('searchconsole', 'v1', credentials=credentials)
        
        response = searchconsole.sites().list().execute()
        
        sites = response.get('siteEntry', [])
        
        logger.info(f"Found {len(sites)} GSC sites")
        
        return {
            "success": True,
            "sites": sites,
            "count": len(sites)
        }
        
    except Exception as e:
        logger.error(f"List GSC sites failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


@mcp.tool()
async def get_gsc_top_queries(
    site_url: str,
    start_date: str,
    end_date: str,
    limit: int = 10
) -> Dict:
    """
    Get top search queries from GSC.
    
    Args:
        site_url: Site URL
        start_date: Start date (YYYY-MM-DD)
        end_date: End date (YYYY-MM-DD)
        limit: Maximum number of queries (default: 10)
    
    Returns:
        Top queries with clicks, impressions, CTR, position
    """
    try:
        credentials = load_credentials()
        
        searchconsole = build('searchconsole', 'v1', credentials=credentials)
        
        request_body = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": ["query"],
            "rowLimit": limit
        }
        
        response = searchconsole.searchanalytics().query(
            siteUrl=site_url,
            body=request_body
        ).execute()
        
        queries = []
        for row in response.get('rows', []):
            queries.append({
                "query": row['keys'][0],
                "clicks": row['clicks'],
                "impressions": row['impressions'],
                "ctr": row['ctr'],
                "position": row['position']
            })
        
        return {
            "success": True,
            "queries": queries,
            "count": len(queries)
        }
        
    except Exception as e:
        logger.error(f"Get top queries failed: {e}")
        return {
            "success": False,
            "error": str(e)
        }


# ============================================================================
# GMC Tools (Placeholder - implement if needed)
# ============================================================================

@mcp.tool()
async def list_gmc_accounts() -> Dict:
    """
    List Google Merchant Center accounts.
    
    Returns:
        List of merchant accounts
    """
    # TODO: Implement using Content API for Shopping
    return {
        "success": False,
        "error": "GMC integration not yet implemented"
    }


# ============================================================================
# Server Entry Point
# ============================================================================

if __name__ == "__main__":
    logger.info("Starting Google Cloud MCP Server...")
    logger.info(f"Using keychain service: {KEYCHAIN_SERVICE}")
    
    # Verify credentials before starting
    try:
        creds = load_credentials()
        logger.info("Credentials verified successfully")
    except Exception as e:
        logger.error(f"Failed to load credentials: {e}")
        logger.error("Make sure OAuth authentication is complete")
        sys.exit(1)
    
    # Run MCP server
    mcp.run()
```

### 2. Update Google Cloud Client

**File**: `/app/mcp/google_cloud_client.py`

Replace the entire file with this subprocess-based approach:

```python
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

            # Start FastMCP server as subprocess
            self.process = await asyncio.create_subprocess_exec(
                sys.executable,  # Use same Python interpreter
                str(server_path),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )

            self.stdin = self.process.stdin
            self.stdout = self.process.stdout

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

            return json.loads(line.decode())
            
        except asyncio.TimeoutError:
            logger.error("Timeout reading from MCP server")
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
```

## Implementation Steps

1. **Create FastMCP Server** (1 hour)
   - [ ] Create `/app/mcp/google_cloud_mcp_server.py`
   - [ ] Implement GA4 tools (run_report, list_properties, top_pages)
   - [ ] Implement GSC tools (query_analytics, list_sites, top_queries)
   - [ ] Add GMC placeholder

2. **Update Client** (30 minutes)
   - [ ] Replace `/app/mcp/google_cloud_client.py`
   - [ ] Use Python subprocess instead of npm
   - [ ] Handle stdin/stdout communication

3. **Test Standalone** (30 minutes)
   - [ ] Run server directly: `python app/mcp/google_cloud_mcp_server.py`
   - [ ] Verify tools are discovered
   - [ ] Test with manual JSON-RPC calls

4. **Integration Test** (30 minutes)
   - [ ] Restart Margot backend
   - [ ] Verify server starts and tools load
   - [ ] Test with real queries

## Testing

### 1. Test Standalone Server
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend

# Run server directly
python app/mcp/google_cloud_mcp_server.py
```

**Expected output:**
```
Starting Google Cloud MCP Server...
Using keychain service: margot-google-oauth
Credentials verified successfully
```

### 2. Test with Manual JSON-RPC
```bash
# In one terminal, run server
python app/mcp/google_cloud_mcp_server.py

# In another terminal, send initialize request
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{}}}' | python app/mcp/google_cloud_mcp_server.py
```

### 3. Test Integration
```bash
# Restart backend
python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Expected logs:**
```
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
User: "Show me revenue for GA4 property 341922028 from Oct 25 to Nov 12"
```

**Expected behavior:**
1. Meta-router selects GOOGLE_CLOUD
2. Chat router loads 6 tools
3. Margot calls gcloud_run_ga4_report
4. Returns REAL data: $89,787.16 (not hallucinated)

## Success Criteria

- [ ] FastMCP server starts without errors
- [ ] Server loads OAuth credentials from Keychain
- [ ] 6 tools discovered (3 GA4, 3 GSC)
- [ ] Backend logs show "Google Cloud initialized (6 tools)"
- [ ] Margot uses real tools instead of hallucinating
- [ ] Revenue query returns correct data: $89,787.16
- [ ] Google Ads breakdown returns correct data: $20,253.35

## Dependencies

Add to `requirements.txt`:

```txt
fastmcp==2.0.0
google-auth==2.29.0
google-auth-oauthlib==1.2.0
google-api-python-client==2.122.0
keyring==24.3.0
```

## Notes

- Server runs as Python subprocess (like Desktop Commander pattern)
- Uses same OAuth flow already implemented
- Loads credentials from macOS Keychain
- FastMCP handles MCP protocol automatically
- Server logs to stderr (MCP uses stdout for protocol)

## Differences from What Claude Code Did

| Aspect | Claude Code (Wrong) | This Ticket (Correct) |
|--------|--------------------|--------------------|
| Package | npm: `@modelcontextprotocol/server-google-cloud` ❌ | Python: Custom FastMCP server ✅ |
| Approach | Connect to external server | Run as subprocess |
| Language | TypeScript (npm) | Python (FastMCP) |
| API Calls | Server makes calls | Server makes direct calls |
| Exists | 404 Not Found | We build it |

## Risk Assessment

**Low Risk:**
- Similar to Desktop Commander pattern (proven)
- FastMCP handles protocol complexity
- Direct API calls with OAuth (no external dependencies)
- Easy to test and debug

**Rollback:**
- Delete `/app/mcp/google_cloud_mcp_server.py`
- Restore old client
- Restart backend
