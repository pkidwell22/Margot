"""Tests for DCR-003: Direct runtime marketing tools.

Tests that each marketing tool handler:
1. Calls get_credential_provider and gets credentials
2. Returns the correct {"success": bool, "content": "<JSON string>"} shape
3. Handles errors gracefully
"""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.google_cloud.marketing_tools import (
    _calculate_metric_totals,
    find_ga4_property,
    find_gmc_account,
    find_gsc_site,
    get_account_summaries,
    get_ga4_top_pages,
    gmc_accounts_get,
    gmc_accounts_issues_list,
    gmc_accounts_list,
    gmc_products_get,
    gmc_products_list,
    gsc_search_analytics_query,
    gsc_sitemaps_list,
    list_gsc_sites,
    query_gsc_analytics,
    register_marketing_tools,
    run_ga4_report,
    summary,
)
from app.services.google_cloud.runtime import DirectGoogleRuntime


# --- Helpers ---


def _mock_creds():
    """Return a mock Credentials object."""
    creds = MagicMock()
    creds.valid = True
    return creds


@pytest.fixture
def mock_credential_provider():
    """Patch the credential provider to return mock credentials."""
    with patch(
        "app.services.google_cloud.marketing_tools.get_credential_provider"
    ) as mock:
        provider = MagicMock()
        provider.get_credentials = AsyncMock(return_value=_mock_creds())
        mock.return_value = provider
        yield mock


# --- Response shape tests ---


class TestResponseShape:
    """All marketing tools must return {"success": bool, "content": str}."""

    def _assert_valid_response(self, result: dict):
        assert "success" in result
        assert "content" in result
        assert isinstance(result["content"], str)
        # Content must be valid JSON
        parsed = json.loads(result["content"])
        assert isinstance(parsed, dict)

    @patch("app.services.google_cloud.marketing_tools.build")
    def test_get_account_summaries(self, mock_build, mock_credential_provider):
        mock_admin = MagicMock()
        mock_admin.accountSummaries().list().execute.return_value = {
            "accountSummaries": [
                {
                    "account": "accounts/123",
                    "displayName": "Test Account",
                    "propertySummaries": [
                        {
                            "property": "properties/456",
                            "displayName": "Test Property",
                        }
                    ],
                }
            ]
        }
        mock_build.return_value = mock_admin

        result = asyncio.get_event_loop().run_until_complete(
            get_account_summaries({}, "user1")
        )

        self._assert_valid_response(result)
        assert result["success"] is True
        parsed = json.loads(result["content"])
        assert parsed["total_accounts"] == 1
        assert parsed["total_properties"] == 1

    @patch("app.services.google_cloud.marketing_tools.build")
    def test_run_ga4_report(self, mock_build, mock_credential_provider):
        mock_analytics = MagicMock()
        mock_analytics.properties().runReport().execute.return_value = {
            "rows": [
                {
                    "dimensionValues": [{"value": "/page1"}],
                    "metricValues": [{"value": "100"}],
                }
            ],
            "metricHeaders": [{"name": "sessions"}],
        }
        mock_build.return_value = mock_analytics

        result = asyncio.get_event_loop().run_until_complete(
            run_ga4_report(
                {
                    "property_id": "123",
                    "start_date": "2024-01-01",
                    "end_date": "2024-01-31",
                    "dimensions": ["pagePath"],
                    "metrics": ["sessions"],
                },
                "user1",
            )
        )

        self._assert_valid_response(result)
        assert result["success"] is True

    @patch("app.services.google_cloud.marketing_tools.build")
    def test_list_gsc_sites(self, mock_build, mock_credential_provider):
        mock_sc = MagicMock()
        mock_sc.sites().list().execute.return_value = {
            "siteEntry": [{"siteUrl": "https://example.com"}]
        }
        mock_build.return_value = mock_sc

        result = asyncio.get_event_loop().run_until_complete(
            list_gsc_sites({}, "user1")
        )

        self._assert_valid_response(result)
        assert result["success"] is True

    @patch("app.services.google_cloud.marketing_tools.build")
    def test_gmc_accounts_list(self, mock_build, mock_credential_provider):
        mock_shopping = MagicMock()
        mock_shopping.accounts().list().execute.return_value = {
            "resources": [{"id": "123", "name": "Test Account"}]
        }
        mock_build.return_value = mock_shopping

        result = asyncio.get_event_loop().run_until_complete(
            gmc_accounts_list({}, "user1")
        )

        self._assert_valid_response(result)
        assert result["success"] is True

    def test_gmc_accounts_issues_list_returns_not_implemented(
        self, mock_credential_provider
    ):
        result = asyncio.get_event_loop().run_until_complete(
            gmc_accounts_issues_list({}, "user1")
        )

        self._assert_valid_response(result)
        parsed = json.loads(result["content"])
        assert parsed["success"] is False
        assert "not yet implemented" in parsed["error"]


# --- Error handling ---


class TestErrorHandling:
    def test_credential_failure_returns_error(self):
        from app.services.google_cloud.connection_manager import GoogleAuthError

        with patch(
            "app.services.google_cloud.marketing_tools.get_credential_provider"
        ) as mock:
            provider = MagicMock()
            provider.get_credentials = AsyncMock(
                side_effect=GoogleAuthError(
                    "Token expired",
                    connection_id="conn1",
                    error_type="refresh_failed",
                )
            )
            mock.return_value = provider

            result = asyncio.get_event_loop().run_until_complete(
                get_account_summaries({}, "user1")
            )

            assert result["success"] is False
            parsed = json.loads(result["content"])
            assert parsed["auth_required"] is True
            assert parsed["error_type"] == "refresh_failed"

    @patch("app.services.google_cloud.marketing_tools.build")
    def test_api_error_returns_error(self, mock_build, mock_credential_provider=None):
        # Patch credential provider separately since it's not a fixture param
        with patch(
            "app.services.google_cloud.marketing_tools.get_credential_provider"
        ) as mock_cp:
            provider = MagicMock()
            provider.get_credentials = AsyncMock(return_value=_mock_creds())
            mock_cp.return_value = provider

            mock_build.side_effect = Exception("API quota exceeded")

            result = asyncio.get_event_loop().run_until_complete(
                get_account_summaries({}, "user1")
            )

            assert result["success"] is False
            parsed = json.loads(result["content"])
            assert "API quota exceeded" in parsed["error"]


# --- Registration ---


class TestRegistration:
    def test_registers_all_36_marketing_tools(self):
        rt = DirectGoogleRuntime()
        register_marketing_tools(rt)
        assert len(rt.registered_tools) == 36

    def test_registered_tool_names(self):
        rt = DirectGoogleRuntime()
        register_marketing_tools(rt)

        expected = {
            # GA4 (23)
            "get_account_summaries",
            "get_property_details",
            "find_ga4_property",
            "list_data_streams",
            "get_data_stream",
            "list_google_ads_links",
            "find_google_ads_link",
            "get_custom_dimensions_and_metrics",
            "list_custom_dimensions",
            "list_custom_metrics",
            "get_custom_dimension",
            "get_custom_metric",
            "list_conversion_events",
            "get_conversion_event",
            "list_key_events",
            "get_key_event",
            "list_measurement_protocol_secrets",
            "get_measurement_protocol_secret",
            "run_ga4_report",
            "run_report",
            "run_realtime_report",
            "list_ga4_properties",
            "get_ga4_top_pages",
            # GSC (6)
            "query_gsc_analytics",
            "list_gsc_sites",
            "get_gsc_top_queries",
            "gsc_search_analytics_query",
            "gsc_sitemaps_list",
            "find_gsc_site",
            # GMC (6)
            "gmc_accounts_list",
            "gmc_accounts_get",
            "gmc_accounts_issues_list",
            "gmc_products_list",
            "gmc_products_get",
            "find_gmc_account",
            # Helper (1)
            "summary",
        }
        assert rt.registered_tools == expected


# --- _calculate_metric_totals ---


class TestMetricTotals:
    def test_calculates_totals(self):
        response = {
            "rows": [
                {"metricValues": [{"value": "10"}, {"value": "5.5"}]},
                {"metricValues": [{"value": "20"}, {"value": "3.5"}]},
            ],
            "metricHeaders": [{"name": "sessions"}, {"name": "bounceRate"}],
        }
        totals = _calculate_metric_totals(response)
        assert totals == {"sessions": 30.0, "bounceRate": 9.0}

    def test_empty_rows(self):
        response = {"rows": [], "metricHeaders": [{"name": "sessions"}]}
        totals = _calculate_metric_totals(response)
        assert totals == {}
