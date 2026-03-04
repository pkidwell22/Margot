"""Direct-mode implementations for marketing Google tools (DCR-003).

GA4 (23 tools), GSC (6 tools), GMC (6 tools), Helper (1 tool) = 36 tools.

Each function follows the pattern:
1. Get credentials via GoogleCredentialProvider
2. Build the appropriate Google API service
3. Execute the API call
4. Return {"success": bool, "content": "<JSON string>"}

The content JSON string matches the exact format returned by the subprocess
MCP server so chat_tools.py and task_executor.py see identical responses.
"""

import asyncio
import functools
import json
import logging
from typing import Dict, List, Optional

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.services.google_cloud.connection_manager import GoogleAuthError
from app.services.google_cloud.credential_provider import get_credential_provider

logger = logging.getLogger(__name__)


def _ok(result: dict) -> dict:
    """Wrap a successful result in the standard response shape."""
    return {"success": True, "content": json.dumps(result, indent=2)}


def _err(error: Exception, tool_name: str) -> dict:
    """Wrap a failure in the standard response shape."""
    if isinstance(error, GoogleAuthError):
        return {"success": False, "content": json.dumps(error.to_dict(), indent=2)}
    logger.error(f"{tool_name} failed: {error}")
    return {
        "success": False,
        "content": json.dumps({"success": False, "error": str(error)}, indent=2),
    }


async def _get_creds(
    user_id: str, tool_name: str, connection_id: Optional[str]
) -> Credentials:
    """Get credentials via the credential provider."""
    provider = get_credential_provider()
    return await provider.get_credentials(user_id, tool_name, connection_id)


async def _run_sync(func, *args, **kwargs):
    """Run a synchronous function in the default executor (thread pool).

    Prevents blocking the event loop with synchronous Google API calls
    (build().execute() uses httplib2/requests under the hood).
    """
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(None, functools.partial(func, *args, **kwargs))


# =============================================================================
# GA4 Account & Property (3 tools)
# =============================================================================


async def get_account_summaries(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "get_account_summaries", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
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

            return {
                "success": True,
                "accounts": accounts,
                "total_accounts": len(accounts),
                "total_properties": total_properties,
            }

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "get_account_summaries")


async def get_property_details(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        creds = await _get_creds(user_id, "get_property_details", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties().get(name=f"properties/{property_id}").execute()
            )
            return {"success": True, "property": response}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "get_property_details")


async def find_ga4_property(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        query = arguments.get("query", "")
        # Reuse get_account_summaries
        summaries_result = await get_account_summaries(
            {}, user_id, connection_id
        )
        summaries = json.loads(summaries_result.get("content", "{}"))

        if not summaries.get("success"):
            return summaries_result

        query_lower = query.lower()
        matches = []
        for account in summaries.get("accounts", []):
            for prop in account.get("properties", []):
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
            return _ok(
                {
                    "success": True,
                    "match": matches[0],
                    "all_matches": matches,
                    "match_count": len(matches),
                }
            )
        else:
            return _ok(
                {"success": False, "error": f"No properties found matching '{query}'"}
            )
    except Exception as e:
        return _err(e, "find_ga4_property")


# =============================================================================
# GA4 Data Streams (2 tools)
# =============================================================================


async def list_data_streams(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        creds = await _get_creds(user_id, "list_data_streams", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .dataStreams()
                .list(parent=f"properties/{property_id}")
                .execute()
            )
            streams = response.get("dataStreams", [])
            return {"success": True, "streams": streams, "total_streams": len(streams)}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "list_data_streams")


async def get_data_stream(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        stream_id = arguments.get("stream_id", "")
        creds = await _get_creds(user_id, "get_data_stream", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .dataStreams()
                .get(name=f"properties/{property_id}/dataStreams/{stream_id}")
                .execute()
            )
            return {"success": True, "stream": response}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "get_data_stream")


# =============================================================================
# GA4 Google Ads (2 tools)
# =============================================================================


async def list_google_ads_links(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        creds = await _get_creds(user_id, "list_google_ads_links", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .googleAdsLinks()
                .list(parent=f"properties/{property_id}")
                .execute()
            )
            links = response.get("googleAdsLinks", [])
            return {"success": True, "links": links, "total_links": len(links)}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "list_google_ads_links")


async def find_google_ads_link(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    return await list_google_ads_links(arguments, user_id, connection_id)


# =============================================================================
# GA4 Custom Dimensions & Metrics (5 tools)
# =============================================================================


async def list_custom_dimensions(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        creds = await _get_creds(user_id, "list_custom_dimensions", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .customDimensions()
                .list(parent=f"properties/{property_id}")
                .execute()
            )
            dimensions = response.get("customDimensions", [])
            return {
                "success": True,
                "custom_dimensions": dimensions,
                "total": len(dimensions),
            }

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "list_custom_dimensions")


async def list_custom_metrics(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        creds = await _get_creds(user_id, "list_custom_metrics", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .customMetrics()
                .list(parent=f"properties/{property_id}")
                .execute()
            )
            metrics = response.get("customMetrics", [])
            return {"success": True, "custom_metrics": metrics, "total": len(metrics)}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "list_custom_metrics")


async def get_custom_dimensions_and_metrics(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        dims = await list_custom_dimensions(arguments, user_id, connection_id)
        metrics = await list_custom_metrics(arguments, user_id, connection_id)

        dims_data = json.loads(dims.get("content", "{}"))
        metrics_data = json.loads(metrics.get("content", "{}"))

        if dims_data.get("success") and metrics_data.get("success"):
            return _ok(
                {
                    "success": True,
                    "custom_dimensions": dims_data.get("custom_dimensions", []),
                    "custom_metrics": metrics_data.get("custom_metrics", []),
                    "total_dimensions": dims_data.get("total", 0),
                    "total_metrics": metrics_data.get("total", 0),
                }
            )
        else:
            return _ok(
                {
                    "success": False,
                    "error": "Failed to retrieve dimensions or metrics",
                }
            )
    except Exception as e:
        return _err(e, "get_custom_dimensions_and_metrics")


async def get_custom_dimension(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        dimension_name = arguments.get("dimension_name", "")
        creds = await _get_creds(user_id, "get_custom_dimension", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .customDimensions()
                .get(
                    name=f"properties/{property_id}/customDimensions/{dimension_name}"
                )
                .execute()
            )
            return {"success": True, "dimension": response}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "get_custom_dimension")


async def get_custom_metric(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        metric_name = arguments.get("metric_name", "")
        creds = await _get_creds(user_id, "get_custom_metric", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .customMetrics()
                .get(name=f"properties/{property_id}/customMetrics/{metric_name}")
                .execute()
            )
            return {"success": True, "metric": response}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "get_custom_metric")


# =============================================================================
# GA4 Conversions & Key Events (4 tools)
# =============================================================================


async def list_conversion_events(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        creds = await _get_creds(user_id, "list_conversion_events", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .conversionEvents()
                .list(parent=f"properties/{property_id}")
                .execute()
            )
            events = response.get("conversionEvents", [])
            return {
                "success": True,
                "conversion_events": events,
                "total_events": len(events),
            }

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "list_conversion_events")


async def get_conversion_event(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        event_name = arguments.get("event_name", "")
        creds = await _get_creds(user_id, "get_conversion_event", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .conversionEvents()
                .get(
                    name=f"properties/{property_id}/conversionEvents/{event_name}"
                )
                .execute()
            )
            return {"success": True, "event": response}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "get_conversion_event")


async def list_key_events(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    return await list_conversion_events(arguments, user_id, connection_id)


async def get_key_event(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    return await get_conversion_event(arguments, user_id, connection_id)


# =============================================================================
# GA4 Measurement Protocol (2 tools)
# =============================================================================


async def list_measurement_protocol_secrets(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        stream_id = arguments.get("stream_id", "")
        creds = await _get_creds(
            user_id, "list_measurement_protocol_secrets", connection_id
        )

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .dataStreams()
                .measurementProtocolSecrets()
                .list(parent=f"properties/{property_id}/dataStreams/{stream_id}")
                .execute()
            )
            secrets = response.get("measurementProtocolSecrets", [])
            return {"success": True, "secrets": secrets, "total": len(secrets)}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "list_measurement_protocol_secrets")


async def get_measurement_protocol_secret(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        stream_id = arguments.get("stream_id", "")
        secret_name = arguments.get("secret_name", "")
        creds = await _get_creds(
            user_id, "get_measurement_protocol_secret", connection_id
        )

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
            response = (
                admin.properties()
                .dataStreams()
                .measurementProtocolSecrets()
                .get(
                    name=f"properties/{property_id}/dataStreams/{stream_id}"
                    f"/measurementProtocolSecrets/{secret_name}"
                )
                .execute()
            )
            return {"success": True, "secret": response}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "get_measurement_protocol_secret")


# =============================================================================
# GA4 Reporting (5 tools)
# =============================================================================


async def run_ga4_report(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        start_date = arguments.get("start_date", "")
        end_date = arguments.get("end_date", "")
        dimensions = arguments.get("dimensions", [])
        metrics = arguments.get("metrics", [])

        creds = await _get_creds(user_id, "run_ga4_report", connection_id)

        def _sync():
            analytics = build("analyticsdata", "v1beta", credentials=creds)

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
            metric_totals = _calculate_metric_totals(response)

            return {
                "success": True,
                "data": response,
                "row_count": len(rows),
                "metric_totals": metric_totals,
            }

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "run_ga4_report")


async def run_report(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        date_ranges = arguments.get("date_ranges", [])
        dimensions = arguments.get("dimensions", [])
        metrics = arguments.get("metrics", [])
        dimension_filter = arguments.get("dimension_filter")
        metric_filter = arguments.get("metric_filter")
        order_bys = arguments.get("order_bys")
        limit = arguments.get("limit")

        creds = await _get_creds(user_id, "run_report", connection_id)

        def _sync():
            analytics = build("analyticsdata", "v1beta", credentials=creds)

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
            metric_totals = _calculate_metric_totals(response)

            return {
                "success": True,
                "data": response,
                "row_count": len(rows),
                "metric_totals": metric_totals,
            }

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "run_report")


async def run_realtime_report(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        dimensions = arguments.get("dimensions", [])
        metrics = arguments.get("metrics", [])
        limit = arguments.get("limit")

        creds = await _get_creds(user_id, "run_realtime_report", connection_id)

        def _sync():
            analytics = build("analyticsdata", "v1beta", credentials=creds)

            request_body = {
                "dimensions": [{"name": dim} for dim in dimensions],
                "metrics": [{"name": metric} for metric in metrics],
            }
            if limit:
                request_body["limit"] = limit

            response = (
                analytics.properties()
                .runRealtimeReport(
                    property=f"properties/{property_id}", body=request_body
                )
                .execute()
            )

            rows = response.get("rows", [])
            metric_totals = _calculate_metric_totals(response)

            return {
                "success": True,
                "data": response,
                "row_count": len(rows),
                "metric_totals": metric_totals,
            }

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "run_realtime_report")


async def list_ga4_properties(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "list_ga4_properties", connection_id)

        def _sync():
            admin = build("analyticsadmin", "v1beta", credentials=creds)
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

            return {"success": True, "properties": properties, "count": len(properties)}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "list_ga4_properties")


async def get_ga4_top_pages(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        property_id = arguments.get("property_id", "")
        start_date = arguments.get("start_date", "")
        end_date = arguments.get("end_date", "")
        limit = arguments.get("limit", 10)

        creds = await _get_creds(user_id, "get_ga4_top_pages", connection_id)

        def _sync():
            analytics = build("analyticsdata", "v1beta", credentials=creds)

            request_body = {
                "dateRanges": [{"startDate": start_date, "endDate": end_date}],
                "dimensions": [{"name": "pagePath"}],
                "metrics": [
                    {"name": "screenPageViews"},
                    {"name": "sessions"},
                    {"name": "activeUsers"},
                ],
                "orderBys": [
                    {"metric": {"metricName": "screenPageViews"}, "desc": True}
                ],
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

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "get_ga4_top_pages")


# =============================================================================
# GSC (6 tools)
# =============================================================================


async def query_gsc_analytics(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        site_url = arguments.get("site_url", "")
        start_date = arguments.get("start_date", "")
        end_date = arguments.get("end_date", "")
        dimensions = arguments.get("dimensions")

        creds = await _get_creds(user_id, "query_gsc_analytics", connection_id)

        if dimensions is None:
            dimensions = ["query"]

        def _sync():
            searchconsole = build("searchconsole", "v1", credentials=creds)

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

            rows = response.get("rows", [])
            return {"success": True, "data": rows, "row_count": len(rows)}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "query_gsc_analytics")


async def list_gsc_sites(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "list_gsc_sites", connection_id)

        def _sync():
            searchconsole = build("searchconsole", "v1", credentials=creds)
            response = searchconsole.sites().list().execute()
            sites = response.get("siteEntry", [])
            return {"success": True, "sites": sites, "count": len(sites)}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "list_gsc_sites")


async def get_gsc_top_queries(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        site_url = arguments.get("site_url", "")
        start_date = arguments.get("start_date", "")
        end_date = arguments.get("end_date", "")
        limit = arguments.get("limit", 10)

        creds = await _get_creds(user_id, "get_gsc_top_queries", connection_id)

        def _sync():
            searchconsole = build("searchconsole", "v1", credentials=creds)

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

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "get_gsc_top_queries")


async def gsc_search_analytics_query(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        site_url = arguments.get("site_url", "")
        start_date = arguments.get("start_date", "")
        end_date = arguments.get("end_date", "")
        dimensions = arguments.get("dimensions", [])
        row_limit = arguments.get("row_limit", 1000)

        creds = await _get_creds(
            user_id, "gsc_search_analytics_query", connection_id
        )

        def _sync():
            searchconsole = build("searchconsole", "v1", credentials=creds)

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
            return {"success": True, "rows": rows, "row_count": len(rows)}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gsc_search_analytics_query")


async def gsc_sitemaps_list(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        site_url = arguments.get("site_url", "")
        creds = await _get_creds(user_id, "gsc_sitemaps_list", connection_id)

        def _sync():
            searchconsole = build("searchconsole", "v1", credentials=creds)
            response = searchconsole.sitemaps().list(siteUrl=site_url).execute()
            sitemaps = response.get("sitemap", [])
            return {"success": True, "sitemaps": sitemaps, "total": len(sitemaps)}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gsc_sitemaps_list")


async def find_gsc_site(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        query = arguments.get("query", "")
        sites_result = await list_gsc_sites({}, user_id, connection_id)
        sites_data = json.loads(sites_result.get("content", "{}"))

        if not sites_data.get("success"):
            return sites_result

        query_lower = query.lower()
        matches = []
        for site in sites_data.get("sites", []):
            site_url = site.get("siteUrl", "")
            if query_lower in site_url.lower():
                matches.append(site)

        if matches:
            return _ok(
                {
                    "success": True,
                    "match": matches[0],
                    "all_matches": matches,
                    "match_count": len(matches),
                }
            )
        else:
            return _ok(
                {"success": False, "error": f"No sites found matching '{query}'"}
            )
    except Exception as e:
        return _err(e, "find_gsc_site")


# =============================================================================
# GMC (6 tools)
# =============================================================================


async def gmc_accounts_list(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        creds = await _get_creds(user_id, "gmc_accounts_list", connection_id)

        def _sync():
            shopping = build("content", "v2.1", credentials=creds)
            response = shopping.accounts().list(merchantId="me").execute()
            accounts = response.get("resources", [])
            return {
                "success": True,
                "accounts": accounts,
                "total_accounts": len(accounts),
            }

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmc_accounts_list")


async def gmc_accounts_get(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        merchant_id = arguments.get("merchant_id", "")
        creds = await _get_creds(user_id, "gmc_accounts_get", connection_id)

        def _sync():
            shopping = build("content", "v2.1", credentials=creds)
            response = (
                shopping.accounts()
                .get(merchantId=merchant_id, accountId=merchant_id)
                .execute()
            )
            return {"success": True, "account": response}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmc_accounts_get")


async def gmc_accounts_issues_list(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    return _ok(
        {"success": False, "error": "GMC account issues API not yet implemented"}
    )


async def gmc_products_list(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        merchant_id = arguments.get("merchant_id", "")
        page_size = arguments.get("page_size", 100)
        page_token = arguments.get("page_token")

        creds = await _get_creds(user_id, "gmc_products_list", connection_id)

        def _sync():
            shopping = build("content", "v2.1", credentials=creds)

            params = {"merchantId": merchant_id, "maxResults": page_size}
            if page_token:
                params["pageToken"] = page_token

            response = shopping.products().list(**params).execute()

            products = response.get("resources", [])
            next_page = response.get("nextPageToken")

            return {
                "success": True,
                "products": products,
                "total_count": len(products),
                "next_page_token": next_page,
            }

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmc_products_list")


async def gmc_products_get(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        merchant_id = arguments.get("merchant_id", "")
        product_id = arguments.get("product_id", "")
        creds = await _get_creds(user_id, "gmc_products_get", connection_id)

        def _sync():
            shopping = build("content", "v2.1", credentials=creds)
            response = (
                shopping.products()
                .get(merchantId=merchant_id, productId=product_id)
                .execute()
            )
            return {"success": True, "product": response}

        result = await _run_sync(_sync)
        return _ok(result)
    except Exception as e:
        return _err(e, "gmc_products_get")


async def find_gmc_account(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        query = arguments.get("query", "")
        accounts_result = await gmc_accounts_list({}, user_id, connection_id)
        accounts_data = json.loads(accounts_result.get("content", "{}"))

        if not accounts_data.get("success"):
            return accounts_result

        query_lower = query.lower()
        matches = []
        for account in accounts_data.get("accounts", []):
            account_id = str(account.get("id", ""))
            account_name = account.get("name", "").lower()
            if query_lower in account_id or query_lower in account_name:
                matches.append(account)

        if matches:
            return _ok(
                {
                    "success": True,
                    "match": matches[0],
                    "all_matches": matches,
                    "match_count": len(matches),
                }
            )
        else:
            return _ok(
                {"success": False, "error": f"No accounts found matching '{query}'"}
            )
    except Exception as e:
        return _err(e, "find_gmc_account")


# =============================================================================
# Helper (1 tool)
# =============================================================================


async def summary(
    arguments: dict, user_id: str, connection_id: Optional[str] = None
) -> dict:
    try:
        ga4_result = await get_account_summaries({}, user_id, connection_id)
        gsc_result = await list_gsc_sites({}, user_id, connection_id)
        gmc_result = await gmc_accounts_list({}, user_id, connection_id)

        ga4_data = json.loads(ga4_result.get("content", "{}"))
        gsc_data = json.loads(gsc_result.get("content", "{}"))
        gmc_data = json.loads(gmc_result.get("content", "{}"))

        return _ok(
            {
                "success": True,
                "ga4": {
                    "accounts": ga4_data.get("total_accounts", 0),
                    "properties": ga4_data.get("total_properties", 0),
                    "properties_list": [],
                },
                "gsc": {
                    "sites": gsc_data.get("count", 0),
                    "sites_list": gsc_data.get("sites", []),
                },
                "gmc": {
                    "accounts": gmc_data.get("total_accounts", 0),
                    "accounts_list": gmc_data.get("accounts", []),
                },
            }
        )
    except Exception as e:
        return _err(e, "summary")


# =============================================================================
# Shared helpers
# =============================================================================


def _calculate_metric_totals(response: dict) -> dict:
    """Calculate metric totals from a GA4 report response."""
    rows = response.get("rows", [])
    metric_totals = {}
    if rows:
        metric_headers = response.get("metricHeaders", [])
        for i, header in enumerate(metric_headers):
            metric_name = header.get("name")
            total = sum(float(row["metricValues"][i]["value"]) for row in rows)
            metric_totals[metric_name] = total
    return metric_totals


# =============================================================================
# Registration
# =============================================================================


def register_marketing_tools(runtime) -> None:
    """Register all marketing tool handlers with a DirectGoogleRuntime."""
    # GA4 Account & Property (3)
    runtime.register_handler("get_account_summaries", get_account_summaries)
    runtime.register_handler("get_property_details", get_property_details)
    runtime.register_handler("find_ga4_property", find_ga4_property)
    # GA4 Data Streams (2)
    runtime.register_handler("list_data_streams", list_data_streams)
    runtime.register_handler("get_data_stream", get_data_stream)
    # GA4 Google Ads (2)
    runtime.register_handler("list_google_ads_links", list_google_ads_links)
    runtime.register_handler("find_google_ads_link", find_google_ads_link)
    # GA4 Custom Dimensions & Metrics (5)
    runtime.register_handler("get_custom_dimensions_and_metrics", get_custom_dimensions_and_metrics)
    runtime.register_handler("list_custom_dimensions", list_custom_dimensions)
    runtime.register_handler("list_custom_metrics", list_custom_metrics)
    runtime.register_handler("get_custom_dimension", get_custom_dimension)
    runtime.register_handler("get_custom_metric", get_custom_metric)
    # GA4 Conversions & Key Events (4)
    runtime.register_handler("list_conversion_events", list_conversion_events)
    runtime.register_handler("get_conversion_event", get_conversion_event)
    runtime.register_handler("list_key_events", list_key_events)
    runtime.register_handler("get_key_event", get_key_event)
    # GA4 Measurement Protocol (2)
    runtime.register_handler("list_measurement_protocol_secrets", list_measurement_protocol_secrets)
    runtime.register_handler("get_measurement_protocol_secret", get_measurement_protocol_secret)
    # GA4 Reporting (5)
    runtime.register_handler("run_ga4_report", run_ga4_report)
    runtime.register_handler("run_report", run_report)
    runtime.register_handler("run_realtime_report", run_realtime_report)
    runtime.register_handler("list_ga4_properties", list_ga4_properties)
    runtime.register_handler("get_ga4_top_pages", get_ga4_top_pages)
    # GSC (6)
    runtime.register_handler("query_gsc_analytics", query_gsc_analytics)
    runtime.register_handler("list_gsc_sites", list_gsc_sites)
    runtime.register_handler("get_gsc_top_queries", get_gsc_top_queries)
    runtime.register_handler("gsc_search_analytics_query", gsc_search_analytics_query)
    runtime.register_handler("gsc_sitemaps_list", gsc_sitemaps_list)
    runtime.register_handler("find_gsc_site", find_gsc_site)
    # GMC (6)
    runtime.register_handler("gmc_accounts_list", gmc_accounts_list)
    runtime.register_handler("gmc_accounts_get", gmc_accounts_get)
    runtime.register_handler("gmc_accounts_issues_list", gmc_accounts_issues_list)
    runtime.register_handler("gmc_products_list", gmc_products_list)
    runtime.register_handler("gmc_products_get", gmc_products_get)
    runtime.register_handler("find_gmc_account", find_gmc_account)
    # Helper (1)
    runtime.register_handler("summary", summary)
