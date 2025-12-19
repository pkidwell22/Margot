"""
Unit tests for GA4 Query Helper - Automatic date range chunking.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, patch, MagicMock

from app.services.ga4_query_helper import (
    GA4QueryHelper,
    DateChunk,
    ChunkResult,
)


class TestDateParsing:
    """Tests for date string parsing."""

    def setup_method(self):
        self.helper = GA4QueryHelper()

    def test_parse_standard_date(self):
        """Test parsing YYYY-MM-DD format."""
        result = self.helper._parse_date("2024-06-15")

        assert result.year == 2024
        assert result.month == 6
        assert result.day == 15

    def test_parse_today(self):
        """Test parsing 'today' relative date."""
        result = self.helper._parse_date("today")
        today = datetime.now()

        assert result.year == today.year
        assert result.month == today.month
        assert result.day == today.day

    def test_parse_yesterday(self):
        """Test parsing 'yesterday' relative date."""
        result = self.helper._parse_date("yesterday")
        yesterday = datetime.now() - timedelta(days=1)

        assert result.year == yesterday.year
        assert result.month == yesterday.month
        assert result.day == yesterday.day

    def test_parse_days_ago(self):
        """Test parsing 'NdaysAgo' relative date."""
        result = self.helper._parse_date("30daysAgo")
        expected = datetime.now() - timedelta(days=30)

        assert result.year == expected.year
        assert result.month == expected.month
        assert result.day == expected.day


class TestDateDimensionDetection:
    """Tests for detecting date-based dimensions."""

    def setup_method(self):
        self.helper = GA4QueryHelper()

    def test_has_date_dimension_with_date(self):
        """Test detection of 'date' dimension."""
        assert self.helper._has_date_dimension(["date", "sessionSource"]) is True

    def test_has_date_dimension_with_date_hour(self):
        """Test detection of 'dateHour' dimension."""
        assert self.helper._has_date_dimension(["dateHour"]) is True

    def test_has_date_dimension_with_date_hour_minute(self):
        """Test detection of 'dateHourMinute' dimension."""
        assert self.helper._has_date_dimension(["dateHourMinute", "country"]) is True

    def test_has_date_dimension_without_date(self):
        """Test no date dimension detected when not present."""
        assert self.helper._has_date_dimension(["country", "city"]) is False

    def test_has_date_dimension_with_session_source_only(self):
        """Test no date dimension with sessionSource only."""
        assert self.helper._has_date_dimension(["sessionSource"]) is False


class TestMonthChunkGeneration:
    """Tests for generating monthly date chunks."""

    def setup_method(self):
        self.helper = GA4QueryHelper()

    def test_single_month_range(self):
        """Test chunk generation for single month range."""
        start = datetime(2024, 3, 15)
        end = datetime(2024, 3, 28)

        chunks = self.helper._generate_month_chunks(start, end)

        assert len(chunks) == 1
        assert chunks[0].start_date == "2024-03-15"
        assert chunks[0].end_date == "2024-03-28"

    def test_spans_two_months(self):
        """Test chunk generation spanning two months."""
        start = datetime(2024, 3, 15)
        end = datetime(2024, 4, 10)

        chunks = self.helper._generate_month_chunks(start, end)

        assert len(chunks) == 2
        assert chunks[0].start_date == "2024-03-15"
        assert chunks[0].end_date == "2024-03-31"
        assert chunks[1].start_date == "2024-04-01"
        assert chunks[1].end_date == "2024-04-10"

    def test_spans_multiple_months(self):
        """Test chunk generation spanning 4 months."""
        start = datetime(2024, 1, 15)
        end = datetime(2024, 4, 10)

        chunks = self.helper._generate_month_chunks(start, end)

        assert len(chunks) == 4
        # First chunk
        assert chunks[0].start_date == "2024-01-15"
        assert chunks[0].end_date == "2024-01-31"
        # February (leap year 2024)
        assert chunks[1].start_date == "2024-02-01"
        assert chunks[1].end_date == "2024-02-29"
        # March
        assert chunks[2].start_date == "2024-03-01"
        assert chunks[2].end_date == "2024-03-31"
        # April (partial)
        assert chunks[3].start_date == "2024-04-01"
        assert chunks[3].end_date == "2024-04-10"

    def test_full_year(self):
        """Test chunk generation for full year."""
        start = datetime(2024, 1, 1)
        end = datetime(2024, 12, 31)

        chunks = self.helper._generate_month_chunks(start, end)

        assert len(chunks) == 12

    def test_chunk_label(self):
        """Test chunk label formatting."""
        chunk = DateChunk(start_date="2024-03-01", end_date="2024-03-31")

        assert chunk.label == "2024-03-01 to 2024-03-31"


class TestMetricAggregation:
    """Tests for metric classification and aggregation."""

    def setup_method(self):
        self.helper = GA4QueryHelper()

    def test_sum_metrics_includes_sessions(self):
        """Test sessions is classified as sum metric."""
        assert "sessions" in self.helper.SUM_METRICS

    def test_sum_metrics_includes_revenue(self):
        """Test totalRevenue is classified as sum metric."""
        assert "totalRevenue" in self.helper.SUM_METRICS

    def test_sum_metrics_includes_transactions(self):
        """Test transactions is classified as sum metric."""
        assert "transactions" in self.helper.SUM_METRICS

    def test_average_metrics_includes_bounce_rate(self):
        """Test bounceRate is classified as average metric."""
        assert "bounceRate" in self.helper.AVERAGE_METRICS

    def test_average_metrics_includes_average_session_duration(self):
        """Test averageSessionDuration is classified as average metric."""
        assert "averageSessionDuration" in self.helper.AVERAGE_METRICS


class TestMetricTotalsCalculation:
    """Tests for calculating metric totals."""

    def setup_method(self):
        self.helper = GA4QueryHelper()

    def test_calculate_metric_totals_single_metric(self):
        """Test calculating totals for single metric."""
        rows = [
            {"metricValues": [{"value": "100"}]},
            {"metricValues": [{"value": "200"}]},
            {"metricValues": [{"value": "50"}]},
        ]
        metrics = ["sessions"]

        totals = self.helper._calculate_metric_totals(rows, metrics)

        assert totals["sessions"] == 350.0

    def test_calculate_metric_totals_multiple_metrics(self):
        """Test calculating totals for multiple metrics."""
        rows = [
            {"metricValues": [{"value": "100"}, {"value": "1500.50"}]},
            {"metricValues": [{"value": "200"}, {"value": "2000.25"}]},
        ]
        metrics = ["sessions", "totalRevenue"]

        totals = self.helper._calculate_metric_totals(rows, metrics)

        assert totals["sessions"] == 300.0
        assert totals["totalRevenue"] == 3500.75

    def test_calculate_metric_totals_empty_rows(self):
        """Test calculating totals with empty rows."""
        rows = []
        metrics = ["sessions"]

        totals = self.helper._calculate_metric_totals(rows, metrics)

        assert totals["sessions"] == 0.0


class TestChunkAggregation:
    """Tests for aggregating chunk results."""

    def setup_method(self):
        self.helper = GA4QueryHelper()

    def test_aggregate_chunk_results_combines_rows(self):
        """Test that successful chunk results are combined."""
        chunk1 = DateChunk("2024-01-01", "2024-01-31")
        chunk2 = DateChunk("2024-02-01", "2024-02-29")

        chunk_results = [
            ChunkResult(
                chunk=chunk1,
                rows=[
                    {"dimensionValues": [{"value": "20240101"}], "metricValues": [{"value": "100"}]},
                    {"dimensionValues": [{"value": "20240102"}], "metricValues": [{"value": "150"}]},
                ],
                row_count=2,
                success=True
            ),
            ChunkResult(
                chunk=chunk2,
                rows=[
                    {"dimensionValues": [{"value": "20240201"}], "metricValues": [{"value": "200"}]},
                ],
                row_count=1,
                success=True
            ),
        ]

        aggregated = self.helper._aggregate_chunk_results(chunk_results, ["date"])

        assert len(aggregated) == 3

    def test_aggregate_chunk_results_skips_failed_chunks(self):
        """Test that failed chunks are skipped in aggregation."""
        chunk1 = DateChunk("2024-01-01", "2024-01-31")
        chunk2 = DateChunk("2024-02-01", "2024-02-29")

        chunk_results = [
            ChunkResult(
                chunk=chunk1,
                rows=[
                    {"dimensionValues": [{"value": "20240101"}], "metricValues": [{"value": "100"}]},
                ],
                row_count=1,
                success=True
            ),
            ChunkResult(
                chunk=chunk2,
                rows=[],
                row_count=0,
                success=False,
                error="API error"
            ),
        ]

        aggregated = self.helper._aggregate_chunk_results(chunk_results, ["date"])

        assert len(aggregated) == 1

    def test_aggregate_chunk_results_sorts_by_date(self):
        """Test that results are sorted by date when date is a dimension."""
        chunk1 = DateChunk("2024-01-01", "2024-01-31")
        chunk2 = DateChunk("2024-02-01", "2024-02-29")

        # Provide in reverse order
        chunk_results = [
            ChunkResult(
                chunk=chunk2,
                rows=[
                    {"dimensionValues": [{"value": "20240201"}], "metricValues": [{"value": "200"}]},
                ],
                row_count=1,
                success=True
            ),
            ChunkResult(
                chunk=chunk1,
                rows=[
                    {"dimensionValues": [{"value": "20240102"}], "metricValues": [{"value": "150"}]},
                    {"dimensionValues": [{"value": "20240101"}], "metricValues": [{"value": "100"}]},
                ],
                row_count=2,
                success=True
            ),
        ]

        aggregated = self.helper._aggregate_chunk_results(chunk_results, ["date"])

        # Should be sorted by date
        assert aggregated[0]["dimensionValues"][0]["value"] == "20240101"
        assert aggregated[1]["dimensionValues"][0]["value"] == "20240102"
        assert aggregated[2]["dimensionValues"][0]["value"] == "20240201"


class TestChunkingThresholds:
    """Tests for chunking threshold detection."""

    def setup_method(self):
        self.helper = GA4QueryHelper()

    def test_short_range_no_chunking(self):
        """Test that short ranges don't trigger chunking."""
        start = datetime(2024, 1, 1)
        end = datetime(2024, 2, 1)  # 31 days

        span_days = (end - start).days
        has_date_dim = self.helper._has_date_dimension(["date"])
        needs_chunking = span_days > self.helper.CHUNK_THRESHOLD_DAYS and has_date_dim

        assert needs_chunking is False

    def test_long_range_with_date_triggers_chunking(self):
        """Test that long ranges with date dimension trigger chunking."""
        start = datetime(2024, 1, 1)
        end = datetime(2024, 6, 1)  # ~150 days

        span_days = (end - start).days
        has_date_dim = self.helper._has_date_dimension(["date"])
        needs_chunking = span_days > self.helper.CHUNK_THRESHOLD_DAYS and has_date_dim

        assert needs_chunking is True

    def test_long_range_without_date_no_chunking(self):
        """Test that long ranges without date dimension don't trigger chunking."""
        start = datetime(2024, 1, 1)
        end = datetime(2024, 6, 1)  # ~150 days

        span_days = (end - start).days
        has_date_dim = self.helper._has_date_dimension(["country", "sessionSource"])
        needs_chunking = span_days > self.helper.CHUNK_THRESHOLD_DAYS and has_date_dim

        assert needs_chunking is False


class TestSmartReportIntegration:
    """Integration tests for the smart report flow."""

    @pytest.fixture
    def mock_client(self):
        """Create a mock Google Cloud MCP client."""
        client = AsyncMock()
        client.call_tool = AsyncMock()
        return client

    @pytest.mark.asyncio
    async def test_short_range_passthrough(self, mock_client):
        """Test that short ranges pass through to single query."""
        helper = GA4QueryHelper()
        helper._client = mock_client

        # Mock the response
        mock_client.call_tool.return_value = {
            "success": True,
            "content": '{"data": {"rows": [{"dimensionValues": [{"value": "20240101"}], "metricValues": [{"value": "100"}]}]}, "metric_totals": {"sessions": 100}}'
        }

        result = await helper.run_smart_report(
            property_id="[CLIENT_PROPERTY_ID]",
            start_date="2024-01-01",
            end_date="2024-01-30",  # 29 days - under threshold
            dimensions=["date"],
            metrics=["sessions"]
        )

        assert result["success"] is True
        assert result["chunked"] is False
        assert result["chunks_used"] == 1
        # Should have called MCP client once
        assert mock_client.call_tool.call_count == 1

    @pytest.mark.asyncio
    async def test_long_range_triggers_chunking(self, mock_client):
        """Test that long ranges trigger chunking."""
        helper = GA4QueryHelper()
        helper._client = mock_client

        # Mock consistent responses for each chunk
        mock_client.call_tool.return_value = {
            "success": True,
            "content": '{"data": {"rows": [{"dimensionValues": [{"value": "20240101"}], "metricValues": [{"value": "100"}]}]}, "metric_totals": {"sessions": 100}}'
        }

        result = await helper.run_smart_report(
            property_id="[CLIENT_PROPERTY_ID]",
            start_date="2024-01-01",
            end_date="2024-06-30",  # ~180 days - over threshold
            dimensions=["date"],
            metrics=["sessions"]
        )

        assert result["success"] is True
        assert result["chunked"] is True
        assert result["chunks_used"] == 6  # Jan through Jun
        # Should have called MCP client 6 times (once per month)
        assert mock_client.call_tool.call_count == 6


class TestOrdering:
    """Tests for result ordering."""

    def setup_method(self):
        self.helper = GA4QueryHelper()

    def test_apply_ordering_by_dimension(self):
        """Test ordering by dimension value."""
        rows = [
            {"dimensionValues": [{"value": "2024-03"}], "metricValues": [{"value": "100"}]},
            {"dimensionValues": [{"value": "2024-01"}], "metricValues": [{"value": "200"}]},
            {"dimensionValues": [{"value": "2024-02"}], "metricValues": [{"value": "150"}]},
        ]
        order_bys = [{"dimension": {"dimensionName": "date"}, "desc": False}]

        ordered = self.helper._apply_ordering(rows, order_bys, ["date"], ["sessions"])

        assert ordered[0]["dimensionValues"][0]["value"] == "2024-01"
        assert ordered[1]["dimensionValues"][0]["value"] == "2024-02"
        assert ordered[2]["dimensionValues"][0]["value"] == "2024-03"

    def test_apply_ordering_by_metric_descending(self):
        """Test ordering by metric value descending."""
        rows = [
            {"dimensionValues": [{"value": "A"}], "metricValues": [{"value": "100"}]},
            {"dimensionValues": [{"value": "B"}], "metricValues": [{"value": "300"}]},
            {"dimensionValues": [{"value": "C"}], "metricValues": [{"value": "200"}]},
        ]
        order_bys = [{"metric": {"metricName": "sessions"}, "desc": True}]

        ordered = self.helper._apply_ordering(rows, order_bys, ["country"], ["sessions"])

        assert ordered[0]["metricValues"][0]["value"] == "300"
        assert ordered[1]["metricValues"][0]["value"] == "200"
        assert ordered[2]["metricValues"][0]["value"] == "100"
