#!/usr/bin/env python3
"""
Custom Google Cloud MCP Server - FULL EXPANSION
84 Tools: GA4 (19) + GSC (6) + GMC (6) + Gmail (14) + Drive (10) + Sheets (8) + Calendar (13) + PageSpeed (2) + Helpers (1) + Enhanced existing (5)

Implements MCP protocol manually using JSON-RPC 2.0 over stdin/stdout.
No FastMCP dependency required.
"""

import sys
import json
import logging
import threading
import asyncio
import base64
from typing import Dict, List, Optional
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
from google.auth.exceptions import RefreshError

# Import connection manager for database-backed credentials
import os
import sys as _sys

# Add parent directory to path for imports
_sys.path.insert(
    0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
from app.services.google_cloud.connection_manager import (
    get_connection_manager,
    GoogleAuthError,
)
from app.database import get_db_session

# Import Gmail tools
from app.mcp.tools.gmail_tools import GmailTools

# Import Drive tools
from app.mcp.tools.drive_tools import DriveTools

# Import Sheets tools
from app.mcp.tools.sheets_tools import SheetsTools

# Import PageSpeed tools
from app.mcp.tools.pagespeed_tools import PageSpeedTools

# Import Calendar tools
from app.mcp.tools.calendar_tools import CalendarTools

# Import Docs tools
from app.mcp.tools.docs_tools import DocsTools

# Import Slides tools
from app.mcp.tools.slides_tools import SlidesTools

# Configure logging to stderr
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

# OAuth configuration
TOKEN_URI = "https://oauth2.googleapis.com/token"

# Thread-local storage for connection context
_context = threading.local()

# Global credentials cache (keyed by connection_id)
_credentials_cache: Dict[str, Credentials] = {}

# Global event loop for async operations
_global_loop: Optional[asyncio.AbstractEventLoop] = None


def get_or_create_event_loop() -> asyncio.AbstractEventLoop:
    """Get or create a global event loop for database operations."""
    global _global_loop
    if _global_loop is None or _global_loop.is_closed():
        _global_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_global_loop)
    return _global_loop


def load_credentials() -> Credentials:
    """
    Load OAuth credentials from database using ConnectionManager.

    Uses thread-local context to determine which connection to use:
    - If connection_id is set: use that specific connection
    - If only user_id is set: use default connection for that user
    - If neither: fall back to default user's default connection

    Returns:
        Google OAuth2 Credentials object
    """
    global _credentials_cache

    # Get connection context from thread-local storage
    user_id = getattr(_context, "user_id", None)
    connection_id = getattr(_context, "connection_id", None)

    # Determine cache key
    cache_key = (
        connection_id
        if connection_id
        else f"default:{user_id}"
        if user_id
        else "default:default"
    )

    # Check cache first
    if cache_key in _credentials_cache:
        creds = _credentials_cache[cache_key]
        if creds.valid:
            logger.debug(f"Using cached credentials for {cache_key}")
            return creds

    try:
        # Use global event loop for async database operations
        loop = get_or_create_event_loop()
        credentials_data = loop.run_until_complete(
            _async_load_credentials(user_id, connection_id)
        )

        # Create Credentials object
        creds = Credentials(
            token=None,  # Will be refreshed
            refresh_token=credentials_data["refresh_token"],
            token_uri=TOKEN_URI,
            client_id=credentials_data["client_id"],
            client_secret=credentials_data["client_secret"],
            scopes=credentials_data["scopes"],
        )

        # Refresh access token - may raise RefreshError if token is revoked/expired
        try:
            creds.refresh(Request())
        except RefreshError as e:
            logger.error(
                f"Token refresh failed for {credentials_data.get('google_email')}: {e}"
            )
            raise GoogleAuthError(
                message=f"Google OAuth token refresh failed: {e}",
                connection_id=credentials_data.get("connection_id"),
                connection_name=credentials_data.get("connection_name"),
                google_email=credentials_data.get("google_email"),
                connection_type=credentials_data.get("connection_type"),
                error_type="refresh_failed",
            )

        # Cache credentials
        _credentials_cache[cache_key] = creds

        logger.info(
            f"Loaded credentials for connection_id={connection_id or 'default'}, "
            f"user_id={user_id or 'default'}, email={credentials_data['google_email']}"
        )

        return creds

    except GoogleAuthError:
        # Re-raise GoogleAuthError without wrapping
        raise
    except Exception as e:
        import traceback

        logger.error(f"Failed to load credentials: {e}\n{traceback.format_exc()}")
        raise RuntimeError(
            f"Failed to load Google Cloud credentials: {type(e).__name__}: {e}"
        )


async def _async_load_credentials(
    user_id: Optional[str], connection_id: Optional[str]
) -> Dict:
    """Async helper to load credentials from database"""
    connection_manager = get_connection_manager()

    async with get_db_session() as db:
        # Get credentials based on connection_id or user_id
        if connection_id:
            logger.info(f"Loading connection by ID: {connection_id}")
            credentials_data = await connection_manager.get_credentials(
                db, connection_id, user_id
            )
        elif user_id:
            logger.info(f"Loading default connection for user: {user_id}")
            connection = await connection_manager.get_default_connection(db, user_id)
            if not connection:
                # Check if user has any connections at all
                all_connections = await connection_manager.list_connections(db, user_id)
                if all_connections:
                    conn_names = [c["name"] for c in all_connections]
                    raise RuntimeError(
                        f"No default connection found for user {user_id}. "
                        f"User has {len(all_connections)} connection(s) but none is set as default: {conn_names}. "
                        f"Set one as default or specify connection_id in the request."
                    )
                else:
                    raise RuntimeError(
                        f"No Google Cloud connections found for user {user_id}. Please connect a Google account first."
                    )
            credentials_data = await connection_manager.get_credentials(
                db, connection["id"], user_id
            )
        else:
            # Fall back to default user from settings
            from app.config import settings

            default_user_id = settings.default_user_id
            logger.info(
                f"Loading default connection for default user: {default_user_id}"
            )
            connection = await connection_manager.get_default_connection(
                db, default_user_id
            )
            if not connection:
                raise RuntimeError(
                    f"No default connection found for default user {default_user_id}"
                )
            credentials_data = await connection_manager.get_credentials(
                db, connection["id"], default_user_id
            )

        if not credentials_data:
            raise RuntimeError("Failed to load credentials from database")

        return credentials_data


def get_gmail_tools() -> GmailTools:
    """
    Get GmailTools instance with current connection credentials.

    Returns:
        GmailTools instance initialized with credentials
    """
    credentials = load_credentials()
    return GmailTools(credentials=credentials)


def get_drive_tools() -> DriveTools:
    """
    Get DriveTools instance with current connection credentials.

    Returns:
        DriveTools instance initialized with credentials
    """
    credentials = load_credentials()
    return DriveTools(credentials=credentials)


def get_sheets_tools() -> SheetsTools:
    """
    Get SheetsTools instance with current connection credentials.

    Returns:
        SheetsTools instance initialized with credentials
    """
    credentials = load_credentials()
    return SheetsTools(credentials=credentials)


def get_calendar_tools() -> CalendarTools:
    """
    Get CalendarTools instance with current connection credentials.

    Returns:
        CalendarTools instance initialized with credentials
    """
    credentials = load_credentials()
    return CalendarTools(credentials=credentials)


def get_docs_tools() -> DocsTools:
    """Get DocsTools instance with current connection credentials."""
    credentials = load_credentials()
    return DocsTools(credentials=credentials)


def get_slides_tools() -> SlidesTools:
    """Get SlidesTools instance with current connection credentials."""
    credentials = load_credentials()
    return SlidesTools(credentials=credentials)


# ============================================================================
# GA4 TOOLS - Account & Property Management (3 tools)
# ============================================================================


def get_account_summaries() -> Dict:
    """Get all GA4 account summaries accessible to user"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = admin.accountSummaries().list().execute()

        accounts = []
        total_properties = 0

        for account_summary in response.get("accountSummaries", []):
            properties = []
            for prop in account_summary.get("propertySummaries", []):
                properties.append(
                    {
                        "property_id": prop["property"].split("/")[-1],
                        "display_name": prop["displayName"],
                    }
                )
                total_properties += 1

            accounts.append(
                {
                    "account_id": account_summary["account"].split("/")[-1],
                    "display_name": account_summary.get("displayName", ""),
                    "properties": properties,
                }
            )

        logger.info(f"Found {len(accounts)} accounts, {total_properties} properties")

        return {
            "success": True,
            "accounts": accounts,
            "total_accounts": len(accounts),
            "total_properties": total_properties,
        }

    except Exception as e:
        logger.error(f"get_account_summaries failed: {e}")
        return {"success": False, "error": str(e)}


def get_property_details(property_id: str) -> Dict:
    """Get detailed metadata for GA4 property"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = admin.properties().get(name=f"properties/{property_id}").execute()

        logger.info(f"Retrieved property details for {property_id}")

        return {"success": True, "property": response}

    except Exception as e:
        logger.error(f"get_property_details failed: {e}")
        return {"success": False, "error": str(e)}


def find_ga4_property(query: str) -> Dict:
    """Find GA4 property by fuzzy search"""
    try:
        summaries = get_account_summaries()

        if not summaries.get("success"):
            return summaries

        query_lower = query.lower()
        matches = []

        for account in summaries["accounts"]:
            for prop in account["properties"]:
                prop_id = prop["property_id"]
                prop_name = prop["display_name"].lower()

                if query_lower in prop_id or query_lower in prop_name:
                    confidence = "high" if query_lower in prop_id else "medium"
                    matches.append(
                        {
                            "property_id": prop_id,
                            "display_name": prop["display_name"],
                            "account": account["display_name"],
                            "confidence": confidence,
                        }
                    )

        if matches:
            matches.sort(key=lambda x: (x["confidence"] == "high"), reverse=True)
            return {
                "success": True,
                "match": matches[0],
                "all_matches": matches,
                "match_count": len(matches),
            }
        else:
            return {
                "success": False,
                "error": f"No properties found matching '{query}'",
            }

    except Exception as e:
        logger.error(f"find_ga4_property failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GA4 TOOLS - Data Streams (2 tools)
# ============================================================================


def list_data_streams(property_id: str) -> Dict:
    """List all data streams for GA4 property"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .dataStreams()
            .list(parent=f"properties/{property_id}")
            .execute()
        )

        streams = response.get("dataStreams", [])
        logger.info(f"Found {len(streams)} data streams")

        return {"success": True, "streams": streams, "total_streams": len(streams)}

    except Exception as e:
        logger.error(f"list_data_streams failed: {e}")
        return {"success": False, "error": str(e)}


def get_data_stream(property_id: str, stream_id: str) -> Dict:
    """Get detailed info for specific data stream"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .dataStreams()
            .get(name=f"properties/{property_id}/dataStreams/{stream_id}")
            .execute()
        )

        return {"success": True, "stream": response}

    except Exception as e:
        logger.error(f"get_data_stream failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GA4 TOOLS - Google Ads Integration (2 tools)
# ============================================================================


def list_google_ads_links(property_id: str) -> Dict:
    """List Google Ads links for property"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .googleAdsLinks()
            .list(parent=f"properties/{property_id}")
            .execute()
        )

        links = response.get("googleAdsLinks", [])
        logger.info(f"Found {len(links)} Google Ads links")

        return {"success": True, "links": links, "total_links": len(links)}

    except Exception as e:
        logger.error(f"list_google_ads_links failed: {e}")
        return {"success": False, "error": str(e)}


def find_google_ads_link(property_id: str) -> Dict:
    """Find Google Ads links (alias for list)"""
    return list_google_ads_links(property_id)


# ============================================================================
# GA4 TOOLS - Custom Dimensions & Metrics (5 tools)
# ============================================================================


def list_custom_dimensions(property_id: str) -> Dict:
    """List all custom dimensions"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .customDimensions()
            .list(parent=f"properties/{property_id}")
            .execute()
        )

        dimensions = response.get("customDimensions", [])
        logger.info(f"Found {len(dimensions)} custom dimensions")

        return {
            "success": True,
            "custom_dimensions": dimensions,
            "total": len(dimensions),
        }

    except Exception as e:
        logger.error(f"list_custom_dimensions failed: {e}")
        return {"success": False, "error": str(e)}


def list_custom_metrics(property_id: str) -> Dict:
    """List all custom metrics"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .customMetrics()
            .list(parent=f"properties/{property_id}")
            .execute()
        )

        metrics = response.get("customMetrics", [])
        logger.info(f"Found {len(metrics)} custom metrics")

        return {"success": True, "custom_metrics": metrics, "total": len(metrics)}

    except Exception as e:
        logger.error(f"list_custom_metrics failed: {e}")
        return {"success": False, "error": str(e)}


def get_custom_dimensions_and_metrics(property_id: str) -> Dict:
    """Get all custom dimensions and metrics"""
    dims = list_custom_dimensions(property_id)
    metrics = list_custom_metrics(property_id)

    if dims.get("success") and metrics.get("success"):
        return {
            "success": True,
            "custom_dimensions": dims["custom_dimensions"],
            "custom_metrics": metrics["custom_metrics"],
            "total_dimensions": dims["total"],
            "total_metrics": metrics["total"],
        }
    else:
        return {"success": False, "error": "Failed to retrieve dimensions or metrics"}


def get_custom_dimension(property_id: str, dimension_name: str) -> Dict:
    """Get specific custom dimension details"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .customDimensions()
            .get(name=f"properties/{property_id}/customDimensions/{dimension_name}")
            .execute()
        )

        return {"success": True, "dimension": response}

    except Exception as e:
        logger.error(f"get_custom_dimension failed: {e}")
        return {"success": False, "error": str(e)}


def get_custom_metric(property_id: str, metric_name: str) -> Dict:
    """Get specific custom metric details"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .customMetrics()
            .get(name=f"properties/{property_id}/customMetrics/{metric_name}")
            .execute()
        )

        return {"success": True, "metric": response}

    except Exception as e:
        logger.error(f"get_custom_metric failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GA4 TOOLS - Conversions & Key Events (4 tools)
# ============================================================================


def list_conversion_events(property_id: str) -> Dict:
    """List all conversion events"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .conversionEvents()
            .list(parent=f"properties/{property_id}")
            .execute()
        )

        events = response.get("conversionEvents", [])
        logger.info(f"Found {len(events)} conversion events")

        return {
            "success": True,
            "conversion_events": events,
            "total_events": len(events),
        }

    except Exception as e:
        logger.error(f"list_conversion_events failed: {e}")
        return {"success": False, "error": str(e)}


def get_conversion_event(property_id: str, event_name: str) -> Dict:
    """Get specific conversion event details"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .conversionEvents()
            .get(name=f"properties/{property_id}/conversionEvents/{event_name}")
            .execute()
        )

        return {"success": True, "event": response}

    except Exception as e:
        logger.error(f"get_conversion_event failed: {e}")
        return {"success": False, "error": str(e)}


def list_key_events(property_id: str) -> Dict:
    """List all key events (alias for conversions)"""
    return list_conversion_events(property_id)


def get_key_event(property_id: str, event_name: str) -> Dict:
    """Get specific key event (alias for conversion event)"""
    return get_conversion_event(property_id, event_name)


# ============================================================================
# GA4 TOOLS - Measurement Protocol (2 tools)
# ============================================================================


def list_measurement_protocol_secrets(property_id: str, stream_id: str) -> Dict:
    """List Measurement Protocol secrets"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .dataStreams()
            .measurementProtocolSecrets()
            .list(parent=f"properties/{property_id}/dataStreams/{stream_id}")
            .execute()
        )

        secrets = response.get("measurementProtocolSecrets", [])
        logger.info(f"Found {len(secrets)} MP secrets")

        return {"success": True, "secrets": secrets, "total": len(secrets)}

    except Exception as e:
        logger.error(f"list_measurement_protocol_secrets failed: {e}")
        return {"success": False, "error": str(e)}


def get_measurement_protocol_secret(
    property_id: str, stream_id: str, secret_name: str
) -> Dict:
    """Get specific Measurement Protocol secret"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = (
            admin.properties()
            .dataStreams()
            .measurementProtocolSecrets()
            .get(
                name=f"properties/{property_id}/dataStreams/{stream_id}/measurementProtocolSecrets/{secret_name}"
            )
            .execute()
        )

        return {"success": True, "secret": response}

    except Exception as e:
        logger.error(f"get_measurement_protocol_secret failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GA4 TOOLS - Advanced Reporting (3 tools: enhanced run_ga4_report + 2 new)
# ============================================================================


def run_ga4_report(
    property_id: str,
    start_date: str,
    end_date: str,
    dimensions: List[str],
    metrics: List[str],
) -> Dict:
    """Run basic GA4 report (maintained for backwards compatibility)"""
    try:
        credentials = load_credentials()
        analytics = build("analyticsdata", "v1beta", credentials=credentials)

        request_body = {
            "dateRanges": [{"startDate": start_date, "endDate": end_date}],
            "dimensions": [{"name": dim} for dim in dimensions],
            "metrics": [{"name": metric} for metric in metrics],
        }

        response = (
            analytics.properties()
            .runReport(property=f"properties/{property_id}", body=request_body)
            .execute()
        )

        rows = response.get("rows", [])
        logger.info(f"GA4 report executed: {len(rows)} rows")

        # Calculate metric totals
        metric_totals = {}
        if rows:
            metric_headers = response.get("metricHeaders", [])
            num_metrics = len(metric_headers)

            for i, header in enumerate(metric_headers):
                metric_name = header.get("name")
                total = sum(float(row["metricValues"][i]["value"]) for row in rows)
                metric_totals[metric_name] = total

        return {
            "success": True,
            "data": response,
            "row_count": len(rows),
            "metric_totals": metric_totals,
        }

    except Exception as e:
        logger.error(f"GA4 report failed: {e}")
        return {"success": False, "error": str(e)}


def run_report(
    property_id: str,
    date_ranges: List[Dict],
    dimensions: List[str],
    metrics: List[str],
    dimension_filter: Optional[Dict] = None,
    metric_filter: Optional[Dict] = None,
    order_bys: Optional[List[Dict]] = None,
    limit: Optional[int] = None,
) -> Dict:
    """Run advanced GA4 report with filtering and sorting"""
    try:
        credentials = load_credentials()
        analytics = build("analyticsdata", "v1beta", credentials=credentials)

        request_body = {
            "dateRanges": date_ranges,
            "dimensions": [{"name": dim} for dim in dimensions],
            "metrics": [{"name": metric} for metric in metrics],
        }

        if dimension_filter:
            request_body["dimensionFilter"] = dimension_filter
        if metric_filter:
            request_body["metricFilter"] = metric_filter
        if order_bys:
            request_body["orderBys"] = order_bys
        if limit:
            request_body["limit"] = limit

        response = (
            analytics.properties()
            .runReport(property=f"properties/{property_id}", body=request_body)
            .execute()
        )

        rows = response.get("rows", [])
        logger.info(f"Advanced GA4 report executed: {len(rows)} rows")

        # Calculate metric totals
        metric_totals = {}
        if rows:
            metric_headers = response.get("metricHeaders", [])

            for i, header in enumerate(metric_headers):
                metric_name = header.get("name")
                total = sum(float(row["metricValues"][i]["value"]) for row in rows)
                metric_totals[metric_name] = total

        return {
            "success": True,
            "data": response,
            "row_count": len(rows),
            "metric_totals": metric_totals,
        }

    except Exception as e:
        logger.error(f"Advanced GA4 report failed: {e}")
        return {"success": False, "error": str(e)}


def run_realtime_report(
    property_id: str,
    dimensions: List[str],
    metrics: List[str],
    limit: Optional[int] = None,
) -> Dict:
    """Get real-time GA4 data (last 30 minutes)"""
    try:
        credentials = load_credentials()
        analytics = build("analyticsdata", "v1beta", credentials=credentials)

        request_body = {
            "dimensions": [{"name": dim} for dim in dimensions],
            "metrics": [{"name": metric} for metric in metrics],
        }

        if limit:
            request_body["limit"] = limit

        response = (
            analytics.properties()
            .runRealtimeReport(property=f"properties/{property_id}", body=request_body)
            .execute()
        )

        rows = response.get("rows", [])
        logger.info(f"Realtime report: {len(rows)} rows")

        # Calculate metric totals
        metric_totals = {}
        if rows:
            metric_headers = response.get("metricHeaders", [])

            for i, header in enumerate(metric_headers):
                metric_name = header.get("name")
                total = sum(float(row["metricValues"][i]["value"]) for row in rows)
                metric_totals[metric_name] = total

        return {
            "success": True,
            "data": response,
            "row_count": len(rows),
            "metric_totals": metric_totals,
        }

    except Exception as e:
        logger.error(f"Realtime report failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GA4 TOOLS - Additional Reporting (3 existing tools from original)
# ============================================================================


def list_ga4_properties() -> Dict:
    """List all accessible GA4 properties"""
    try:
        credentials = load_credentials()
        admin = build("analyticsadmin", "v1beta", credentials=credentials)

        response = admin.accountSummaries().list().execute()

        properties = []
        for account in response.get("accountSummaries", []):
            for prop in account.get("propertySummaries", []):
                properties.append(
                    {
                        "property_id": prop["property"].split("/")[-1],
                        "display_name": prop["displayName"],
                        "account": account.get("displayName", ""),
                    }
                )

        logger.info(f"Found {len(properties)} GA4 properties")

        return {"success": True, "properties": properties, "count": len(properties)}

    except Exception as e:
        logger.error(f"List properties failed: {e}")
        return {"success": False, "error": str(e)}


def get_ga4_top_pages(
    property_id: str, start_date: str, end_date: str, limit: int = 10
) -> Dict:
    """Get top-performing pages from GA4"""
    try:
        credentials = load_credentials()
        analytics = build("analyticsdata", "v1beta", credentials=credentials)

        request_body = {
            "dateRanges": [{"startDate": start_date, "endDate": end_date}],
            "dimensions": [{"name": "pagePath"}],
            "metrics": [
                {"name": "screenPageViews"},
                {"name": "sessions"},
                {"name": "activeUsers"},
            ],
            "orderBys": [{"metric": {"metricName": "screenPageViews"}, "desc": True}],
            "limit": limit,
        }

        response = (
            analytics.properties()
            .runReport(property=f"properties/{property_id}", body=request_body)
            .execute()
        )

        pages = []
        for row in response.get("rows", []):
            pages.append(
                {
                    "page": row["dimensionValues"][0]["value"],
                    "views": row["metricValues"][0]["value"],
                    "sessions": row["metricValues"][1]["value"],
                    "users": row["metricValues"][2]["value"],
                }
            )

        return {"success": True, "pages": pages, "count": len(pages)}

    except Exception as e:
        logger.error(f"Get top pages failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GSC TOOLS (4 tools: 3 existing + 1 enhanced)
# ============================================================================


def query_gsc_analytics(
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: Optional[List[str]] = None,
) -> Dict:
    """Query Google Search Console analytics (basic)"""
    try:
        credentials = load_credentials()
        searchconsole = build("searchconsole", "v1", credentials=credentials)

        if dimensions is None:
            dimensions = ["query"]

        request_body = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": dimensions,
            "rowLimit": 1000,
        }

        response = (
            searchconsole.searchanalytics()
            .query(siteUrl=site_url, body=request_body)
            .execute()
        )

        logger.info(f"GSC query executed: {len(response.get('rows', []))} rows")

        return {
            "success": True,
            "data": response.get("rows", []),
            "row_count": len(response.get("rows", [])),
        }

    except Exception as e:
        logger.error(f"GSC query failed: {e}")
        return {"success": False, "error": str(e)}


def list_gsc_sites() -> Dict:
    """List all verified GSC sites"""
    try:
        credentials = load_credentials()
        searchconsole = build("searchconsole", "v1", credentials=credentials)

        response = searchconsole.sites().list().execute()
        sites = response.get("siteEntry", [])

        logger.info(f"Found {len(sites)} GSC sites")

        return {"success": True, "sites": sites, "count": len(sites)}

    except Exception as e:
        logger.error(f"List GSC sites failed: {e}")
        return {"success": False, "error": str(e)}


def get_gsc_top_queries(
    site_url: str, start_date: str, end_date: str, limit: int = 10
) -> Dict:
    """Get top search queries from GSC"""
    try:
        credentials = load_credentials()
        searchconsole = build("searchconsole", "v1", credentials=credentials)

        request_body = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": ["query"],
            "rowLimit": limit,
        }

        response = (
            searchconsole.searchanalytics()
            .query(siteUrl=site_url, body=request_body)
            .execute()
        )

        queries = []
        for row in response.get("rows", []):
            queries.append(
                {
                    "query": row["keys"][0],
                    "clicks": row["clicks"],
                    "impressions": row["impressions"],
                    "ctr": row["ctr"],
                    "position": row["position"],
                }
            )

        return {"success": True, "queries": queries, "count": len(queries)}

    except Exception as e:
        logger.error(f"Get top queries failed: {e}")
        return {"success": False, "error": str(e)}


def gsc_search_analytics_query(
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: List[str],
    row_limit: int = 1000,
) -> Dict:
    """Run advanced Search Console analytics query"""
    try:
        credentials = load_credentials()
        searchconsole = build("searchconsole", "v1", credentials=credentials)

        request_body = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": dimensions,
            "rowLimit": row_limit,
        }

        response = (
            searchconsole.searchanalytics()
            .query(siteUrl=site_url, body=request_body)
            .execute()
        )

        rows = response.get("rows", [])
        logger.info(f"GSC advanced query: {len(rows)} rows")

        return {"success": True, "rows": rows, "row_count": len(rows)}

    except Exception as e:
        logger.error(f"GSC advanced query failed: {e}")
        return {"success": False, "error": str(e)}


def gsc_sitemaps_list(site_url: str) -> Dict:
    """List all sitemaps for GSC property"""
    try:
        credentials = load_credentials()
        searchconsole = build("searchconsole", "v1", credentials=credentials)

        response = searchconsole.sitemaps().list(siteUrl=site_url).execute()

        sitemaps = response.get("sitemap", [])
        logger.info(f"Found {len(sitemaps)} sitemaps")

        return {"success": True, "sitemaps": sitemaps, "total": len(sitemaps)}

    except Exception as e:
        logger.error(f"List sitemaps failed: {e}")
        return {"success": False, "error": str(e)}


def find_gsc_site(query: str) -> Dict:
    """Find GSC site by fuzzy search"""
    try:
        sites_result = list_gsc_sites()

        if not sites_result.get("success"):
            return sites_result

        query_lower = query.lower()
        matches = []

        for site in sites_result["sites"]:
            site_url = site.get("siteUrl", "")
            if query_lower in site_url.lower():
                matches.append(site)

        if matches:
            return {
                "success": True,
                "match": matches[0],
                "all_matches": matches,
                "match_count": len(matches),
            }
        else:
            return {"success": False, "error": f"No sites found matching '{query}'"}

    except Exception as e:
        logger.error(f"find_gsc_site failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GMC TOOLS (6 tools)
# ============================================================================


def gmc_accounts_list() -> Dict:
    """List all Google Merchant Center accounts"""
    try:
        credentials = load_credentials()
        shopping = build("content", "v2.1", credentials=credentials)

        response = shopping.accounts().list(merchantId="me").execute()

        accounts = response.get("resources", [])
        logger.info(f"Found {len(accounts)} GMC accounts")

        return {"success": True, "accounts": accounts, "total_accounts": len(accounts)}

    except Exception as e:
        logger.error(f"List GMC accounts failed: {e}")
        return {"success": False, "error": str(e)}


def gmc_accounts_get(merchant_id: str) -> Dict:
    """Get detailed metadata for GMC account"""
    try:
        credentials = load_credentials()
        shopping = build("content", "v2.1", credentials=credentials)

        response = (
            shopping.accounts()
            .get(merchantId=merchant_id, accountId=merchant_id)
            .execute()
        )

        return {"success": True, "account": response}

    except Exception as e:
        logger.error(f"Get GMC account failed: {e}")
        return {"success": False, "error": str(e)}


def gmc_accounts_issues_list(merchant_id: str, page_size: Optional[int] = 100) -> Dict:
    """List all account-level issues for GMC"""
    try:
        # Note: This may require different API endpoint
        # For now return placeholder
        return {"success": False, "error": "GMC account issues API not yet implemented"}

    except Exception as e:
        logger.error(f"List GMC issues failed: {e}")
        return {"success": False, "error": str(e)}


def gmc_products_list(
    merchant_id: str, page_size: Optional[int] = 100, page_token: Optional[str] = None
) -> Dict:
    """List products in GMC"""
    try:
        credentials = load_credentials()
        shopping = build("content", "v2.1", credentials=credentials)

        params = {"merchantId": merchant_id, "maxResults": page_size}

        if page_token:
            params["pageToken"] = page_token

        response = shopping.products().list(**params).execute()

        products = response.get("resources", [])
        next_page = response.get("nextPageToken")

        logger.info(f"Found {len(products)} products")

        return {
            "success": True,
            "products": products,
            "total_count": len(products),
            "next_page_token": next_page,
        }

    except Exception as e:
        logger.error(f"List GMC products failed: {e}")
        return {"success": False, "error": str(e)}


def gmc_products_get(merchant_id: str, product_id: str) -> Dict:
    """Get detailed info for specific GMC product"""
    try:
        credentials = load_credentials()
        shopping = build("content", "v2.1", credentials=credentials)

        response = (
            shopping.products()
            .get(merchantId=merchant_id, productId=product_id)
            .execute()
        )

        return {"success": True, "product": response}

    except Exception as e:
        logger.error(f"Get GMC product failed: {e}")
        return {"success": False, "error": str(e)}


def find_gmc_account(query: str) -> Dict:
    """Find GMC account by fuzzy search"""
    try:
        accounts_result = gmc_accounts_list()

        if not accounts_result.get("success"):
            return accounts_result

        query_lower = query.lower()
        matches = []

        for account in accounts_result["accounts"]:
            account_id = str(account.get("id", ""))
            account_name = account.get("name", "").lower()

            if query_lower in account_id or query_lower in account_name:
                matches.append(account)

        if matches:
            return {
                "success": True,
                "match": matches[0],
                "all_matches": matches,
                "match_count": len(matches),
            }
        else:
            return {"success": False, "error": f"No accounts found matching '{query}'"}

    except Exception as e:
        logger.error(f"find_gmc_account failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GMAIL TOOLS (14 tools)
# ============================================================================

# Search & Listing (3 tools)


def gmail_search_messages(
    query: str, max_results: int = 10, include_spam_trash: bool = False
) -> Dict:
    """Search Gmail messages using Gmail query syntax"""
    try:
        gmail = get_gmail_tools()
        result = gmail.search_messages(query, max_results, include_spam_trash)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_search_messages failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_list_messages(
    label_ids: Optional[List[str]] = None,
    max_results: int = 10,
    page_token: Optional[str] = None,
) -> Dict:
    """List Gmail messages in mailbox or label"""
    try:
        gmail = get_gmail_tools()
        result = gmail.list_messages(label_ids, max_results, page_token)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_list_messages failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_list_threads(
    query: Optional[str] = None,
    label_ids: Optional[List[str]] = None,
    max_results: int = 10,
) -> Dict:
    """List Gmail threads"""
    try:
        gmail = get_gmail_tools()
        result = gmail.list_threads(query, label_ids, max_results)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_list_threads failed: {e}")
        return {"success": False, "error": str(e)}


# Message Reading (3 tools)


def gmail_get_message(message_id: str, format: str = "full") -> Dict:
    """Get full Gmail message details"""
    try:
        gmail = get_gmail_tools()
        result = gmail.get_message(message_id, format)
        return {"success": True, "message": result}
    except Exception as e:
        logger.error(f"gmail_get_message failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_get_thread(thread_id: str, format: str = "full") -> Dict:
    """Get all messages in a Gmail thread"""
    try:
        gmail = get_gmail_tools()
        result = gmail.get_thread(thread_id, format)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_get_thread failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_get_attachment(message_id: str, attachment_id: str) -> Dict:
    """Download Gmail attachment"""
    try:
        gmail = get_gmail_tools()
        result = gmail.get_attachment(message_id, attachment_id)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_get_attachment failed: {e}")
        return {"success": False, "error": str(e)}


# Message Sending (2 tools)


def gmail_send_message(
    to: List[str],
    subject: str,
    body: str,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    reply_to: Optional[str] = None,
    is_html: bool = False,
    attachments: Optional[List[Dict]] = None,
) -> Dict:
    """Send a new Gmail message with optional attachments"""
    try:
        gmail = get_gmail_tools()
        result = gmail.send_message(
            to=to,
            subject=subject,
            body=body,
            cc=cc,
            bcc=bcc,
            reply_to=reply_to,
            is_html=is_html,
            attachments=attachments,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_send_message failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_create_draft(
    to: List[str],
    subject: str,
    body: str,
    cc: Optional[List[str]] = None,
    bcc: Optional[List[str]] = None,
    reply_to: Optional[str] = None,
    is_html: bool = False,
    attachments: Optional[List[Dict]] = None,
) -> Dict:
    """Create a Gmail draft message without sending, with optional attachments"""
    try:
        gmail = get_gmail_tools()
        result = gmail.create_draft(
            to=to,
            subject=subject,
            body=body,
            cc=cc,
            bcc=bcc,
            reply_to=reply_to,
            is_html=is_html,
            attachments=attachments,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_create_draft failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_reply_to_message(
    message_id: str, body: str, reply_all: bool = False, is_html: bool = False
) -> Dict:
    """Reply to a Gmail message"""
    try:
        gmail = get_gmail_tools()
        result = gmail.reply_to_message(message_id, body, reply_all, is_html)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_reply_to_message failed: {e}")
        return {"success": False, "error": str(e)}


# Labels & Organization (4 tools)


def gmail_list_labels() -> Dict:
    """List all Gmail labels"""
    try:
        gmail = get_gmail_tools()
        result = gmail.list_labels()
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_list_labels failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_modify_labels(
    message_ids: List[str],
    add_labels: Optional[List[str]] = None,
    remove_labels: Optional[List[str]] = None,
) -> Dict:
    """Add or remove labels from Gmail messages"""
    try:
        gmail = get_gmail_tools()
        result = gmail.modify_labels(message_ids, add_labels, remove_labels)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_modify_labels failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_mark_as_read(message_ids: List[str]) -> Dict:
    """Mark Gmail messages as read"""
    try:
        gmail = get_gmail_tools()
        result = gmail.mark_as_read(message_ids)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_mark_as_read failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_mark_as_unread(message_ids: List[str]) -> Dict:
    """Mark Gmail messages as unread"""
    try:
        gmail = get_gmail_tools()
        result = gmail.mark_as_unread(message_ids)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_mark_as_unread failed: {e}")
        return {"success": False, "error": str(e)}


# Batch Operations (2 tools)


def gmail_batch_delete(message_ids: List[str], permanent: bool = False) -> Dict:
    """Delete multiple Gmail messages"""
    try:
        gmail = get_gmail_tools()
        result = gmail.batch_delete(message_ids, permanent)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_batch_delete failed: {e}")
        return {"success": False, "error": str(e)}


def gmail_batch_archive(message_ids: List[str]) -> Dict:
    """Archive multiple Gmail messages (remove INBOX label)"""
    try:
        gmail = get_gmail_tools()
        result = gmail.batch_archive(message_ids)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gmail_batch_archive failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# DRIVE TOOLS (10 tools)
# ============================================================================

# File Search & Listing (3 tools)


def drive_search_files(
    query: str, max_results: int = 20, order_by: str = "modifiedTime desc"
) -> Dict:
    """Search files in Google Drive using Drive API query syntax"""
    try:
        drive = get_drive_tools()
        result = drive.search_files(query, max_results, order_by)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_search_files failed: {e}")
        return {"success": False, "error": str(e)}


def drive_list_files_in_folder(
    folder_id: str, max_results: int = 20, order_by: str = "name"
) -> Dict:
    """List files in a specific Google Drive folder"""
    try:
        drive = get_drive_tools()
        result = drive.list_files_in_folder(folder_id, max_results, order_by)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_list_files_in_folder failed: {e}")
        return {"success": False, "error": str(e)}


def drive_list_recent_files(max_results: int = 20, days: int = 7) -> Dict:
    """List recently modified files in Google Drive"""
    try:
        drive = get_drive_tools()
        result = drive.list_recent_files(max_results, days)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_list_recent_files failed: {e}")
        return {"success": False, "error": str(e)}


# File Reading & Metadata (3 tools)


def drive_get_file_metadata(file_id: str, include_permissions: bool = False) -> Dict:
    """Get detailed metadata for a Google Drive file"""
    try:
        drive = get_drive_tools()
        result = drive.get_file_metadata(file_id, include_permissions)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_get_file_metadata failed: {e}")
        return {"success": False, "error": str(e)}


def drive_read_file_content(file_id: str, mime_type: Optional[str] = None) -> Dict:
    """Read content of a Google Drive file (Docs, Sheets, text files)"""
    try:
        drive = get_drive_tools()
        result = drive.read_file_content(file_id, mime_type)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_read_file_content failed: {e}")
        return {"success": False, "error": str(e)}


def drive_export_google_doc(file_id: str, format: str = "text") -> Dict:
    """Export a Google Doc as text, HTML, or PDF"""
    try:
        drive = get_drive_tools()
        result = drive.export_google_doc(file_id, format)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_export_google_doc failed: {e}")
        return {"success": False, "error": str(e)}


# File Operations (2 tools)


def drive_download_file(file_id: str, destination_path: str) -> Dict:
    """Download a file from Google Drive to local filesystem"""
    try:
        drive = get_drive_tools()
        result = drive.download_file(file_id, destination_path)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_download_file failed: {e}")
        return {"success": False, "error": str(e)}


def drive_upload_file(
    file_path: str,
    name: Optional[str] = None,
    parent_folder_id: Optional[str] = None,
    mime_type: Optional[str] = None,
) -> Dict:
    """Upload a file to Google Drive"""
    try:
        drive = get_drive_tools()
        result = drive.upload_file(file_path, name, parent_folder_id, mime_type)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_upload_file failed: {e}")
        return {"success": False, "error": str(e)}


# Folder Operations (2 tools)


def drive_list_folders(
    parent_folder_id: Optional[str] = None, max_results: int = 20
) -> Dict:
    """List folders in Google Drive"""
    try:
        drive = get_drive_tools()
        result = drive.list_folders(parent_folder_id, max_results)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_list_folders failed: {e}")
        return {"success": False, "error": str(e)}


def drive_create_folder(name: str, parent_folder_id: Optional[str] = None) -> Dict:
    """Create a new folder in Google Drive"""
    try:
        drive = get_drive_tools()
        result = drive.create_folder(name, parent_folder_id)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"drive_create_folder failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GOOGLE SHEETS TOOLS (8 tools)
# ============================================================================

# Spreadsheet Reading (3 tools)


def sheets_get_values(
    spreadsheet_id: str, range: str, value_render_option: str = "FORMATTED_VALUE"
) -> Dict:
    """
    Get values from a Google Sheets range.

    Args:
        spreadsheet_id: The spreadsheet ID from the URL
        range: A1 notation (e.g., "Sheet1!A1:C10", "Sheet1", "A:A")
        value_render_option: FORMATTED_VALUE, UNFORMATTED_VALUE, or FORMULA
    """
    try:
        sheets = get_sheets_tools()
        result = sheets.get_sheet_values(spreadsheet_id, range, value_render_option)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_get_values failed: {e}")
        return {"success": False, "error": str(e)}


def sheets_get_multiple_ranges(
    spreadsheet_id: str, ranges: List[str], value_render_option: str = "FORMATTED_VALUE"
) -> Dict:
    """Get values from multiple ranges in one request (more efficient)"""
    try:
        sheets = get_sheets_tools()
        result = sheets.get_multiple_ranges(spreadsheet_id, ranges, value_render_option)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_get_multiple_ranges failed: {e}")
        return {"success": False, "error": str(e)}


def sheets_get_metadata(spreadsheet_id: str) -> Dict:
    """Get spreadsheet metadata (sheet names, dimensions, etc.)"""
    try:
        sheets = get_sheets_tools()
        result = sheets.get_sheet_metadata(spreadsheet_id)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_get_metadata failed: {e}")
        return {"success": False, "error": str(e)}


# Data Writing (3 tools)


def sheets_update_values(
    spreadsheet_id: str, range: str, values: List[List], value_input_option: str = "RAW"
) -> Dict:
    """
    Update values in a spreadsheet range.

    Args:
        spreadsheet_id: The spreadsheet ID
        range: A1 notation (e.g., "Sheet1!A1:C3")
        values: 2D array [[row1], [row2], ...]
        value_input_option: RAW or USER_ENTERED
    """
    try:
        sheets = get_sheets_tools()
        result = sheets.update_values(spreadsheet_id, range, values, value_input_option)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_update_values failed: {e}")
        return {"success": False, "error": str(e)}


def sheets_append_values(
    spreadsheet_id: str, range: str, values: List[List], value_input_option: str = "RAW"
) -> Dict:
    """Append rows to the end of a sheet"""
    try:
        sheets = get_sheets_tools()
        result = sheets.append_values(spreadsheet_id, range, values, value_input_option)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_append_values failed: {e}")
        return {"success": False, "error": str(e)}


def sheets_batch_update(
    spreadsheet_id: str, updates: List[Dict], value_input_option: str = "RAW"
) -> Dict:
    """Perform multiple range updates in one request (efficient)"""
    try:
        sheets = get_sheets_tools()
        result = sheets.batch_update_values(spreadsheet_id, updates, value_input_option)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_batch_update failed: {e}")
        return {"success": False, "error": str(e)}


# Range Operations (2 tools)


def sheets_clear_range(spreadsheet_id: str, range: str) -> Dict:
    """Clear values from a range (keeps formatting)"""
    try:
        sheets = get_sheets_tools()
        result = sheets.clear_range(spreadsheet_id, range)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_clear_range failed: {e}")
        return {"success": False, "error": str(e)}


def sheets_copy_paste(
    spreadsheet_id: str,
    source_range: str,
    destination_range: str,
    paste_type: str = "NORMAL",
) -> Dict:
    """Copy data from one range to another"""
    try:
        sheets = get_sheets_tools()
        result = sheets.copy_paste_range(
            spreadsheet_id, source_range, destination_range, paste_type
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_copy_paste failed: {e}")
        return {"success": False, "error": str(e)}


def sheets_spreadsheet_batch_update(spreadsheet_id: str, requests: List[Dict]) -> Dict:
    """Execute batch update for spreadsheet formatting, structure, and validation"""
    try:
        sheets = get_sheets_tools()
        result = sheets.spreadsheet_batch_update(spreadsheet_id, requests)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_spreadsheet_batch_update failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# GOOGLE CALENDAR TOOLS (9 tools)
# ============================================================================


def gcal_list_calendars(show_deleted: bool = False, show_hidden: bool = False) -> Dict:
    """List user's Google Calendars"""
    try:
        calendar = get_calendar_tools()
        result = calendar.list_calendars(show_deleted, show_hidden)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gcal_list_calendars failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_get_primary_calendar() -> Dict:
    """Get primary calendar details"""
    try:
        calendar = get_calendar_tools()
        result = calendar.get_primary_calendar()
        return {"success": True, "calendar": result}
    except Exception as e:
        logger.error(f"gcal_get_primary_calendar failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_list_events(
    calendar_id: str = "primary",
    time_min: Optional[str] = None,
    time_max: Optional[str] = None,
    max_results: int = 10,
    order_by: str = "startTime",
    single_events: bool = True,
    q: Optional[str] = None,
) -> Dict:
    """List calendar events in a date range"""
    try:
        calendar = get_calendar_tools()
        result = calendar.list_events(
            calendar_id=calendar_id,
            time_min=time_min,
            time_max=time_max,
            max_results=max_results,
            order_by=order_by,
            single_events=single_events,
            q=q,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gcal_list_events failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_get_event(event_id: str, calendar_id: str = "primary") -> Dict:
    """Get specific calendar event"""
    try:
        calendar = get_calendar_tools()
        result = calendar.get_event(event_id, calendar_id)
        return {"success": True, "event": result}
    except Exception as e:
        logger.error(f"gcal_get_event failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_search_events(
    query: str,
    calendar_id: str = "primary",
    time_min: Optional[str] = None,
    time_max: Optional[str] = None,
    max_results: int = 25,
) -> Dict:
    """Search calendar events by text"""
    try:
        calendar = get_calendar_tools()
        result = calendar.search_events(
            query=query,
            calendar_id=calendar_id,
            time_min=time_min,
            time_max=time_max,
            max_results=max_results,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gcal_search_events failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_create_event(
    summary: str,
    start: str,
    end: str,
    calendar_id: str = "primary",
    description: Optional[str] = None,
    location: Optional[str] = None,
    attendees: Optional[List[str]] = None,
    all_day: bool = False,
    timezone: Optional[str] = None,
) -> Dict:
    """Create a calendar event"""
    try:
        calendar = get_calendar_tools()
        result = calendar.create_event(
            summary=summary,
            start=start,
            end=end,
            calendar_id=calendar_id,
            description=description,
            location=location,
            attendees=attendees,
            all_day=all_day,
            timezone=timezone,
        )
        return {"success": True, "event": result}
    except Exception as e:
        logger.error(f"gcal_create_event failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_quick_add(text: str, calendar_id: str = "primary") -> Dict:
    """Create event from natural language (e.g., 'Lunch with John tomorrow at noon')"""
    try:
        calendar = get_calendar_tools()
        result = calendar.quick_add_event(text, calendar_id)
        return {"success": True, "event": result}
    except Exception as e:
        logger.error(f"gcal_quick_add failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_update_event(
    event_id: str,
    calendar_id: str = "primary",
    summary: Optional[str] = None,
    start: Optional[str] = None,
    end: Optional[str] = None,
    description: Optional[str] = None,
    location: Optional[str] = None,
    attendees: Optional[List[str]] = None,
    all_day: Optional[bool] = None,
) -> Dict:
    """Update an existing calendar event"""
    try:
        calendar = get_calendar_tools()
        result = calendar.update_event(
            event_id=event_id,
            calendar_id=calendar_id,
            summary=summary,
            start=start,
            end=end,
            description=description,
            location=location,
            attendees=attendees,
            all_day=all_day,
        )
        return {"success": True, "event": result}
    except Exception as e:
        logger.error(f"gcal_update_event failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_delete_event(
    event_id: str, calendar_id: str = "primary", send_notifications: bool = True
) -> Dict:
    """Delete a calendar event"""
    try:
        calendar = get_calendar_tools()
        result = calendar.delete_event(event_id, calendar_id, send_notifications)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gcal_delete_event failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# CALENDAR TOOLS - PHASE 4: ADVANCED FEATURES (4 tools)
# ============================================================================


def gcal_create_recurring_event(
    summary: str,
    start: str,
    end: str,
    recurrence_rule: str,
    calendar_id: str = "primary",
    description: Optional[str] = None,
    location: Optional[str] = None,
    attendees: Optional[List[str]] = None,
    count: Optional[int] = None,
    until: Optional[str] = None,
    timezone: Optional[str] = None,
) -> Dict:
    """Create a recurring calendar event"""
    try:
        calendar = get_calendar_tools()
        result = calendar.create_recurring_event(
            summary=summary,
            start=start,
            end=end,
            recurrence_rule=recurrence_rule,
            calendar_id=calendar_id,
            description=description,
            location=location,
            attendees=attendees,
            count=count,
            until=until,
            timezone=timezone,
        )
        return {"success": True, "event": result}
    except Exception as e:
        logger.error(f"gcal_create_recurring_event failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_list_recurring_instances(
    event_id: str,
    calendar_id: str = "primary",
    time_min: Optional[str] = None,
    time_max: Optional[str] = None,
    max_results: int = 10,
) -> Dict:
    """List instances of a recurring event"""
    try:
        calendar = get_calendar_tools()
        result = calendar.list_recurring_instances(
            event_id=event_id,
            calendar_id=calendar_id,
            time_min=time_min,
            time_max=time_max,
            max_results=max_results,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gcal_list_recurring_instances failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_check_freebusy(
    time_min: str, time_max: str, calendar_ids: Optional[List[str]] = None
) -> Dict:
    """Check free/busy status for calendars"""
    try:
        calendar = get_calendar_tools()
        result = calendar.check_freebusy(
            time_min=time_min, time_max=time_max, calendar_ids=calendar_ids
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gcal_check_freebusy failed: {e}")
        return {"success": False, "error": str(e)}


def gcal_find_available_slots(
    time_min: str,
    time_max: str,
    duration_minutes: int = 60,
    calendar_id: str = "primary",
    working_hours_start: int = 9,
    working_hours_end: int = 17,
) -> Dict:
    """Find available time slots in a date range"""
    try:
        calendar = get_calendar_tools()
        result = calendar.find_available_slots(
            time_min=time_min,
            time_max=time_max,
            duration_minutes=duration_minutes,
            calendar_id=calendar_id,
            working_hours_start=working_hours_start,
            working_hours_end=working_hours_end,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"gcal_find_available_slots failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# PAGESPEED INSIGHTS TOOLS (2 tools)
# ============================================================================


def pagespeed_run_analysis(
    url: str,
    strategy: str = "mobile",
    categories: Optional[List[str]] = None,
    locale: str = "en",
) -> Dict:
    """Run PageSpeed Insights analysis on a URL"""
    try:
        credentials = load_credentials()
        pagespeed = PageSpeedTools(credentials)
        result = pagespeed.run_analysis(url, strategy, categories, locale)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"pagespeed_run_analysis failed: {e}")
        return {"success": False, "error": str(e)}


def pagespeed_compare_mobile_desktop(
    url: str, categories: Optional[List[str]] = None
) -> Dict:
    """Compare mobile and desktop PageSpeed analysis"""
    try:
        credentials = load_credentials()
        pagespeed = PageSpeedTools(credentials)
        result = pagespeed.compare_mobile_desktop(url, categories)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"pagespeed_compare_mobile_desktop failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# SHEETS SEMANTIC TOOLS (3 tools)
# ============================================================================


def sheets_find_rows(
    spreadsheet_id: str,
    sheet_name: str,
    header_row: int = 1,
    filters: Optional[Dict] = None,
) -> Dict:
    """Find rows in a Google Sheet by header-based filters."""
    try:
        sheets = get_sheets_tools()
        result = sheets.find_rows(spreadsheet_id, sheet_name, header_row, filters)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_find_rows failed: {e}")
        return {"success": False, "error": str(e)}


def sheets_update_cell_by_lookup(
    spreadsheet_id: str,
    sheet_name: str,
    header_row: int = 1,
    row_match: Optional[Dict] = None,
    column_name: str = "",
    new_value: str = "",
) -> Dict:
    """Update a single cell found by header-based row lookup."""
    try:
        sheets = get_sheets_tools()
        result = sheets.update_cell_by_lookup(
            spreadsheet_id, sheet_name, header_row, row_match, column_name, new_value
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_update_cell_by_lookup failed: {e}")
        return {"success": False, "error": str(e)}


def sheets_update_row_by_lookup(
    spreadsheet_id: str,
    sheet_name: str,
    header_row: int = 1,
    row_match: Optional[Dict] = None,
    updates: Optional[Dict] = None,
) -> Dict:
    """Update multiple cells in a row found by header-based lookup."""
    try:
        sheets = get_sheets_tools()
        result = sheets.update_row_by_lookup(
            spreadsheet_id, sheet_name, header_row, row_match, updates
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"sheets_update_row_by_lookup failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# DOCS TOOLS (4 tools)
# ============================================================================


def docs_create_document(
    title: str,
    content: str = "",
    parent_folder_id: Optional[str] = None,
) -> Dict:
    """Create a native Google Doc with optional content and target folder."""
    try:
        docs = get_docs_tools()
        result = docs.create_document(title, content, parent_folder_id)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_create_document failed: {e}")
        return {"success": False, "error": str(e)}


def docs_get_document_structure(document_id: str) -> Dict:
    """Get block-level structure of a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.get_document_structure(document_id)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_get_document_structure failed: {e}")
        return {"success": False, "error": str(e)}


def docs_replace_text(
    document_id: str,
    old_text: str,
    new_text: str,
    match_case: bool = True,
) -> Dict:
    """Global find-and-replace in a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.replace_text(document_id, old_text, new_text, match_case)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_replace_text failed: {e}")
        return {"success": False, "error": str(e)}


def docs_edit_block(
    document_id: str,
    anchor: Dict,
    expected_text: str,
    new_text: str,
) -> Dict:
    """Edit a single block in a Google Doc using anchored patch with expected_text safety."""
    try:
        docs = get_docs_tools()
        result = docs.edit_block(document_id, anchor, expected_text, new_text)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_edit_block failed: {e}")
        return {"success": False, "error": str(e)}


def docs_insert_section_after_heading(
    document_id: str,
    after_heading: str,
    section_heading: str,
    content: str,
    heading_level: int = 2,
    format_markdown: bool = True,
) -> Dict:
    """Insert a new section after an existing heading section in a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.insert_section_after_heading(
            document_id,
            after_heading,
            section_heading,
            content,
            heading_level=heading_level,
            format_markdown=format_markdown,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_insert_section_after_heading failed: {e}")
        return {"success": False, "error": str(e)}


def docs_replace_section_by_heading(
    document_id: str,
    section_heading: str,
    content: str,
    new_heading: Optional[str] = None,
    heading_level: Optional[int] = None,
    format_markdown: bool = True,
) -> Dict:
    """Replace an existing heading section in a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.replace_section_by_heading(
            document_id,
            section_heading,
            content,
            new_heading=new_heading,
            heading_level=heading_level,
            format_markdown=format_markdown,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_replace_section_by_heading failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# DOCS FORMATTING TOOLS (3 tools)
# ============================================================================


def docs_format_text(
    document_id: str,
    target: Dict,
    bold: bool = None,
    italic: bool = None,
    underline: bool = None,
    strikethrough: bool = None,
    font_size: int = None,
    foreground_color: str = None,
    link_url: str = None,
) -> Dict:
    """Apply text-level formatting to targeted text in a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.format_text(
            document_id,
            target,
            bold=bold,
            italic=italic,
            underline=underline,
            strikethrough=strikethrough,
            font_size=font_size,
            foreground_color=foreground_color,
            link_url=link_url,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_format_text failed: {e}")
        return {"success": False, "error": str(e)}


def docs_format_paragraph(
    document_id: str,
    target: Dict,
    named_style: str = None,
    alignment: str = None,
    line_spacing: float = None,
    space_above: int = None,
    space_below: int = None,
    indent_start: int = None,
) -> Dict:
    """Apply paragraph-level formatting to targeted paragraphs in a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.format_paragraph(
            document_id,
            target,
            named_style=named_style,
            alignment=alignment,
            line_spacing=line_spacing,
            space_above=space_above,
            space_below=space_below,
            indent_start=indent_start,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_format_paragraph failed: {e}")
        return {"success": False, "error": str(e)}


def docs_apply_list(
    document_id: str,
    target: Dict,
    list_type: str = "BULLET",
) -> Dict:
    """Apply or remove list formatting on targeted paragraphs in a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.apply_list(document_id, target, list_type=list_type)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_apply_list failed: {e}")
        return {"success": False, "error": str(e)}


def docs_format_markdown(document_id: str) -> Dict:
    """Deterministic post-create markdown cleanup for a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.format_markdown(document_id)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_format_markdown failed: {e}")
        return {"success": False, "error": str(e)}


def docs_insert_image(
    document_id: str,
    insert_at: Dict,
    image_url: str,
    width: int = None,
    height: int = None,
) -> Dict:
    """Insert an image from an HTTPS URL into a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.insert_image(
            document_id, insert_at, image_url, width=width, height=height
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_insert_image failed: {e}")
        return {"success": False, "error": str(e)}


def docs_compose_report(
    title: str,
    sections: list,
    subtitle: str = None,
    parent_folder_id: str = None,
    include_provenance: bool = True,
) -> Dict:
    """Create a polished Google Doc report from structured section data."""
    try:
        docs = get_docs_tools()
        result = docs.compose_report(
            title,
            sections,
            subtitle=subtitle,
            parent_folder_id=parent_folder_id,
            include_provenance=include_provenance,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_compose_report failed: {e}")
        return {"success": False, "error": str(e)}


def docs_append_to_section(
    document_id: str,
    section_heading: str,
    content: str,
    format_markdown: bool = True,
) -> Dict:
    """Append content to the end of an existing section in a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.append_to_section(
            document_id, section_heading, content,
            format_markdown=format_markdown,
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_append_to_section failed: {e}")
        return {"success": False, "error": str(e)}


def docs_qa_check(
    document_id: str,
    expected_sections: list = None,
) -> Dict:
    """Run quality assurance checks on a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.qa_check(document_id, expected_sections=expected_sections)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_qa_check failed: {e}")
        return {"success": False, "error": str(e)}


def docs_insert_table(
    document_id: str, insert_at: Dict, rows: int, columns: int
) -> Dict:
    """Insert an N×M table at a target position in a Google Doc."""
    try:
        docs = get_docs_tools()
        result = docs.insert_table(document_id, insert_at, rows, columns)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_insert_table failed: {e}")
        return {"success": False, "error": str(e)}


def docs_update_table_cells(document_id: str, table_index: int, cells: list) -> Dict:
    """Populate cell text by row/column position in a Google Doc table."""
    try:
        docs = get_docs_tools()
        result = docs.update_table_cells(document_id, table_index, cells)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_update_table_cells failed: {e}")
        return {"success": False, "error": str(e)}


def docs_share_document(
    document_id: str,
    email: str,
    role: str = "reader",
    notify: bool = True,
) -> Dict:
    """Share a Google Doc with a specific collaborator by email."""
    try:
        docs = get_docs_tools()
        result = docs.share_document(document_id, email, role=role, notify=notify)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"docs_share_document failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# SLIDES TOOLS (3 tools)
# ============================================================================


def slides_get_presentation_structure(presentation_id: str) -> Dict:
    """Get slide-and-shape-level structure of a Google Slides deck."""
    try:
        slides = get_slides_tools()
        result = slides.get_presentation_structure(presentation_id)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"slides_get_presentation_structure failed: {e}")
        return {"success": False, "error": str(e)}


def slides_replace_text(
    presentation_id: str,
    old_text: str,
    new_text: str,
    match_case: bool = True,
) -> Dict:
    """Global find-and-replace in a Google Slides presentation."""
    try:
        slides = get_slides_tools()
        result = slides.replace_text(presentation_id, old_text, new_text, match_case)
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"slides_replace_text failed: {e}")
        return {"success": False, "error": str(e)}


def slides_edit_shape_text(
    presentation_id: str,
    anchor: Dict,
    expected_text: str,
    new_text: str,
) -> Dict:
    """Edit text in a single shape using anchored patch with expected_text safety."""
    try:
        slides = get_slides_tools()
        result = slides.edit_shape_text(
            presentation_id, anchor, expected_text, new_text
        )
        return {"success": True, **result}
    except Exception as e:
        logger.error(f"slides_edit_shape_text failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# HELPER TOOLS (1 tool)
# ============================================================================


def summary() -> Dict:
    """Get unified summary of all accessible GA4/GSC/GMC resources"""
    try:
        ga4_summary = get_account_summaries()
        gsc_summary = list_gsc_sites()
        gmc_summary = gmc_accounts_list()

        return {
            "success": True,
            "ga4": {
                "accounts": ga4_summary.get("total_accounts", 0),
                "properties": ga4_summary.get("total_properties", 0),
                "properties_list": [],  # Could expand this
            },
            "gsc": {
                "sites": gsc_summary.get("count", 0),
                "sites_list": gsc_summary.get("sites", []),
            },
            "gmc": {
                "accounts": gmc_summary.get("total_accounts", 0),
                "accounts_list": gmc_summary.get("accounts", []),
            },
        }

    except Exception as e:
        logger.error(f"Summary failed: {e}")
        return {"success": False, "error": str(e)}


# ============================================================================
# TOOLS REGISTRY - ALL 37 TOOLS
# ============================================================================

TOOLS = [
    # GA4 - Account & Property Management
    {
        "name": "get_account_summaries",
        "description": "Get all GA4 account summaries accessible to the user. Returns accounts with their properties.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_property_details",
        "description": "Get detailed metadata for a GA4 property including timezone, currency, industry category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {
                    "type": "string",
                    "description": "GA4 property ID (e.g., '[CLIENT_PROPERTY_ID]')",
                }
            },
            "required": ["property_id"],
        },
    },
    {
        "name": "find_ga4_property",
        "description": "Find GA4 property by fuzzy search across all accessible properties. Useful when user mentions property by name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Search term (e.g., 'gatedepot', 'gate depot', '[CLIENT_PROPERTY_ID]')",
                }
            },
            "required": ["query"],
        },
    },
    # GA4 - Data Streams
    {
        "name": "list_data_streams",
        "description": "List all data streams for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "get_data_stream",
        "description": "Get detailed info for a specific data stream.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "stream_id": {"type": "string"},
            },
            "required": ["property_id", "stream_id"],
        },
    },
    # GA4 - Google Ads
    {
        "name": "list_google_ads_links",
        "description": "List Google Ads links for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "find_google_ads_link",
        "description": "Find Google Ads links (alias for list_google_ads_links).",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    # GA4 - Custom Dimensions & Metrics
    {
        "name": "get_custom_dimensions_and_metrics",
        "description": "Get all custom dimensions and metrics for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "list_custom_dimensions",
        "description": "List all custom dimensions.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "list_custom_metrics",
        "description": "List all custom metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "get_custom_dimension",
        "description": "Get specific custom dimension details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "dimension_name": {"type": "string"},
            },
            "required": ["property_id", "dimension_name"],
        },
    },
    {
        "name": "get_custom_metric",
        "description": "Get specific custom metric details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "metric_name": {"type": "string"},
            },
            "required": ["property_id", "metric_name"],
        },
    },
    # GA4 - Conversions & Key Events
    {
        "name": "list_conversion_events",
        "description": "List all conversion events for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "get_conversion_event",
        "description": "Get specific conversion event details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "event_name": {"type": "string"},
            },
            "required": ["property_id", "event_name"],
        },
    },
    {
        "name": "list_key_events",
        "description": "List all key events (formerly conversions).",
        "inputSchema": {
            "type": "object",
            "properties": {"property_id": {"type": "string"}},
            "required": ["property_id"],
        },
    },
    {
        "name": "get_key_event",
        "description": "Get specific key event details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "event_name": {"type": "string"},
            },
            "required": ["property_id", "event_name"],
        },
    },
    # GA4 - Measurement Protocol
    {
        "name": "list_measurement_protocol_secrets",
        "description": "List Measurement Protocol secrets for server-side tracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "stream_id": {"type": "string"},
            },
            "required": ["property_id", "stream_id"],
        },
    },
    {
        "name": "get_measurement_protocol_secret",
        "description": "Get specific Measurement Protocol secret.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "stream_id": {"type": "string"},
                "secret_name": {"type": "string"},
            },
            "required": ["property_id", "stream_id", "secret_name"],
        },
    },
    # GA4 - Reporting (Enhanced + New)
    {
        "name": "run_ga4_report",
        "description": """Run basic GA4 report. Returns pre-calculated metric totals to avoid LLM arithmetic errors.

CRITICAL REVENUE METRICS:
- Use 'totalRevenue' for revenue queries (NOT 'revenue'!)
- Use 'purchaseRevenue' for e-commerce purchase revenue specifically
- Use 'transactions' for transaction counts (returns count, not $)

VALID GA4 METRICS (use these exact names):
- totalRevenue: Total revenue in USD (all sources)
- purchaseRevenue: E-commerce purchase revenue
- transactions: Number of completed transactions (count)
- ecommercePurchases: Count of purchase events (count)
- sessions: Number of sessions
- activeUsers: Number of active users
- screenPageViews: Number of page views
- eventCount: Number of events
- averageSessionDuration: Average session length in seconds

PARAMETER FORMATS:
- start_date: YYYY-MM-DD format (e.g., '2025-10-25') or 'yesterday'/'today'/'NdaysAgo'
- end_date: YYYY-MM-DD format (e.g., '2025-11-13') or 'yesterday'/'today'/'NdaysAgo'
- dimensions: Array of dimension names (e.g., ['date', 'pagePath'])
- metrics: Array of metric names from the list above

DIMENSION EXAMPLES (for dimensions parameter):
- date: Daily breakdown (API returns YYYYMMDD format)
- pagePath: By page URL
- eventName: By event type
- country: By geographic region

For full GA4 API schema: https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema""",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "metrics": {"type": "array", "items": {"type": "string"}},
            },
            "required": [
                "property_id",
                "start_date",
                "end_date",
                "dimensions",
                "metrics",
            ],
        },
    },
    {
        "name": "run_report",
        "description": """Run advanced GA4 report with filtering, sorting, and multiple date ranges. Pre-calculates all metric totals server-side.

REVENUE METRICS: Use 'totalRevenue' for revenue (NOT 'revenue'!), 'purchaseRevenue' for e-commerce only.
COMMON METRICS: totalRevenue, purchaseRevenue, transactions (count!), sessions, activeUsers, screenPageViews
See run_ga4_report for full metric list.""",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "date_ranges": {"type": "array", "items": {"type": "object"}},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "metrics": {"type": "array", "items": {"type": "string"}},
                "dimension_filter": {"type": "object"},
                "metric_filter": {"type": "object"},
                "order_bys": {"type": "array", "items": {"type": "object"}},
                "limit": {"type": "integer"},
            },
            "required": ["property_id", "date_ranges", "dimensions", "metrics"],
        },
    },
    {
        "name": "run_realtime_report",
        "description": "Get real-time GA4 data (last 30 minutes). Shows active users right now.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "metrics": {"type": "array", "items": {"type": "string"}},
                "limit": {"type": "integer"},
            },
            "required": ["property_id", "dimensions", "metrics"],
        },
    },
    {
        "name": "list_ga4_properties",
        "description": "List all accessible GA4 properties.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_ga4_top_pages",
        "description": "Get top-performing pages from GA4.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["property_id", "start_date", "end_date"],
        },
    },
    # GSC Tools
    {
        "name": "query_gsc_analytics",
        "description": "Query Google Search Console analytics (basic).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "site_url": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["site_url", "start_date", "end_date"],
        },
    },
    {
        "name": "list_gsc_sites",
        "description": "List all verified Google Search Console sites.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "get_gsc_top_queries",
        "description": "Get top search queries from GSC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "site_url": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "limit": {"type": "integer", "default": 10},
            },
            "required": ["site_url", "start_date", "end_date"],
        },
    },
    {
        "name": "gsc_search_analytics_query",
        "description": "Run advanced Search Console analytics query with multiple dimensions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "site_url": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "row_limit": {"type": "integer", "default": 1000},
            },
            "required": ["site_url", "start_date", "end_date", "dimensions"],
        },
    },
    {
        "name": "gsc_sitemaps_list",
        "description": "List all sitemaps for a GSC property.",
        "inputSchema": {
            "type": "object",
            "properties": {"site_url": {"type": "string"}},
            "required": ["site_url"],
        },
    },
    {
        "name": "find_gsc_site",
        "description": "Find GSC site by fuzzy search.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    # GMC Tools
    {
        "name": "gmc_accounts_list",
        "description": "List all Google Merchant Center accounts.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "gmc_accounts_get",
        "description": "Get detailed metadata for GMC account.",
        "inputSchema": {
            "type": "object",
            "properties": {"merchant_id": {"type": "string"}},
            "required": ["merchant_id"],
        },
    },
    {
        "name": "gmc_accounts_issues_list",
        "description": "List all account-level issues for GMC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"},
                "page_size": {"type": "integer", "default": 100},
            },
            "required": ["merchant_id"],
        },
    },
    {
        "name": "gmc_products_list",
        "description": "List products in GMC with pagination support.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"},
                "page_size": {"type": "integer", "default": 100},
                "page_token": {"type": "string"},
            },
            "required": ["merchant_id"],
        },
    },
    {
        "name": "gmc_products_get",
        "description": "Get detailed info for specific GMC product.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"},
                "product_id": {"type": "string"},
            },
            "required": ["merchant_id", "product_id"],
        },
    },
    {
        "name": "find_gmc_account",
        "description": "Find GMC account by fuzzy search.",
        "inputSchema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    # Gmail Tools - Search & Listing
    {
        "name": "gmail_search_messages",
        "description": "Search Gmail messages using Gmail query syntax (e.g., 'from:support@example.com is:unread').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Gmail search query"},
                "max_results": {"type": "integer", "default": 10},
                "include_spam_trash": {"type": "boolean", "default": False},
            },
            "required": ["query"],
        },
    },
    {
        "name": "gmail_list_messages",
        "description": "List Gmail messages in mailbox or by label.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "label_ids": {"type": "array", "items": {"type": "string"}},
                "max_results": {"type": "integer", "default": 10},
                "page_token": {"type": "string"},
            },
            "required": [],
        },
    },
    {
        "name": "gmail_list_threads",
        "description": "List Gmail email threads.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "label_ids": {"type": "array", "items": {"type": "string"}},
                "max_results": {"type": "integer", "default": 10},
            },
            "required": [],
        },
    },
    # Gmail Tools - Message Reading
    {
        "name": "gmail_get_message",
        "description": "Get full Gmail message details including body and attachments.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string", "description": "Gmail message ID"},
                "format": {
                    "type": "string",
                    "default": "full",
                    "enum": ["full", "metadata", "minimal"],
                },
            },
            "required": ["message_id"],
        },
    },
    {
        "name": "gmail_get_thread",
        "description": "Get all messages in a Gmail thread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "thread_id": {"type": "string", "description": "Gmail thread ID"},
                "format": {"type": "string", "default": "full"},
            },
            "required": ["thread_id"],
        },
    },
    {
        "name": "gmail_get_attachment",
        "description": "Download a Gmail attachment.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string"},
                "attachment_id": {"type": "string"},
            },
            "required": ["message_id", "attachment_id"],
        },
    },
    # Gmail Tools - Message Sending
    {
        "name": "gmail_send_message",
        "description": "Send a new Gmail message with optional file attachments. Prefer markdown body content; the system auto-formats markdown into styled HTML. Set is_html=true only for complete pre-rendered HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Recipient email addresses",
                },
                "subject": {"type": "string"},
                "body": {
                    "type": "string",
                    "description": "Email body in markdown format (preferred). Markdown is automatically converted to styled HTML email.",
                },
                "cc": {"type": "array", "items": {"type": "string"}},
                "bcc": {"type": "array", "items": {"type": "string"}},
                "reply_to": {"type": "string"},
                "is_html": {
                    "type": "boolean",
                    "default": False,
                    "description": "Set true only when body already contains complete pre-rendered HTML. Keep false for markdown or plain text.",
                },
                "attachments": {
                    "type": "array",
                    "description": "List of file attachments. Three modes: local path, base64 content, or Drive file ID.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Local file path to attach",
                            },
                            "content": {
                                "type": "string",
                                "description": "Base64-encoded file content (alternative to path)",
                            },
                            "drive_file_id": {
                                "type": "string",
                                "description": "Google Drive file ID to attach. Google Workspace files (Docs/Sheets/Slides) are exported automatically.",
                            },
                            "export_format": {
                                "type": "string",
                                "description": "Export format for Google Workspace files: pdf, docx, xlsx, csv, pptx, txt, html. Defaults to pdf for Docs/Slides, xlsx for Sheets.",
                            },
                            "filename": {
                                "type": "string",
                                "description": "Override filename (required if using content)",
                            },
                            "content_type": {
                                "type": "string",
                                "description": "MIME type override (optional)",
                            },
                        },
                    },
                },
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "gmail_create_draft",
        "description": "Create a Gmail draft message without sending, with optional attachments. Prefer markdown body content; the system auto-formats markdown into styled HTML. Set is_html=true only for complete pre-rendered HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "to": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Recipient email addresses",
                },
                "subject": {"type": "string", "description": "Email subject"},
                "body": {
                    "type": "string",
                    "description": "Email body in markdown format (preferred). Markdown is automatically converted to styled HTML email.",
                },
                "cc": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "CC recipients",
                },
                "bcc": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "BCC recipients",
                },
                "reply_to": {"type": "string", "description": "Reply-to address"},
                "is_html": {
                    "type": "boolean",
                    "default": False,
                    "description": "Set true only when body already contains complete pre-rendered HTML. Keep false for markdown or plain text.",
                },
                "attachments": {
                    "type": "array",
                    "description": "List of file attachments. Three modes: local path, base64 content, or Drive file ID.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {
                                "type": "string",
                                "description": "Local file path to attach",
                            },
                            "content": {
                                "type": "string",
                                "description": "Base64-encoded file content (alternative to path)",
                            },
                            "drive_file_id": {
                                "type": "string",
                                "description": "Google Drive file ID to attach. Google Workspace files are exported automatically.",
                            },
                            "export_format": {
                                "type": "string",
                                "description": "Export format for Google Workspace files: pdf, docx, xlsx, csv, pptx, txt, html.",
                            },
                            "filename": {
                                "type": "string",
                                "description": "Override filename (required if using content)",
                            },
                            "content_type": {
                                "type": "string",
                                "description": "MIME type override (optional)",
                            },
                        },
                    },
                },
            },
            "required": ["to", "subject", "body"],
        },
    },
    {
        "name": "gmail_reply_to_message",
        "description": "Reply to an existing Gmail message. Prefer markdown body content; the system auto-formats markdown into styled HTML. Set is_html=true only for complete pre-rendered HTML.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_id": {"type": "string"},
                "body": {
                    "type": "string",
                    "description": "Reply body in markdown format (preferred). Markdown is automatically converted to styled HTML email.",
                },
                "reply_all": {"type": "boolean", "default": False},
                "is_html": {
                    "type": "boolean",
                    "default": False,
                    "description": "Set true only when body already contains complete pre-rendered HTML. Keep false for markdown or plain text.",
                },
            },
            "required": ["message_id", "body"],
        },
    },
    # Gmail Tools - Labels & Organization
    {
        "name": "gmail_list_labels",
        "description": "List all Gmail labels (folders).",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "gmail_modify_labels",
        "description": "Add or remove labels from Gmail messages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}},
                "add_labels": {"type": "array", "items": {"type": "string"}},
                "remove_labels": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["message_ids"],
        },
    },
    {
        "name": "gmail_mark_as_read",
        "description": "Mark Gmail messages as read.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["message_ids"],
        },
    },
    {
        "name": "gmail_mark_as_unread",
        "description": "Mark Gmail messages as unread.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["message_ids"],
        },
    },
    # Gmail Tools - Batch Operations
    {
        "name": "gmail_batch_delete",
        "description": "Delete multiple Gmail messages (move to trash or permanently delete).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}},
                "permanent": {"type": "boolean", "default": False},
            },
            "required": ["message_ids"],
        },
    },
    {
        "name": "gmail_batch_archive",
        "description": "Archive multiple Gmail messages (remove from INBOX).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "message_ids": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["message_ids"],
        },
    },
    # Drive Tools - File Search & Listing
    {
        "name": "drive_search_files",
        "description": "Search files in Google Drive using Drive API query syntax (name contains 'X', mimeType='Y', starred = true, etc.).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Drive API query syntax"},
                "max_results": {"type": "integer", "default": 20},
                "order_by": {"type": "string", "default": "modifiedTime desc"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "drive_list_files_in_folder",
        "description": "List files in a specific Google Drive folder.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "folder_id": {"type": "string"},
                "max_results": {"type": "integer", "default": 20},
                "order_by": {"type": "string", "default": "name"},
            },
            "required": ["folder_id"],
        },
    },
    {
        "name": "drive_list_recent_files",
        "description": "List recently modified files in Google Drive.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "max_results": {"type": "integer", "default": 20},
                "days": {"type": "integer", "default": 7},
            },
            "required": [],
        },
    },
    # Drive Tools - File Reading & Metadata
    {
        "name": "drive_get_file_metadata",
        "description": "Get detailed metadata for a Google Drive file.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string"},
                "include_permissions": {"type": "boolean", "default": False},
            },
            "required": ["file_id"],
        },
    },
    {
        "name": "drive_read_file_content",
        "description": "Read content of a Google Drive file (Docs, Sheets, text files, PDFs).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string"},
                "mime_type": {"type": "string"},
            },
            "required": ["file_id"],
        },
    },
    {
        "name": "drive_export_google_doc",
        "description": "Export a Google Doc as text, HTML, PDF, or DOCX.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string"},
                "format": {
                    "type": "string",
                    "default": "text",
                    "enum": ["text", "html", "pdf", "docx"],
                },
            },
            "required": ["file_id"],
        },
    },
    # Drive Tools - File Operations
    {
        "name": "drive_download_file",
        "description": "Download a file from Google Drive to local filesystem.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_id": {"type": "string"},
                "destination_path": {"type": "string"},
            },
            "required": ["file_id", "destination_path"],
        },
    },
    {
        "name": "drive_upload_file",
        "description": "Upload a file to Google Drive.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "name": {"type": "string"},
                "parent_folder_id": {"type": "string"},
                "mime_type": {"type": "string"},
            },
            "required": ["file_path"],
        },
    },
    # Drive Tools - Folder Operations
    {
        "name": "drive_list_folders",
        "description": "List folders in Google Drive.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "parent_folder_id": {"type": "string"},
                "max_results": {"type": "integer", "default": 20},
            },
            "required": [],
        },
    },
    {
        "name": "drive_create_folder",
        "description": "Create a new folder in Google Drive.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "parent_folder_id": {"type": "string"},
            },
            "required": ["name"],
        },
    },
    # Google Sheets Tools
    {
        "name": "sheets_get_values",
        "description": "Get values from a Google Sheets range. Supports A1 notation (Sheet1!A1:C10, Sheet1, A:A, 1:1).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The spreadsheet ID from the URL",
                },
                "range": {
                    "type": "string",
                    "description": "A1 notation range (e.g., 'Sheet1!A1:C10', 'Sheet1', 'A:A')",
                },
                "value_render_option": {
                    "type": "string",
                    "description": "FORMATTED_VALUE, UNFORMATTED_VALUE, or FORMULA",
                },
            },
            "required": ["spreadsheet_id", "range"],
        },
    },
    {
        "name": "sheets_get_multiple_ranges",
        "description": "Get values from multiple ranges in one efficient request.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "ranges": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of A1 notation ranges",
                },
                "value_render_option": {
                    "type": "string",
                    "description": "FORMATTED_VALUE, UNFORMATTED_VALUE, or FORMULA",
                },
            },
            "required": ["spreadsheet_id", "ranges"],
        },
    },
    {
        "name": "sheets_get_metadata",
        "description": "Get spreadsheet metadata (sheet names, dimensions, etc.).",
        "inputSchema": {
            "type": "object",
            "properties": {"spreadsheet_id": {"type": "string"}},
            "required": ["spreadsheet_id"],
        },
    },
    {
        "name": "sheets_update_values",
        "description": "Update values in a spreadsheet range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "range": {
                    "type": "string",
                    "description": "A1 notation (e.g., 'Sheet1!A1:C3')",
                },
                "values": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "string"}},
                    "description": "2D array of values [[row1], [row2], ...]",
                },
                "value_input_option": {
                    "type": "string",
                    "description": "RAW or USER_ENTERED",
                },
            },
            "required": ["spreadsheet_id", "range", "values"],
        },
    },
    {
        "name": "sheets_append_values",
        "description": "Append rows to the end of a sheet.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "range": {
                    "type": "string",
                    "description": "Range to append to (e.g., 'Sheet1!A:C')",
                },
                "values": {
                    "type": "array",
                    "items": {"type": "array", "items": {"type": "string"}},
                    "description": "2D array of values to append",
                },
                "value_input_option": {
                    "type": "string",
                    "description": "RAW or USER_ENTERED",
                },
            },
            "required": ["spreadsheet_id", "range", "values"],
        },
    },
    {
        "name": "sheets_batch_update",
        "description": "Perform multiple range updates in one efficient request.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "updates": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "range": {"type": "string"},
                            "values": {
                                "type": "array",
                                "items": {"type": "array", "items": {"type": "string"}},
                            },
                        },
                    },
                    "description": "List of {range, values} update objects",
                },
                "value_input_option": {
                    "type": "string",
                    "description": "RAW or USER_ENTERED",
                },
            },
            "required": ["spreadsheet_id", "updates"],
        },
    },
    {
        "name": "sheets_clear_range",
        "description": "Clear values from a range (keeps formatting).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "range": {
                    "type": "string",
                    "description": "A1 notation range to clear",
                },
            },
            "required": ["spreadsheet_id", "range"],
        },
    },
    {
        "name": "sheets_copy_paste",
        "description": "Copy data from one range to another.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {"type": "string"},
                "source_range": {
                    "type": "string",
                    "description": "Source range in A1 notation",
                },
                "destination_range": {
                    "type": "string",
                    "description": "Destination range in A1 notation",
                },
                "paste_type": {
                    "type": "string",
                    "description": "NORMAL, VALUES, or FORMAT",
                },
            },
            "required": ["spreadsheet_id", "source_range", "destination_range"],
        },
    },
    {
        "name": "sheets_spreadsheet_batch_update",
        "description": "Execute batch update requests for spreadsheet formatting, structure, and validation. Use for creating sheets, adding dropdowns, setting column widths, formatting cells, freezing rows. NOT for writing values - use sheets_update_values or sheets_batch_update instead.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The spreadsheet ID",
                },
                "requests": {
                    "type": "array",
                    "description": "List of request objects per Sheets API batchUpdate spec. Common types: addSheet, deleteSheet, updateSheetProperties, setDataValidation, updateDimensionProperties, repeatCell, mergeCells, updateBorders, autoResizeDimensions",
                    "items": {"type": "object"},
                },
            },
            "required": ["spreadsheet_id", "requests"],
        },
    },
    # Google Calendar Tools
    {
        "name": "gcal_list_calendars",
        "description": "List user's Google Calendars (primary and secondary calendars).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "show_deleted": {
                    "type": "boolean",
                    "description": "Include deleted calendars",
                },
                "show_hidden": {
                    "type": "boolean",
                    "description": "Include hidden calendars",
                },
            },
        },
    },
    {
        "name": "gcal_get_primary_calendar",
        "description": "Get details of the user's primary Google Calendar.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "gcal_list_events",
        "description": "List calendar events in a date range. Defaults to upcoming events from now.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "time_min": {
                    "type": "string",
                    "description": "Start time (RFC3339 format, e.g., '2025-01-20T00:00:00Z')",
                },
                "time_max": {
                    "type": "string",
                    "description": "End time (RFC3339 format)",
                },
                "max_results": {
                    "type": "number",
                    "description": "Maximum events to return (1-2500, default: 10)",
                },
                "order_by": {
                    "type": "string",
                    "description": "'startTime' or 'updated'",
                },
                "single_events": {
                    "type": "boolean",
                    "description": "Expand recurring events into instances (default: true)",
                },
                "q": {"type": "string", "description": "Free text search query"},
            },
        },
    },
    {
        "name": "gcal_get_event",
        "description": "Get details of a specific calendar event by ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "description": "Event ID"},
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "gcal_search_events",
        "description": "Search calendar events by text query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Text search query"},
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "time_min": {
                    "type": "string",
                    "description": "Start time (RFC3339 format)",
                },
                "time_max": {
                    "type": "string",
                    "description": "End time (RFC3339 format)",
                },
                "max_results": {
                    "type": "number",
                    "description": "Maximum results (1-2500, default: 25)",
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "gcal_create_event",
        "description": "Create a new calendar event.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "Event title (required)"},
                "start": {
                    "type": "string",
                    "description": "Start datetime (RFC3339, e.g., '2025-01-20T10:00:00-08:00') or date (YYYY-MM-DD for all-day)",
                },
                "end": {
                    "type": "string",
                    "description": "End datetime (RFC3339) or date",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "description": {"type": "string", "description": "Event description"},
                "location": {"type": "string", "description": "Event location"},
                "attendees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of attendee email addresses",
                },
                "all_day": {
                    "type": "boolean",
                    "description": "Whether this is an all-day event",
                },
                "timezone": {
                    "type": "string",
                    "description": "Timezone (e.g., 'America/Los_Angeles')",
                },
            },
            "required": ["summary", "start", "end"],
        },
    },
    {
        "name": "gcal_quick_add",
        "description": "Create event from natural language (e.g., 'Lunch with John tomorrow at noon', 'Team meeting next Tuesday 2-3pm').",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Natural language event description",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "gcal_update_event",
        "description": "Update an existing calendar event. Only specified fields will be changed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "description": "Event ID (required)"},
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "summary": {"type": "string", "description": "New event title"},
                "start": {
                    "type": "string",
                    "description": "New start datetime (RFC3339) or date",
                },
                "end": {
                    "type": "string",
                    "description": "New end datetime (RFC3339) or date",
                },
                "description": {
                    "type": "string",
                    "description": "New description (empty string to clear)",
                },
                "location": {
                    "type": "string",
                    "description": "New location (empty string to clear)",
                },
                "attendees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "New attendee list (replaces existing)",
                },
                "all_day": {
                    "type": "boolean",
                    "description": "Change to/from all-day event",
                },
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "gcal_delete_event",
        "description": "Delete a calendar event.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {"type": "string", "description": "Event ID (required)"},
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "send_notifications": {
                    "type": "boolean",
                    "description": "Send cancellation emails to attendees (default: true)",
                },
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "gcal_create_recurring_event",
        "description": "Create a recurring calendar event with customizable patterns (daily, weekly, monthly, yearly, or custom RRULE).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "Event title (required)"},
                "start": {
                    "type": "string",
                    "description": "Start datetime of first occurrence (RFC3339, e.g., '2025-01-20T10:00:00-05:00')",
                },
                "end": {
                    "type": "string",
                    "description": "End datetime of first occurrence (RFC3339)",
                },
                "recurrence_rule": {
                    "type": "string",
                    "description": "Recurrence pattern: 'DAILY', 'WEEKLY', 'MONTHLY', 'YEARLY', or custom RRULE string",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "description": {"type": "string", "description": "Event description"},
                "location": {"type": "string", "description": "Event location"},
                "attendees": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of attendee email addresses",
                },
                "count": {
                    "type": "integer",
                    "description": "Number of occurrences (e.g., 10 for 10 repetitions)",
                },
                "until": {
                    "type": "string",
                    "description": "End date for recurrence (YYYYMMDD format, e.g., '20250131')",
                },
                "timezone": {
                    "type": "string",
                    "description": "Timezone (e.g., 'America/New_York')",
                },
            },
            "required": ["summary", "start", "end", "recurrence_rule"],
        },
    },
    {
        "name": "gcal_list_recurring_instances",
        "description": "List all instances of a recurring event within a time range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "event_id": {
                    "type": "string",
                    "description": "Recurring event ID (required)",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID (default: 'primary')",
                },
                "time_min": {
                    "type": "string",
                    "description": "Lower bound (RFC3339 format)",
                },
                "time_max": {
                    "type": "string",
                    "description": "Upper bound (RFC3339 format)",
                },
                "max_results": {
                    "type": "integer",
                    "description": "Maximum instances to return (default: 10, max: 2500)",
                },
            },
            "required": ["event_id"],
        },
    },
    {
        "name": "gcal_check_freebusy",
        "description": "Check free/busy status for one or more calendars in a time range. Useful for finding when someone is available.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "time_min": {
                    "type": "string",
                    "description": "Start time (RFC3339 format, required)",
                },
                "time_max": {
                    "type": "string",
                    "description": "End time (RFC3339 format, required)",
                },
                "calendar_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Calendar IDs to check (default: ['primary'])",
                },
            },
            "required": ["time_min", "time_max"],
        },
    },
    {
        "name": "gcal_find_available_slots",
        "description": "Find available time slots in a date range, respecting working hours and existing events. Useful for scheduling meetings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "time_min": {
                    "type": "string",
                    "description": "Start of search range (RFC3339 format, required)",
                },
                "time_max": {
                    "type": "string",
                    "description": "End of search range (RFC3339 format, required)",
                },
                "duration_minutes": {
                    "type": "integer",
                    "description": "Required slot duration in minutes (default: 60)",
                },
                "calendar_id": {
                    "type": "string",
                    "description": "Calendar ID to check (default: 'primary')",
                },
                "working_hours_start": {
                    "type": "integer",
                    "description": "Start of working hours (24h format, default: 9)",
                },
                "working_hours_end": {
                    "type": "integer",
                    "description": "End of working hours (24h format, default: 17)",
                },
            },
            "required": ["time_min", "time_max"],
        },
    },
    # PageSpeed Insights Tools
    {
        "name": "pagespeed_run_analysis",
        "description": """Run Google PageSpeed Insights analysis on a URL.

    Analyzes website performance using Lighthouse and returns comprehensive metrics including:
    - Core Web Vitals (LCP, FID, CLS)
    - Performance score (0-100)
    - Accessibility, Best Practices, and SEO scores
    - Optimization opportunities with potential savings
    - Real user experience data (CrUX) when available

    Use cases:
    - Performance auditing for client websites
    - SEO optimization analysis
    - Core Web Vitals monitoring
    - Mobile vs desktop comparison
    - Before/after optimization validation

    Note: URL must be publicly accessible (not localhost or private networks).
    Rate limit: 25 queries per 100 seconds per user.
    """,
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL to analyze (must be publicly accessible, starting with http:// or https://)",
                },
                "strategy": {
                    "type": "string",
                    "enum": ["mobile", "desktop"],
                    "description": "Analysis strategy: 'mobile' (default) or 'desktop'",
                },
                "categories": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "PERFORMANCE",
                            "ACCESSIBILITY",
                            "BEST_PRACTICES",
                            "SEO",
                        ],
                    },
                    "description": "Categories to analyze (default: ['PERFORMANCE']). Options: PERFORMANCE, ACCESSIBILITY, BEST_PRACTICES, SEO",
                },
                "locale": {
                    "type": "string",
                    "description": "Locale for formatted results (default: 'en'). Examples: 'en', 'es', 'fr', 'de'",
                },
            },
            "required": ["url"],
        },
    },
    {
        "name": "pagespeed_compare_mobile_desktop",
        "description": """Run PageSpeed analysis for both mobile and desktop strategies.

    Returns side-by-side comparison of:
    - Category scores (Performance, Accessibility, Best Practices, SEO)
    - Core Web Vitals for both mobile and desktop
    - Score differences to identify mobile/desktop gaps
    - Optimization opportunities for each platform

    Use cases:
    - Responsive design validation
    - Mobile-first optimization
    - Cross-device performance analysis
    - Identifying platform-specific issues

    Note: This executes two separate API calls (mobile + desktop).
    Rate limit applies: 25 queries per 100 seconds per user.
    """,
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL to analyze (must be publicly accessible)",
                },
                "categories": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": [
                            "PERFORMANCE",
                            "ACCESSIBILITY",
                            "BEST_PRACTICES",
                            "SEO",
                        ],
                    },
                    "description": "Categories to analyze (default: ['PERFORMANCE'])",
                },
            },
            "required": ["url"],
        },
    },
    # === SHEETS SEMANTIC TOOLS ===
    {
        "name": "sheets_find_rows",
        "description": "Find rows in a Google Sheet by header-name + value filters. Returns matching rows with their row numbers and data. Use this to discover rows before updating with sheets_update_cell_by_lookup or sheets_update_row_by_lookup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The Google Sheets spreadsheet ID.",
                },
                "sheet_name": {
                    "type": "string",
                    "description": "Name of the sheet tab (e.g., 'Sheet1').",
                },
                "header_row": {
                    "type": "integer",
                    "description": "Row number containing headers (default: 1).",
                },
                "filters": {
                    "type": "object",
                    "description": 'Filter criteria as {header_name: expected_value}. All filters must match (AND). Example: {"Status": "Not Started", "Owner": "Patrick"}.',
                },
            },
            "required": ["spreadsheet_id", "sheet_name"],
        },
    },
    {
        "name": "sheets_update_cell_by_lookup",
        "description": "Update a single cell in a Google Sheet by header-based row lookup + column name. Fails if 0 or 2+ rows match the filter — narrow your filter for exactly one match.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The Google Sheets spreadsheet ID.",
                },
                "sheet_name": {
                    "type": "string",
                    "description": "Name of the sheet tab.",
                },
                "header_row": {
                    "type": "integer",
                    "description": "Row number containing headers (default: 1).",
                },
                "row_match": {
                    "type": "object",
                    "description": "Filter to find the target row: {header_name: value}. Must match exactly one row.",
                },
                "column_name": {
                    "type": "string",
                    "description": "Header name of the column to update.",
                },
                "new_value": {
                    "type": "string",
                    "description": "New value to write to the cell.",
                },
            },
            "required": [
                "spreadsheet_id",
                "sheet_name",
                "row_match",
                "column_name",
                "new_value",
            ],
        },
    },
    {
        "name": "sheets_update_row_by_lookup",
        "description": "Update multiple cells in a single row by header-based lookup. Fails if 0 or 2+ rows match. Provide updates as {column_name: new_value} for each cell to change.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "spreadsheet_id": {
                    "type": "string",
                    "description": "The Google Sheets spreadsheet ID.",
                },
                "sheet_name": {
                    "type": "string",
                    "description": "Name of the sheet tab.",
                },
                "header_row": {
                    "type": "integer",
                    "description": "Row number containing headers (default: 1).",
                },
                "row_match": {
                    "type": "object",
                    "description": "Filter to find the target row: {header_name: value}. Must match exactly one row.",
                },
                "updates": {
                    "type": "object",
                    "description": 'Cells to update: {column_name: new_value}. Example: {"Status": "Done", "Owner": "Patrick"}.',
                },
            },
            "required": ["spreadsheet_id", "sheet_name", "row_match", "updates"],
        },
    },
    # === DOCS TOOLS ===
    {
        "name": "docs_create_document",
        "description": "Create a native Google Doc from generated text. Prefer this over drive_upload_file when turning chat/report content into a Google Doc. Optionally place the document in a Drive folder.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Title for the new Google Doc.",
                },
                "content": {
                    "type": "string",
                    "description": "Initial content to insert into the new document.",
                },
                "parent_folder_id": {
                    "type": "string",
                    "description": "Optional Drive folder ID to move the new document into.",
                },
            },
            "required": ["title"],
        },
    },
    {
        "name": "docs_get_document_structure",
        "description": "Get the block-level structure of a Google Doc. Returns blocks with synthetic block_index, text content, character index ranges, and heading/paragraph/list classification. Use this before docs_edit_block to discover block targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID (from the URL after /d/).",
                },
            },
            "required": ["document_id"],
        },
    },
    {
        "name": "docs_replace_text",
        "description": "Global find-and-replace across an entire Google Doc. Replaces all occurrences of old_text with new_text.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "old_text": {
                    "type": "string",
                    "description": "Text to find in the document.",
                },
                "new_text": {
                    "type": "string",
                    "description": "Replacement text.",
                },
                "match_case": {
                    "type": "boolean",
                    "description": "Whether the search is case-sensitive (default: true).",
                },
            },
            "required": ["document_id", "old_text", "new_text"],
        },
    },
    {
        "name": "docs_edit_block",
        "description": "Edit a single block in a Google Doc using anchored patch. Requires expected_text to match current content (safety check). Always call docs_get_document_structure first to get block targets. Table cells are read-only in v1.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "anchor": {
                    "type": "object",
                    "description": "Block selector: {block_index: N} for ordinal lookup or {contains_text: '...'} for text search. Use block_index from docs_get_document_structure.",
                },
                "expected_text": {
                    "type": "string",
                    "description": "Text expected at the anchor location. Must match current content exactly (after normalization). Prevents stale edits.",
                },
                "new_text": {
                    "type": "string",
                    "description": "Replacement text for the block.",
                },
            },
            "required": ["document_id", "anchor", "expected_text", "new_text"],
        },
    },
    {
        "name": "docs_insert_section_after_heading",
        "description": "Insert a new report/document section after an existing heading section in a Google Doc. This is a higher-level helper for updating docs without manually resolving anchors. Optionally runs docs_format_markdown afterward.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "after_heading": {
                    "type": "string",
                    "description": "Heading text to insert after. Matches a unique existing heading section.",
                },
                "section_heading": {
                    "type": "string",
                    "description": "Heading text for the new inserted section.",
                },
                "content": {
                    "type": "string",
                    "description": "Body content for the new section. Markdown/report text is allowed.",
                },
                "heading_level": {
                    "type": "integer",
                    "description": "Heading level for the new section (1-6, default: 2).",
                },
                "format_markdown": {
                    "type": "boolean",
                    "description": "Whether to run docs_format_markdown after insertion (default: true).",
                },
            },
            "required": ["document_id", "after_heading", "section_heading", "content"],
        },
    },
    {
        "name": "docs_replace_section_by_heading",
        "description": "Replace an existing heading section in a Google Doc by heading text. By default this keeps the existing heading and replaces only the section body. Optionally provide new_heading to rewrite the full section heading too.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "section_heading": {
                    "type": "string",
                    "description": "Heading text of the section to replace.",
                },
                "content": {
                    "type": "string",
                    "description": "New body content for the section. Markdown/report text is allowed.",
                },
                "new_heading": {
                    "type": "string",
                    "description": "Optional replacement heading text. If omitted, the existing heading is preserved.",
                },
                "heading_level": {
                    "type": "integer",
                    "description": "Optional heading level to use when new_heading is provided (1-6).",
                },
                "format_markdown": {
                    "type": "boolean",
                    "description": "Whether to run docs_format_markdown after replacement (default: true).",
                },
            },
            "required": ["document_id", "section_heading", "content"],
        },
    },
    # === DOCS FORMATTING TOOLS ===
    {
        "name": "docs_format_text",
        "description": "Apply text-level formatting (bold, italic, underline, font size, color, links) to targeted text in a Google Doc. Only the properties you specify are changed; other styles are preserved. Use docs_get_document_structure first to identify targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "target": {
                    "type": "object",
                    "description": "Target specification. Use one of: {start_index, end_index} for explicit range, {block_index: N} for a block, {text: '...', occurrence: 1, section_heading: '...'} for exact substring match, or {heading_section: '...'} for a heading and its content.",
                },
                "bold": {
                    "type": "boolean",
                    "description": "Set bold on (true) or off (false).",
                },
                "italic": {
                    "type": "boolean",
                    "description": "Set italic on (true) or off (false).",
                },
                "underline": {
                    "type": "boolean",
                    "description": "Set underline on (true) or off (false).",
                },
                "strikethrough": {
                    "type": "boolean",
                    "description": "Set strikethrough on (true) or off (false).",
                },
                "font_size": {
                    "type": "integer",
                    "description": "Font size in points (e.g. 12, 14, 18).",
                },
                "foreground_color": {
                    "type": "string",
                    "description": "Text color as hex string (e.g. '#FF0000' for red).",
                },
                "link_url": {
                    "type": "string",
                    "description": "URL to apply as hyperlink. Empty string removes existing link.",
                },
            },
            "required": ["document_id", "target"],
        },
    },
    {
        "name": "docs_format_paragraph",
        "description": "Apply paragraph-level formatting (heading style, alignment, spacing, indentation) to targeted paragraphs in a Google Doc. Use namedStyleType to set heading levels (HEADING_1 through HEADING_6, TITLE, SUBTITLE, NORMAL_TEXT). Only specified properties are changed.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "target": {
                    "type": "object",
                    "description": "Target specification. Use one of: {start_index, end_index}, {block_index: N}, {text: '...'}, or {heading_section: '...'}.",
                },
                "named_style": {
                    "type": "string",
                    "description": "Named style type: NORMAL_TEXT, HEADING_1, HEADING_2, HEADING_3, HEADING_4, HEADING_5, HEADING_6, TITLE, SUBTITLE.",
                },
                "alignment": {
                    "type": "string",
                    "description": "Paragraph alignment: START, CENTER, END, JUSTIFIED.",
                },
                "line_spacing": {
                    "type": "number",
                    "description": "Line spacing multiplier (e.g. 1.0 for single, 1.15, 1.5, 2.0 for double).",
                },
                "space_above": {
                    "type": "integer",
                    "description": "Space above paragraph in points.",
                },
                "space_below": {
                    "type": "integer",
                    "description": "Space below paragraph in points.",
                },
                "indent_start": {
                    "type": "integer",
                    "description": "Start indentation in points.",
                },
            },
            "required": ["document_id", "target"],
        },
    },
    {
        "name": "docs_apply_list",
        "description": "Apply or remove bullet/numbered list formatting on targeted paragraphs in a Google Doc. Flat lists only (no nesting).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "target": {
                    "type": "object",
                    "description": "Target specification. Use one of: {start_index, end_index}, {block_index: N}, {text: '...'}, or {heading_section: '...'}.",
                },
                "list_type": {
                    "type": "string",
                    "description": "List type: BULLET (default), NUMBER, or REMOVE to clear list formatting.",
                },
            },
            "required": ["document_id", "target"],
        },
    },
    {
        "name": "docs_format_markdown",
        "description": "Deterministic post-create cleanup for documents containing markdown text. Converts heading markers (# ## ###) to native heading styles, removes --- horizontal rules, converts markdown bullet/numbered lists to native lists, and converts **bold**/*italic* markers to native formatting. Call this immediately after docs_create_document when the source content is markdown or report text. Does NOT handle markdown tables (pipe syntax) — those remain as-is.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID to clean up.",
                },
            },
            "required": ["document_id"],
        },
    },
    # === DOCS IMAGE TOOLS ===
    {
        "name": "docs_insert_image",
        "description": "Insert an image from an HTTPS URL into a Google Doc. Use insert_at to specify where (same contract as docs_insert_table). Only publicly fetchable HTTPS URLs are supported.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "insert_at": {
                    "type": "object",
                    "description": "Insertion target: {index: N}, {after_block: N}, {after_heading: '...'}, or {end: true}.",
                },
                "image_url": {
                    "type": "string",
                    "description": "Publicly accessible HTTPS image URL.",
                },
                "width": {
                    "type": "integer",
                    "description": "Optional image width in points.",
                },
                "height": {
                    "type": "integer",
                    "description": "Optional image height in points.",
                },
            },
            "required": ["document_id", "insert_at", "image_url"],
        },
    },
    # === DOCS REPORT COMPOSITION ===
    {
        "name": "docs_compose_report",
        "description": "Create a polished Google Doc report from structured section data. Produces native formatting (headings, tables, bullet lists, numbered action plans) without markdown intermediaries. Each section has a type (text, table, metrics, bullets, action_plan) and is rendered using native Docs API calls. Tables for 'table' and 'metrics' types are created as native Docs tables.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Report title.",
                },
                "sections": {
                    "type": "array",
                    "description": "Ordered list of report sections.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "heading": {
                                "type": "string",
                                "description": "Section heading text.",
                            },
                            "level": {
                                "type": "integer",
                                "description": "Heading level (2-4). Default: 2.",
                            },
                            "type": {
                                "type": "string",
                                "enum": ["text", "table", "metrics", "action_plan", "bullets"],
                                "description": "Section content type.",
                            },
                            "content": {
                                "type": "string",
                                "description": "Body text for 'text' and 'bullets' types. For bullets, separate items with newlines.",
                            },
                            "rows": {
                                "type": "array",
                                "items": {"type": "array", "items": {"type": "string"}},
                                "description": "Table data for 'table' type. First row is headers.",
                            },
                            "metrics": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "label": {"type": "string"},
                                        "value": {"type": "string"},
                                        "change": {"type": "string"},
                                    },
                                },
                                "description": "KPI list for 'metrics' type. Each: {label, value, change}.",
                            },
                            "actions": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "action": {"type": "string"},
                                        "owner": {"type": "string"},
                                        "deadline": {"type": "string"},
                                    },
                                },
                                "description": "Action items for 'action_plan' type. Each: {action, owner?, deadline?}.",
                            },
                            "caption": {
                                "type": "string",
                                "description": "Optional caption below table or metrics block.",
                            },
                        },
                        "required": ["heading", "type"],
                    },
                },
                "subtitle": {
                    "type": "string",
                    "description": "Optional subtitle/metadata line below the title.",
                },
                "parent_folder_id": {
                    "type": "string",
                    "description": "Optional Google Drive folder ID to place the document in.",
                },
                "include_provenance": {
                    "type": "boolean",
                    "description": "Whether to add a 'Generated by Margot' footer (default: true).",
                },
            },
            "required": ["title", "sections"],
        },
    },
    # === DOCS SECTION UPDATE TOOLS ===
    {
        "name": "docs_append_to_section",
        "description": "Append content to the end of an existing section in a Google Doc. Preserves existing section content. Safer than docs_replace_section_by_heading for additive updates. Formatting is scoped to the inserted content only — never runs whole-document cleanup.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "section_heading": {
                    "type": "string",
                    "description": "Heading text of the section to append to.",
                },
                "content": {
                    "type": "string",
                    "description": "Content to append.",
                },
                "format_markdown": {
                    "type": "boolean",
                    "description": "Format the inserted content (default: true). Scoped to inserted range only.",
                },
            },
            "required": ["document_id", "section_heading", "content"],
        },
    },
    # === DOCS QA TOOLS ===
    {
        "name": "docs_qa_check",
        "description": "Run quality assurance checks on a Google Doc. Detects markdown remnants, escaped newlines, residual composer anchors, heading hierarchy issues, missing sections, empty sections, and style compliance. Use after docs_compose_report or section update tools to verify document quality before claiming completion.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "expected_sections": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Optional list of section heading texts that should be present.",
                },
            },
            "required": ["document_id"],
        },
    },
    # === DOCS TABLE TOOLS ===
    {
        "name": "docs_insert_table",
        "description": "Insert an N×M table at a target position in a Google Doc. Use insert_at to specify where: {index: N} for explicit position, {after_block: N} to insert after a block, {after_heading: '...'} to insert after a heading section, or {end: true} to append at document end. Call docs_get_document_structure first to identify insertion targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "insert_at": {
                    "type": "object",
                    "description": "Insertion target: {index: N}, {after_block: N}, {after_heading: '...'}, or {end: true}.",
                },
                "rows": {
                    "type": "integer",
                    "description": "Number of rows in the table.",
                },
                "columns": {
                    "type": "integer",
                    "description": "Number of columns in the table.",
                },
            },
            "required": ["document_id", "insert_at", "rows", "columns"],
        },
    },
    {
        "name": "docs_update_table_cells",
        "description": "Populate cell text by row/column position in an existing table. Use table_index (0-based ordinal from docs_get_document_structure) to identify the table. Each cell is specified as {row: N, column: N, text: '...'}.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID.",
                },
                "table_index": {
                    "type": "integer",
                    "description": "0-based table ordinal from structure readback (table_index field on table_cell blocks).",
                },
                "cells": {
                    "type": "array",
                    "description": "List of cells to populate: [{row: 0, column: 0, text: 'Header'}, ...].",
                    "items": {
                        "type": "object",
                        "properties": {
                            "row": {"type": "integer"},
                            "column": {"type": "integer"},
                            "text": {"type": "string"},
                        },
                        "required": ["row", "column", "text"],
                    },
                },
            },
            "required": ["document_id", "table_index", "cells"],
        },
    },
    {
        "name": "docs_share_document",
        "description": "Share a Google Doc with a specific collaborator by email. Supports reader, commenter, and writer roles. Uses Drive permissions API. Returns permission ID and document link for delivery confirmation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "document_id": {
                    "type": "string",
                    "description": "The Google Docs document ID to share.",
                },
                "email": {
                    "type": "string",
                    "description": "The email address of the collaborator to share with.",
                },
                "role": {
                    "type": "string",
                    "enum": ["reader", "commenter", "writer"],
                    "default": "reader",
                    "description": "Permission role: reader (view only), commenter (view + comment), writer (full edit).",
                },
                "notify": {
                    "type": "boolean",
                    "default": True,
                    "description": "Whether to send a notification email to the collaborator.",
                },
            },
            "required": ["document_id", "email"],
        },
    },
    # === SLIDES TOOLS ===
    {
        "name": "slides_get_presentation_structure",
        "description": "Get the slide-and-shape-level structure of a Google Slides presentation. Returns slides with their text-bearing shapes including object_id, placeholder_type, and text content. Use this before slides_edit_shape_text to discover shape targets.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "presentation_id": {
                    "type": "string",
                    "description": "The Google Slides presentation ID (from the URL after /d/).",
                },
            },
            "required": ["presentation_id"],
        },
    },
    {
        "name": "slides_replace_text",
        "description": "Global find-and-replace across an entire Google Slides presentation. Replaces all occurrences of old_text with new_text in all shapes on all slides.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "presentation_id": {
                    "type": "string",
                    "description": "The Google Slides presentation ID.",
                },
                "old_text": {
                    "type": "string",
                    "description": "Text to find in the presentation.",
                },
                "new_text": {
                    "type": "string",
                    "description": "Replacement text.",
                },
                "match_case": {
                    "type": "boolean",
                    "description": "Whether the search is case-sensitive (default: true).",
                },
            },
            "required": ["presentation_id", "old_text", "new_text"],
        },
    },
    {
        "name": "slides_edit_shape_text",
        "description": "Edit text in a single shape on a Google Slide using anchored patch. Requires expected_text to match current content (safety check). Always call slides_get_presentation_structure first to get shape targets. Use object_id (preferred) or placeholder_type as anchor.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "presentation_id": {
                    "type": "string",
                    "description": "The Google Slides presentation ID.",
                },
                "anchor": {
                    "type": "object",
                    "description": "Shape selector: {slide_id, object_id} for direct lookup or {slide_id, placeholder_type: 'TITLE'|'SUBTITLE'|'BODY'} for placeholder match. object_id is preferred.",
                },
                "expected_text": {
                    "type": "string",
                    "description": "Text expected in the shape. Must match current content exactly. Prevents stale edits.",
                },
                "new_text": {
                    "type": "string",
                    "description": "Replacement text for the shape.",
                },
            },
            "required": ["presentation_id", "anchor", "expected_text", "new_text"],
        },
    },
    # Helper Tools
    {
        "name": "summary",
        "description": "Get unified summary of all accessible GA4/GSC/GMC resources.",
        "inputSchema": {"type": "object", "properties": {}, "required": []},
    },
]

# Map tool names to functions
TOOL_FUNCTIONS = {
    # GA4 Account & Property
    "get_account_summaries": get_account_summaries,
    "get_property_details": get_property_details,
    "find_ga4_property": find_ga4_property,
    # GA4 Data Streams
    "list_data_streams": list_data_streams,
    "get_data_stream": get_data_stream,
    # GA4 Google Ads
    "list_google_ads_links": list_google_ads_links,
    "find_google_ads_link": find_google_ads_link,
    # GA4 Custom Dimensions & Metrics
    "get_custom_dimensions_and_metrics": get_custom_dimensions_and_metrics,
    "list_custom_dimensions": list_custom_dimensions,
    "list_custom_metrics": list_custom_metrics,
    "get_custom_dimension": get_custom_dimension,
    "get_custom_metric": get_custom_metric,
    # GA4 Conversions & Key Events
    "list_conversion_events": list_conversion_events,
    "get_conversion_event": get_conversion_event,
    "list_key_events": list_key_events,
    "get_key_event": get_key_event,
    # GA4 Measurement Protocol
    "list_measurement_protocol_secrets": list_measurement_protocol_secrets,
    "get_measurement_protocol_secret": get_measurement_protocol_secret,
    # GA4 Reporting
    "run_ga4_report": run_ga4_report,
    "run_report": run_report,
    "run_realtime_report": run_realtime_report,
    "list_ga4_properties": list_ga4_properties,
    "get_ga4_top_pages": get_ga4_top_pages,
    # GSC
    "query_gsc_analytics": query_gsc_analytics,
    "list_gsc_sites": list_gsc_sites,
    "get_gsc_top_queries": get_gsc_top_queries,
    "gsc_search_analytics_query": gsc_search_analytics_query,
    "gsc_sitemaps_list": gsc_sitemaps_list,
    "find_gsc_site": find_gsc_site,
    # GMC
    "gmc_accounts_list": gmc_accounts_list,
    "gmc_accounts_get": gmc_accounts_get,
    "gmc_accounts_issues_list": gmc_accounts_issues_list,
    "gmc_products_list": gmc_products_list,
    "gmc_products_get": gmc_products_get,
    "find_gmc_account": find_gmc_account,
    # Gmail
    "gmail_search_messages": gmail_search_messages,
    "gmail_list_messages": gmail_list_messages,
    "gmail_list_threads": gmail_list_threads,
    "gmail_get_message": gmail_get_message,
    "gmail_get_thread": gmail_get_thread,
    "gmail_get_attachment": gmail_get_attachment,
    "gmail_send_message": gmail_send_message,
    "gmail_create_draft": gmail_create_draft,
    "gmail_reply_to_message": gmail_reply_to_message,
    "gmail_list_labels": gmail_list_labels,
    "gmail_modify_labels": gmail_modify_labels,
    "gmail_mark_as_read": gmail_mark_as_read,
    "gmail_mark_as_unread": gmail_mark_as_unread,
    "gmail_batch_delete": gmail_batch_delete,
    "gmail_batch_archive": gmail_batch_archive,
    # Drive
    "drive_search_files": drive_search_files,
    "drive_list_files_in_folder": drive_list_files_in_folder,
    "drive_list_recent_files": drive_list_recent_files,
    "drive_get_file_metadata": drive_get_file_metadata,
    "drive_read_file_content": drive_read_file_content,
    "drive_export_google_doc": drive_export_google_doc,
    "drive_download_file": drive_download_file,
    "drive_upload_file": drive_upload_file,
    "drive_list_folders": drive_list_folders,
    "drive_create_folder": drive_create_folder,
    # Google Sheets Tools
    "sheets_get_values": sheets_get_values,
    "sheets_get_multiple_ranges": sheets_get_multiple_ranges,
    "sheets_get_metadata": sheets_get_metadata,
    "sheets_update_values": sheets_update_values,
    "sheets_append_values": sheets_append_values,
    "sheets_batch_update": sheets_batch_update,
    "sheets_clear_range": sheets_clear_range,
    "sheets_copy_paste": sheets_copy_paste,
    "sheets_spreadsheet_batch_update": sheets_spreadsheet_batch_update,
    # Google Calendar Tools
    "gcal_list_calendars": gcal_list_calendars,
    "gcal_get_primary_calendar": gcal_get_primary_calendar,
    "gcal_list_events": gcal_list_events,
    "gcal_get_event": gcal_get_event,
    "gcal_search_events": gcal_search_events,
    "gcal_create_event": gcal_create_event,
    "gcal_quick_add": gcal_quick_add,
    "gcal_update_event": gcal_update_event,
    "gcal_delete_event": gcal_delete_event,
    "gcal_create_recurring_event": gcal_create_recurring_event,
    "gcal_list_recurring_instances": gcal_list_recurring_instances,
    "gcal_check_freebusy": gcal_check_freebusy,
    "gcal_find_available_slots": gcal_find_available_slots,
    # PageSpeed Insights
    "pagespeed_run_analysis": lambda **kwargs: pagespeed_run_analysis(**kwargs),
    "pagespeed_compare_mobile_desktop": lambda **kwargs: pagespeed_compare_mobile_desktop(
        **kwargs
    ),
    # Sheets Semantic
    "sheets_find_rows": lambda **kwargs: sheets_find_rows(**kwargs),
    "sheets_update_cell_by_lookup": lambda **kwargs: sheets_update_cell_by_lookup(
        **kwargs
    ),
    "sheets_update_row_by_lookup": lambda **kwargs: sheets_update_row_by_lookup(
        **kwargs
    ),
    # Docs
    "docs_create_document": lambda **kwargs: docs_create_document(**kwargs),
    "docs_get_document_structure": lambda **kwargs: docs_get_document_structure(
        **kwargs
    ),
    "docs_replace_text": lambda **kwargs: docs_replace_text(**kwargs),
    "docs_edit_block": lambda **kwargs: docs_edit_block(**kwargs),
    "docs_insert_section_after_heading": lambda **kwargs: docs_insert_section_after_heading(
        **kwargs
    ),
    "docs_replace_section_by_heading": lambda **kwargs: docs_replace_section_by_heading(
        **kwargs
    ),
    # Docs formatting
    "docs_format_text": lambda **kwargs: docs_format_text(**kwargs),
    "docs_format_paragraph": lambda **kwargs: docs_format_paragraph(**kwargs),
    "docs_apply_list": lambda **kwargs: docs_apply_list(**kwargs),
    "docs_format_markdown": lambda **kwargs: docs_format_markdown(**kwargs),
    # Docs images
    "docs_insert_image": lambda **kwargs: docs_insert_image(**kwargs),
    # Docs report composition
    "docs_compose_report": lambda **kwargs: docs_compose_report(**kwargs),
    # Docs section updates
    "docs_append_to_section": lambda **kwargs: docs_append_to_section(**kwargs),
    # Docs QA
    "docs_qa_check": lambda **kwargs: docs_qa_check(**kwargs),
    # Docs tables
    "docs_insert_table": lambda **kwargs: docs_insert_table(**kwargs),
    "docs_update_table_cells": lambda **kwargs: docs_update_table_cells(**kwargs),
    "docs_share_document": lambda **kwargs: docs_share_document(**kwargs),
    # Slides
    "slides_get_presentation_structure": lambda **kwargs: slides_get_presentation_structure(
        **kwargs
    ),
    "slides_replace_text": lambda **kwargs: slides_replace_text(**kwargs),
    "slides_edit_shape_text": lambda **kwargs: slides_edit_shape_text(**kwargs),
    # Helper
    "summary": summary,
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
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "google-cloud-mcp", "version": "2.0.0"},
        },
    }


def handle_tools_list(request_id: int) -> Dict:
    """Handle tools/list request"""
    return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": TOOLS}}


def handle_tools_call(request_id: int, params: Dict) -> Dict:
    """Handle tools/call request with connection context support"""
    tool_name = params.get("name")
    arguments = params.get("arguments", {})

    if tool_name not in TOOL_FUNCTIONS:
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32601, "message": f"Tool not found: {tool_name}"},
        }

    try:
        # Extract connection context from arguments
        user_id = arguments.pop("user_id", None)
        connection_id = arguments.pop("connection_id", None)

        # Set context in thread-local storage
        _context.user_id = user_id
        _context.connection_id = connection_id

        # Log connection context
        if connection_id:
            logger.info(
                f"Tool {tool_name} using connection {connection_id} for user {user_id}"
            )
        elif user_id:
            logger.info(f"Tool {tool_name} using default connection for user {user_id}")
        else:
            logger.info(f"Tool {tool_name} using default connection")

        # Call tool function (without user_id/connection_id in arguments)
        result = TOOL_FUNCTIONS[tool_name](**arguments)

        # Clear context after execution
        _context.user_id = None
        _context.connection_id = None

        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(result, indent=2)}]
            },
        }

    except GoogleAuthError as auth_error:
        logger.error(f"Auth error for tool {tool_name}: {auth_error}")
        # Clear context on error
        _context.user_id = None
        _context.connection_id = None

        # Return structured auth error that frontend can handle
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "content": [
                    {"type": "text", "text": json.dumps(auth_error.to_dict(), indent=2)}
                ]
            },
        }

    except HttpError as http_error:
        logger.error(f"HTTP error for tool {tool_name}: {http_error}")
        # Clear context on error
        _context.user_id = None
        _context.connection_id = None

        # Check if it's an auth-related HTTP error (401/403)
        if http_error.resp.status in (401, 403):
            auth_error_response = {
                "success": False,
                "error": f"Google API authentication error: {http_error}",
                "auth_required": True,
                "error_type": f"http_{http_error.resp.status}",
                "connection_id": None,
                "connection_name": None,
                "google_email": None,
                "reauth_endpoint": None,
            }
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(auth_error_response, indent=2),
                        }
                    ]
                },
            }

        # Non-auth HTTP error
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32000, "message": f"HttpError: {http_error}"},
        }

    except Exception as e:
        import traceback

        logger.error(
            f"Tool execution error: {type(e).__name__}: {e}\n{traceback.format_exc()}"
        )
        # Clear context on error
        _context.user_id = None
        _context.connection_id = None

        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "error": {"code": -32000, "message": f"{type(e).__name__}: {e}"},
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
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def main():
    """Main server loop - read from stdin, write to stdout"""
    # CRITICAL: Redirect stdout to stderr during initialization
    original_stdout = sys.stdout
    sys.stdout = sys.stderr

    try:
        logger.info("Starting Google Cloud MCP Server - FULL EXPANSION")

        # Try to verify credentials (optional - tools will fail if not available)
        try:
            load_credentials()
            logger.info("Credentials verified successfully")
        except Exception as e:
            logger.warning(f"Credentials not available at startup: {e}")
            logger.info("Server will start but tools will require OAuth authentication")

        logger.info(f"Server ready with {len(TOOLS)} tools")

    finally:
        # Restore stdout for JSON-RPC
        sys.stdout = original_stdout

    # Main loop: read JSON-RPC requests from stdin
    for line in sys.stdin:
        try:
            request = json.loads(line)
            response = process_request(request)

            if response:
                print(json.dumps(response), flush=True)

        except json.JSONDecodeError as e:
            logger.error(f"Invalid JSON: {e}")
        except Exception as e:
            logger.error(f"Request processing error: {e}")


if __name__ == "__main__":
    main()
