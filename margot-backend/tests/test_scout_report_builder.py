"""
Tests for Scout Report Builder (Ticket 07)

Tests the EnhancedReportBuilder and EnhancedEmailBuilder classes
for visual reports with score indicators, trends, and recommendations.
"""

import pytest
from unittest.mock import MagicMock
from app.services.scout_report_builder import (
    score_color, score_label, trend_arrow, trend_arrow_text,
    EnhancedReportBuilder, EnhancedEmailBuilder,
    build_enhanced_report, build_enhanced_email
)


class TestScoreColor:
    """Tests for score_color function."""

    def test_good_score_green(self):
        """Test scores >= 90 return green."""
        assert score_color(90) == "#0cce6b"
        assert score_color(95) == "#0cce6b"
        assert score_color(100) == "#0cce6b"

    def test_medium_score_orange(self):
        """Test scores 50-89 return orange."""
        assert score_color(50) == "#ffa400"
        assert score_color(75) == "#ffa400"
        assert score_color(89) == "#ffa400"

    def test_poor_score_red(self):
        """Test scores < 50 return red."""
        assert score_color(0) == "#ff4e42"
        assert score_color(25) == "#ff4e42"
        assert score_color(49) == "#ff4e42"


class TestScoreLabel:
    """Tests for score_label function."""

    def test_good_label(self):
        """Test scores >= 90 return 'Good'."""
        assert score_label(90) == "Good"
        assert score_label(100) == "Good"

    def test_needs_improvement_label(self):
        """Test scores 50-89 return 'Needs Improvement'."""
        assert score_label(50) == "Needs Improvement"
        assert score_label(89) == "Needs Improvement"

    def test_poor_label(self):
        """Test scores < 50 return 'Poor'."""
        assert score_label(0) == "Poor"
        assert score_label(49) == "Poor"


class TestTrendArrow:
    """Tests for trend_arrow function."""

    def test_improvement_arrow(self):
        """Test positive delta > 2 returns green up arrow."""
        result = trend_arrow(5)
        assert "↑" in result
        assert "#0cce6b" in result

    def test_regression_arrow(self):
        """Test negative delta < -2 returns red down arrow."""
        result = trend_arrow(-5)
        assert "↓" in result
        assert "#ff4e42" in result

    def test_stable_arrow(self):
        """Test delta between -2 and 2 returns gray right arrow."""
        result = trend_arrow(0)
        assert "→" in result
        assert "#888" in result

        result = trend_arrow(2)
        assert "→" in result

        result = trend_arrow(-2)
        assert "→" in result


class TestTrendArrowText:
    """Tests for trend_arrow_text function."""

    def test_improvement_returns_up(self):
        """Test positive delta returns up arrow and green."""
        arrow, color = trend_arrow_text(5)
        assert arrow == "↑"
        assert color == "#0cce6b"

    def test_regression_returns_down(self):
        """Test negative delta returns down arrow and red."""
        arrow, color = trend_arrow_text(-5)
        assert arrow == "↓"
        assert color == "#ff4e42"

    def test_stable_returns_right(self):
        """Test small delta returns right arrow and gray."""
        arrow, color = trend_arrow_text(0)
        assert arrow == "→"
        assert color == "#888888"


class TestEnhancedReportBuilder:
    """Tests for EnhancedReportBuilder class."""

    @pytest.fixture
    def mock_task(self):
        """Create a mock task."""
        from enum import Enum

        class Priority(Enum):
            HIGH = "High"
            MEDIUM = "Medium"
            LOW = "Low"

        task = MagicMock()
        task.task_name = "Reduce unused CSS"
        task.priority = Priority.HIGH
        task.category = "PERFORMANCE"
        task.is_recurring = False
        task.months_open = 0
        return task

    @pytest.fixture
    def mock_comparison(self):
        """Create a mock comparison object."""
        comparison = MagicMock()
        comparison.has_previous = True
        comparison.previous_date = "2025-11"
        comparison.new_issues = ["issue-a"]
        comparison.resolved_issues = ["issue-b"]
        comparison.recurring_issues = ["issue-c"]

        # Mock score trends
        trend = MagicMock()
        trend.category = "Performance"
        trend.previous = 60
        trend.current = 75
        trend.delta = 15
        comparison.score_trends = [trend]

        return comparison

    @pytest.fixture
    def summary_stats(self):
        """Create summary stats dict."""
        return {
            "pages_analyzed": 5,
            "total_tasks": 12,
            "high_priority": 3,
            "medium_priority": 6,
            "low_priority": 3,
            "avg_performance": 65,
            "avg_seo": 85,
            "avg_accessibility": 78,
            "avg_best_practices": 80,
            "recurring_tasks": 2
        }

    def test_build_html_returns_complete_document(self, summary_stats, mock_task):
        """Test that build_html returns a complete HTML document."""
        builder = EnhancedReportBuilder(
            client_name="Test Client",
            summary_stats=summary_stats,
            tasks=[mock_task]
        )

        html = builder.build_html()

        assert "<!DOCTYPE html>" in html
        assert "<html>" in html
        assert "</html>" in html
        assert "Test Client" in html

    def test_build_html_includes_score_cards(self, summary_stats, mock_task):
        """Test that HTML includes score cards section."""
        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[mock_task]
        )

        html = builder.build_html()

        assert "Overall Scores" in html
        assert "Performance" in html
        assert "SEO" in html
        assert "Accessibility" in html
        assert "Best Practices" in html
        assert "65" in html  # avg_performance

    def test_build_html_includes_executive_summary(self, summary_stats, mock_task):
        """Test that HTML includes executive summary."""
        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[mock_task]
        )

        html = builder.build_html()

        assert "5" in html  # pages_analyzed
        assert "12" in html  # total_tasks
        assert "3" in html  # high_priority

    def test_build_html_includes_trend_comparison(self, summary_stats, mock_task, mock_comparison):
        """Test that HTML includes trend comparison when available."""
        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[mock_task],
            comparison=mock_comparison
        )

        html = builder.build_html()

        assert "Month-over-Month" in html
        assert "2025-11" in html
        assert "Previous" in html
        assert "Current" in html

    def test_build_html_no_trend_without_comparison(self, summary_stats, mock_task):
        """Test that trend section is absent without comparison."""
        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[mock_task],
            comparison=None
        )

        html = builder.build_html()

        assert "Month-over-Month" not in html

    def test_build_html_includes_top_actions(self, summary_stats, mock_task):
        """Test that HTML includes top actions section."""
        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[mock_task]
        )

        html = builder.build_html()

        assert "Focus on These First" in html
        assert "Reduce unused CSS" in html

    def test_build_html_no_actions_when_no_high_priority(self, summary_stats):
        """Test that actions section shows success message when no high priority."""
        from enum import Enum

        class Priority(Enum):
            LOW = "Low"

        low_task = MagicMock()
        low_task.task_name = "Minor issue"
        low_task.priority = Priority.LOW
        low_task.category = "SEO"
        low_task.is_recurring = False

        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[low_task]
        )

        html = builder.build_html()

        assert "Great Job" in html

    def test_build_html_includes_page_breakdown(self, summary_stats, mock_task):
        """Test that HTML includes page breakdown when page_scores provided."""
        page_scores = {
            "/:mobile": {
                "page": "/",
                "strategy": "mobile",
                "categories": {
                    "PERFORMANCE": 65,
                    "SEO": 85,
                    "ACCESSIBILITY": 78,
                    "BEST_PRACTICES": 80
                }
            }
        }

        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[mock_task],
            page_scores=page_scores
        )

        html = builder.build_html()

        assert "Page Breakdown" in html
        assert "/" in html

    def test_build_html_includes_task_list(self, summary_stats, mock_task):
        """Test that HTML includes full task list."""
        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[mock_task]
        )

        html = builder.build_html()

        assert "All Issues" in html
        assert "Priority" in html
        assert "Issue" in html
        assert "Category" in html
        assert "Reduce unused CSS" in html

    def test_build_html_shows_recurring_badge(self, summary_stats):
        """Test that recurring tasks show badge."""
        from enum import Enum

        class Priority(Enum):
            HIGH = "High"

        recurring_task = MagicMock()
        recurring_task.task_name = "Recurring issue"
        recurring_task.priority = Priority.HIGH
        recurring_task.category = "PERFORMANCE"
        recurring_task.is_recurring = True
        recurring_task.months_open = 3

        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[recurring_task]
        )

        html = builder.build_html()

        assert "Recurring" in html
        assert "recurring-badge" in html

    def test_build_html_includes_footer(self, summary_stats, mock_task):
        """Test that HTML includes footer."""
        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[mock_task]
        )

        html = builder.build_html()

        assert "Mountain Meadow Systems" in html
        assert "footer" in html

    def test_build_html_includes_styles(self, summary_stats, mock_task):
        """Test that HTML includes CSS styles."""
        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[mock_task]
        )

        html = builder.build_html()

        assert "<style>" in html
        assert "score-good" in html
        assert "score-poor" in html
        assert "priority-high" in html

    def test_empty_tasks_shows_message(self, summary_stats):
        """Test that empty task list shows message."""
        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            tasks=[]
        )

        html = builder.build_html()

        assert "No issues found" in html


class TestEnhancedEmailBuilder:
    """Tests for EnhancedEmailBuilder class."""

    @pytest.fixture
    def summary_stats(self):
        """Create summary stats dict."""
        return {
            "pages_analyzed": 5,
            "total_tasks": 12,
            "high_priority": 3,
            "avg_performance": 65,
            "avg_seo": 85,
            "avg_accessibility": 78,
            "avg_best_practices": 80
        }

    @pytest.fixture
    def mock_comparison(self):
        """Create a mock comparison object."""
        comparison = MagicMock()
        comparison.has_previous = True
        comparison.previous_date = "2025-11"
        comparison.new_issues = ["issue-a"]
        comparison.resolved_issues = ["issue-b"]
        comparison.recurring_issues = ["issue-c"]

        # Mock score trends
        trend = MagicMock()
        trend.category = "Performance"
        trend.delta = 10
        comparison.score_trends = [trend]

        return comparison

    def test_build_html_returns_email_content(self, summary_stats):
        """Test that build_html returns email content."""
        builder = EnhancedEmailBuilder(
            client_name="Test Client",
            summary_stats=summary_stats,
            doc_url="https://docs.google.com/document/d/123",
            sheet_url="https://docs.google.com/spreadsheets/d/456"
        )

        html = builder.build_html()

        assert "Test Client" in html
        assert "PageSpeed Audit" in html

    def test_build_html_includes_score_summary(self, summary_stats):
        """Test that email includes score summary."""
        builder = EnhancedEmailBuilder(
            client_name="Test",
            summary_stats=summary_stats
        )

        html = builder.build_html()

        assert "65" in html  # performance score
        assert "12" in html  # total tasks
        assert "3" in html   # high priority
        assert "Performance" in html

    def test_build_html_includes_action_buttons(self, summary_stats):
        """Test that email includes action buttons."""
        builder = EnhancedEmailBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            doc_url="https://docs.google.com/document/d/123",
            sheet_url="https://docs.google.com/spreadsheets/d/456"
        )

        html = builder.build_html()

        assert "View Full Report" in html
        assert "View Task List" in html
        assert "document/d/123" in html
        assert "spreadsheets/d/456" in html

    def test_build_html_includes_trend_section(self, summary_stats, mock_comparison):
        """Test that email includes trend section when comparison available."""
        builder = EnhancedEmailBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            comparison=mock_comparison
        )

        html = builder.build_html()

        assert "2025-11" in html
        assert "↑" in html  # improvement arrow

    def test_build_html_no_trend_without_comparison(self, summary_stats):
        """Test that trend section is absent without comparison."""
        builder = EnhancedEmailBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            comparison=None
        )

        html = builder.build_html()

        # Should not have the comparison date
        assert "vs 2025" not in html

    def test_build_html_high_priority_alert(self, summary_stats):
        """Test that email shows alert for high priority issues."""
        builder = EnhancedEmailBuilder(
            client_name="Test",
            summary_stats=summary_stats
        )

        html = builder.build_html()

        assert "Action Required" in html
        assert "high priority" in html

    def test_build_html_no_high_priority_success(self):
        """Test that email shows success when no high priority."""
        stats = {
            "pages_analyzed": 5,
            "total_tasks": 3,
            "high_priority": 0,
            "avg_performance": 95
        }

        builder = EnhancedEmailBuilder(
            client_name="Test",
            summary_stats=stats
        )

        html = builder.build_html()

        assert "Great Job" in html

    def test_build_html_includes_pdf_note(self, summary_stats):
        """Test that email includes PDF attachment note."""
        builder = EnhancedEmailBuilder(
            client_name="Test",
            summary_stats=summary_stats
        )

        html = builder.build_html()

        assert "PDF report attached" in html

    def test_build_html_includes_footer(self, summary_stats):
        """Test that email includes footer."""
        builder = EnhancedEmailBuilder(
            client_name="Test",
            summary_stats=summary_stats
        )

        html = builder.build_html()

        assert "Mountain Meadow Systems" in html

    def test_trend_section_shows_issue_counts(self, summary_stats, mock_comparison):
        """Test that trend section shows issue counts."""
        builder = EnhancedEmailBuilder(
            client_name="Test",
            summary_stats=summary_stats,
            comparison=mock_comparison
        )

        html = builder.build_html()

        assert "1 new" in html
        assert "1 resolved" in html
        assert "1 recurring" in html


class TestConvenienceFunctions:
    """Tests for convenience functions."""

    def test_build_enhanced_report(self):
        """Test build_enhanced_report convenience function."""
        from enum import Enum

        class Priority(Enum):
            HIGH = "High"

        task = MagicMock()
        task.task_name = "Test task"
        task.priority = Priority.HIGH
        task.category = "PERFORMANCE"
        task.is_recurring = False

        stats = {
            "pages_analyzed": 5,
            "total_tasks": 1,
            "high_priority": 1,
            "avg_performance": 70,
            "avg_seo": 80,
            "avg_accessibility": 85,
            "avg_best_practices": 75
        }

        html = build_enhanced_report(
            client_name="Test Client",
            summary_stats=stats,
            tasks=[task]
        )

        assert "<!DOCTYPE html>" in html
        assert "Test Client" in html

    def test_build_enhanced_email(self):
        """Test build_enhanced_email convenience function."""
        stats = {
            "pages_analyzed": 5,
            "total_tasks": 10,
            "high_priority": 2,
            "avg_performance": 70
        }

        html = build_enhanced_email(
            client_name="Test Client",
            summary_stats=stats,
            doc_url="https://example.com/doc",
            sheet_url="https://example.com/sheet"
        )

        assert "Test Client" in html
        assert "example.com/doc" in html
        assert "example.com/sheet" in html


class TestScoreCardColors:
    """Tests for score card color classes."""

    def test_good_score_uses_green_class(self):
        """Test that good scores (90+) use green color class."""
        stats = {
            "avg_performance": 95,
            "avg_seo": 90,
            "avg_accessibility": 92,
            "avg_best_practices": 91
        }

        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=stats,
            tasks=[]
        )

        html = builder.build_html()

        assert "score-good" in html
        assert "label-good" in html

    def test_medium_score_uses_orange_class(self):
        """Test that medium scores (50-89) use orange color class."""
        stats = {
            "avg_performance": 65,
            "avg_seo": 75,
            "avg_accessibility": 60,
            "avg_best_practices": 70
        }

        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=stats,
            tasks=[]
        )

        html = builder.build_html()

        assert "score-ok" in html
        assert "label-ok" in html

    def test_poor_score_uses_red_class(self):
        """Test that poor scores (<50) use red color class."""
        stats = {
            "avg_performance": 30,
            "avg_seo": 45,
            "avg_accessibility": 25,
            "avg_best_practices": 40
        }

        builder = EnhancedReportBuilder(
            client_name="Test",
            summary_stats=stats,
            tasks=[]
        )

        html = builder.build_html()

        assert "score-poor" in html
        assert "label-poor" in html
