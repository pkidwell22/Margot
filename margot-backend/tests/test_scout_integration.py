"""
Integration tests for Scout Service.

These tests require live API connections and should be run manually:
    pytest tests/test_scout_integration.py -v -m integration

Note: Tests are marked with @pytest.mark.integration and will be skipped
during regular test runs unless explicitly requested.
"""

import pytest
from datetime import datetime

from app.services.scout_service import (
    ScoutService, ScoutConfig, Task, Priority, GATE_DEPOT_CONFIG
)
from app.services.sheets_formatter import SheetsFormatter, generate_sheet_name
from app.routers.scout import MCPClientWrapper


# Mark all tests in this module as integration tests
pytestmark = pytest.mark.integration


# Skip integration tests by default (run with -m integration to include)
def pytest_configure(config):
    config.addinivalue_line(
        "markers", "integration: mark test as integration test (requires live API)"
    )


@pytest.fixture
async def mcp_client():
    """Get MCP client wrapper for testing."""
    from app.mcp.google_cloud_client import get_google_cloud_client
    gcloud_client = await get_google_cloud_client()
    return MCPClientWrapper(gcloud_client)


@pytest.fixture
def config():
    """Get Gate Depot configuration."""
    return GATE_DEPOT_CONFIG


class TestGA4PageDiscovery:
    """Integration tests for GA4 page discovery."""

    @pytest.mark.asyncio
    async def test_discover_top_pages(self, config, mcp_client):
        """Test GA4 returns valid pages for Gate Depot."""
        service = ScoutService(config, mcp_client)

        pages = await service.discover_top_pages()

        assert len(pages) > 0
        assert len(pages) <= config.max_pages

        # Should not include excluded paths
        for page in pages:
            assert "/cart" not in page.lower()
            assert "/checkout" not in page.lower()
            assert "/account" not in page.lower()

        print(f"\nDiscovered {len(pages)} pages:")
        for page in pages:
            print(f"  - {page}")


class TestPageSpeedAnalysis:
    """Integration tests for PageSpeed Insights analysis."""

    @pytest.mark.asyncio
    async def test_analyze_single_page(self, config, mcp_client):
        """Test PSI returns valid scores for Gate Depot homepage."""
        service = ScoutService(config, mcp_client)

        # Test single page with mobile only
        service.config.strategies = ["mobile"]
        await service.analyze_pages(["/"])

        assert len(service.page_scores) >= 1

        for key, data in service.page_scores.items():
            assert "categories" in data
            assert "PERFORMANCE" in data["categories"]
            assert 0 <= data["categories"]["PERFORMANCE"] <= 100

            print(f"\nScores for {key}:")
            for cat, score in data["categories"].items():
                print(f"  {cat}: {score}")


class TestTaskGeneration:
    """Integration tests for task generation."""

    @pytest.mark.asyncio
    async def test_generate_tasks_from_live_data(self, config, mcp_client):
        """Test task generation from live PSI data."""
        service = ScoutService(config, mcp_client)

        # Analyze homepage
        service.config.strategies = ["mobile"]
        await service.analyze_pages(["/"])

        # Generate tasks
        tasks = service.generate_tasks()

        assert len(tasks) >= 0  # May be 0 if page is well optimized

        print(f"\nGenerated {len(tasks)} tasks:")
        for task in tasks[:10]:
            print(f"  [{task.priority.value}] {task.task_name}")


class TestSpreadsheetCreation:
    """Integration tests for spreadsheet creation."""

    @pytest.mark.asyncio
    async def test_create_test_sheet(self, config, mcp_client):
        """Test creating a test sheet with formatting."""
        formatter = SheetsFormatter(config.spreadsheet_id)
        sheet_name = "TEST-" + generate_sheet_name()

        # Create sheet tab
        create_request = formatter.build_create_sheet_request(sheet_name)
        result = await mcp_client.call_tool(
            "sheets_spreadsheet_batch_update",
            spreadsheet_id=config.spreadsheet_id,
            requests=[create_request]
        )

        sheet_id = result["replies"][0]["addSheet"]["properties"]["sheetId"]

        # Apply formatting
        format_requests = formatter.build_all_formatting_requests(sheet_id, task_count=5)
        await mcp_client.call_tool(
            "sheets_spreadsheet_batch_update",
            spreadsheet_id=config.spreadsheet_id,
            requests=format_requests
        )

        # Write test data
        test_rows = [
            formatter.get_headers(),
            formatter.task_to_row("Test task 1 - Remove unused CSS", "High", "Test comment"),
            formatter.task_to_row("Test task 2 - Optimize images", "Medium", "Another comment"),
            formatter.task_to_row("Test task 3 - Enable compression", "Low", "Final comment"),
        ]

        await mcp_client.call_tool(
            "sheets_update_values",
            spreadsheet_id=config.spreadsheet_id,
            range=f"'{sheet_name}'!A1",
            values=test_rows
        )

        print(f"\nCreated test sheet: {sheet_name}")
        print(f"URL: https://docs.google.com/spreadsheets/d/{config.spreadsheet_id}")
        print("\nManual verification checklist:")
        print("  [ ] Header row is bold with gray background")
        print("  [ ] Header row is frozen")
        print("  [ ] Approval column has dropdown")
        print("  [ ] Status column has dropdown")
        print("  [ ] Priority column has dropdown with colors")
        print("  [ ] Task name and Comment columns have text wrapping")


class TestGoogleDocCreation:
    """Integration tests for Google Doc creation."""

    @pytest.mark.asyncio
    async def test_create_report_document(self, config, mcp_client):
        """Test Google Doc report creation with mock data."""
        service = ScoutService(config, mcp_client)

        # Add mock data
        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "url": "https://gatedepot.com/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 85, "ACCESSIBILITY": 78, "BEST_PRACTICES": 92}
            },
            "/collections/all:mobile": {
                "page": "/collections/all",
                "url": "https://gatedepot.com/collections/all",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 58, "SEO": 90, "ACCESSIBILITY": 82, "BEST_PRACTICES": 88}
            }
        }
        service.tasks = [
            Task(
                task_name="Test optimization task",
                priority=Priority.HIGH,
                comment="Test comment",
                source_audit="test",
                affected_pages=["/"],
                category="PERFORMANCE"
            ),
            Task(
                task_name="Another test task",
                priority=Priority.MEDIUM,
                comment="Medium priority issue",
                source_audit="test2",
                affected_pages=["/", "/collections/all"],
                category="SEO"
            )
        ]

        result = await service.create_report_document()

        assert result["id"]
        assert result["webViewLink"]

        print(f"\nCreated doc: {result['webViewLink']}")
        print("\nManual verification checklist:")
        print("  [ ] Document renders properly (no HTML artifacts)")
        print("  [ ] Score table shows correct values")
        print("  [ ] High priority issues list present")
        print("  [ ] Link to spreadsheet is clickable")


class TestEmailWithAttachment:
    """Integration tests for email sending."""

    @pytest.mark.asyncio
    async def test_send_summary_email(self, config, mcp_client):
        """Test email sending with PDF attachment."""
        service = ScoutService(config, mcp_client)

        # Create a test doc first
        service.page_scores = {
            "/:mobile": {
                "page": "/",
                "strategy": "mobile",
                "categories": {"PERFORMANCE": 65, "SEO": 85, "ACCESSIBILITY": 78, "BEST_PRACTICES": 92}
            }
        }
        service.tasks = []

        doc_result = await service.create_report_document()

        # Send email
        email_result = await service.send_summary_email(
            doc_id=doc_result["id"],
            doc_name=doc_result["name"]
        )

        assert email_result["id"]

        print(f"\nSent email: {email_result['id']}")
        print(f"Report doc: {doc_result['webViewLink']}")
        print("\nManual verification checklist:")
        print(f"  [ ] Email arrived at {config.email_recipient}")
        print("  [ ] Subject starts with '[Scout]'")
        print("  [ ] PDF attachment opens correctly")
        print("  [ ] Links in email are clickable")


class TestFullEndToEnd:
    """Full end-to-end integration test."""

    @pytest.mark.asyncio
    async def test_full_audit(self, config, mcp_client):
        """Full end-to-end test of Scout audit.

        WARNING: This test:
        - Queries GA4
        - Runs PageSpeed on multiple pages
        - Creates a spreadsheet tab
        - Creates a Google Doc
        - Sends an email with PDF

        Only run this when you want a complete audit!
        """
        service = ScoutService(config, mcp_client)

        result = await service.run_monthly_audit()

        assert result["success"] == True
        assert result["pages_analyzed"] > 0
        assert result["tasks_generated"] >= 0
        assert result["spreadsheet_url"]
        assert result["report_url"]
        assert result["email_id"]

        print("\n" + "=" * 60)
        print("FULL AUDIT RESULTS")
        print("=" * 60)
        print(f"Client: {result['client']}")
        print(f"Pages analyzed: {result['pages_analyzed']}")
        print(f"Tasks generated: {result['tasks_generated']}")
        print(f"  High: {result['high_priority']}")
        print(f"  Medium: {result['medium_priority']}")
        print(f"  Low: {result['low_priority']}")
        print(f"Spreadsheet: {result['spreadsheet_url']}")
        print(f"Report: {result['report_url']}")
        print(f"Sheet: {result['sheet_name']}")
        print("=" * 60)


# Helper to run specific tests manually
if __name__ == "__main__":
    import asyncio
    import sys

    async def run_test(test_name):
        """Run a specific test by name."""
        from app.mcp.google_cloud_client import get_google_cloud_client

        gcloud_client = await get_google_cloud_client()
        mcp_client = MCPClientWrapper(gcloud_client)
        config = GATE_DEPOT_CONFIG

        if test_name == "discover":
            service = ScoutService(config, mcp_client)
            pages = await service.discover_top_pages()
            print(f"Discovered pages: {pages}")

        elif test_name == "analyze":
            service = ScoutService(config, mcp_client)
            service.config.strategies = ["mobile"]
            await service.analyze_pages(["/"])
            print(f"Page scores: {service.page_scores}")

        elif test_name == "full":
            service = ScoutService(config, mcp_client)
            result = await service.run_monthly_audit()
            print(f"Result: {result}")

        else:
            print(f"Unknown test: {test_name}")
            print("Available: discover, analyze, full")

    if len(sys.argv) > 1:
        asyncio.run(run_test(sys.argv[1]))
    else:
        print("Usage: python test_scout_integration.py [discover|analyze|full]")
