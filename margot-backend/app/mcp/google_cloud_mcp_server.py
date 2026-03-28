#!/usr/bin/env python3
"""Google Cloud MCP Server — compatibility/fallback target.

Subprocess server implementing JSON-RPC 2.0 over stdin/stdout.
The canonical runtime is DirectGoogleRuntime in services/google_cloud/runtime.py.
This server is spawned by google_cloud_client.py when SubprocessGoogleRuntime
is used (fallback path or explicit subprocess mode).

Tool schemas are defined in services/google_cloud/tool_schemas.py.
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

# Import Google tool implementations from canonical location
from app.services.google_cloud.tools.gmail_tools import GmailTools
from app.services.google_cloud.tools.drive_tools import DriveTools
from app.services.google_cloud.tools.sheets_tools import SheetsTools
from app.services.google_cloud.tools.pagespeed_tools import PageSpeedTools
from app.services.google_cloud.tools.calendar_tools import CalendarTools
from app.services.google_cloud.tools.docs_tools import DocsTools
from app.services.google_cloud.tools.slides_tools import SlidesTools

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


# Tool schemas are defined in services/google_cloud/tool_schemas.py
from app.services.google_cloud.tool_schemas import TOOLS  # noqa: E402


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
