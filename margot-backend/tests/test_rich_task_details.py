"""
Tests for Rich Task Details (Ticket 01)

Tests the RichTaskExtractor class and TaskDetail formatting.
"""

import pytest
from app.services.scout_service import (
    RichTaskExtractor,
    TaskDetail,
    Priority,
    AUDIT_TASK_MAP,
    IMPLEMENTATION_HINTS
)


class TestRichTaskExtractor:
    """Tests for RichTaskExtractor class."""

    def test_extracts_file_details(self):
        """Verify extractor captures file URLs and sizes from audit items."""
        extractor = RichTaskExtractor("https://example.com")

        findings = [{
            "page": "/",
            "score": 0.4,
            "details": {
                "overallSavingsBytes": 102400,
                "items": [
                    {"url": "https://example.com/styles.min.css", "wastedBytes": 89000},
                    {"url": "https://example.com/slick.css", "wastedBytes": 35000}
                ]
            }
        }]

        task = extractor.extract_task(
            "unused-css-rules",
            AUDIT_TASK_MAP["unused-css-rules"],
            findings
        )

        assert len(task.affected_files) == 2
        assert task.total_savings_bytes == 102400
        # 102400 bytes = 100 KB
        assert "100 KB" in task.task_name or "99 KB" in task.task_name

    def test_deduplicates_files_across_pages(self):
        """Same file on multiple pages should only appear once."""
        extractor = RichTaskExtractor("https://example.com")

        findings = [
            {
                "page": "/",
                "score": 0.5,
                "details": {
                    "items": [{"url": "https://example.com/app.js", "wastedBytes": 50000}]
                }
            },
            {
                "page": "/products",
                "score": 0.5,
                "details": {
                    "items": [{"url": "https://example.com/app.js", "wastedBytes": 50000}]
                }
            }
        ]

        task = extractor.extract_task(
            "unused-javascript",
            AUDIT_TASK_MAP["unused-javascript"],
            findings
        )

        # Same file appearing on multiple pages should not be duplicated
        assert len(task.affected_files) == 1
        assert len(task.affected_pages) == 2

    def test_generates_psi_link(self):
        """Verify PSI link is generated with correct format."""
        extractor = RichTaskExtractor("https://gatedepot.com")

        findings = [{"page": "/steel-gates", "score": 0.3, "details": {}}]

        task = extractor.extract_task(
            "color-contrast",
            AUDIT_TASK_MAP["color-contrast"],
            findings
        )

        assert "pagespeed.web.dev" in task.psi_link
        assert "color-contrast" in task.psi_link
        assert "gatedepot.com" in task.psi_link

    def test_includes_implementation_hint(self):
        """Verify implementation hints are included for known audits."""
        extractor = RichTaskExtractor("https://example.com")

        findings = [{"page": "/", "score": 0.5, "details": {}}]

        task = extractor.extract_task(
            "offscreen-images",
            AUDIT_TASK_MAP["offscreen-images"],
            findings
        )

        assert "lazy" in task.implementation_hint.lower()

    def test_priority_from_score(self):
        """Verify score to priority conversion."""
        extractor = RichTaskExtractor("https://example.com")

        # High priority (score < 0.5)
        task_high = extractor.extract_task(
            "unused-css-rules",
            AUDIT_TASK_MAP["unused-css-rules"],
            [{"page": "/", "score": 0.3, "details": {}}]
        )
        assert task_high.priority == Priority.HIGH

        # Medium priority (0.5 <= score < 0.75)
        task_medium = extractor.extract_task(
            "unused-css-rules",
            AUDIT_TASK_MAP["unused-css-rules"],
            [{"page": "/", "score": 0.6, "details": {}}]
        )
        assert task_medium.priority == Priority.MEDIUM

        # Low priority (score >= 0.75)
        task_low = extractor.extract_task(
            "unused-css-rules",
            AUDIT_TASK_MAP["unused-css-rules"],
            [{"page": "/", "score": 0.8, "details": {}}]
        )
        assert task_low.priority == Priority.LOW

    def test_uses_worst_score_across_findings(self):
        """Verify priority is based on worst score when multiple findings."""
        extractor = RichTaskExtractor("https://example.com")

        findings = [
            {"page": "/", "score": 0.8, "details": {}},      # Would be Low
            {"page": "/about", "score": 0.3, "details": {}},  # Would be High
            {"page": "/contact", "score": 0.6, "details": {}} # Would be Medium
        ]

        task = extractor.extract_task(
            "unused-css-rules",
            AUDIT_TASK_MAP["unused-css-rules"],
            findings
        )

        # Should use worst score (0.3 -> High)
        assert task.priority == Priority.HIGH

    def test_sorts_files_by_wasted_bytes(self):
        """Verify files are sorted by wasted bytes (largest first)."""
        extractor = RichTaskExtractor("https://example.com")

        findings = [{
            "page": "/",
            "score": 0.5,
            "details": {
                "items": [
                    {"url": "https://example.com/small.css", "wastedBytes": 1000},
                    {"url": "https://example.com/large.css", "wastedBytes": 50000},
                    {"url": "https://example.com/medium.css", "wastedBytes": 10000}
                ]
            }
        }]

        task = extractor.extract_task(
            "unused-css-rules",
            AUDIT_TASK_MAP["unused-css-rules"],
            findings
        )

        assert task.affected_files[0]["url"] == "https://example.com/large.css"
        assert task.affected_files[1]["url"] == "https://example.com/medium.css"
        assert task.affected_files[2]["url"] == "https://example.com/small.css"

    def test_extracts_time_savings(self):
        """Verify time savings are extracted and formatted."""
        extractor = RichTaskExtractor("https://example.com")

        findings = [{
            "page": "/",
            "score": 0.5,
            "details": {
                "overallSavingsMs": 2500,
                "items": []
            }
        }]

        task = extractor.extract_task(
            "render-blocking-resources",
            AUDIT_TASK_MAP["render-blocking-resources"],
            findings
        )

        assert task.total_savings_ms == 2500
        # Should include time savings in task name
        assert "2.5s" in task.task_name or "2500ms" in task.task_name


class TestTaskDetailFormatting:
    """Tests for TaskDetail formatting methods."""

    def test_format_comment_with_files(self):
        """Verify comment format includes files, savings, and pages."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[
                {"url": "https://example.com/app.js", "wastedBytes": 50000},
                {"url": "https://example.com/vendor.js", "wastedBytes": 30000}
            ],
            affected_pages=["/", "/products"],
            total_savings_bytes=80000
        )

        comment = task.format_comment()

        assert "Files:" in comment
        assert "app.js" in comment
        assert "Savings:" in comment
        assert "Pages:" in comment

    def test_format_comment_truncates_many_files(self):
        """Verify comment truncates when more than 5 files."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[
                {"url": f"https://example.com/file{i}.js", "wastedBytes": 1000}
                for i in range(10)
            ],
            affected_pages=["/"]
        )

        comment = task.format_comment()

        # Should only show 5 files + "more" indicator
        assert "+5 more" in comment

    def test_format_comment_truncates_many_pages(self):
        """Verify comment truncates when more than 3 pages."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/page1", "/page2", "/page3", "/page4", "/page5"]
        )

        comment = task.format_comment()

        # Should only show 2 pages + "more" indicator
        assert "+3 more" in comment

    def test_format_savings_bytes_kb(self):
        """Verify byte savings format in KB."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"],
            total_savings_bytes=50000  # ~48 KB
        )

        savings = task.format_savings()
        assert "48 KB" in savings or "49 KB" in savings

    def test_format_savings_bytes_mb(self):
        """Verify byte savings format in MB."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"],
            total_savings_bytes=1500000  # ~1.4 MB
        )

        assert "1.4 MB" in task.format_savings() or "1.5 MB" in task.format_savings()

    def test_format_savings_milliseconds(self):
        """Verify time savings format."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"],
            total_savings_ms=2500
        )

        assert "2.5s" in task.format_savings()

    def test_format_savings_combined(self):
        """Verify combined byte and time savings."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"],
            total_savings_bytes=50000,
            total_savings_ms=1500
        )

        savings = task.format_savings()
        assert "KB" in savings
        assert "1.5s" in savings
        assert "+" in savings  # Combined format

    def test_format_savings_empty(self):
        """Verify empty savings format when no savings."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"],
            total_savings_bytes=0,
            total_savings_ms=0
        )

        assert task.format_savings() == ""

    def test_extract_filename_simple(self):
        """Verify filename extraction from URL."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"]
        )

        assert task._extract_filename("https://example.com/styles.css") == "styles.css"
        assert task._extract_filename("https://example.com/js/app.bundle.js") == "app.bundle.js"

    def test_extract_filename_with_query_params(self):
        """Verify query params are stripped from filename."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"]
        )

        result = task._extract_filename("https://example.com/app.js?v=1234&cache=bust")
        assert result == "app.js"
        assert "?" not in result

    def test_extract_filename_long_truncates(self):
        """Verify long filenames are truncated."""
        task = TaskDetail(
            task_name="Test",
            priority=Priority.HIGH,
            category="PERFORMANCE",
            affected_files=[],
            affected_pages=["/"]
        )

        long_filename = "very-long-filename-that-exceeds-forty-characters-limit.js"
        result = task._extract_filename(f"https://example.com/{long_filename}")

        assert len(result) <= 40
        assert result.endswith("...")


class TestImplementationHints:
    """Tests for IMPLEMENTATION_HINTS dictionary."""

    def test_has_hints_for_common_performance_audits(self):
        """Verify hints exist for common performance audits."""
        performance_audits = [
            "unused-css-rules",
            "unused-javascript",
            "render-blocking-resources",
            "offscreen-images",
            "uses-webp-images",
            "unminified-css",
            "unminified-javascript",
            "uses-text-compression"
        ]

        for audit_id in performance_audits:
            assert audit_id in IMPLEMENTATION_HINTS, f"Missing hint for {audit_id}"
            assert len(IMPLEMENTATION_HINTS[audit_id]) > 10, f"Hint too short for {audit_id}"

    def test_has_hints_for_common_accessibility_audits(self):
        """Verify hints exist for common accessibility audits."""
        a11y_audits = [
            "color-contrast",
            "image-alt",
            "heading-order",
            "link-name"
        ]

        for audit_id in a11y_audits:
            assert audit_id in IMPLEMENTATION_HINTS, f"Missing hint for {audit_id}"

    def test_has_hints_for_common_seo_audits(self):
        """Verify hints exist for common SEO audits."""
        seo_audits = [
            "meta-description",
            "tap-targets",
            "viewport"
        ]

        for audit_id in seo_audits:
            assert audit_id in IMPLEMENTATION_HINTS, f"Missing hint for {audit_id}"

    def test_hints_are_actionable(self):
        """Verify hints contain actionable guidance."""
        # Check a sample of hints for actionable keywords
        actionable_keywords = [
            "add", "use", "enable", "set", "remove", "replace",
            "implement", "ensure", "check", "consider", "inline",
            "defer", "compress", "break", "move", "load", "serve",
            "update", "consolidate", "avoid", "fix", "reduce"
        ]

        for audit_id, hint in IMPLEMENTATION_HINTS.items():
            hint_lower = hint.lower()
            has_actionable = any(kw in hint_lower for kw in actionable_keywords)
            assert has_actionable, f"Hint for {audit_id} lacks actionable guidance"


class TestAuditTaskMapCoverage:
    """Tests to verify AUDIT_TASK_MAP has hints for mapped audits."""

    def test_all_mapped_audits_have_hints(self):
        """Verify all audits in AUDIT_TASK_MAP have implementation hints."""
        missing_hints = []

        for audit_id in AUDIT_TASK_MAP.keys():
            if audit_id not in IMPLEMENTATION_HINTS:
                missing_hints.append(audit_id)

        # Allow some missing (new audits may not have hints yet)
        # But we should have coverage for most
        coverage = (len(AUDIT_TASK_MAP) - len(missing_hints)) / len(AUDIT_TASK_MAP)
        assert coverage >= 0.7, f"Only {coverage:.0%} of audits have hints. Missing: {missing_hints}"
