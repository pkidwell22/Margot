#!/usr/bin/env python3
"""
Custom Google Cloud MCP Server - FULL EXPANSION (Python 3.9 compatible)
37 Tools: GA4 (19) + GSC (4) + GMC (6) + Helpers (1) + Enhanced existing (7)

Implements MCP protocol manually using JSON-RPC 2.0 over stdin/stdout.
No FastMCP dependency required.
"""

import sys
import json
import logging
import warnings
from typing import Dict, List, Optional

# Suppress Python warnings
warnings.filterwarnings("ignore")

# Fix Python 3.9 compatibility
import importlib.metadata
if not hasattr(importlib.metadata, 'packages_distributions'):
    def packages_distributions():
        return {}
    importlib.metadata.packages_distributions = packages_distributions

from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google.auth.transport.requests import Request
import keyring

# Configure logging to stderr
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
        refresh_token = keyring.get_password(KEYCHAIN_SERVICE, "refresh_token")

        if not refresh_token:
            raise RuntimeError("Not authenticated. No refresh token found.")

        import os
        client_secret_path = os.getenv(
            "GOOGLE_CLIENT_SECRET_PATH",
            "./secrets/google-client-secret.json"
        )

        with open(client_secret_path, 'r') as f:
            client_config = json.load(f)
            client_id = client_config["installed"]["client_id"]
            client_secret = client_config["installed"]["client_secret"]

        _credentials = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri=TOKEN_URI,
            client_id=client_id,
            client_secret=client_secret,
            scopes=SCOPES
        )

        _credentials.refresh(Request())
        logger.info("OAuth credentials loaded and refreshed")
        return _credentials

    except Exception as e:
        logger.error(f"Failed to load credentials: {e}")
        raise


# ============================================================================
# GA4 TOOLS - Account & Property Management (3 tools)
# ============================================================================

def get_account_summaries() -> Dict:
    """Get all GA4 account summaries accessible to user"""
    try:
        credentials = load_credentials()
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.accountSummaries().list().execute()

        accounts = []
        total_properties = 0

        for account_summary in response.get('accountSummaries', []):
            properties = []
            for prop in account_summary.get('propertySummaries', []):
                properties.append({
                    "property_id": prop['property'].split('/')[-1],
                    "display_name": prop['displayName']
                })
                total_properties += 1

            accounts.append({
                "account_id": account_summary['account'].split('/')[-1],
                "display_name": account_summary.get('displayName', ''),
                "properties": properties
            })

        logger.info(f"Found {len(accounts)} accounts, {total_properties} properties")

        return {
            "success": True,
            "accounts": accounts,
            "total_accounts": len(accounts),
            "total_properties": total_properties
        }

    except Exception as e:
        logger.error(f"get_account_summaries failed: {e}")
        return {"success": False, "error": str(e)}


def get_property_details(property_id: str) -> Dict:
    """Get detailed metadata for GA4 property"""
    try:
        credentials = load_credentials()
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().get(
            name=f"properties/{property_id}"
        ).execute()

        logger.info(f"Retrieved property details for {property_id}")

        return {
            "success": True,
            "property": response
        }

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
                    matches.append({
                        "property_id": prop_id,
                        "display_name": prop["display_name"],
                        "account": account["display_name"],
                        "confidence": confidence
                    })

        if matches:
            matches.sort(key=lambda x: (x["confidence"] == "high"), reverse=True)
            return {
                "success": True,
                "match": matches[0],
                "all_matches": matches,
                "match_count": len(matches)
            }
        else:
            return {
                "success": False,
                "error": f"No properties found matching '{query}'"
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
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().dataStreams().list(
            parent=f"properties/{property_id}"
        ).execute()

        streams = response.get('dataStreams', [])
        logger.info(f"Found {len(streams)} data streams")

        return {
            "success": True,
            "streams": streams,
            "total_streams": len(streams)
        }

    except Exception as e:
        logger.error(f"list_data_streams failed: {e}")
        return {"success": False, "error": str(e)}


def get_data_stream(property_id: str, stream_id: str) -> Dict:
    """Get detailed info for specific data stream"""
    try:
        credentials = load_credentials()
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().dataStreams().get(
            name=f"properties/{property_id}/dataStreams/{stream_id}"
        ).execute()

        return {
            "success": True,
            "stream": response
        }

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
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().googleAdsLinks().list(
            parent=f"properties/{property_id}"
        ).execute()

        links = response.get('googleAdsLinks', [])
        logger.info(f"Found {len(links)} Google Ads links")

        return {
            "success": True,
            "links": links,
            "total_links": len(links)
        }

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
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().customDimensions().list(
            parent=f"properties/{property_id}"
        ).execute()

        dimensions = response.get('customDimensions', [])
        logger.info(f"Found {len(dimensions)} custom dimensions")

        return {
            "success": True,
            "custom_dimensions": dimensions,
            "total": len(dimensions)
        }

    except Exception as e:
        logger.error(f"list_custom_dimensions failed: {e}")
        return {"success": False, "error": str(e)}


def list_custom_metrics(property_id: str) -> Dict:
    """List all custom metrics"""
    try:
        credentials = load_credentials()
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().customMetrics().list(
            parent=f"properties/{property_id}"
        ).execute()

        metrics = response.get('customMetrics', [])
        logger.info(f"Found {len(metrics)} custom metrics")

        return {
            "success": True,
            "custom_metrics": metrics,
            "total": len(metrics)
        }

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
            "total_metrics": metrics["total"]
        }
    else:
        return {
            "success": False,
            "error": "Failed to retrieve dimensions or metrics"
        }


def get_custom_dimension(property_id: str, dimension_name: str) -> Dict:
    """Get specific custom dimension details"""
    try:
        credentials = load_credentials()
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().customDimensions().get(
            name=f"properties/{property_id}/customDimensions/{dimension_name}"
        ).execute()

        return {
            "success": True,
            "dimension": response
        }

    except Exception as e:
        logger.error(f"get_custom_dimension failed: {e}")
        return {"success": False, "error": str(e)}


def get_custom_metric(property_id: str, metric_name: str) -> Dict:
    """Get specific custom metric details"""
    try:
        credentials = load_credentials()
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().customMetrics().get(
            name=f"properties/{property_id}/customMetrics/{metric_name}"
        ).execute()

        return {
            "success": True,
            "metric": response
        }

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
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().conversionEvents().list(
            parent=f"properties/{property_id}"
        ).execute()

        events = response.get('conversionEvents', [])
        logger.info(f"Found {len(events)} conversion events")

        return {
            "success": True,
            "conversion_events": events,
            "total_events": len(events)
        }

    except Exception as e:
        logger.error(f"list_conversion_events failed: {e}")
        return {"success": False, "error": str(e)}


def get_conversion_event(property_id: str, event_name: str) -> Dict:
    """Get specific conversion event details"""
    try:
        credentials = load_credentials()
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().conversionEvents().get(
            name=f"properties/{property_id}/conversionEvents/{event_name}"
        ).execute()

        return {
            "success": True,
            "event": response
        }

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
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().dataStreams().measurementProtocolSecrets().list(
            parent=f"properties/{property_id}/dataStreams/{stream_id}"
        ).execute()

        secrets = response.get('measurementProtocolSecrets', [])
        logger.info(f"Found {len(secrets)} MP secrets")

        return {
            "success": True,
            "secrets": secrets,
            "total": len(secrets)
        }

    except Exception as e:
        logger.error(f"list_measurement_protocol_secrets failed: {e}")
        return {"success": False, "error": str(e)}


def get_measurement_protocol_secret(property_id: str, stream_id: str, secret_name: str) -> Dict:
    """Get specific Measurement Protocol secret"""
    try:
        credentials = load_credentials()
        admin = build('analyticsadmin', 'v1beta', credentials=credentials)

        response = admin.properties().dataStreams().measurementProtocolSecrets().get(
            name=f"properties/{property_id}/dataStreams/{stream_id}/measurementProtocolSecrets/{secret_name}"
        ).execute()

        return {
            "success": True,
            "secret": response
        }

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
    metrics: List[str]
) -> Dict:
    """Run basic GA4 report (maintained for backwards compatibility)"""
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

        # Calculate metric totals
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
            "metric_totals": metric_totals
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
    limit: Optional[int] = None
) -> Dict:
    """Run advanced GA4 report with filtering and sorting"""
    try:
        credentials = load_credentials()
        analytics = build('analyticsdata', 'v1beta', credentials=credentials)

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

        response = analytics.properties().runReport(
            property=f"properties/{property_id}",
            body=request_body
        ).execute()

        rows = response.get('rows', [])
        logger.info(f"Advanced GA4 report executed: {len(rows)} rows")

        # Calculate metric totals
        metric_totals = {}
        if rows:
            metric_headers = response.get('metricHeaders', [])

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
            "metric_totals": metric_totals
        }

    except Exception as e:
        logger.error(f"Advanced GA4 report failed: {e}")
        return {"success": False, "error": str(e)}


def run_realtime_report(
    property_id: str,
    dimensions: List[str],
    metrics: List[str],
    limit: Optional[int] = None
) -> Dict:
    """Get real-time GA4 data (last 30 minutes)"""
    try:
        credentials = load_credentials()
        analytics = build('analyticsdata', 'v1beta', credentials=credentials)

        request_body = {
            "dimensions": [{"name": dim} for dim in dimensions],
            "metrics": [{"name": metric} for metric in metrics],
        }

        if limit:
            request_body["limit"] = limit

        response = analytics.properties().runRealtimeReport(
            property=f"properties/{property_id}",
            body=request_body
        ).execute()

        rows = response.get('rows', [])
        logger.info(f"Realtime report: {len(rows)} rows")

        # Calculate metric totals
        metric_totals = {}
        if rows:
            metric_headers = response.get('metricHeaders', [])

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
            "metric_totals": metric_totals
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


# ============================================================================
# GSC TOOLS (4 tools: 3 existing + 1 enhanced)
# ============================================================================

def query_gsc_analytics(
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: Optional[List[str]] = None
) -> Dict:
    """Query Google Search Console analytics (basic)"""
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


def gsc_search_analytics_query(
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: List[str],
    row_limit: int = 1000
) -> Dict:
    """Run advanced Search Console analytics query"""
    try:
        credentials = load_credentials()
        searchconsole = build('searchconsole', 'v1', credentials=credentials)

        request_body = {
            "startDate": start_date,
            "endDate": end_date,
            "dimensions": dimensions,
            "rowLimit": row_limit
        }

        response = searchconsole.searchanalytics().query(
            siteUrl=site_url,
            body=request_body
        ).execute()

        rows = response.get('rows', [])
        logger.info(f"GSC advanced query: {len(rows)} rows")

        return {
            "success": True,
            "rows": rows,
            "row_count": len(rows)
        }

    except Exception as e:
        logger.error(f"GSC advanced query failed: {e}")
        return {"success": False, "error": str(e)}


def gsc_sitemaps_list(site_url: str) -> Dict:
    """List all sitemaps for GSC property"""
    try:
        credentials = load_credentials()
        searchconsole = build('searchconsole', 'v1', credentials=credentials)

        response = searchconsole.sitemaps().list(
            siteUrl=site_url
        ).execute()

        sitemaps = response.get('sitemap', [])
        logger.info(f"Found {len(sitemaps)} sitemaps")

        return {
            "success": True,
            "sitemaps": sitemaps,
            "total": len(sitemaps)
        }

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
                "match_count": len(matches)
            }
        else:
            return {
                "success": False,
                "error": f"No sites found matching '{query}'"
            }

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
        shopping = build('content', 'v2.1', credentials=credentials)

        response = shopping.accounts().list(
            merchantId='me'
        ).execute()

        accounts = response.get('resources', [])
        logger.info(f"Found {len(accounts)} GMC accounts")

        return {
            "success": True,
            "accounts": accounts,
            "total_accounts": len(accounts)
        }

    except Exception as e:
        logger.error(f"List GMC accounts failed: {e}")
        return {"success": False, "error": str(e)}


def gmc_accounts_get(merchant_id: str) -> Dict:
    """Get detailed metadata for GMC account"""
    try:
        credentials = load_credentials()
        shopping = build('content', 'v2.1', credentials=credentials)

        response = shopping.accounts().get(
            merchantId=merchant_id,
            accountId=merchant_id
        ).execute()

        return {
            "success": True,
            "account": response
        }

    except Exception as e:
        logger.error(f"Get GMC account failed: {e}")
        return {"success": False, "error": str(e)}


def gmc_accounts_issues_list(
    merchant_id: str,
    page_size: Optional[int] = 100
) -> Dict:
    """List all account-level issues for GMC"""
    try:
        # Note: This may require different API endpoint
        # For now return placeholder
        return {
            "success": False,
            "error": "GMC account issues API not yet implemented"
        }

    except Exception as e:
        logger.error(f"List GMC issues failed: {e}")
        return {"success": False, "error": str(e)}


def gmc_products_list(
    merchant_id: str,
    page_size: Optional[int] = 100,
    page_token: Optional[str] = None
) -> Dict:
    """List products in GMC"""
    try:
        credentials = load_credentials()
        shopping = build('content', 'v2.1', credentials=credentials)

        params = {
            "merchantId": merchant_id,
            "maxResults": page_size
        }

        if page_token:
            params["pageToken"] = page_token

        response = shopping.products().list(**params).execute()

        products = response.get('resources', [])
        next_page = response.get('nextPageToken')

        logger.info(f"Found {len(products)} products")

        return {
            "success": True,
            "products": products,
            "total_count": len(products),
            "next_page_token": next_page
        }

    except Exception as e:
        logger.error(f"List GMC products failed: {e}")
        return {"success": False, "error": str(e)}


def gmc_products_get(merchant_id: str, product_id: str) -> Dict:
    """Get detailed info for specific GMC product"""
    try:
        credentials = load_credentials()
        shopping = build('content', 'v2.1', credentials=credentials)

        response = shopping.products().get(
            merchantId=merchant_id,
            productId=product_id
        ).execute()

        return {
            "success": True,
            "product": response
        }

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
                "match_count": len(matches)
            }
        else:
            return {
                "success": False,
                "error": f"No accounts found matching '{query}'"
            }

    except Exception as e:
        logger.error(f"find_gmc_account failed: {e}")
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
                "properties_list": []  # Could expand this
            },
            "gsc": {
                "sites": gsc_summary.get("count", 0),
                "sites_list": gsc_summary.get("sites", [])
            },
            "gmc": {
                "accounts": gmc_summary.get("total_accounts", 0),
                "accounts_list": gmc_summary.get("accounts", [])
            }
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
        "inputSchema": {"type": "object", "properties": {}, "required": []}
    },
    {
        "name": "get_property_details",
        "description": "Get detailed metadata for a GA4 property including timezone, currency, industry category.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string", "description": "GA4 property ID (e.g., '[CLIENT_PROPERTY_ID]')"}
            },
            "required": ["property_id"]
        }
    },
    {
        "name": "find_ga4_property",
        "description": "Find GA4 property by fuzzy search across all accessible properties. Useful when user mentions property by name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search term (e.g., 'gatedepot', 'gate depot', '[CLIENT_PROPERTY_ID]')"}
            },
            "required": ["query"]
        }
    },

    # GA4 - Data Streams
    {
        "name": "list_data_streams",
        "description": "List all data streams for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"}
            },
            "required": ["property_id"]
        }
    },
    {
        "name": "get_data_stream",
        "description": "Get detailed info for a specific data stream.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "stream_id": {"type": "string"}
            },
            "required": ["property_id", "stream_id"]
        }
    },

    # GA4 - Google Ads
    {
        "name": "list_google_ads_links",
        "description": "List Google Ads links for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"}
            },
            "required": ["property_id"]
        }
    },
    {
        "name": "find_google_ads_link",
        "description": "Find Google Ads links (alias for list_google_ads_links).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"}
            },
            "required": ["property_id"]
        }
    },

    # GA4 - Custom Dimensions & Metrics
    {
        "name": "get_custom_dimensions_and_metrics",
        "description": "Get all custom dimensions and metrics for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"}
            },
            "required": ["property_id"]
        }
    },
    {
        "name": "list_custom_dimensions",
        "description": "List all custom dimensions.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"}
            },
            "required": ["property_id"]
        }
    },
    {
        "name": "list_custom_metrics",
        "description": "List all custom metrics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"}
            },
            "required": ["property_id"]
        }
    },
    {
        "name": "get_custom_dimension",
        "description": "Get specific custom dimension details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "dimension_name": {"type": "string"}
            },
            "required": ["property_id", "dimension_name"]
        }
    },
    {
        "name": "get_custom_metric",
        "description": "Get specific custom metric details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "metric_name": {"type": "string"}
            },
            "required": ["property_id", "metric_name"]
        }
    },

    # GA4 - Conversions & Key Events
    {
        "name": "list_conversion_events",
        "description": "List all conversion events for a GA4 property.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"}
            },
            "required": ["property_id"]
        }
    },
    {
        "name": "get_conversion_event",
        "description": "Get specific conversion event details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "event_name": {"type": "string"}
            },
            "required": ["property_id", "event_name"]
        }
    },
    {
        "name": "list_key_events",
        "description": "List all key events (formerly conversions).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"}
            },
            "required": ["property_id"]
        }
    },
    {
        "name": "get_key_event",
        "description": "Get specific key event details.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "event_name": {"type": "string"}
            },
            "required": ["property_id", "event_name"]
        }
    },

    # GA4 - Measurement Protocol
    {
        "name": "list_measurement_protocol_secrets",
        "description": "List Measurement Protocol secrets for server-side tracking.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "stream_id": {"type": "string"}
            },
            "required": ["property_id", "stream_id"]
        }
    },
    {
        "name": "get_measurement_protocol_secret",
        "description": "Get specific Measurement Protocol secret.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "property_id": {"type": "string"},
                "stream_id": {"type": "string"},
                "secret_name": {"type": "string"}
            },
            "required": ["property_id", "stream_id", "secret_name"]
        }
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
                "metrics": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["property_id", "start_date", "end_date", "dimensions", "metrics"]
        }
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
                "date_ranges": {"type": "array"},
                "dimensions": {"type": "array", "items": {"type": "string"}},
                "metrics": {"type": "array", "items": {"type": "string"}},
                "dimension_filter": {"type": "object"},
                "metric_filter": {"type": "object"},
                "order_bys": {"type": "array"},
                "limit": {"type": "integer"}
            },
            "required": ["property_id", "date_ranges", "dimensions", "metrics"]
        }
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
                "limit": {"type": "integer"}
            },
            "required": ["property_id", "dimensions", "metrics"]
        }
    },
    {
        "name": "list_ga4_properties",
        "description": "List all accessible GA4 properties.",
        "inputSchema": {"type": "object", "properties": {}, "required": []}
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
                "limit": {"type": "integer", "default": 10}
            },
            "required": ["property_id", "start_date", "end_date"]
        }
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
                "dimensions": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["site_url", "start_date", "end_date"]
        }
    },
    {
        "name": "list_gsc_sites",
        "description": "List all verified Google Search Console sites.",
        "inputSchema": {"type": "object", "properties": {}, "required": []}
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
                "limit": {"type": "integer", "default": 10}
            },
            "required": ["site_url", "start_date", "end_date"]
        }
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
                "row_limit": {"type": "integer", "default": 1000}
            },
            "required": ["site_url", "start_date", "end_date", "dimensions"]
        }
    },
    {
        "name": "gsc_sitemaps_list",
        "description": "List all sitemaps for a GSC property.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "site_url": {"type": "string"}
            },
            "required": ["site_url"]
        }
    },
    {
        "name": "find_gsc_site",
        "description": "Find GSC site by fuzzy search.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"}
            },
            "required": ["query"]
        }
    },

    # GMC Tools
    {
        "name": "gmc_accounts_list",
        "description": "List all Google Merchant Center accounts.",
        "inputSchema": {"type": "object", "properties": {}, "required": []}
    },
    {
        "name": "gmc_accounts_get",
        "description": "Get detailed metadata for GMC account.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"}
            },
            "required": ["merchant_id"]
        }
    },
    {
        "name": "gmc_accounts_issues_list",
        "description": "List all account-level issues for GMC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"},
                "page_size": {"type": "integer", "default": 100}
            },
            "required": ["merchant_id"]
        }
    },
    {
        "name": "gmc_products_list",
        "description": "List products in GMC with pagination support.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"},
                "page_size": {"type": "integer", "default": 100},
                "page_token": {"type": "string"}
            },
            "required": ["merchant_id"]
        }
    },
    {
        "name": "gmc_products_get",
        "description": "Get detailed info for specific GMC product.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "merchant_id": {"type": "string"},
                "product_id": {"type": "string"}
            },
            "required": ["merchant_id", "product_id"]
        }
    },
    {
        "name": "find_gmc_account",
        "description": "Find GMC account by fuzzy search.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"}
            },
            "required": ["query"]
        }
    },

    # Helper Tools
    {
        "name": "summary",
        "description": "Get unified summary of all accessible GA4/GSC/GMC resources.",
        "inputSchema": {"type": "object", "properties": {}, "required": []}
    }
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
            "capabilities": {
                "tools": {}
            },
            "serverInfo": {
                "name": "google-cloud-mcp",
                "version": "2.0.0"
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
        result = TOOL_FUNCTIONS[tool_name](**arguments)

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
    original_stdout = sys.stdout
    sys.stdout = sys.stderr

    try:
        logger.info("Starting Google Cloud MCP Server - FULL EXPANSION (Python 3.9)")
        logger.info(f"Using keychain service: {KEYCHAIN_SERVICE}")

        # Verify credentials
        try:
            load_credentials()
            logger.info("Credentials verified successfully")
        except Exception as e:
            logger.error(f"Failed to load credentials: {e}")
            sys.exit(1)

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
