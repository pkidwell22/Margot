#!/usr/bin/env python3
"""
Custom Google Cloud MCP Server (Python 3.9 compatible)

Implements MCP protocol manually using JSON-RPC 2.0 over stdin/stdout.
No FastMCP dependency required.
"""

import sys
import json
import logging
import warnings
from typing import Dict, List, Optional

# Suppress Python warnings (especially deprecation warnings for Python 3.9)
warnings.filterwarnings("ignore")

# CRITICAL: Fix Python 3.9 compatibility issue BEFORE importing Google libraries
# The importlib.metadata.packages_distributions attribute was added in Python 3.10
# Google API libraries try to use it and print errors to stdout when it's missing
import importlib.metadata
if not hasattr(importlib.metadata, 'packages_distributions'):
    # Provide a stub function for Python 3.9
    def packages_distributions():
        return {}
    importlib.metadata.packages_distributions = packages_distributions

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

        rows = response.get('rows', [])
        logger.info(f"GA4 report executed: {len(rows)} rows")

        # Calculate metric totals to avoid LLM arithmetic errors
        metric_totals = {}
        if rows:
            metric_headers = response.get('metricHeaders', [])
            num_metrics = len(metric_headers)
            
            for i, header in enumerate(metric_headers):
                metric_name = header.get('name')
                total = sum(
                    float(row['metricValues'][i]['value']) 
                    for row in rows
                )
                metric_totals[metric_name] = total

        return {
            "success": True,
            "data": response,
            "row_count": len(rows),
            "metric_totals": metric_totals  # Pre-calculated totals!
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
                    "description": "GA4 property ID (e.g., '[CLIENT_PROPERTY_ID]')"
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
    # CRITICAL: Redirect stdout to stderr during initialization
    # This prevents error messages from polluting the JSON-RPC protocol
    original_stdout = sys.stdout
    sys.stdout = sys.stderr
    
    try:
        logger.info("Starting Google Cloud MCP Server (Python 3.9 compatible)...")
        logger.info(f"Using keychain service: {KEYCHAIN_SERVICE}")

        # Verify credentials (may trigger importlib.metadata warnings)
        try:
            load_credentials()
            logger.info("Credentials verified successfully")
        except Exception as e:
            logger.error(f"Failed to load credentials: {e}")
            sys.exit(1)

        logger.info(f"Server ready with {len(TOOLS)} tools")
    
    finally:
        # Restore stdout for JSON-RPC communication
        sys.stdout = original_stdout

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
