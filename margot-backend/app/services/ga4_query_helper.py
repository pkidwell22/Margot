"""
GA4 Query Helper - Automatic date range chunking to avoid API truncation.

The GA4 Data API can return truncated results for large date ranges with
daily dimensions. This service automatically chunks queries into monthly
segments and aggregates results transparently.
"""

import asyncio
import logging
import time
from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass
import json

# Use the standard logger pattern - messages are prefixed with [GA4_SMART_REPORT] for easy filtering
logger = logging.getLogger(__name__)


@dataclass
class DateChunk:
    """Represents a date range chunk for querying."""
    start_date: str  # YYYY-MM-DD
    end_date: str    # YYYY-MM-DD

    @property
    def label(self) -> str:
        return f"{self.start_date} to {self.end_date}"


@dataclass
class ChunkResult:
    """Result from a single chunk query."""
    chunk: DateChunk
    rows: List[Dict[str, Any]]
    row_count: int
    success: bool
    error: Optional[str] = None


class GA4QueryHelper:
    """
    Handles automatic chunking of large GA4 date range queries.

    The GA4 Data API returns truncated results (often exactly 100 rows starting
    from an arbitrary date) when querying large date ranges with daily granularity.
    This helper automatically detects such queries, chunks them into monthly
    segments, executes them, and aggregates results transparently.

    Usage:
        from app.mcp.google_cloud_client import get_google_cloud_client

        helper = GA4QueryHelper()
        result = await helper.run_smart_report(
            property_id="[CLIENT_PROPERTY_ID]",
            start_date="2024-01-01",
            end_date="2024-12-31",
            dimensions=["date"],
            metrics=["sessions", "totalRevenue"]
        )
    """

    # Thresholds
    CHUNK_THRESHOLD_DAYS = 90  # Chunk if range exceeds this
    TRUNCATION_WARNING_ROWS = 100  # GA4 often truncates at exactly 100

    # Metrics that should be summed vs averaged when aggregating
    SUM_METRICS = {
        "sessions", "totalUsers", "newUsers", "activeUsers",
        "screenPageViews", "eventCount", "conversions",
        "totalRevenue", "purchaseRevenue", "transactions",
        "itemsPurchased", "addToCarts", "checkouts",
        "itemRevenue", "itemsViewed", "itemsAddedToCart",
        "bounces", "userEngagementDuration", "engagedSessions",
        "screenPageViewsPerSession", "eventsPerSession",
        "ecommercePurchases", "grossPurchaseRevenue",
        "itemsCheckedOut", "itemsClickedInList",
        "totalAdRevenue", "publisherAdImpressions"
    }

    AVERAGE_METRICS = {
        "bounceRate", "engagementRate", "averageSessionDuration",
        "sessionsPerUser", "averagePurchaseRevenue",
        "averageRevenuePerUser", "cartToViewRate"
    }

    def __init__(self):
        self._client = None

    async def _get_client(self):
        """Get or create the Google Cloud MCP client."""
        if self._client is None:
            from app.mcp.google_cloud_client import get_google_cloud_client
            self._client = await get_google_cloud_client()
        return self._client

    async def run_smart_report(
        self,
        property_id: str,
        start_date: str,
        end_date: str,
        dimensions: List[str],
        metrics: List[str],
        dimension_filter: Optional[Dict] = None,
        metric_filter: Optional[Dict] = None,
        order_bys: Optional[List[Dict]] = None,
        limit: Optional[int] = None,
        connection_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Run a GA4 report with automatic chunking for large date ranges.

        Automatically detects if the date range needs chunking and handles
        aggregation transparently.

        Args:
            property_id: GA4 property ID (numeric, e.g., "[CLIENT_PROPERTY_ID]")
            start_date: Start date (YYYY-MM-DD, "today", "yesterday", "NdaysAgo")
            end_date: End date (YYYY-MM-DD, "today", "yesterday", "NdaysAgo")
            dimensions: List of dimensions (e.g., ["date", "sessionSource"])
            metrics: List of metrics (e.g., ["sessions", "totalRevenue"])
            dimension_filter: Optional dimension filter expression
            metric_filter: Optional metric filter expression
            order_bys: Optional ordering specification
            limit: Optional row limit
            connection_id: Optional Google Cloud connection ID
            user_id: Optional user ID for connection selection

        Returns:
            Dict with keys:
                - success: Whether the query succeeded
                - rows: List of result rows
                - row_count: Total row count
                - metric_totals: Pre-calculated totals for all metrics
                - chunked: Whether chunking was used
                - chunks_used: Number of chunks (if chunked)
                - date_range: Original date range requested
        """
        request_start_time = time.time()

        # Log the incoming request
        logger.info(
            f"[GA4_SMART_REPORT] Request received | "
            f"property_id={property_id} | "
            f"date_range={start_date} to {end_date} | "
            f"dimensions={dimensions} | "
            f"metrics={metrics}"
        )

        if dimension_filter:
            logger.debug(f"[GA4_SMART_REPORT] Dimension filter: {json.dumps(dimension_filter)}")
        if metric_filter:
            logger.debug(f"[GA4_SMART_REPORT] Metric filter: {json.dumps(metric_filter)}")

        # Calculate date range span
        start = self._parse_date(start_date)
        end = self._parse_date(end_date)
        span_days = (end - start).days

        logger.info(
            f"[GA4_SMART_REPORT] Date range analysis | "
            f"span_days={span_days} | "
            f"threshold={self.CHUNK_THRESHOLD_DAYS} | "
            f"has_date_dimension={self._has_date_dimension(dimensions)}"
        )

        # Determine if chunking is needed
        needs_chunking = (
            span_days > self.CHUNK_THRESHOLD_DAYS and
            self._has_date_dimension(dimensions)
        )

        if not needs_chunking:
            # Single query - pass through to standard GA4 tool
            logger.info(
                f"[GA4_SMART_REPORT] Mode: SINGLE QUERY | "
                f"Reason: {'date range within threshold' if span_days <= self.CHUNK_THRESHOLD_DAYS else 'no date dimension'}"
            )

            query_start = time.time()
            result = await self._run_single_report(
                property_id=property_id,
                start_date=start_date,
                end_date=end_date,
                dimensions=dimensions,
                metrics=metrics,
                dimension_filter=dimension_filter,
                metric_filter=metric_filter,
                order_bys=order_bys,
                limit=limit,
                connection_id=connection_id,
                user_id=user_id
            )
            query_duration = time.time() - query_start

            if not result.get("success"):
                logger.error(
                    f"[GA4_SMART_REPORT] Single query FAILED | "
                    f"error={result.get('error')} | "
                    f"duration={query_duration:.2f}s"
                )
                return result

            total_duration = time.time() - request_start_time
            logger.info(
                f"[GA4_SMART_REPORT] Single query SUCCESS | "
                f"rows={result.get('row_count', 0)} | "
                f"query_duration={query_duration:.2f}s | "
                f"total_duration={total_duration:.2f}s"
            )

            return {
                "success": True,
                "rows": result.get("rows", []),
                "row_count": result.get("row_count", 0),
                "metric_totals": result.get("metric_totals", {}),
                "chunked": False,
                "chunks_used": 1,
                "date_range": {"start": start_date, "end": end_date}
            }

        # Chunked query
        chunks = self._generate_month_chunks(start, end)
        logger.info(
            f"[GA4_SMART_REPORT] Mode: CHUNKED QUERY | "
            f"chunks={len(chunks)} | "
            f"span_days={span_days}"
        )

        # Log chunk details
        for i, chunk in enumerate(chunks):
            logger.debug(f"[GA4_SMART_REPORT] Chunk {i+1}/{len(chunks)}: {chunk.label}")

        # Execute chunks sequentially (MCP client has a lock anyway)
        chunks_start = time.time()
        chunk_results = await self._execute_chunks(
            property_id=property_id,
            chunks=chunks,
            dimensions=dimensions,
            metrics=metrics,
            dimension_filter=dimension_filter,
            metric_filter=metric_filter,
            connection_id=connection_id,
            user_id=user_id
        )
        chunks_duration = time.time() - chunks_start

        # Log chunk execution results
        successful_chunks = [cr for cr in chunk_results if cr.success]
        failed_chunks = [cr for cr in chunk_results if not cr.success]
        total_rows_from_chunks = sum(cr.row_count for cr in successful_chunks)

        logger.info(
            f"[GA4_SMART_REPORT] Chunk execution complete | "
            f"successful={len(successful_chunks)}/{len(chunks)} | "
            f"failed={len(failed_chunks)} | "
            f"total_rows={total_rows_from_chunks} | "
            f"duration={chunks_duration:.2f}s"
        )

        if failed_chunks:
            for fc in failed_chunks:
                logger.warning(
                    f"[GA4_SMART_REPORT] Chunk FAILED | "
                    f"chunk={fc.chunk.label} | "
                    f"error={fc.error}"
                )

        # Aggregate results
        aggregation_start = time.time()
        aggregated_rows = self._aggregate_chunk_results(chunk_results, dimensions)
        aggregation_duration = time.time() - aggregation_start

        logger.debug(
            f"[GA4_SMART_REPORT] Aggregation complete | "
            f"rows={len(aggregated_rows)} | "
            f"duration={aggregation_duration:.4f}s"
        )

        # Calculate metric totals
        metric_totals = self._calculate_metric_totals(aggregated_rows, metrics)

        # Log metric totals
        totals_str = ", ".join([f"{k}={v:,.2f}" for k, v in metric_totals.items()])
        logger.info(f"[GA4_SMART_REPORT] Metric totals: {totals_str}")

        # Apply ordering if specified
        if order_bys:
            aggregated_rows = self._apply_ordering(aggregated_rows, order_bys, dimensions, metrics)
            logger.debug(f"[GA4_SMART_REPORT] Applied ordering: {order_bys}")

        # Apply limit if specified
        if limit:
            original_count = len(aggregated_rows)
            aggregated_rows = aggregated_rows[:limit]
            logger.debug(
                f"[GA4_SMART_REPORT] Applied limit | "
                f"limit={limit} | "
                f"before={original_count} | "
                f"after={len(aggregated_rows)}"
            )

        total_duration = time.time() - request_start_time
        logger.info(
            f"[GA4_SMART_REPORT] Request complete | "
            f"mode=CHUNKED | "
            f"chunks={len(chunks)} | "
            f"total_rows={len(aggregated_rows)} | "
            f"total_duration={total_duration:.2f}s | "
            f"avg_per_chunk={chunks_duration/len(chunks):.2f}s"
        )

        return {
            "success": True,
            "rows": aggregated_rows,
            "row_count": len(aggregated_rows),
            "metric_totals": metric_totals,
            "chunked": True,
            "chunks_used": len(chunks),
            "date_range": {"start": start_date, "end": end_date},
            "chunk_details": [
                {"chunk": cr.chunk.label, "rows": cr.row_count, "success": cr.success}
                for cr in chunk_results
            ]
        }

    def _parse_date(self, date_str: str) -> datetime:
        """Parse date string, handling relative dates."""
        if date_str == "today":
            return datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        elif date_str == "yesterday":
            return (datetime.now() - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        elif date_str.endswith("daysAgo"):
            days = int(date_str.replace("daysAgo", ""))
            return (datetime.now() - timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)
        else:
            return datetime.strptime(date_str, "%Y-%m-%d")

    def _has_date_dimension(self, dimensions: List[str]) -> bool:
        """Check if query includes date-based dimensions that cause truncation."""
        date_dimensions = {"date", "dateHour", "dateHourMinute", "day", "dayOfWeek"}
        return bool(set(dimensions) & date_dimensions)

    def _generate_month_chunks(self, start: datetime, end: datetime) -> List[DateChunk]:
        """Generate monthly date chunks covering the full range."""
        chunks = []
        current = start

        while current <= end:
            # End of this chunk is end of month or the final end date
            month_end = (current + relativedelta(months=1)).replace(day=1) - timedelta(days=1)
            chunk_end = min(month_end, end)

            chunks.append(DateChunk(
                start_date=current.strftime("%Y-%m-%d"),
                end_date=chunk_end.strftime("%Y-%m-%d")
            ))

            # Move to first day of next month
            current = (current + relativedelta(months=1)).replace(day=1)

        return chunks

    async def _run_single_report(
        self,
        property_id: str,
        start_date: str,
        end_date: str,
        dimensions: List[str],
        metrics: List[str],
        dimension_filter: Optional[Dict] = None,
        metric_filter: Optional[Dict] = None,
        order_bys: Optional[List[Dict]] = None,
        limit: Optional[int] = None,
        connection_id: Optional[str] = None,
        user_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Execute a single GA4 report query via MCP."""

        client = await self._get_client()

        # Build arguments for run_report tool
        arguments = {
            "property_id": property_id,
            "date_ranges": [{"startDate": start_date, "endDate": end_date}],
            "dimensions": dimensions,
            "metrics": metrics,
        }

        if dimension_filter:
            arguments["dimension_filter"] = dimension_filter
        if metric_filter:
            arguments["metric_filter"] = metric_filter
        if order_bys:
            arguments["order_bys"] = order_bys
        if limit:
            arguments["limit"] = limit
        if connection_id:
            arguments["connection_id"] = connection_id
        if user_id:
            arguments["user_id"] = user_id

        # Call the MCP tool
        result = await client.call_tool(
            tool_name="run_report",
            arguments=arguments
        )

        if not result.get("success"):
            return {
                "success": False,
                "error": result.get("error", "Unknown error"),
                "rows": [],
                "row_count": 0
            }

        # Parse the content (it's a JSON string from MCP)
        try:
            content = result.get("content", "{}")
            if isinstance(content, str):
                data = json.loads(content)
            else:
                data = content

            # Extract rows from the GA4 response format
            if isinstance(data, dict):
                rows = data.get("data", {}).get("rows", [])
                if not rows:
                    rows = data.get("rows", [])
                metric_totals = data.get("metric_totals", {})
            else:
                rows = []
                metric_totals = {}

            return {
                "success": True,
                "rows": rows,
                "row_count": len(rows),
                "metric_totals": metric_totals
            }

        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse GA4 response: {e}")
            return {
                "success": False,
                "error": f"Failed to parse response: {e}",
                "rows": [],
                "row_count": 0
            }

    async def _execute_chunks(
        self,
        property_id: str,
        chunks: List[DateChunk],
        dimensions: List[str],
        metrics: List[str],
        dimension_filter: Optional[Dict],
        metric_filter: Optional[Dict],
        connection_id: Optional[str],
        user_id: Optional[str]
    ) -> List[ChunkResult]:
        """Execute chunk queries sequentially (MCP has stdio lock)."""

        results = []
        total_chunks = len(chunks)

        for i, chunk in enumerate(chunks):
            chunk_num = i + 1
            chunk_start_time = time.time()

            logger.info(
                f"[GA4_SMART_REPORT] Executing chunk {chunk_num}/{total_chunks} | "
                f"range={chunk.label}"
            )

            try:
                result = await self._run_single_report(
                    property_id=property_id,
                    start_date=chunk.start_date,
                    end_date=chunk.end_date,
                    dimensions=dimensions,
                    metrics=metrics,
                    dimension_filter=dimension_filter,
                    metric_filter=metric_filter,
                    connection_id=connection_id,
                    user_id=user_id
                )

                chunk_duration = time.time() - chunk_start_time
                rows = result.get("rows", [])

                # Warn if this chunk might be truncated
                if len(rows) == self.TRUNCATION_WARNING_ROWS:
                    logger.warning(
                        f"[GA4_SMART_REPORT] Chunk {chunk_num}/{total_chunks} TRUNCATION WARNING | "
                        f"range={chunk.label} | "
                        f"rows={len(rows)} (exactly {self.TRUNCATION_WARNING_ROWS} - possible truncation)"
                    )

                if result.get("success"):
                    logger.info(
                        f"[GA4_SMART_REPORT] Chunk {chunk_num}/{total_chunks} SUCCESS | "
                        f"range={chunk.label} | "
                        f"rows={len(rows)} | "
                        f"duration={chunk_duration:.2f}s"
                    )
                else:
                    logger.error(
                        f"[GA4_SMART_REPORT] Chunk {chunk_num}/{total_chunks} FAILED | "
                        f"range={chunk.label} | "
                        f"error={result.get('error')} | "
                        f"duration={chunk_duration:.2f}s"
                    )

                results.append(ChunkResult(
                    chunk=chunk,
                    rows=rows,
                    row_count=len(rows),
                    success=result.get("success", False),
                    error=result.get("error") if not result.get("success") else None
                ))

            except Exception as e:
                chunk_duration = time.time() - chunk_start_time
                logger.error(
                    f"[GA4_SMART_REPORT] Chunk {chunk_num}/{total_chunks} EXCEPTION | "
                    f"range={chunk.label} | "
                    f"error={str(e)} | "
                    f"duration={chunk_duration:.2f}s"
                )
                results.append(ChunkResult(
                    chunk=chunk,
                    rows=[],
                    row_count=0,
                    success=False,
                    error=str(e)
                ))

        return results

    def _aggregate_chunk_results(
        self,
        chunk_results: List[ChunkResult],
        dimensions: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Aggregate rows from multiple chunks.

        For date-based queries, rows are simply combined (each date appears once).
        """

        all_rows = []
        for cr in chunk_results:
            if cr.success:
                all_rows.extend(cr.rows)

        # If date is a dimension, each row is unique - just combine and sort
        if "date" in dimensions:
            # Sort by date (first dimension value)
            all_rows.sort(
                key=lambda r: r.get("dimensionValues", [{}])[0].get("value", "")
            )

        return all_rows

    def _calculate_metric_totals(
        self,
        rows: List[Dict[str, Any]],
        metrics: List[str]
    ) -> Dict[str, float]:
        """Calculate totals for all metrics."""

        totals = {metric: 0.0 for metric in metrics}

        for row in rows:
            metric_values = row.get("metricValues", [])
            for i, metric in enumerate(metrics):
                if i < len(metric_values):
                    try:
                        value = float(metric_values[i].get("value", 0))
                        totals[metric] += value
                    except (ValueError, TypeError):
                        pass

        return totals

    def _apply_ordering(
        self,
        rows: List[Dict],
        order_bys: List[Dict],
        dimensions: List[str],
        metrics: List[str]
    ) -> List[Dict]:
        """Apply ordering to aggregated results."""

        if not order_bys:
            return rows

        # Handle first order_by specification
        order = order_bys[0]
        desc = order.get("desc", False)

        if "dimension" in order:
            dim_name = order["dimension"].get("dimensionName", "")
            try:
                dim_index = dimensions.index(dim_name)
                rows.sort(
                    key=lambda r: r.get("dimensionValues", [{}])[dim_index].get("value", ""),
                    reverse=desc
                )
            except (ValueError, IndexError):
                pass

        elif "metric" in order:
            metric_name = order["metric"].get("metricName", "")
            try:
                metric_index = metrics.index(metric_name)
                rows.sort(
                    key=lambda r: float(r.get("metricValues", [{}])[metric_index].get("value", 0)),
                    reverse=desc
                )
            except (ValueError, IndexError):
                pass

        return rows


# Singleton instance
_helper: Optional[GA4QueryHelper] = None


async def get_ga4_query_helper() -> GA4QueryHelper:
    """Get or create the GA4 query helper singleton."""
    global _helper
    if _helper is None:
        _helper = GA4QueryHelper()
    return _helper


async def run_ga4_smart_report(
    property_id: str,
    start_date: str,
    end_date: str,
    dimensions: List[str],
    metrics: List[str],
    **kwargs
) -> Dict[str, Any]:
    """
    Convenience function to run a smart GA4 report.

    Example:
        result = await run_ga4_smart_report(
            property_id="[CLIENT_PROPERTY_ID]",
            start_date="2024-01-01",
            end_date="2024-12-31",
            dimensions=["date"],
            metrics=["sessions", "totalRevenue"]
        )
    """
    helper = await get_ga4_query_helper()
    return await helper.run_smart_report(
        property_id=property_id,
        start_date=start_date,
        end_date=end_date,
        dimensions=dimensions,
        metrics=metrics,
        **kwargs
    )
