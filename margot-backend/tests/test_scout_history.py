"""
Tests for Scout Historical Tracking (Ticket 05)

Tests the ScoutHistoryManager for month-over-month comparisons and trend tracking.
"""

import pytest
import tempfile
import shutil
import json
from pathlib import Path
from app.services.scout_history import (
    ScoutHistoryManager, HistoricalComparison, ScoreTrend, ScoreSnapshot,
    TrendDirection, IssueRecord
)


class TestTrendDirection:
    """Tests for TrendDirection enum."""

    def test_all_directions_defined(self):
        """Verify all expected directions are defined."""
        expected = ["up", "down", "stable", "new"]
        actual = [d.value for d in TrendDirection]
        for direction in expected:
            assert direction in actual


class TestScoreSnapshot:
    """Tests for ScoreSnapshot dataclass."""

    def test_average_calculation(self):
        """Test average score calculation."""
        snapshot = ScoreSnapshot(
            date="2025-12",
            performance=60,
            seo=80,
            accessibility=90,
            best_practices=70
        )
        assert snapshot.average() == 75.0

    def test_average_with_zeros(self):
        """Test average with some zeros."""
        snapshot = ScoreSnapshot(
            date="2025-12",
            performance=0,
            seo=100,
            accessibility=0,
            best_practices=100
        )
        assert snapshot.average() == 50.0


class TestIssueRecord:
    """Tests for IssueRecord dataclass."""

    def test_is_recurring_with_one_occurrence(self):
        """Test is_recurring is False with one occurrence."""
        record = IssueRecord(
            audit_id="unused-css",
            first_seen="2025-12",
            last_seen="2025-12",
            occurrences=1
        )
        assert record.is_recurring == False

    def test_is_recurring_with_multiple_occurrences(self):
        """Test is_recurring is True with 2+ occurrences."""
        record = IssueRecord(
            audit_id="unused-css",
            first_seen="2025-10",
            last_seen="2025-12",
            occurrences=3
        )
        assert record.is_recurring == True

    def test_months_open_same_month(self):
        """Test months_open for same month."""
        record = IssueRecord(
            audit_id="unused-css",
            first_seen="2025-12",
            last_seen="2025-12",
            occurrences=1
        )
        assert record.months_open == 1

    def test_months_open_multiple_months(self):
        """Test months_open spanning multiple months."""
        record = IssueRecord(
            audit_id="unused-css",
            first_seen="2025-10",
            last_seen="2025-12",
            occurrences=3
        )
        assert record.months_open == 3

    def test_months_open_year_boundary(self):
        """Test months_open across year boundary."""
        record = IssueRecord(
            audit_id="unused-css",
            first_seen="2024-11",
            last_seen="2025-02",
            occurrences=4
        )
        assert record.months_open == 4


class TestScoreTrend:
    """Tests for ScoreTrend dataclass."""

    def test_format_improvement(self):
        """Test formatting for improvement."""
        trend = ScoreTrend(
            category="Performance",
            current=70,
            previous=50,
            direction=TrendDirection.UP,
            delta=20
        )
        formatted = trend.format()
        assert "50" in formatted
        assert "70" in formatted
        assert "20" in formatted

    def test_format_regression(self):
        """Test formatting for regression."""
        trend = ScoreTrend(
            category="SEO",
            current=85,
            previous=100,
            direction=TrendDirection.DOWN,
            delta=-15
        )
        formatted = trend.format()
        assert "100" in formatted
        assert "85" in formatted
        assert "15" in formatted

    def test_format_new(self):
        """Test formatting for new (no previous data)."""
        trend = ScoreTrend(
            category="Performance",
            current=70,
            previous=0,
            direction=TrendDirection.NEW,
            delta=0
        )
        formatted = trend.format()
        assert "new" in formatted.lower()
        assert "70" in formatted

    def test_arrow_up(self):
        """Test arrow for improvement."""
        trend = ScoreTrend("Test", 70, 50, TrendDirection.UP, 20)
        assert trend.arrow == "↑"

    def test_arrow_down(self):
        """Test arrow for regression."""
        trend = ScoreTrend("Test", 50, 70, TrendDirection.DOWN, -20)
        assert trend.arrow == "↓"

    def test_arrow_stable(self):
        """Test arrow for stable."""
        trend = ScoreTrend("Test", 70, 70, TrendDirection.STABLE, 0)
        assert trend.arrow == "→"


class TestHistoricalComparison:
    """Tests for HistoricalComparison dataclass."""

    def test_summary_no_previous(self):
        """Test summary when no previous data."""
        comparison = HistoricalComparison(has_previous=False)
        summary = comparison.summary()
        assert "first audit" in summary.lower()

    def test_summary_with_previous(self):
        """Test summary with previous data."""
        comparison = HistoricalComparison(
            has_previous=True,
            previous_date="2025-11",
            score_trends=[
                ScoreTrend("Performance", 70, 50, TrendDirection.UP, 20)
            ],
            new_issues=["issue-a", "issue-b"],
            resolved_issues=["issue-c"],
            recurring_issues=["issue-d"]
        )
        summary = comparison.summary()
        assert "2025-11" in summary
        assert "Performance" in summary
        assert "New issues: 2" in summary
        assert "Resolved: 1" in summary
        assert "Recurring: 1" in summary


class TestScoutHistoryManager:
    """Tests for ScoutHistoryManager class."""

    @pytest.fixture
    def manager(self):
        """Create manager with temp directory."""
        temp_dir = tempfile.mkdtemp()
        mgr = ScoutHistoryManager(history_dir=temp_dir)
        yield mgr
        shutil.rmtree(temp_dir)

    def test_init_creates_directory(self):
        """Test that init creates the history directory."""
        temp_dir = tempfile.mkdtemp()
        shutil.rmtree(temp_dir)  # Remove so we can test creation

        manager = ScoutHistoryManager(history_dir=temp_dir)

        assert Path(temp_dir).exists()
        shutil.rmtree(temp_dir)

    def test_first_audit_has_no_comparison(self, manager):
        """Test that first audit has no previous comparison."""
        comparison = manager.get_comparison(
            "Test Client",
            {"PERFORMANCE": 62},
            ["unused-css-rules"]
        )

        assert comparison.has_previous == False

    def test_records_and_retrieves_audit(self, manager):
        """Test recording and retrieving audit data."""
        manager.record_audit(
            "Test Client",
            "2025-12",
            {"PERFORMANCE": 62, "SEO": 97},
            ["unused-css-rules", "color-contrast"]
        )

        # Second audit should have comparison
        comparison = manager.get_comparison(
            "Test Client",
            {"PERFORMANCE": 70, "SEO": 95},
            ["unused-css-rules"]
        )

        assert comparison.has_previous == True
        assert comparison.previous_date == "2025-12"

    def test_detects_score_improvement(self, manager):
        """Test detecting score improvement."""
        manager.record_audit("Test", "2025-11", {"PERFORMANCE": 50}, [])

        comparison = manager.get_comparison("Test", {"PERFORMANCE": 70}, [])

        perf_trend = next(t for t in comparison.score_trends if t.category == "Performance")
        assert perf_trend.direction == TrendDirection.UP
        assert perf_trend.delta == 20

    def test_detects_score_regression(self, manager):
        """Test detecting score regression."""
        manager.record_audit("Test", "2025-11", {"SEO": 100}, [])

        comparison = manager.get_comparison("Test", {"SEO": 85}, [])

        seo_trend = next(t for t in comparison.score_trends if t.category == "SEO")
        assert seo_trend.direction == TrendDirection.DOWN
        assert seo_trend.delta == -15

    def test_detects_stable_scores(self, manager):
        """Test detecting stable scores (within threshold)."""
        manager.record_audit("Test", "2025-11", {"PERFORMANCE": 70}, [])

        comparison = manager.get_comparison("Test", {"PERFORMANCE": 71}, [])

        perf_trend = next(t for t in comparison.score_trends if t.category == "Performance")
        assert perf_trend.direction == TrendDirection.STABLE

    def test_tracks_recurring_issues(self, manager):
        """Test tracking recurring issues."""
        # First audit
        manager.record_audit("Test", "2025-10", {}, ["issue-a"])
        # Second audit
        manager.record_audit("Test", "2025-11", {}, ["issue-a"])

        comparison = manager.get_comparison("Test", {}, ["issue-a"])

        assert "issue-a" in comparison.recurring_issues

    def test_detects_new_issues(self, manager):
        """Test detecting new issues."""
        manager.record_audit("Test", "2025-11", {}, ["issue-a"])

        comparison = manager.get_comparison("Test", {}, ["issue-a", "issue-b"])

        assert "issue-b" in comparison.new_issues

    def test_detects_resolved_issues(self, manager):
        """Test detecting resolved issues."""
        manager.record_audit("Test", "2025-11", {}, ["issue-a", "issue-b"])

        comparison = manager.get_comparison("Test", {}, ["issue-a"])

        assert "issue-b" in comparison.resolved_issues

    def test_issue_history_tracks_occurrences(self, manager):
        """Test that issue history tracks occurrences correctly."""
        manager.record_audit("Test", "2025-10", {}, ["issue-a"])
        manager.record_audit("Test", "2025-11", {}, ["issue-a"])
        manager.record_audit("Test", "2025-12", {}, ["issue-a"])

        record = manager.get_issue_history("Test", "issue-a")

        assert record.occurrences == 3
        assert record.first_seen == "2025-10"
        assert record.last_seen == "2025-12"
        assert record.is_recurring == True

    def test_issue_history_marks_resolved(self, manager):
        """Test that resolved issues are marked correctly."""
        manager.record_audit("Test", "2025-10", {}, ["issue-a"])
        manager.record_audit("Test", "2025-11", {}, [])  # Issue resolved

        record = manager.get_issue_history("Test", "issue-a")

        assert record.resolved == True
        assert record.resolved_date == "2025-11"

    def test_issue_comes_back_after_resolved(self, manager):
        """Test that recurring issue after resolution is tracked."""
        manager.record_audit("Test", "2025-10", {}, ["issue-a"])
        manager.record_audit("Test", "2025-11", {}, [])  # Issue resolved
        manager.record_audit("Test", "2025-12", {}, ["issue-a"])  # Issue back

        record = manager.get_issue_history("Test", "issue-a")

        assert record.resolved == False
        assert record.occurrences == 2
        assert record.last_seen == "2025-12"

    def test_get_issue_history_returns_none_for_missing(self, manager):
        """Test get_issue_history returns None for non-existent issue."""
        record = manager.get_issue_history("Test", "nonexistent")
        assert record is None

    def test_score_trend_returns_snapshots(self, manager):
        """Test get_score_trend returns ScoreSnapshot objects."""
        manager.record_audit("Test", "2025-10", {
            "PERFORMANCE": 50, "SEO": 80, "ACCESSIBILITY": 90, "BEST_PRACTICES": 70
        }, [])
        manager.record_audit("Test", "2025-11", {
            "PERFORMANCE": 60, "SEO": 85, "ACCESSIBILITY": 92, "BEST_PRACTICES": 75
        }, [])

        snapshots = manager.get_score_trend("Test", months=6)

        assert len(snapshots) == 2
        assert isinstance(snapshots[0], ScoreSnapshot)
        assert snapshots[0].date == "2025-10"
        assert snapshots[1].performance == 60

    def test_history_limited_to_24_months(self, manager):
        """Test that history is limited to 24 months."""
        # Create 30 monthly audits
        for i in range(30):
            year = 2023 + (i // 12)
            month = (i % 12) + 1
            date = f"{year}-{month:02d}"
            manager.record_audit("Test", date, {"PERFORMANCE": 50 + i}, [])

        # Load and check
        history = manager._load_history("Test")
        assert len(history["scores"]) == 24
        assert len(history["audits"]) == 24

    def test_has_history_returns_false_for_new_client(self, manager):
        """Test has_history returns False for new client."""
        assert manager.has_history("New Client") == False

    def test_has_history_returns_true_after_audit(self, manager):
        """Test has_history returns True after recording audit."""
        manager.record_audit("Test", "2025-12", {"PERFORMANCE": 70}, [])
        assert manager.has_history("Test") == True

    def test_get_history_summary(self, manager):
        """Test get_history_summary returns correct data."""
        manager.record_audit("Test", "2025-10", {}, ["issue-a", "issue-b"])
        manager.record_audit("Test", "2025-11", {}, ["issue-a"])  # issue-b resolved
        manager.record_audit("Test", "2025-12", {}, ["issue-a", "issue-c"])  # issue-c new

        summary = manager.get_history_summary("Test")

        assert summary["total_audits"] == 3
        assert summary["months_tracked"] == 3
        assert summary["total_issues_seen"] == 3
        assert summary["resolved_issues"] == 1  # issue-b
        assert summary["recurring_issues"] == 1  # issue-a
        assert summary["first_audit"] == "2025-10"
        assert summary["last_audit"] == "2025-12"

    def test_client_name_sanitized(self, manager):
        """Test that client names are sanitized for file paths."""
        manager.record_audit("Test Client LLC", "2025-12", {"PERFORMANCE": 70}, [])

        history_path = manager._get_history_path("Test Client LLC")
        assert "test-client-llc" in str(history_path)
        assert " " not in str(history_path)

    def test_history_persists_across_instances(self, manager):
        """Test that history persists across manager instances."""
        manager.record_audit("Test", "2025-12", {"PERFORMANCE": 70}, ["issue-a"])

        # Create new manager with same directory
        new_manager = ScoutHistoryManager(history_dir=str(manager.history_dir))

        record = new_manager.get_issue_history("Test", "issue-a")
        assert record is not None
        assert record.occurrences == 1

    def test_multiple_categories_tracked(self, manager):
        """Test that all categories are tracked correctly."""
        manager.record_audit("Test", "2025-11", {
            "PERFORMANCE": 50,
            "SEO": 80,
            "ACCESSIBILITY": 90,
            "BEST_PRACTICES": 70
        }, [])

        comparison = manager.get_comparison("Test", {
            "PERFORMANCE": 60,
            "SEO": 85,
            "ACCESSIBILITY": 88,
            "BEST_PRACTICES": 75
        }, [])

        assert len(comparison.score_trends) == 4

        categories = [t.category for t in comparison.score_trends]
        assert "Performance" in categories
        assert "SEO" in categories
        assert "Accessibility" in categories
        assert "Best Practices" in categories
