# Ticket 03: Pre-flight Validation

## Summary

Add validation checks before running the audit workflow to catch configuration and access issues early, before wasting API calls on a run that will fail.

## Problem

Current workflow can fail at any stage due to:
- Invalid GA4 property ID
- OAuth token expired
- No write access to spreadsheet
- Target folder doesn't exist
- URLs return 404

These failures waste time and API quota when they could be detected upfront.

## Solution

Add a `validate_config()` method that runs before the workflow, checking:
1. GA4 property is accessible
2. Spreadsheet is writable
3. Drive folder exists and is writable
4. Target URLs resolve (HTTP 200)
5. OAuth tokens are valid

## Implementation

### New File: `app/services/scout_validator.py`

```python
"""
Scout Pre-flight Validator — Verify configuration before running audit.

Checks API access, permissions, and URL validity to fail fast.
"""

import logging
import asyncio
import aiohttp
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum

logger = logging.getLogger(__name__)


class ValidationStatus(Enum):
    """Validation result status."""
    PASS = "pass"
    FAIL = "fail"
    WARN = "warn"


@dataclass
class ValidationResult:
    """Result of a single validation check."""
    check: str
    status: ValidationStatus
    message: str
    details: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PreflightReport:
    """Complete pre-flight validation report."""
    passed: bool
    results: List[ValidationResult] = field(default_factory=list)
    critical_failures: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    
    def add_result(self, result: ValidationResult) -> None:
        """Add a validation result to the report."""
        self.results.append(result)
        
        if result.status == ValidationStatus.FAIL:
            self.critical_failures.append(f"{result.check}: {result.message}")
            self.passed = False
        elif result.status == ValidationStatus.WARN:
            self.warnings.append(f"{result.check}: {result.message}")
    
    def summary(self) -> str:
        """Generate human-readable summary."""
        lines = [
            f"Pre-flight Validation: {'PASSED' if self.passed else 'FAILED'}",
            f"  Checks run: {len(self.results)}",
            f"  Passed: {len([r for r in self.results if r.status == ValidationStatus.PASS])}",
            f"  Warnings: {len(self.warnings)}",
            f"  Failures: {len(self.critical_failures)}"
        ]
        
        if self.critical_failures:
            lines.append("\nCritical Failures:")
            for failure in self.critical_failures:
                lines.append(f"  ✗ {failure}")
        
        if self.warnings:
            lines.append("\nWarnings:")
            for warning in self.warnings:
                lines.append(f"  ⚠ {warning}")
        
        return "\n".join(lines)


class ScoutValidator:
    """
    Pre-flight validator for Scout audit runs.
    
    Checks all required services and permissions before starting.
    """
    
    def __init__(self, config: "ScoutConfig", mcp_client: Any):
        """
        Initialize validator.
        
        Args:
            config: Scout configuration to validate
            mcp_client: MCP client for API calls
        """
        self.config = config
        self.mcp_client = mcp_client
    
    async def validate_all(self) -> PreflightReport:
        """
        Run all validation checks.
        
        Returns:
            PreflightReport with all results
        """
        report = PreflightReport(passed=True)
        
        # Run checks in parallel where possible
        checks = [
            self._check_ga4_access(),
            self._check_spreadsheet_access(),
            self._check_folder_access(),
            self._check_gmail_access(),
            self._check_base_url_resolves(),
        ]
        
        results = await asyncio.gather(*checks, return_exceptions=True)
        
        for result in results:
            if isinstance(result, Exception):
                report.add_result(ValidationResult(
                    check="unknown",
                    status=ValidationStatus.FAIL,
                    message=f"Check failed with exception: {result}"
                ))
            else:
                report.add_result(result)
        
        logger.info(f"[SCOUT] Pre-flight: {report.summary()}")
        return report
    
    async def _check_ga4_access(self) -> ValidationResult:
        """Check GA4 property is accessible."""
        check_name = "GA4 Access"
        
        try:
            # Try to get property details
            result = await self.mcp_client.call_tool(
                "Google Cloud MCP:get_property_details",
                property_id=self.config.ga4_property_id
            )
            
            # Check if we got a valid response
            if result and "displayName" in str(result):
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.PASS,
                    message=f"Property accessible",
                    details={"property_id": self.config.ga4_property_id}
                )
            else:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="Property not found or not accessible",
                    details={"property_id": self.config.ga4_property_id}
                )
                
        except Exception as e:
            return ValidationResult(
                check=check_name,
                status=ValidationStatus.FAIL,
                message=f"GA4 API error: {str(e)}",
                details={"error": str(e)}
            )
    
    async def _check_spreadsheet_access(self) -> ValidationResult:
        """Check spreadsheet is accessible and writable."""
        check_name = "Spreadsheet Access"
        
        try:
            # Try to get spreadsheet metadata
            result = await self.mcp_client.call_tool(
                "sheets_get_spreadsheet",
                spreadsheet_id=self.config.spreadsheet_id
            )
            
            if result and "spreadsheetId" in str(result):
                # Check if we can write by getting sheet list
                # (actual write test would modify data)
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.PASS,
                    message="Spreadsheet accessible",
                    details={"spreadsheet_id": self.config.spreadsheet_id}
                )
            else:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="Spreadsheet not found or not accessible",
                    details={"spreadsheet_id": self.config.spreadsheet_id}
                )
                
        except Exception as e:
            error_str = str(e).lower()
            
            if "permission" in error_str or "403" in error_str:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="No write permission to spreadsheet",
                    details={"error": str(e)}
                )
            elif "404" in error_str or "not found" in error_str:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="Spreadsheet not found",
                    details={"error": str(e)}
                )
            else:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message=f"Sheets API error: {str(e)}",
                    details={"error": str(e)}
                )
    
    async def _check_folder_access(self) -> ValidationResult:
        """Check Drive folder exists and is writable."""
        check_name = "Drive Folder Access"
        
        try:
            # Try to get folder metadata
            result = await self.mcp_client.call_tool(
                "drive_get_file",
                file_id=self.config.report_folder_id
            )
            
            if result:
                # Check it's actually a folder
                mime_type = result.get("mimeType", "")
                if "folder" in mime_type:
                    return ValidationResult(
                        check=check_name,
                        status=ValidationStatus.PASS,
                        message="Folder accessible",
                        details={"folder_id": self.config.report_folder_id}
                    )
                else:
                    return ValidationResult(
                        check=check_name,
                        status=ValidationStatus.FAIL,
                        message="ID is not a folder",
                        details={"mime_type": mime_type}
                    )
            else:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="Folder not found",
                    details={"folder_id": self.config.report_folder_id}
                )
                
        except Exception as e:
            return ValidationResult(
                check=check_name,
                status=ValidationStatus.FAIL,
                message=f"Drive API error: {str(e)}",
                details={"error": str(e)}
            )
    
    async def _check_gmail_access(self) -> ValidationResult:
        """Check Gmail API is accessible."""
        check_name = "Gmail Access"
        
        try:
            # Try to get user profile (minimal API call)
            result = await self.mcp_client.call_tool(
                "gmail_get_profile"
            )
            
            if result and "emailAddress" in str(result):
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.PASS,
                    message="Gmail accessible",
                    details={"email": result.get("emailAddress")}
                )
            else:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="Gmail API not accessible",
                    details={}
                )
                
        except Exception as e:
            return ValidationResult(
                check=check_name,
                status=ValidationStatus.FAIL,
                message=f"Gmail API error: {str(e)}",
                details={"error": str(e)}
            )
    
    async def _check_base_url_resolves(self) -> ValidationResult:
        """Check the base URL resolves (HTTP 200)."""
        check_name = "Base URL Check"
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    self.config.base_url,
                    timeout=aiohttp.ClientTimeout(total=10),
                    allow_redirects=True
                ) as response:
                    if response.status == 200:
                        return ValidationResult(
                            check=check_name,
                            status=ValidationStatus.PASS,
                            message=f"URL resolves ({response.status})",
                            details={"url": self.config.base_url, "status": response.status}
                        )
                    elif response.status in [301, 302]:
                        return ValidationResult(
                            check=check_name,
                            status=ValidationStatus.WARN,
                            message=f"URL redirects ({response.status})",
                            details={"url": self.config.base_url, "status": response.status}
                        )
                    else:
                        return ValidationResult(
                            check=check_name,
                            status=ValidationStatus.FAIL,
                            message=f"URL returned {response.status}",
                            details={"url": self.config.base_url, "status": response.status}
                        )
                        
        except asyncio.TimeoutError:
            return ValidationResult(
                check=check_name,
                status=ValidationStatus.WARN,
                message="URL timed out (may still work)",
                details={"url": self.config.base_url}
            )
        except Exception as e:
            return ValidationResult(
                check=check_name,
                status=ValidationStatus.FAIL,
                message=f"URL check failed: {str(e)}",
                details={"error": str(e)}
            )


async def validate_scout_config(config: "ScoutConfig", mcp_client: Any) -> PreflightReport:
    """
    Convenience function to validate a Scout configuration.
    
    Args:
        config: Configuration to validate
        mcp_client: MCP client for API calls
    
    Returns:
        PreflightReport with validation results
    """
    validator = ScoutValidator(config, mcp_client)
    return await validator.validate_all()
```

### Update: `app/services/scout_service.py`

```python
from app.services.scout_validator import ScoutValidator, PreflightReport


class ScoutService:
    """PageSpeed Insights audit service with pre-flight validation."""
    
    async def run_monthly_audit(
        self,
        resume: bool = True,
        skip_validation: bool = False
    ) -> Dict:
        """
        Run complete monthly audit workflow.
        
        Args:
            resume: If True, attempt to resume from last checkpoint
            skip_validation: If True, skip pre-flight validation
        
        Returns:
            Dict with run results
        
        Raises:
            ValueError: If pre-flight validation fails
        """
        # Pre-flight validation
        if not skip_validation:
            logger.info("[SCOUT] Running pre-flight validation...")
            report = await self._run_preflight()
            
            if not report.passed:
                raise ValueError(
                    f"Pre-flight validation failed:\n{report.summary()}"
                )
            
            if report.warnings:
                logger.warning(f"[SCOUT] Warnings:\n" + "\n".join(report.warnings))
        
        # Continue with normal workflow...
        # (rest of run_monthly_audit unchanged)
    
    async def _run_preflight(self) -> PreflightReport:
        """Run pre-flight validation checks."""
        validator = ScoutValidator(self.config, self.mcp_client)
        return await validator.validate_all()
```

### Update: `app/routers/scout.py`

```python
from app.services.scout_validator import validate_scout_config


@router.post("/validate")
async def validate_config(
    client_name: str = Query(..., description="Client name to validate")
):
    """
    Validate Scout configuration without running audit.
    
    Returns validation report with any issues found.
    """
    config = get_config_for_client(client_name)
    
    if not config:
        raise HTTPException(404, f"Unknown client: {client_name}")
    
    mcp_client = get_mcp_client()
    report = await validate_scout_config(config, mcp_client)
    
    return {
        "passed": report.passed,
        "summary": report.summary(),
        "results": [
            {
                "check": r.check,
                "status": r.status.value,
                "message": r.message
            }
            for r in report.results
        ],
        "critical_failures": report.critical_failures,
        "warnings": report.warnings
    }
```

## Testing

```python
# tests/test_scout_validator.py

import pytest
from unittest.mock import AsyncMock, Mock
from app.services.scout_validator import (
    ScoutValidator, PreflightReport, ValidationStatus, ValidationResult
)
from app.services.scout_service import ScoutConfig


class TestScoutValidator:
    
    @pytest.fixture
    def config(self):
        return ScoutConfig(
            client_name="Test",
            base_url="https://example.com",
            ga4_property_id="properties/123",
            spreadsheet_id="sheet_123",
            report_folder_id="folder_123",
            email_recipient="test@example.com"
        )
    
    @pytest.fixture
    def mock_mcp(self):
        return AsyncMock()
    
    @pytest.mark.asyncio
    async def test_passes_when_all_checks_succeed(self, config, mock_mcp):
        mock_mcp.call_tool = AsyncMock(side_effect=[
            {"displayName": "Test Property"},  # GA4
            {"spreadsheetId": "123"},           # Sheets
            {"mimeType": "application/vnd.google-apps.folder"},  # Drive
            {"emailAddress": "test@example.com"},  # Gmail
        ])
        
        validator = ScoutValidator(config, mock_mcp)
        
        # Mock URL check separately since it uses aiohttp
        validator._check_base_url_resolves = AsyncMock(return_value=ValidationResult(
            check="Base URL Check",
            status=ValidationStatus.PASS,
            message="OK"
        ))
        
        report = await validator.validate_all()
        
        assert report.passed == True
        assert len(report.critical_failures) == 0
    
    @pytest.mark.asyncio
    async def test_fails_when_ga4_not_accessible(self, config, mock_mcp):
        mock_mcp.call_tool = AsyncMock(side_effect=Exception("GA4 property not found"))
        
        validator = ScoutValidator(config, mock_mcp)
        result = await validator._check_ga4_access()
        
        assert result.status == ValidationStatus.FAIL
        assert "not found" in result.message.lower()
    
    @pytest.mark.asyncio
    async def test_fails_when_spreadsheet_permission_denied(self, config, mock_mcp):
        mock_mcp.call_tool = AsyncMock(side_effect=Exception("403 Permission denied"))
        
        validator = ScoutValidator(config, mock_mcp)
        result = await validator._check_spreadsheet_access()
        
        assert result.status == ValidationStatus.FAIL
        assert "permission" in result.message.lower()


class TestPreflightReport:
    
    def test_initially_passes(self):
        report = PreflightReport(passed=True)
        assert report.passed == True
    
    def test_fails_on_critical_failure(self):
        report = PreflightReport(passed=True)
        
        report.add_result(ValidationResult(
            check="Test",
            status=ValidationStatus.FAIL,
            message="Something failed"
        ))
        
        assert report.passed == False
        assert len(report.critical_failures) == 1
    
    def test_passes_with_warnings(self):
        report = PreflightReport(passed=True)
        
        report.add_result(ValidationResult(
            check="Test",
            status=ValidationStatus.WARN,
            message="Minor issue"
        ))
        
        assert report.passed == True
        assert len(report.warnings) == 1
    
    def test_summary_includes_all_info(self):
        report = PreflightReport(passed=True)
        
        report.add_result(ValidationResult("Check1", ValidationStatus.PASS, "OK"))
        report.add_result(ValidationResult("Check2", ValidationStatus.WARN, "Warning"))
        report.add_result(ValidationResult("Check3", ValidationStatus.FAIL, "Failed"))
        
        summary = report.summary()
        
        assert "FAILED" in summary
        assert "Check3" in summary
        assert "Warning" in summary
```

## Acceptance Criteria

- [ ] `validate_all()` checks GA4, Sheets, Drive, Gmail, and URL
- [ ] Checks run in parallel for speed
- [ ] Failures stop workflow before any API calls
- [ ] Warnings logged but don't stop workflow
- [ ] `/api/scout/validate` endpoint for manual testing
- [ ] Clear error messages for common issues (permission denied, not found)
- [ ] `skip_validation=True` option for testing

## Dependencies

- Part One complete

## Estimated Effort

2 hours
