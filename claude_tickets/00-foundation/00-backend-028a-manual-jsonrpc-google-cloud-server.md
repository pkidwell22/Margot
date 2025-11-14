# Backend-028a: Build Custom Google Cloud MCP Server WITHOUT FastMCP

## Status
- **Status**: Ready for Implementation
- **Priority**: **CRITICAL** - Fixes Python 3.9 compatibility
- **Estimated Time**: 30 minutes
- **Assignee**: Claude Code
- **Replaces**: Backend-028 (FastMCP version - requires Python 3.10+)

## Problem

Backend-028 used FastMCP which requires Python 3.10+, but Margot is running on Python 3.9:

```
ERROR: Could not find a version that satisfies the requirement fastmcp==2.9.2
FastMCP requires: Python >=3.10
Your Python: 3.9
```

## Solution

Implement the MCP server using **manual JSON-RPC 2.0 protocol** instead of FastMCP. The protocol is simple:
- Read JSON requests from stdin
- Write JSON responses to stdout  
- Handle three methods: initialize, tools/list, tools/call

No external MCP library needed!

## Technical Implementation

### Replace FastMCP Server

**File**: `/app/mcp/google_cloud_mcp_server.py`

```python
#!/usr/bin/env python3
"""
Custom Google Cloud MCP Server (Python 3.9 compatible)

Implements MCP protocol manually using JSON-RPC 2.0 over stdin/stdout.
No FastMCP dependency required.
"""

import sys
import json
import logging
from typing import Dict, List, Optional
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
import keyring

# Configure logging to stderr (stdout is for MCP protocol)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr
)
logger = logging.getLogger(__name__)

# OAuth configuration
KEYCHAIN_SERVICE = "margot-google-oauth"
TOKEN_URI = "https://oauth2.googleapis.com/token"
SCOPES = [
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/webmasters.readonly",
    "https://www.googleapis.com/auth/content",
]

# Global credentials
_credentials: Optional[Credentials] = None


def load_credentials() -> Credentials:
    """Load OAuth credentials from macOS Keychain"""
    global _credentials
    
    if _credentials and _credentials.valid:
        return _credentials
    
    try:
        # Load refresh token from keychain
        refresh_token = keyring.get_password(KEYCHAIN_SERVICE, "refresh_token")
        
        if not refresh_token:
            raise RuntimeError("Not authenticated. No refresh token found.")
        
        # Load client credentials
        import os
        client_secret_path = os.getenv(
            "GOOGLE_CLIENT_SECRET_PATH",
            "./secrets/google-client-secret.json"
        )
        
        with open(client_secret_path, 'r') as f:
            client_config = json.load(f)
            client_id = client_config["installed"]["client_id"]
            client_secret = client_config["installed"]["client_secret"]
        
        # Create credentials
        _credentials = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri=TOKEN_URI,
            client_id=client_id,
            client_secret=client_secret,
            scopes=SCOPES
        )
        
        # Refresh to get access token
        _credentials.refresh(Request())
        
        logger.info("OAuth credentials loaded and refreshed")
        return _credentials
        
    except Exception as e:
        logger.error(f"Failed to load credentials: {e}")
        raise


# ============================================================================
# Tool Implementations
# ============================================================================

def run_ga4_report(
    property_id: str,
    start_date: str,
    end_date: str,
    dimensions: List[str],
    metrics: List[str]
) -> Dict:
    """Run a Google Analytics 4 report"""
    try:
        credentials = load_credentials()
        analytics = build('analyticsdata', 'v1beta', credentials=credentials)
        
        request_body = {
            "dateRanges": [{"startDate": start_date, "endDate": end_date}],
            "dimensions": [{"name": dim} for dim in dimensions],
            "metrics": [{"name": metric} for metric in metrics],
        }
        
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
        return {"success": False, "error": str(e)}


def list_ga4_properties() -> Dict:
    """List all accessible GA4 properties"""
    try:
        credentials = load_credentials()
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)
        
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
        return {"success": False, "error": str(e)}


def get_ga4_top_pages(
    property_id: str,
    start_date: str,
    end_date: str,
    limit: int = 10
) -> Dict:
    """Get top-performing pages from GA4"""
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
        
        return {"success": True, "pages": pages, "count": len(pages)}
        
    except Exception as e:
        logger.error(f"Get top pages failed: {e}")
        return {"success": False, "error": str(e)}


def query_gsc_analytics(
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: Optional[List[str]] = None
) -> Dict:
    """Query Google Search Console analytics"""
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
        return {"success": False, "error": str(e)}


def list_gsc_sites() -> Dict:
    """List all verified GSC sites"""
    try:
        credentials = load_credentials()
        searchconsole = build('searchconsole', 'v1', credentials=credentials)
        
        response = searchconsole.sites().list().execute()
        sites = response.get('siteEntry', [])
        
        logger.info(f"Found {len(sites)} GSC sites")
        
        return {"success": True, "sites": sites, "count": len(sites)}
        
    except Exception as e:
        logger.error(f"List GSC sites failed: {e}")
        return {"success": False, "error": str(e)}


def get_gsc_top_queries(
    site_url: str,
    start_date: str,
    end_date: str,
    limit: int = 10
) -> Dict:
    """Get top search queries from GSC"""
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
        
        return {"success": True, "queries": queries, "count": len(queries)}
        
    except Exception as e:
        logger.error(f"Get top queries failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# Tool Registry
# ============================================================================

TOOLS = [
    {
        "name": "run_ga4_report",
        "description": "Run a Google Analytics 4 report with custom dimensions and metrics",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "GA4 property ID (e.g., '341922028')"
                },
                "start_date": {
                    "type": "string",
                    "description": "Start date in YYYY-MM-DD format"
                },
                "end_date": {
                    "type": "string",
                    "description": "End date in YYYY-MM-DD format"
                },
                "dimensions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of dimension names (e.g., ['date', 'country', 'sessionDefaultChannelGroup'])"
                },
                "metrics": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of metric names (e.g., ['totalRevenue', 'ecommercePurchases', 'activeUsers'])"
                }
            },
            "required": ["property_id", "start_date", "end_date", "dimensions", "metrics"]
        }
    },
    {
        "name": "list_ga4_properties",
        "description": "List all accessible GA4 properties",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "required": []
        }
    },
    {
        "name": "get_ga4_top_pages",
        "description": "Get top-performing pages from GA4",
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
        "description": "Query Google Search Console search performance data",
        "inputSchema": {
            "type": "object",
            "properties": {
                "site_url": {
                    "type": "string",
                    "description": "Site URL (e.g., 'https://www.gatedepot.com/')"
                },
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "dimensions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "default": ["query"]
                }
            },
            "required": ["site_url", "start_date", "end_date"]
        }
    },
    {
        "name": "list_gsc_sites",
        "description": "List all verified Google Search Console sites",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "required": []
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
                "limit": {"type": "integer", "default": 10}
            },
            "required": ["site_url", "start_date", "end_date"]
        }
    }
]

# Map tool names to functions
TOOL_FUNCTIONS = {
    "run_ga4_report": run_ga4_report,
    "list_ga4_properties": list_ga4_properties,
    "get_ga4_top_pages": get_ga4_top_pages,
    "query_gsc_analytics": query_gsc_analytics,
    "list_gsc_sites": list_gsc_sites,
    "get_gsc_top_queries": get_gsc_top_queries,
}


# ============================================================================
# MCP Protocol Handler (JSON-RPC 2.0)
# ============================================================================

def handle_initialize(request_id: int, params: Dict) -> Dict:
    """Handle initialize request"""
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {}
            },
            "serverInfo": {
                "name": "google-cloud-mcp",
                "version": "1.0.0"
            }
        }
    }


def handle_tools_list(request_id: int) -> Dict:
    """Handle tools/list request"""
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": {
            "tools": TOOLS
        }
    }


def handle_tools_call(request_id: int, params: Dict) -> Dict:
    """Handle tools/call request"""
    tool_name = params.get("name")
    arguments = params.get("arguments", {})
    
    if tool_name not in TOOL_FUNCTIONS:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": -32601,
                "message": f"Tool not found: {tool_name}"
            }
        }
    
    try:
        # Call the tool function
        result = TOOL_FUNCTIONS[tool_name](**arguments)
        
        # Format result as MCP content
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
        
    except Exception as e:
        logger.error(f"Tool execution error: {e}")
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": -32000,
                "message": str(e)
            }
        }


def process_request(request: Dict) -> Optional[Dict]:
    """Process a single JSON-RPC request"""
    method = request.get("method")
    request_id = request.get("id")
    params = request.get("params", {})
    
    if method == "initialize":
        return handle_initialize(request_id, params)
    elif method == "tools/list":
        return handle_tools_list(request_id)
    elif method == "tools/call":
        return handle_tools_call(request_id, params)
    else:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {
                "code": -32601,
                "message": f"Method not found: {method}"
            }
        }


def main():
    """Main server loop - read from stdin, write to stdout"""
    logger.info("Starting Google Cloud MCP Server (Python 3.9 compatible)...")
    logger.info(f"Using keychain service: {KEYCHAIN_SERVICE}")
    
    # Verify credentials
    try:
        load_credentials()
        logger.info("Credentials verified successfully")
    except Exception as e:
        logger.error(f"Failed to load credentials: {e}")
        sys.exit(1)
    
    logger.info(f"Server ready with {len(TOOLS)} tools")
    
    # Main loop: read JSON-RPC requests from stdin
    for line in sys.stdin:
        try:
            request = json.loads(line)
            response = process_request(request)
            
            if response:
                # Write response to stdout
                print(json.dumps(response), flush=True)
                
        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON: {e}")
        except Exception as e:
            logger.error(f"Request processing error: {e}")


if __name__ == "__main__":
    main()
```

### Update requirements.txt

**File**: `/requirements.txt`

Remove `fastmcp` and keep only what we need:

```txt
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
google-auth==2.29.0
google-auth-oauthlib==1.2.0
google-api-python-client==2.122.0
```

## Implementation Steps

1. **Replace Server File** (10 minutes)
   - [ ] Replace `/app/mcp/google_cloud_mcp_server.py`
   - [ ] Implements JSON-RPC 2.0 manually
   - [ ] No FastMCP dependency

2. **Update Requirements** (5 minutes)
   - [ ] Remove `fastmcp==2.9.2`
   - [ ] Keep Google API dependencies

3. **Install Dependencies** (5 minutes)
   ```bash
   pip install google-auth==2.29.0 google-auth-oauthlib==1.2.0 google-api-python-client==2.122.0
   ```

4. **Test** (10 minutes)
   - [ ] Test standalone server
   - [ ] Test integration
   - [ ] Verify real data returned

## Testing

### 1. Test Standalone
```bash
# Run server directly
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{}}}' | python app/mcp/google_cloud_mcp_server.py
```

**Expected:**
```json
{"jsonrpc":"2.0","id":1,"result":{"protocolVersion":"2024-11-05",...}}
```

### 2. Test Integration
Restart backend and test with Margot.

## Success Criteria

- [ ] No FastMCP dependency
- [ ] Works with Python 3.9
- [ ] 6 tools available
- [ ] Returns real GA4 data
- [ ] No hallucinations

## Key Differences

| Aspect | FastMCP Version | Manual JSON-RPC |
|--------|----------------|-----------------|
| Python Version | >=3.10 | >=3.9 ✅ |
| Dependencies | fastmcp package | None (manual) |
| Protocol | FastMCP handles it | We implement it |
| Complexity | Simple (library) | Still simple (100 lines) |

## Notes

- JSON-RPC 2.0 is just: read JSON from stdin, write JSON to stdout
- MCP protocol has 3 methods: initialize, tools/list, tools/call
- No external MCP library needed
- Works with Python 3.9 ✅
