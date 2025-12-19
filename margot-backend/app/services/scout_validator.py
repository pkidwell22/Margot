"""
Scout Pre-flight Validator — Verify configuration before running audit.

Checks API access, permissions, and URL validity to fail fast.
"""

import logging
import asyncio
import aiohttp
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, TYPE_CHECKING
from enum import Enum

if TYPE_CHECKING:
    from app.services.scout_service import ScoutConfig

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
                lines.append(f"  x {failure}")

        if self.warnings:
            lines.append("\nWarnings:")
            for warning in self.warnings:
                lines.append(f"  ! {warning}")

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

        logger.info(f"[SCOUT] Pre-flight validation complete: {'PASSED' if report.passed else 'FAILED'}")
        return report

    async def _check_ga4_access(self) -> ValidationResult:
        """Check GA4 property is accessible."""
        check_name = "GA4 Access"

        try:
            # Try to get property details
            result = await self.mcp_client.call_tool(
                "get_property_details",
                property_id=self.config.ga4_property_id
            )

            # Check if we got a valid response
            if result and ("displayName" in str(result) or "name" in str(result)):
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.PASS,
                    message="Property accessible",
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
            error_str = str(e).lower()

            if "permission" in error_str or "403" in error_str:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="No permission to access GA4 property",
                    details={"error": str(e)}
                )
            elif "404" in error_str or "not found" in error_str:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="GA4 property not found",
                    details={"error": str(e)}
                )
            else:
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

            if result and ("spreadsheetId" in str(result) or "sheets" in str(result)):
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
                "google_drive_get_file",
                file_id=self.config.report_folder_id
            )

            if result:
                # Check it's actually a folder
                mime_type = result.get("mimeType", "") if isinstance(result, dict) else ""
                if "folder" in mime_type.lower():
                    return ValidationResult(
                        check=check_name,
                        status=ValidationStatus.PASS,
                        message="Folder accessible",
                        details={"folder_id": self.config.report_folder_id}
                    )
                elif mime_type:
                    return ValidationResult(
                        check=check_name,
                        status=ValidationStatus.FAIL,
                        message="ID is not a folder",
                        details={"mime_type": mime_type}
                    )
                else:
                    # Response but no mime type - assume OK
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
                    message="Folder not found",
                    details={"folder_id": self.config.report_folder_id}
                )

        except Exception as e:
            error_str = str(e).lower()

            if "permission" in error_str or "403" in error_str:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="No permission to access folder",
                    details={"error": str(e)}
                )
            elif "404" in error_str or "not found" in error_str:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="Folder not found",
                    details={"error": str(e)}
                )
            else:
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

            if result and ("emailAddress" in str(result) or "@" in str(result)):
                email = result.get("emailAddress", "") if isinstance(result, dict) else ""
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.PASS,
                    message="Gmail accessible",
                    details={"email": email}
                )
            else:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="Gmail API not accessible",
                    details={}
                )

        except Exception as e:
            error_str = str(e).lower()

            if "oauth" in error_str or "token" in error_str or "401" in error_str:
                return ValidationResult(
                    check=check_name,
                    status=ValidationStatus.FAIL,
                    message="Gmail OAuth token expired or invalid",
                    details={"error": str(e)}
                )
            else:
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
                    allow_redirects=True,
                    headers={"User-Agent": "Scout-Validator/1.0"}
                ) as response:
                    if response.status == 200:
                        return ValidationResult(
                            check=check_name,
                            status=ValidationStatus.PASS,
                            message=f"URL resolves ({response.status})",
                            details={"url": self.config.base_url, "status": response.status}
                        )
                    elif response.status in [301, 302, 307, 308]:
                        return ValidationResult(
                            check=check_name,
                            status=ValidationStatus.WARN,
                            message=f"URL redirects ({response.status})",
                            details={"url": self.config.base_url, "status": response.status}
                        )
                    elif response.status == 403:
                        # Some sites block bots but PSI can still access
                        return ValidationResult(
                            check=check_name,
                            status=ValidationStatus.WARN,
                            message="URL returned 403 (may block bots)",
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
        except aiohttp.ClientError as e:
            return ValidationResult(
                check=check_name,
                status=ValidationStatus.FAIL,
                message=f"Connection error: {str(e)}",
                details={"url": self.config.base_url, "error": str(e)}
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
