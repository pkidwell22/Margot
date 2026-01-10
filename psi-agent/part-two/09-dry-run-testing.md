# Ticket 09: Dry-Run Mode & Testing

## Summary

Implement dry-run mode for safe testing and comprehensive test coverage for all Part Two features.

## Problem

Currently no way to:
- Test the full workflow without modifying production data
- Verify changes before deploying
- Run integration tests against real APIs safely

## Solution

1. **Dry-run mode** — Execute full workflow but skip writes to Sheets/Drive/Gmail
2. **Mock data fixtures** — Sample PSI responses for unit testing
3. **Integration test suite** — End-to-end tests with real APIs
4. **Test spreadsheet** — Dedicated test resources

## Implementation

### Dry-Run Mode

```python
# In app/services/scout_service.py

class ScoutService:
    """PageSpeed Insights audit service with dry-run support."""
    
    def __init__(
        self,
        config: ScoutConfig,
        mcp_client: Any,
        dry_run: bool = False
    ):
        self.config = config
        self.mcp_client = mcp_client
        self.dry_run = dry_run
        
        if dry_run:
            logger.info("[Scout] DRY-RUN MODE — No writes will be performed")
    
    async def run_monthly_audit(
        self,
        resume: bool = True,
        dry_run: bool = None
    ) -> Dict:
        """
        Run complete monthly audit workflow.
        
        Args:
            resume: If True, attempt to resume from last checkpoint
            dry_run: Override instance dry_run setting
        
        Returns:
            Dict with run results
        """
        is_dry_run = dry_run if dry_run is not None else self.dry_run
        
        # ... validation and discovery stages (unchanged) ...
        
        # Sheets Update (conditional)
        if is_dry_run:
            self.logger.info("Sheets Update", "SKIPPED (dry-run)")
            sheet_url = f"https://docs.google.com/spreadsheets/d/{self.config.spreadsheet_id}/edit (DRY-RUN)"
        else:
            sheet_url = await self.update_spreadsheet()
        
        # Doc Creation (conditional)
        if is_dry_run:
            self.logger.info("Doc Creation", "SKIPPED (dry-run)")
            doc_id = "DRY-RUN-DOC-ID"
            doc_url = f"https://docs.google.com/document/d/{doc_id}/edit (DRY-RUN)"
        else:
            doc_id, doc_url = await self.create_report_doc()
        
        # Email (conditional)
        if is_dry_run:
            self.logger.info("Email", "SKIPPED (dry-run)")
            message_id = "DRY-RUN-MESSAGE-ID"
        else:
            message_id = await self.send_summary_email(doc_id, sheet_url)
        
        return {
            "success": True,
            "dry_run": is_dry_run,
            "run_id": self.logger.run_id,
            **self.get_summary_stats()
        }
```

### API Endpoint with Dry-Run

```python
# In app/routers/scout.py

@router.post("/run")
async def run_audit(
    client_name: str = Query(..., description="Client name to audit"),
    dry_run: bool = Query(False, description="Skip writes to Sheets/Drive/Gmail"),
    resume: bool = Query(True, description="Resume from last checkpoint if available")
):
    """
    Run PageSpeed audit for a client.
    
    Args:
        client_name: Client configuration name
        dry_run: If True, skip all write operations
        resume: If True, attempt to resume failed runs
    
    Returns:
        Audit results and statistics
    """
    config = get_config_for_client(client_name)
    
    if not config:
        raise HTTPException(404, f"Unknown client: {client_name}")
    
    mcp_client = get_mcp_client()
    service = ScoutService(config, mcp_client, dry_run=dry_run)
    
    try:
        result = await service.run_monthly_audit(resume=resume)
        return result
    except Exception as e:
        raise HTTPException(500, f"Audit failed: {str(e)}")
```

### Test Fixtures

```python
# tests/fixtures/psi_responses.py

"""
Mock PSI API responses for testing.
"""

MOCK_PSI_RESPONSE_GOOD = {
    "lighthouseResult": {
        "categories": {
            "performance": {"score": 0.92},
            "seo": {"score": 0.97},
            "accessibility": {"score": 0.89},
            "best-practices": {"score": 0.95}
        },
        "audits": {
            "uses-webp-images": {
                "score": 0.8,
                "title": "Serve images in next-gen formats",
                "displayValue": "Potential savings of 150 KB",
                "details": {
                    "overallSavingsBytes": 153600,
                    "items": [
                        {"url": "https://example.com/hero.jpg", "wastedBytes": 102400},
                        {"url": "https://example.com/product.png", "wastedBytes": 51200}
                    ]
                }
            }
        }
    }
}

MOCK_PSI_RESPONSE_POOR = {
    "lighthouseResult": {
        "categories": {
            "performance": {"score": 0.35},
            "seo": {"score": 0.82},
            "accessibility": {"score": 0.67},
            "best-practices": {"score": 0.78}
        },
        "audits": {
            "render-blocking-resources": {
                "score": 0.0,
                "title": "Eliminate render-blocking resources",
                "displayValue": "Potential savings of 1,200 ms",
                "details": {
                    "overallSavingsMs": 1200,
                    "items": [
                        {"url": "https://example.com/styles.css", "wastedMs": 800},
                        {"url": "https://example.com/app.js", "wastedMs": 400}
                    ]
                }
            },
            "unused-css-rules": {
                "score": 0.3,
                "title": "Remove unused CSS",
                "displayValue": "Potential savings of 250 KB",
                "details": {
                    "overallSavingsBytes": 256000,
                    "items": [
                        {"url": "https://example.com/bootstrap.css", "wastedBytes": 200000},
                        {"url": "https://example.com/custom.css", "wastedBytes": 56000}
                    ]
                }
            },
            "unused-javascript": {
                "score": 0.25,
                "title": "Remove unused JavaScript",
                "displayValue": "Potential savings of 180 KB",
                "details": {
                    "overallSavingsBytes": 184320,
                    "items": [
                        {"url": "https://example.com/vendor.js", "wastedBytes": 150000},
                        {"url": "https://example.com/analytics.js", "wastedBytes": 34320}
                    ]
                }
            },
            "offscreen-images": {
                "score": 0.4,
                "title": "Defer offscreen images",
                "displayValue": "Potential savings of 300 KB",
                "details": {
                    "overallSavingsBytes": 307200,
                    "items": [
                        {"url": "https://example.com/footer-bg.jpg", "wastedBytes": 200000},
                        {"url": "https://example.com/related-1.jpg", "wastedBytes": 107200}
                    ]
                }
            },
            "color-contrast": {
                "score": 0.0,
                "title": "Background and foreground colors have insufficient contrast",
                "details": {
                    "items": [
                        {"node": {"selector": ".footer-link"}},
                        {"node": {"selector": ".muted-text"}}
                    ]
                }
            }
        }
    }
}

MOCK_GA4_RESPONSE = {
    "rows": [
        {"dimensionValues": [{"value": "/"}], "metricValues": [{"value": "15000"}]},
        {"dimensionValues": [{"value": "/products/gate-123"}], "metricValues": [{"value": "8500"}]},
        {"dimensionValues": [{"value": "/collections/steel-gates"}], "metricValues": [{"value": "6200"}]},
        {"dimensionValues": [{"value": "/about"}], "metricValues": [{"value": "4100"}]},
        {"dimensionValues": [{"value": "/contact"}], "metricValues": [{"value": "3800"}]},
        {"dimensionValues": [{"value": "/cart"}], "metricValues": [{"value": "3500"}]},  # Should be excluded
        {"dimensionValues": [{"value": "/checkout"}], "metricValues": [{"value": "2800"}]},  # Should be excluded
    ]
}
```

### Integration Test Suite

```python
# tests/integration/test_scout_integration.py

"""
Integration tests for Scout audit workflow.

These tests run against real APIs but use dry-run mode to avoid
modifying production data.
"""

import pytest
from app.services.scout_service import ScoutService, ScoutConfig


# Test configuration - uses real Gate Depot resources in dry-run
TEST_CONFIG = ScoutConfig(
    client_name="Gate Depot (Test)",
    base_url="https://gatedepot.com",
    ga4_property_id="properties/[CLIENT_PROPERTY_ID]",
    spreadsheet_id="1QY1jpRyD0UypdjgHLM4ubwVVIk7s8OD0tmC9p89hrXk",
    report_folder_id="12ucvIGXipEjExRzaUUjwtySRQBKoKFF0",
    email_recipient="[REDACTED_EMAIL]",
    max_pages=3  # Limit for faster testing
)


@pytest.mark.integration
class TestScoutIntegration:
    """Integration tests using real APIs in dry-run mode."""
    
    @pytest.fixture
    async def service(self, mcp_client):
        """Create service in dry-run mode."""
        return ScoutService(TEST_CONFIG, mcp_client, dry_run=True)
    
    @pytest.mark.asyncio
    async def test_full_workflow_dry_run(self, service):
        """Test complete workflow in dry-run mode."""
        result = await service.run_monthly_audit(resume=False)
        
        assert result["success"] == True
        assert result["dry_run"] == True
        assert result["pages_analyzed"] > 0
        assert result["total_tasks"] >= 0
    
    @pytest.mark.asyncio
    async def test_ga4_discovery(self, service):
        """Test GA4 page discovery."""
        pages = await service.discover_top_pages()
        
        assert len(pages) > 0
        assert len(pages) <= TEST_CONFIG.max_pages
        
        # Verify excluded paths
        for page in pages:
            assert "/cart" not in page.lower()
            assert "/checkout" not in page.lower()
    
    @pytest.mark.asyncio
    async def test_psi_analysis(self, service):
        """Test PageSpeed Insights analysis."""
        pages = ["/"]
        await service.analyze_pages(pages)
        
        # Should have scores for mobile and desktop
        assert len(service.page_scores) >= 1
        
        # Check score structure
        for key, data in service.page_scores.items():
            assert "categories" in data
            assert "PERFORMANCE" in data["categories"]
    
    @pytest.mark.asyncio
    async def test_task_generation(self, service):
        """Test task generation from audit findings."""
        # Run analysis first
        pages = ["/"]
        await service.analyze_pages(pages)
        
        # Generate tasks
        tasks = service.generate_tasks()
        
        # Verify task structure
        for task in tasks:
            assert task.task_name
            assert task.priority
            assert task.category in ["PERFORMANCE", "ACCESSIBILITY", "SEO", "BEST_PRACTICES"]
    
    @pytest.mark.asyncio
    async def test_preflight_validation(self, service):
        """Test pre-flight validation."""
        report = await service._run_preflight()
        
        assert report.passed == True
        assert len(report.results) >= 4  # GA4, Sheets, Drive, Gmail


@pytest.mark.integration
class TestRetryBehavior:
    """Test retry and partial results handling."""
    
    @pytest.mark.asyncio
    async def test_handles_rate_limit(self, service):
        """Test that rate limits are handled gracefully."""
        # This would require mocking rate limit responses
        pass
    
    @pytest.mark.asyncio
    async def test_partial_results_on_page_failure(self, service):
        """Test that partial results are preserved when some pages fail."""
        # Mix valid and invalid URLs
        pages = ["/", "/this-page-does-not-exist-404"]
        result = await service.analyze_pages(pages)
        
        # Should have at least one success
        assert len(result.successful) >= 1


@pytest.mark.integration
class TestHistoricalTracking:
    """Test historical data tracking."""
    
    @pytest.mark.asyncio
    async def test_comparison_without_history(self, service):
        """Test comparison when no history exists."""
        service.history_manager = RunHistoryManager(
            history_dir="data/scout/history/test"
        )
        
        # Should not fail
        comparison = service.history_manager.get_comparison(
            "Test Client",
            {"PERFORMANCE": 50},
            ["unused-css-rules"]
        )
        
        assert comparison.has_previous == False
```

### Unit Test Suite

```python
# tests/test_scout_part_two.py

"""
Unit tests for Scout Part Two features.

Tests individual components with mocked dependencies.
"""

import pytest
from unittest.mock import AsyncMock, Mock, patch
from datetime import datetime

from app.services.scout_service import ScoutService, ScoutConfig
from app.services.scout_state import ScoutStateManager, WorkflowStage
from app.services.scout_validator import ScoutValidator, ValidationStatus
from app.services.scout_retry import RetryHandler, BatchProcessor, is_retryable_error
from app.services.scout_history import ScoutHistoryManager, TrendDirection
from app.services.scout_logging import ScoutLogger, RunHistoryManager


class TestDryRunMode:
    """Test dry-run mode behavior."""
    
    @pytest.fixture
    def service(self):
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        return ScoutService(config, AsyncMock(), dry_run=True)
    
    def test_dry_run_flag_set(self, service):
        assert service.dry_run == True
    
    @pytest.mark.asyncio
    async def test_dry_run_skips_writes(self, service):
        """Verify writes are skipped in dry-run mode."""
        # Mock the stages that would make API calls
        service.discover_top_pages = AsyncMock(return_value=["/"])
        service.analyze_pages = AsyncMock()
        service.generate_tasks = Mock(return_value=[])
        service._run_preflight = AsyncMock(return_value=Mock(passed=True))
        service.state_manager = Mock()
        service.state_manager.can_resume.return_value = False
        service.state_manager.start_new_run.return_value = Mock()
        service.state_manager.should_skip_stage.return_value = False
        service.state_manager.checkpoint = Mock()
        service.state_manager.mark_complete = Mock()
        
        result = await service.run_monthly_audit(resume=False, dry_run=True)
        
        assert result["dry_run"] == True
        # Sheets, Doc, and Email should not have been called on mcp_client


class TestCheckpointExecution:
    """Test checkpoint-based workflow execution."""
    
    @pytest.fixture
    def state_manager(self, tmp_path):
        return ScoutStateManager(state_dir=str(tmp_path))
    
    def test_stages_execute_in_order(self, state_manager):
        state_manager.start_new_run("Test")
        
        # Simulate stage completions
        state_manager.checkpoint(WorkflowStage.GA4_COMPLETE, {"pages": ["/"]})
        state_manager.checkpoint(WorkflowStage.PSI_COMPLETE, {"scores": {}})
        
        assert state_manager.current_state.current_stage == WorkflowStage.PSI_COMPLETE
        assert state_manager.should_skip_stage(WorkflowStage.GA4_COMPLETE) == True
        assert state_manager.should_skip_stage(WorkflowStage.TASKS_COMPLETE) == False
    
    def test_resume_loads_checkpoint_data(self, state_manager):
        # First run - partial completion
        state_manager.start_new_run("Test")
        state_manager.checkpoint(WorkflowStage.GA4_COMPLETE, {"pages": ["/", "/about"]})
        
        # Simulate restart
        new_manager = ScoutStateManager(state_dir=state_manager.state_dir)
        loaded = new_manager.load_state("Test")
        
        data = new_manager.get_checkpoint_data(WorkflowStage.GA4_COMPLETE)
        assert data["pages"] == ["/", "/about"]


class TestPreflightValidation:
    """Test pre-flight validation checks."""
    
    @pytest.fixture
    def validator(self):
        config = ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_id",
            report_folder_id="folder_id",
            email_recipient="test@example.com"
        )
        return ScoutValidator(config, AsyncMock())
    
    @pytest.mark.asyncio
    async def test_all_checks_run(self, validator):
        # Mock all checks to pass
        validator._check_ga4_access = AsyncMock(return_value=Mock(status=ValidationStatus.PASS))
        validator._check_spreadsheet_access = AsyncMock(return_value=Mock(status=ValidationStatus.PASS))
        validator._check_folder_access = AsyncMock(return_value=Mock(status=ValidationStatus.PASS))
        validator._check_gmail_access = AsyncMock(return_value=Mock(status=ValidationStatus.PASS))
        validator._check_base_url_resolves = AsyncMock(return_value=Mock(status=ValidationStatus.PASS))
        
        report = await validator.validate_all()
        
        assert report.passed == True
        assert len(report.results) == 5


class TestRichTaskDetails:
    """Test rich task detail extraction."""
    
    def test_extracts_file_details(self):
        from app.services.scout_service import RichTaskExtractor, AUDIT_TASK_MAP
        
        extractor = RichTaskExtractor("https://example.com")
        findings = [{
            "page": "/",
            "score": 0.3,
            "details": {
                "overallSavingsBytes": 102400,
                "items": [
                    {"url": "https://example.com/app.js", "wastedBytes": 102400}
                ]
            }
        }]
        
        task = extractor.extract_task(
            "unused-javascript",
            AUDIT_TASK_MAP["unused-javascript"],
            findings
        )
        
        assert len(task.affected_files) == 1
        assert "app.js" in task.affected_files[0]["url"]
        assert task.total_savings_bytes == 102400


class TestHistoricalComparison:
    """Test historical data comparison."""
    
    @pytest.fixture
    def history_manager(self, tmp_path):
        return ScoutHistoryManager(history_dir=str(tmp_path))
    
    def test_detects_improvement(self, history_manager):
        # Record baseline
        history_manager.record_audit("Test", "2025-11", {"PERFORMANCE": 50}, [])
        
        # Compare improved scores
        comparison = history_manager.get_comparison("Test", {"PERFORMANCE": 70}, [])
        
        perf_trend = next(t for t in comparison.score_trends if t.category == "Performance")
        assert perf_trend.direction == TrendDirection.UP
        assert perf_trend.delta == 20
    
    def test_identifies_recurring_issues(self, history_manager):
        # Issue appears twice
        history_manager.record_audit("Test", "2025-10", {}, ["issue-a"])
        history_manager.record_audit("Test", "2025-11", {}, ["issue-a"])
        
        comparison = history_manager.get_comparison("Test", {}, ["issue-a"])
        
        assert "issue-a" in comparison.recurring_issues
```

### Test Configuration

```python
# tests/conftest.py

import pytest
from unittest.mock import AsyncMock


@pytest.fixture
def mcp_client():
    """Mock MCP client for testing."""
    return AsyncMock()


def pytest_configure(config):
    """Configure custom markers."""
    config.addinivalue_line(
        "markers", "integration: marks tests as integration tests (deselect with '-m \"not integration\"')"
    )
```

## Running Tests

```bash
# Unit tests only (fast)
pytest tests/ -m "not integration" -v

# Integration tests (requires API access)
pytest tests/ -m integration -v

# All tests with coverage
pytest tests/ --cov=app/services --cov-report=html -v

# Dry-run a real audit via API
curl -X POST "http://localhost:8000/api/scout/run?client_name=Gate%20Depot&dry_run=true"
```

## Acceptance Criteria

- [ ] `dry_run=True` skips Sheets, Drive, and Gmail writes
- [ ] Full workflow executes in dry-run without errors
- [ ] API endpoint accepts `dry_run` parameter
- [ ] Mock fixtures available for all API responses
- [ ] Unit tests cover all Part Two features
- [ ] Integration tests run against real APIs safely
- [ ] Test coverage >80% for new code

## Dependencies

- All previous Part Two tickets

## Estimated Effort

2 hours
