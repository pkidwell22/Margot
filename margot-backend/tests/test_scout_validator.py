"""
Tests for Scout Pre-flight Validation (Ticket 03)

Tests the ScoutValidator class for verifying API access before audit runs.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.scout_validator import (
    ValidationStatus, ValidationResult, PreflightReport, ScoutValidator,
    validate_scout_config
)
from app.services.scout_service import ScoutConfig


@pytest.fixture
def sample_config():
    """Create a sample ScoutConfig for testing."""
    return ScoutConfig(
        client_name="Test Client",
        base_url="https://example.com",
        ga4_property_id="123456789",
        spreadsheet_id="1ABC123",
        report_folder_id="folder123",
        email_recipient="test@example.com"
    )


@pytest.fixture
def mock_mcp_client():
    """Create a mock MCP client."""
    return AsyncMock()


class TestValidationStatus:
    """Tests for ValidationStatus enum."""

    def test_all_statuses_defined(self):
        """Verify all expected statuses are defined."""
        expected = ["pass", "fail", "warn"]
        actual = [s.value for s in ValidationStatus]
        for status in expected:
            assert status in actual

    def test_status_values(self):
        """Test specific status values."""
        assert ValidationStatus.PASS.value == "pass"
        assert ValidationStatus.FAIL.value == "fail"
        assert ValidationStatus.WARN.value == "warn"


class TestValidationResult:
    """Tests for ValidationResult dataclass."""

    def test_default_values(self):
        """Test default values for ValidationResult."""
        result = ValidationResult(
            check="Test Check",
            status=ValidationStatus.PASS,
            message="Test passed"
        )
        assert result.details == {}

    def test_with_details(self):
        """Test ValidationResult with details."""
        result = ValidationResult(
            check="GA4 Access",
            status=ValidationStatus.FAIL,
            message="Property not found",
            details={"property_id": "123456", "error": "404"}
        )
        assert result.check == "GA4 Access"
        assert result.status == ValidationStatus.FAIL
        assert result.details["property_id"] == "123456"


class TestPreflightReport:
    """Tests for PreflightReport dataclass."""

    def test_initial_state(self):
        """Test initial state of PreflightReport."""
        report = PreflightReport(passed=True)
        assert report.passed == True
        assert report.results == []
        assert report.critical_failures == []
        assert report.warnings == []

    def test_add_pass_result(self):
        """Test adding a passing result."""
        report = PreflightReport(passed=True)
        result = ValidationResult(
            check="Test",
            status=ValidationStatus.PASS,
            message="OK"
        )
        report.add_result(result)

        assert len(report.results) == 1
        assert report.passed == True
        assert len(report.critical_failures) == 0

    def test_add_fail_result_sets_passed_false(self):
        """Test that adding a failing result sets passed to False."""
        report = PreflightReport(passed=True)
        result = ValidationResult(
            check="GA4 Access",
            status=ValidationStatus.FAIL,
            message="Property not accessible"
        )
        report.add_result(result)

        assert report.passed == False
        assert len(report.critical_failures) == 1
        assert "GA4 Access" in report.critical_failures[0]

    def test_add_warn_result_keeps_passed_true(self):
        """Test that adding a warning keeps passed as True."""
        report = PreflightReport(passed=True)
        result = ValidationResult(
            check="URL Check",
            status=ValidationStatus.WARN,
            message="URL returned 403"
        )
        report.add_result(result)

        assert report.passed == True
        assert len(report.warnings) == 1
        assert "URL Check" in report.warnings[0]

    def test_summary_passed(self):
        """Test summary output for passed validation."""
        report = PreflightReport(passed=True)
        report.add_result(ValidationResult(
            check="Test1", status=ValidationStatus.PASS, message="OK"
        ))
        report.add_result(ValidationResult(
            check="Test2", status=ValidationStatus.PASS, message="OK"
        ))

        summary = report.summary()
        assert "PASSED" in summary
        assert "Checks run: 2" in summary
        assert "Passed: 2" in summary

    def test_summary_failed(self):
        """Test summary output for failed validation."""
        report = PreflightReport(passed=True)
        report.add_result(ValidationResult(
            check="GA4", status=ValidationStatus.FAIL, message="No access"
        ))

        summary = report.summary()
        assert "FAILED" in summary
        assert "Failures: 1" in summary
        assert "Critical Failures:" in summary

    def test_summary_with_warnings(self):
        """Test summary output with warnings."""
        report = PreflightReport(passed=True)
        report.add_result(ValidationResult(
            check="URL", status=ValidationStatus.WARN, message="Timeout"
        ))

        summary = report.summary()
        assert "PASSED" in summary
        assert "Warnings: 1" in summary
        assert "Warnings:" in summary


class TestScoutValidator:
    """Tests for ScoutValidator class."""

    @pytest.mark.asyncio
    async def test_validate_all_runs_all_checks(self, sample_config, mock_mcp_client):
        """Test that validate_all runs all checks."""
        # Mock all tool calls to succeed
        mock_mcp_client.call_tool = AsyncMock(return_value={
            "displayName": "Test Property",
            "spreadsheetId": "123",
            "mimeType": "application/vnd.google-apps.folder",
            "emailAddress": "test@example.com"
        })

        validator = ScoutValidator(sample_config, mock_mcp_client)

        with patch('aiohttp.ClientSession') as mock_session:
            mock_response = AsyncMock()
            mock_response.status = 200
            mock_response.__aenter__ = AsyncMock(return_value=mock_response)
            mock_response.__aexit__ = AsyncMock(return_value=None)

            mock_cm = AsyncMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_response)
            mock_cm.__aexit__ = AsyncMock(return_value=None)

            mock_session_instance = MagicMock()
            mock_session_instance.get = MagicMock(return_value=mock_cm)
            mock_session_instance.__aenter__ = AsyncMock(return_value=mock_session_instance)
            mock_session_instance.__aexit__ = AsyncMock(return_value=None)
            mock_session.return_value = mock_session_instance

            report = await validator.validate_all()

        # Should have 5 checks (GA4, Spreadsheet, Folder, Gmail, URL)
        assert len(report.results) == 5

    @pytest.mark.asyncio
    async def test_check_ga4_access_success(self, sample_config, mock_mcp_client):
        """Test GA4 access check success."""
        mock_mcp_client.call_tool = AsyncMock(return_value={
            "displayName": "Test Property",
            "name": "properties/123456789"
        })

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_ga4_access()

        assert result.status == ValidationStatus.PASS
        assert result.check == "GA4 Access"
        mock_mcp_client.call_tool.assert_called_once_with(
            "get_property_details",
            property_id=sample_config.ga4_property_id
        )

    @pytest.mark.asyncio
    async def test_check_ga4_access_not_found(self, sample_config, mock_mcp_client):
        """Test GA4 access check when property not found."""
        mock_mcp_client.call_tool = AsyncMock(return_value={})

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_ga4_access()

        assert result.status == ValidationStatus.FAIL
        assert "not found" in result.message.lower() or "not accessible" in result.message.lower()

    @pytest.mark.asyncio
    async def test_check_ga4_access_permission_denied(self, sample_config, mock_mcp_client):
        """Test GA4 access check with permission denied."""
        mock_mcp_client.call_tool = AsyncMock(
            side_effect=Exception("403 Permission denied")
        )

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_ga4_access()

        assert result.status == ValidationStatus.FAIL
        assert "permission" in result.message.lower()

    @pytest.mark.asyncio
    async def test_check_spreadsheet_access_success(self, sample_config, mock_mcp_client):
        """Test spreadsheet access check success."""
        mock_mcp_client.call_tool = AsyncMock(return_value={
            "spreadsheetId": "1ABC123",
            "sheets": [{"properties": {"title": "Sheet1"}}]
        })

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_spreadsheet_access()

        assert result.status == ValidationStatus.PASS
        assert result.check == "Spreadsheet Access"

    @pytest.mark.asyncio
    async def test_check_spreadsheet_access_not_found(self, sample_config, mock_mcp_client):
        """Test spreadsheet access check when not found."""
        mock_mcp_client.call_tool = AsyncMock(
            side_effect=Exception("404 Spreadsheet not found")
        )

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_spreadsheet_access()

        assert result.status == ValidationStatus.FAIL
        assert "not found" in result.message.lower()

    @pytest.mark.asyncio
    async def test_check_folder_access_success(self, sample_config, mock_mcp_client):
        """Test folder access check success."""
        mock_mcp_client.call_tool = AsyncMock(return_value={
            "id": "folder123",
            "mimeType": "application/vnd.google-apps.folder",
            "name": "Reports"
        })

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_folder_access()

        assert result.status == ValidationStatus.PASS
        assert result.check == "Drive Folder Access"

    @pytest.mark.asyncio
    async def test_check_folder_access_not_a_folder(self, sample_config, mock_mcp_client):
        """Test folder access check when ID is not a folder."""
        mock_mcp_client.call_tool = AsyncMock(return_value={
            "id": "file123",
            "mimeType": "application/pdf",
            "name": "Document.pdf"
        })

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_folder_access()

        assert result.status == ValidationStatus.FAIL
        assert "not a folder" in result.message.lower()

    @pytest.mark.asyncio
    async def test_check_gmail_access_success(self, sample_config, mock_mcp_client):
        """Test Gmail access check success."""
        mock_mcp_client.call_tool = AsyncMock(return_value={
            "emailAddress": "user@example.com",
            "messagesTotal": 1000
        })

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_gmail_access()

        assert result.status == ValidationStatus.PASS
        assert result.check == "Gmail Access"
        assert result.details.get("email") == "user@example.com"

    @pytest.mark.asyncio
    async def test_check_gmail_access_token_expired(self, sample_config, mock_mcp_client):
        """Test Gmail access check with expired token."""
        mock_mcp_client.call_tool = AsyncMock(
            side_effect=Exception("401 OAuth token expired")
        )

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_gmail_access()

        assert result.status == ValidationStatus.FAIL
        assert "token" in result.message.lower() or "oauth" in result.message.lower()

    @pytest.mark.asyncio
    async def test_check_base_url_resolves_success(self, sample_config):
        """Test URL check success."""
        validator = ScoutValidator(sample_config, AsyncMock())

        with patch('aiohttp.ClientSession') as mock_session:
            mock_response = AsyncMock()
            mock_response.status = 200

            mock_cm = MagicMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_response)
            mock_cm.__aexit__ = AsyncMock(return_value=None)

            mock_session_instance = MagicMock()
            mock_session_instance.get = MagicMock(return_value=mock_cm)
            mock_session_instance.__aenter__ = AsyncMock(return_value=mock_session_instance)
            mock_session_instance.__aexit__ = AsyncMock(return_value=None)
            mock_session.return_value = mock_session_instance

            result = await validator._check_base_url_resolves()

        assert result.status == ValidationStatus.PASS
        assert "200" in result.message

    @pytest.mark.asyncio
    async def test_check_base_url_resolves_redirect(self, sample_config):
        """Test URL check with redirect."""
        validator = ScoutValidator(sample_config, AsyncMock())

        with patch('aiohttp.ClientSession') as mock_session:
            mock_response = AsyncMock()
            mock_response.status = 301

            mock_cm = MagicMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_response)
            mock_cm.__aexit__ = AsyncMock(return_value=None)

            mock_session_instance = MagicMock()
            mock_session_instance.get = MagicMock(return_value=mock_cm)
            mock_session_instance.__aenter__ = AsyncMock(return_value=mock_session_instance)
            mock_session_instance.__aexit__ = AsyncMock(return_value=None)
            mock_session.return_value = mock_session_instance

            result = await validator._check_base_url_resolves()

        assert result.status == ValidationStatus.WARN
        assert "redirect" in result.message.lower()

    @pytest.mark.asyncio
    async def test_check_base_url_resolves_403(self, sample_config):
        """Test URL check with 403 (may block bots)."""
        validator = ScoutValidator(sample_config, AsyncMock())

        with patch('aiohttp.ClientSession') as mock_session:
            mock_response = AsyncMock()
            mock_response.status = 403

            mock_cm = MagicMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_response)
            mock_cm.__aexit__ = AsyncMock(return_value=None)

            mock_session_instance = MagicMock()
            mock_session_instance.get = MagicMock(return_value=mock_cm)
            mock_session_instance.__aenter__ = AsyncMock(return_value=mock_session_instance)
            mock_session_instance.__aexit__ = AsyncMock(return_value=None)
            mock_session.return_value = mock_session_instance

            result = await validator._check_base_url_resolves()

        assert result.status == ValidationStatus.WARN
        assert "403" in result.message

    @pytest.mark.asyncio
    async def test_check_base_url_resolves_500(self, sample_config):
        """Test URL check with server error."""
        validator = ScoutValidator(sample_config, AsyncMock())

        with patch('aiohttp.ClientSession') as mock_session:
            mock_response = AsyncMock()
            mock_response.status = 500

            mock_cm = MagicMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_response)
            mock_cm.__aexit__ = AsyncMock(return_value=None)

            mock_session_instance = MagicMock()
            mock_session_instance.get = MagicMock(return_value=mock_cm)
            mock_session_instance.__aenter__ = AsyncMock(return_value=mock_session_instance)
            mock_session_instance.__aexit__ = AsyncMock(return_value=None)
            mock_session.return_value = mock_session_instance

            result = await validator._check_base_url_resolves()

        assert result.status == ValidationStatus.FAIL
        assert "500" in result.message

    @pytest.mark.asyncio
    async def test_check_base_url_resolves_timeout(self, sample_config):
        """Test URL check with timeout."""
        import asyncio
        validator = ScoutValidator(sample_config, AsyncMock())

        with patch('aiohttp.ClientSession') as mock_session:
            mock_session_instance = MagicMock()
            mock_session_instance.get = MagicMock(
                side_effect=asyncio.TimeoutError()
            )
            mock_session_instance.__aenter__ = AsyncMock(return_value=mock_session_instance)
            mock_session_instance.__aexit__ = AsyncMock(return_value=None)
            mock_session.return_value = mock_session_instance

            result = await validator._check_base_url_resolves()

        assert result.status == ValidationStatus.WARN
        assert "timed out" in result.message.lower()


class TestValidateScoutConfig:
    """Tests for validate_scout_config convenience function."""

    @pytest.mark.asyncio
    async def test_validate_scout_config_returns_report(self, sample_config, mock_mcp_client):
        """Test that validate_scout_config returns a PreflightReport."""
        mock_mcp_client.call_tool = AsyncMock(return_value={
            "displayName": "Test",
            "spreadsheetId": "123",
            "mimeType": "application/vnd.google-apps.folder",
            "emailAddress": "test@example.com"
        })

        with patch('aiohttp.ClientSession') as mock_session:
            mock_response = AsyncMock()
            mock_response.status = 200

            mock_cm = MagicMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_response)
            mock_cm.__aexit__ = AsyncMock(return_value=None)

            mock_session_instance = MagicMock()
            mock_session_instance.get = MagicMock(return_value=mock_cm)
            mock_session_instance.__aenter__ = AsyncMock(return_value=mock_session_instance)
            mock_session_instance.__aexit__ = AsyncMock(return_value=None)
            mock_session.return_value = mock_session_instance

            report = await validate_scout_config(sample_config, mock_mcp_client)

        assert isinstance(report, PreflightReport)
        assert len(report.results) == 5


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    @pytest.mark.asyncio
    async def test_exception_in_check_becomes_fail_result(self, sample_config, mock_mcp_client):
        """Test that exceptions in checks become FAIL results."""
        # Make GA4 check raise an unexpected exception
        mock_mcp_client.call_tool = AsyncMock(
            side_effect=Exception("Unexpected error")
        )

        validator = ScoutValidator(sample_config, mock_mcp_client)
        result = await validator._check_ga4_access()

        assert result.status == ValidationStatus.FAIL
        assert "error" in result.message.lower()

    @pytest.mark.asyncio
    async def test_multiple_failures_all_recorded(self, sample_config, mock_mcp_client):
        """Test that multiple failures are all recorded in report."""
        # All API calls fail
        mock_mcp_client.call_tool = AsyncMock(
            side_effect=Exception("All services down")
        )

        validator = ScoutValidator(sample_config, mock_mcp_client)

        with patch('aiohttp.ClientSession') as mock_session:
            mock_session_instance = MagicMock()
            mock_session_instance.get = MagicMock(
                side_effect=Exception("Connection error")
            )
            mock_session_instance.__aenter__ = AsyncMock(return_value=mock_session_instance)
            mock_session_instance.__aexit__ = AsyncMock(return_value=None)
            mock_session.return_value = mock_session_instance

            report = await validator.validate_all()

        assert report.passed == False
        # At least 4 failures (GA4, Sheets, Folder, Gmail) - URL might be different
        assert len(report.critical_failures) >= 4

    @pytest.mark.asyncio
    async def test_partial_success(self, sample_config, mock_mcp_client):
        """Test report with mix of pass/fail/warn results."""
        call_count = 0

        async def mixed_responses(tool_name, **kwargs):
            nonlocal call_count
            call_count += 1
            if tool_name == "get_property_details":
                return {"displayName": "OK"}
            elif tool_name == "sheets_get_spreadsheet":
                raise Exception("404 Not found")
            elif tool_name == "google_drive_get_file":
                return {"mimeType": "application/vnd.google-apps.folder"}
            elif tool_name == "gmail_get_profile":
                return {"emailAddress": "test@example.com"}
            return {}

        mock_mcp_client.call_tool = AsyncMock(side_effect=mixed_responses)

        validator = ScoutValidator(sample_config, mock_mcp_client)

        with patch('aiohttp.ClientSession') as mock_session:
            mock_response = AsyncMock()
            mock_response.status = 403  # Will be a warning

            mock_cm = MagicMock()
            mock_cm.__aenter__ = AsyncMock(return_value=mock_response)
            mock_cm.__aexit__ = AsyncMock(return_value=None)

            mock_session_instance = MagicMock()
            mock_session_instance.get = MagicMock(return_value=mock_cm)
            mock_session_instance.__aenter__ = AsyncMock(return_value=mock_session_instance)
            mock_session_instance.__aexit__ = AsyncMock(return_value=None)
            mock_session.return_value = mock_session_instance

            report = await validator.validate_all()

        # Should have failed (due to spreadsheet failure)
        assert report.passed == False

        # Count results by status
        passes = len([r for r in report.results if r.status == ValidationStatus.PASS])
        fails = len([r for r in report.results if r.status == ValidationStatus.FAIL])
        warns = len([r for r in report.results if r.status == ValidationStatus.WARN])

        assert passes >= 2  # GA4 and Gmail/Folder should pass
        assert fails >= 1   # Spreadsheet should fail
        assert warns >= 1   # URL should warn (403)
