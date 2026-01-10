"""Unit tests for Scout Service - PageSpeed Insights audit agent."""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from app.services.scout_service import (
    ScoutService, ScoutConfig, Task, Priority,
    AUDIT_TASK_MAP, EXCLUDED_PATHS
)


class TestScoutConfig:
    """Tests for ScoutConfig dataclass."""

    def test_default_values(self):
        """Test that default values are set correctly."""
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )

        assert config.max_pages == 10
        assert config.strategies == ["mobile", "desktop"]
        assert "PERFORMANCE" in config.categories
        assert "ACCESSIBILITY" in config.categories
        assert "SEO" in config.categories
        assert "BEST_PRACTICES" in config.categories

    def test_custom_values(self):
        """Test that custom values override defaults."""
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com",
            max_pages=20,
            strategies=["mobile"],
            categories=["PERFORMANCE"]
        )

        assert config.max_pages == 20
        assert config.strategies == ["mobile"]
        assert config.categories == ["PERFORMANCE"]


class TestPathExclusion:
    """Tests for path exclusion logic."""

    @pytest.fixture
    def service(self):
        config = Mock()
        mcp_client = Mock()
        return ScoutService(config, mcp_client)

    def test_excludes_cart(self, service):
        """Test cart paths are excluded."""
        assert service._should_exclude_path("/cart") == True
        assert service._should_exclude_path("/cart/items") == True
        assert service._should_exclude_path("/Cart") == True

    def test_excludes_checkout(self, service):
        """Test checkout paths are excluded."""
        assert service._should_exclude_path("/checkout") == True
        assert service._should_exclude_path("/checkout/shipping") == True
        assert service._should_exclude_path("/Checkout/Payment") == True

    def test_excludes_account(self, service):
        """Test account paths are excluded."""
        assert service._should_exclude_path("/account") == True
        assert service._should_exclude_path("/my-account") == True
        assert service._should_exclude_path("/account/settings") == True

    def test_excludes_login_register(self, service):
        """Test login and register paths are excluded."""
        assert service._should_exclude_path("/login") == True
        assert service._should_exclude_path("/register") == True

    def test_excludes_search(self, service):
        """Test search paths are excluded."""
        assert service._should_exclude_path("/search") == True
        assert service._should_exclude_path("/search?q=test") == True

    def test_excludes_api(self, service):
        """Test API paths are excluded."""
        assert service._should_exclude_path("/api/products") == True
        assert service._should_exclude_path("/api/v1/data") == True

    def test_allows_product_pages(self, service):
        """Test product pages are not excluded."""
        assert service._should_exclude_path("/products/gate-123") == False
        assert service._should_exclude_path("/collections/all") == False
        assert service._should_exclude_path("/") == False

    def test_allows_category_pages(self, service):
        """Test category pages are not excluded."""
        assert service._should_exclude_path("/collections/gates") == False
        assert service._should_exclude_path("/categories/hardware") == False

    def test_allows_about_contact(self, service):
        """Test static pages are not excluded."""
        assert service._should_exclude_path("/about") == False
        assert service._should_exclude_path("/contact") == False
        assert service._should_exclude_path("/faq") == False


class TestPriorityMapping:
    """Tests for score to priority mapping."""

    @pytest.fixture
    def service(self):
        config = Mock()
        mcp_client = Mock()
        return ScoutService(config, mcp_client)

    def test_high_priority_scores(self, service):
        """Test scores below 0.5 map to HIGH priority."""
        assert service._score_to_priority(0.0) == Priority.HIGH
        assert service._score_to_priority(0.25) == Priority.HIGH
        assert service._score_to_priority(0.49) == Priority.HIGH

    def test_medium_priority_scores(self, service):
        """Test scores 0.5-0.74 map to MEDIUM priority."""
        assert service._score_to_priority(0.5) == Priority.MEDIUM
        assert service._score_to_priority(0.6) == Priority.MEDIUM
        assert service._score_to_priority(0.74) == Priority.MEDIUM

    def test_low_priority_scores(self, service):
        """Test scores 0.75+ map to LOW priority."""
        assert service._score_to_priority(0.75) == Priority.LOW
        assert service._score_to_priority(0.9) == Priority.LOW
        assert service._score_to_priority(1.0) == Priority.LOW


class TestSavingsCalculation:
    """Tests for savings calculation from audit findings."""

    @pytest.fixture
    def service(self):
        config = Mock()
        mcp_client = Mock()
        return ScoutService(config, mcp_client)

    def test_byte_savings_megabytes(self, service):
        """Test byte savings in MB."""
        findings = [{"details": {"overallSavingsBytes": 1500000}}]
        result = service._calculate_total_savings(findings)
        assert "MB" in result
        assert "1.4" in result

    def test_byte_savings_kilobytes(self, service):
        """Test byte savings in KB."""
        findings = [{"details": {"overallSavingsBytes": 50000}}]
        result = service._calculate_total_savings(findings)
        assert "KB" in result
        assert "49" in result

    def test_byte_savings_bytes(self, service):
        """Test byte savings in bytes."""
        findings = [{"details": {"overallSavingsBytes": 500}}]
        result = service._calculate_total_savings(findings)
        assert "bytes" in result
        assert "500" in result

    def test_time_savings_seconds(self, service):
        """Test time savings in seconds."""
        findings = [{"details": {"overallSavingsMs": 2500}}]
        result = service._calculate_total_savings(findings)
        assert "s" in result
        assert "2.5" in result

    def test_time_savings_milliseconds(self, service):
        """Test time savings in milliseconds."""
        findings = [{"details": {"overallSavingsMs": 500}}]
        result = service._calculate_total_savings(findings)
        assert "ms" in result
        assert "500" in result

    def test_no_savings(self, service):
        """Test when no savings are available."""
        findings = [{"details": {}}]
        result = service._calculate_total_savings(findings)
        assert result is None

    def test_combined_savings(self, service):
        """Test combined savings from multiple findings."""
        findings = [
            {"details": {"overallSavingsBytes": 50000}},
            {"details": {"overallSavingsBytes": 60000}}
        ]
        result = service._calculate_total_savings(findings)
        assert "KB" in result
        # Should be ~107 KB


class TestTaskGeneration:
    """Tests for task generation from audit findings."""

    @pytest.fixture
    def config(self):
        return ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )

    def test_generates_tasks_from_findings(self, config):
        """Test that tasks are generated from audit findings."""
        service = ScoutService(config, Mock())

        # Simulate findings
        service.audit_findings = {
            "unused-css-rules": [
                {
                    "page": "/",
                    "strategy": "mobile",
                    "score": 0.3,
                    "displayValue": "100 KB",
                    "details": {"overallSavingsBytes": 102400}
                },
                {
                    "page": "/products",
                    "strategy": "mobile",
                    "score": 0.4,
                    "displayValue": "80 KB",
                    "details": {"overallSavingsBytes": 81920}
                }
            ]
        }

        tasks = service.generate_tasks()

        assert len(tasks) == 1
        assert tasks[0].priority == Priority.HIGH  # 0.3 < 0.5
        assert "unused css" in tasks[0].task_name.lower()
        assert len(tasks[0].affected_pages) == 2
        assert "/" in tasks[0].affected_pages
        assert "/products" in tasks[0].affected_pages

    def test_tasks_sorted_by_priority(self, config):
        """Test that tasks are sorted by priority (High first)."""
        service = ScoutService(config, Mock())

        service.audit_findings = {
            "unused-css-rules": [
                {"page": "/", "strategy": "mobile", "score": 0.8, "displayValue": "", "details": {}}
            ],
            "render-blocking-resources": [
                {"page": "/", "strategy": "mobile", "score": 0.2, "displayValue": "", "details": {}}
            ],
            "uses-webp-images": [
                {"page": "/", "strategy": "mobile", "score": 0.6, "displayValue": "", "details": {}}
            ],
        }

        tasks = service.generate_tasks()

        assert len(tasks) == 3
        assert tasks[0].priority == Priority.HIGH
        assert tasks[1].priority == Priority.MEDIUM
        assert tasks[2].priority == Priority.LOW

    def test_task_deduplication(self, config):
        """Test that pages are deduplicated in task generation."""
        service = ScoutService(config, Mock())

        service.audit_findings = {
            "unused-css-rules": [
                {"page": "/", "strategy": "mobile", "score": 0.3, "displayValue": "", "details": {}},
                {"page": "/", "strategy": "desktop", "score": 0.4, "displayValue": "", "details": {}},
                {"page": "/products", "strategy": "mobile", "score": 0.5, "displayValue": "", "details": {}},
            ]
        }

        tasks = service.generate_tasks()

        assert len(tasks) == 1
        # Should only have 2 unique pages, not 3 entries
        assert len(tasks[0].affected_pages) == 2

    def test_unknown_audit_skipped(self, config):
        """Test that unknown audits are skipped."""
        service = ScoutService(config, Mock())

        service.audit_findings = {
            "unknown-audit-id": [
                {"page": "/", "strategy": "mobile", "score": 0.3, "displayValue": "", "details": {}}
            ]
        }

        tasks = service.generate_tasks()

        assert len(tasks) == 0

    def test_savings_included_in_task_name(self, config):
        """Test that savings are included in task name when available."""
        service = ScoutService(config, Mock())

        service.audit_findings = {
            "unused-css-rules": [
                {
                    "page": "/",
                    "strategy": "mobile",
                    "score": 0.3,
                    "displayValue": "",
                    "details": {"overallSavingsBytes": 102400}
                }
            ]
        }

        tasks = service.generate_tasks()

        assert "savings" in tasks[0].task_name.lower()


class TestSummaryStats:
    """Tests for summary statistics."""

    @pytest.fixture
    def config(self):
        return ScoutConfig(
            client_name="Test Client",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )

    def test_summary_stats_structure(self, config):
        """Test that summary stats have correct structure."""
        service = ScoutService(config, Mock())

        # Simulate some data
        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 75, "SEO": 90, "ACCESSIBILITY": 85, "BEST_PRACTICES": 80}
            },
            "/:desktop": {
                "page": "/",
                "strategy": "desktop",
                "categories": {"PERFORMANCE": 85, "SEO": 95, "ACCESSIBILITY": 90, "BEST_PRACTICES": 85}
            }
        }
        service.tasks = [
            Task(task_name="Task 1", priority=Priority.HIGH, comment="", source_audit="", affected_pages=[], category="PERFORMANCE"),
            Task(task_name="Task 2", priority=Priority.MEDIUM, comment="", source_audit="", affected_pages=[], category="SEO"),
        ]

        stats = service.get_summary_stats()

        assert stats["client_name"] == "Test Client"
        assert stats["pages_analyzed"] == 1  # Only one unique page
        assert stats["total_tasks"] == 2
        assert stats["high_priority"] == 1
        assert stats["medium_priority"] == 1
        assert stats["low_priority"] == 0
        assert "avg_performance" in stats
        assert "avg_seo" in stats


class TestAuditTaskMap:
    """Tests for the AUDIT_TASK_MAP constant."""

    def test_all_mappings_have_required_fields(self):
        """Test that all audit mappings have required fields."""
        for audit_id, config in AUDIT_TASK_MAP.items():
            assert "task" in config, f"Missing 'task' for {audit_id}"
            assert "category" in config, f"Missing 'category' for {audit_id}"
            assert config["category"] in ["PERFORMANCE", "ACCESSIBILITY", "SEO", "BEST_PRACTICES"], \
                f"Invalid category for {audit_id}: {config['category']}"

    def test_performance_audits_count(self):
        """Test that sufficient performance audits exist."""
        performance_audits = [k for k, v in AUDIT_TASK_MAP.items() if v["category"] == "PERFORMANCE"]
        assert len(performance_audits) >= 20, f"Expected 20+ performance audits, got {len(performance_audits)}"

    def test_accessibility_audits_count(self):
        """Test that sufficient accessibility audits exist."""
        a11y_audits = [k for k, v in AUDIT_TASK_MAP.items() if v["category"] == "ACCESSIBILITY"]
        assert len(a11y_audits) >= 10, f"Expected 10+ accessibility audits, got {len(a11y_audits)}"

    def test_seo_audits_count(self):
        """Test that sufficient SEO audits exist."""
        seo_audits = [k for k, v in AUDIT_TASK_MAP.items() if v["category"] == "SEO"]
        assert len(seo_audits) >= 10, f"Expected 10+ SEO audits, got {len(seo_audits)}"

    def test_best_practices_audits_count(self):
        """Test that sufficient best practices audits exist."""
        bp_audits = [k for k, v in AUDIT_TASK_MAP.items() if v["category"] == "BEST_PRACTICES"]
        assert len(bp_audits) >= 10, f"Expected 10+ best practices audits, got {len(bp_audits)}"

    def test_total_audit_count(self):
        """Test that total audit count is 40+."""
        assert len(AUDIT_TASK_MAP) >= 40, f"Expected 40+ total audits, got {len(AUDIT_TASK_MAP)}"


class TestExcludedPaths:
    """Tests for the EXCLUDED_PATHS constant."""

    def test_cart_in_excluded(self):
        """Test that cart is in excluded paths."""
        assert "/cart" in EXCLUDED_PATHS

    def test_checkout_in_excluded(self):
        """Test that checkout is in excluded paths."""
        assert "/checkout" in EXCLUDED_PATHS

    def test_account_in_excluded(self):
        """Test that account is in excluded paths."""
        assert "/account" in EXCLUDED_PATHS

    def test_api_in_excluded(self):
        """Test that API paths are in excluded paths."""
        assert "/api/" in EXCLUDED_PATHS

    def test_minimum_excluded_count(self):
        """Test that sufficient paths are excluded."""
        assert len(EXCLUDED_PATHS) >= 10, f"Expected 10+ excluded paths, got {len(EXCLUDED_PATHS)}"


class TestReportGeneration:
    """Tests for report generation methods."""

    @pytest.fixture
    def config(self):
        return ScoutConfig(
            client_name="Test Client",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )

    def test_build_report_html_structure(self, config):
        """Test that report HTML contains required elements."""
        service = ScoutService(config, Mock())

        # Add some mock data
        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "url": "https://example.com/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            }
        }
        service.tasks = [
            Task(
                task_name="Test task",
                priority=Priority.HIGH,
                comment="Test comment",
                source_audit="test-audit",
                affected_pages=["/"],
                category="PERFORMANCE"
            )
        ]

        html = service._build_report_html()

        # Check structure - using enhanced report builder
        assert "Test Client" in html
        assert "PageSpeed Insights Audit Report" in html
        assert "Pages Analyzed" in html
        assert "High Priority" in html
        assert "Mountain Meadow Systems" in html  # Footer
        assert "score-card" in html  # Score cards
        assert "Focus on These First" in html  # Top actions

    def test_build_report_html_includes_scores(self, config):
        """Test that report HTML includes score table."""
        service = ScoutService(config, Mock())

        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "url": "https://example.com/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            }
        }
        service.tasks = []

        html = service._build_report_html()

        assert "Performance" in html
        assert "SEO" in html
        assert "Accessibility" in html
        assert "Best Practices" in html

    def test_score_class_good(self, config):
        """Test score class for good scores (90+)."""
        service = ScoutService(config, Mock())
        assert service._score_class(95) == "score-good"
        assert service._score_class(90) == "score-good"

    def test_score_class_needs_improvement(self, config):
        """Test score class for needs improvement (50-89)."""
        service = ScoutService(config, Mock())
        assert service._score_class(75) == "score-needs-improvement"
        assert service._score_class(50) == "score-needs-improvement"

    def test_score_class_poor(self, config):
        """Test score class for poor scores (<50)."""
        service = ScoutService(config, Mock())
        assert service._score_class(49) == "score-poor"
        assert service._score_class(0) == "score-poor"

    def test_score_class_na(self, config):
        """Test score class for N/A values."""
        service = ScoutService(config, Mock())
        assert service._score_class("N/A") == ""

    def test_build_high_priority_list_with_tasks(self, config):
        """Test high priority list with tasks."""
        service = ScoutService(config, Mock())
        service.tasks = [
            Task(task_name="Task 1", priority=Priority.HIGH, comment="", source_audit="", affected_pages=[], category="PERFORMANCE"),
            Task(task_name="Task 2", priority=Priority.HIGH, comment="", source_audit="", affected_pages=[], category="PERFORMANCE"),
            Task(task_name="Task 3", priority=Priority.MEDIUM, comment="", source_audit="", affected_pages=[], category="SEO"),
        ]

        html = service._build_high_priority_list()

        assert "Task 1" in html
        assert "Task 2" in html
        assert "Task 3" not in html  # Medium priority not included
        assert "priority-list" in html

    def test_build_high_priority_list_empty(self, config):
        """Test high priority list with no high priority tasks."""
        service = ScoutService(config, Mock())
        service.tasks = [
            Task(task_name="Task 1", priority=Priority.LOW, comment="", source_audit="", affected_pages=[], category="PERFORMANCE"),
        ]

        html = service._build_high_priority_list()

        assert "No high priority issues found" in html
        assert "Great job" in html

    def test_build_high_priority_list_max_five(self, config):
        """Test that high priority list is limited to 5 items."""
        service = ScoutService(config, Mock())
        service.tasks = [
            Task(task_name=f"Task {i}", priority=Priority.HIGH, comment="", source_audit="", affected_pages=[], category="PERFORMANCE")
            for i in range(10)
        ]

        html = service._build_high_priority_list()

        # Count occurrences of "Task"
        assert html.count("<li>") == 5

    def test_build_category_breakdown(self, config):
        """Test category breakdown summary."""
        service = ScoutService(config, Mock())
        service.tasks = [
            Task(task_name="Task 1", priority=Priority.HIGH, comment="", source_audit="", affected_pages=[], category="PERFORMANCE"),
            Task(task_name="Task 2", priority=Priority.HIGH, comment="", source_audit="", affected_pages=[], category="PERFORMANCE"),
            Task(task_name="Task 3", priority=Priority.MEDIUM, comment="", source_audit="", affected_pages=[], category="SEO"),
        ]

        html = service._build_category_breakdown()

        assert "Performance: 2 issue(s)" in html
        assert "Seo: 1 issue(s)" in html

    def test_build_category_breakdown_empty(self, config):
        """Test category breakdown with no tasks."""
        service = ScoutService(config, Mock())
        service.tasks = []

        html = service._build_category_breakdown()

        assert "No issues categorized" in html

    def test_build_score_table_rows_mobile_only(self, config):
        """Test that score table only includes mobile scores."""
        service = ScoutService(config, Mock())
        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            },
            "/:desktop": {
                "page": "/",
                "strategy": "desktop",
                "categories": {"PERFORMANCE": 75, "SEO": 95, "ACCESSIBILITY": 80, "BEST_PRACTICES": 90}
            }
        }

        html = service._build_score_table_rows()

        # Should only have one row (mobile)
        assert html.count("<tr>") == 1

    def test_build_score_table_truncates_long_paths(self, config):
        """Test that long page paths are truncated."""
        service = ScoutService(config, Mock())
        service.page_scores = {
            "/very/long/path/that/exceeds/forty/characters/limit:mobile": {
                "page": "/very/long/path/that/exceeds/forty/characters/limit",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            }
        }

        html = service._build_score_table_rows()

        assert "..." in html
        assert "/very/long/path/that/exceeds/forty/characters/limit" not in html

    @pytest.mark.asyncio
    async def test_create_report_document(self, config):
        """Test create_report_document calls MCP client correctly."""
        mock_client = AsyncMock()
        mock_client.call_tool.return_value = {
            "id": "doc123",
            "name": "Test Report",
            "webViewLink": "https://docs.google.com/document/d/doc123"
        }

        service = ScoutService(config, mock_client)
        service.page_scores = {}
        service.tasks = []

        result = await service.create_report_document()

        assert result["id"] == "doc123"
        mock_client.call_tool.assert_called_once()
        call_args = mock_client.call_tool.call_args
        assert call_args[0][0] == "drive_upload_file"
        assert call_args[1]["parent_folder_id"] == "folder_id"
        assert call_args[1]["mime_type"] == "application/vnd.google-apps.document"


class TestEmailSummary:
    """Tests for email summary functionality."""

    @pytest.fixture
    def config(self):
        return ScoutConfig(
            client_name="Test Client",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )

    def test_build_email_html_structure(self, config):
        """Test email HTML structure."""
        service = ScoutService(config, Mock())

        # Add mock data
        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            }
        }
        service.tasks = [
            Task(
                task_name="Fix images",
                priority=Priority.HIGH,
                comment="Test",
                source_audit="test",
                affected_pages=["/"],
                category="PERFORMANCE"
            )
        ]

        html = service._build_email_html("doc123")

        assert "Test Client" in html
        assert "PageSpeed Audit" in html
        assert "doc123" in html  # Doc link
        assert "sheet_id" in html  # Sheet link
        assert "PDF report attached" in html
        assert "Mountain Meadow Systems" in html

    def test_email_includes_stats(self, config):
        """Test email includes stats summary - enhanced format."""
        service = ScoutService(config, Mock())

        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            }
        }
        service.tasks = []

        html = service._build_email_html("doc123")

        # Enhanced email shows Performance score, Issues Found, High Priority
        assert "Performance" in html
        assert "Issues Found" in html
        assert "High Priority" in html

    def test_email_high_priority_alert(self, config):
        """Test email shows action required alert for high priority tasks."""
        service = ScoutService(config, Mock())

        service.page_scores = {}
        service.tasks = [
            Task(task_name="Task 1", priority=Priority.HIGH, comment="", source_audit="", affected_pages=[], category="PERFORMANCE"),
            Task(task_name="Task 2", priority=Priority.HIGH, comment="", source_audit="", affected_pages=[], category="PERFORMANCE"),
            Task(task_name="Task 3", priority=Priority.MEDIUM, comment="", source_audit="", affected_pages=[], category="SEO"),
        ]

        html = service._build_email_html("doc123")

        # Enhanced email shows "Action Required" with count, not individual task names
        assert "Action Required" in html
        assert "2 high priority" in html

    def test_email_high_priority_count(self, config):
        """Test email shows correct high priority count."""
        service = ScoutService(config, Mock())

        service.page_scores = {}
        service.tasks = [
            Task(task_name=f"Task {i}", priority=Priority.HIGH, comment="", source_audit="", affected_pages=[], category="PERFORMANCE")
            for i in range(10)
        ]

        html = service._build_email_html("doc123")

        # Enhanced email shows count of high priority issues
        assert "10 high priority" in html
        assert "Action Required" in html

    def test_email_no_high_priority(self, config):
        """Test email shows success message when no high priority issues."""
        service = ScoutService(config, Mock())

        service.page_scores = {}
        service.tasks = []

        html = service._build_email_html("doc123")

        # Enhanced email shows "Great Job!" for no high priority
        assert "Great Job" in html

    def test_email_includes_action_buttons(self, config):
        """Test email includes action buttons for report and sheet."""
        service = ScoutService(config, Mock())

        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 90, "ACCESSIBILITY": 75, "BEST_PRACTICES": 85}
            }
        }
        service.tasks = []

        html = service._build_email_html("doc123")

        assert "View Full Report" in html
        assert "View Task List" in html
        assert "doc123" in html
        assert "sheet_id" in html

    @pytest.mark.asyncio
    async def test_send_summary_email(self, config):
        """Test send_summary_email calls MCP client correctly."""
        import base64

        mock_client = AsyncMock()

        # Mock PDF export and email send
        mock_client.call_tool.side_effect = [
            # First call: export PDF
            {"content": base64.b64encode(b"fake pdf content").decode()},
            # Second call: send email
            {"id": "email123", "threadId": "thread456"}
        ]

        service = ScoutService(config, mock_client)
        service.page_scores = {}
        service.tasks = []

        result = await service.send_summary_email("doc123", "Test Report")

        assert result["id"] == "email123"

        # Verify PDF export was called
        export_call = mock_client.call_tool.call_args_list[0]
        assert export_call[0][0] == "drive_export_google_doc"
        assert export_call[1]["file_id"] == "doc123"
        assert export_call[1]["format"] == "pdf"

        # Verify email was sent with attachment
        email_call = mock_client.call_tool.call_args_list[1]
        assert email_call[0][0] == "gmail_send_message"
        assert email_call[1]["to"] == ["test@example.com"]  # Must be a list
        assert email_call[1]["is_html"] == True
        assert "attachments" in email_call[1]
        assert email_call[1]["attachments"][0]["filename"] == "Test Report.pdf"

    @pytest.mark.asyncio
    async def test_send_summary_email_subject_format(self, config):
        """Test email subject follows correct format."""
        import base64

        mock_client = AsyncMock()
        mock_client.call_tool.side_effect = [
            {"content": base64.b64encode(b"pdf").decode()},
            {"id": "email123", "threadId": "thread456"}
        ]

        service = ScoutService(config, mock_client)
        service.page_scores = {}
        service.tasks = []

        await service.send_summary_email("doc123", "Test Report")

        email_call = mock_client.call_tool.call_args_list[1]
        subject = email_call[1]["subject"]

        assert "[Scout]" in subject
        assert "Test Client" in subject
        assert "PSI Audit" in subject
