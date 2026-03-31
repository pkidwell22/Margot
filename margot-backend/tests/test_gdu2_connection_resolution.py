"""Google connection routing contract tests (GDU2-002, GCLR-002).

Tests the TOOL_CONNECTION_TYPE mapping correctness, schema↔routing parity,
prefix-based routing rules, per-type resolution behavior, and the
is_default limitation documentation.
"""

import pytest
from app.services.google_cloud.credential_provider import TOOL_CONNECTION_TYPE


# ---------------------------------------------------------------------------
# TOOL_CONNECTION_TYPE mapping correctness
# ---------------------------------------------------------------------------


class TestToolConnectionTypeMapping:
    """Verify tool-to-connection-type mapping is complete and correct."""

    def test_all_tools_mapped(self):
        """Every tool should have a connection type mapping."""
        assert len(TOOL_CONNECTION_TYPE) >= 105

    def test_pagespeed_maps_to_marketing(self):
        """PageSpeed tools should be marketing, not productivity."""
        assert TOOL_CONNECTION_TYPE["pagespeed_run_analysis"] == "marketing"
        assert TOOL_CONNECTION_TYPE["pagespeed_compare_mobile_desktop"] == "marketing"

    def test_ga4_maps_to_marketing(self):
        assert TOOL_CONNECTION_TYPE["run_ga4_report"] == "marketing"
        assert TOOL_CONNECTION_TYPE["run_report"] == "marketing"
        assert TOOL_CONNECTION_TYPE["run_realtime_report"] == "marketing"

    def test_gsc_maps_to_marketing(self):
        assert TOOL_CONNECTION_TYPE["gsc_search_analytics_query"] == "marketing"
        assert TOOL_CONNECTION_TYPE["list_gsc_sites"] == "marketing"

    def test_gmc_maps_to_marketing(self):
        assert TOOL_CONNECTION_TYPE["gmc_products_list"] == "marketing"
        assert TOOL_CONNECTION_TYPE["gmc_accounts_list"] == "marketing"

    def test_gmail_maps_to_productivity(self):
        assert TOOL_CONNECTION_TYPE["gmail_send_message"] == "productivity"
        assert TOOL_CONNECTION_TYPE["gmail_search_messages"] == "productivity"

    def test_drive_maps_to_productivity(self):
        assert TOOL_CONNECTION_TYPE["drive_search_files"] == "productivity"
        assert TOOL_CONNECTION_TYPE["drive_upload_file"] == "productivity"

    def test_docs_maps_to_productivity(self):
        assert TOOL_CONNECTION_TYPE["docs_get_document_structure"] == "productivity"
        assert TOOL_CONNECTION_TYPE["docs_edit_block"] == "productivity"
        assert TOOL_CONNECTION_TYPE["docs_create_document"] == "productivity"
        assert (
            TOOL_CONNECTION_TYPE["docs_insert_section_after_heading"] == "productivity"
        )
        assert TOOL_CONNECTION_TYPE["docs_replace_section_by_heading"] == "productivity"

    def test_docs_formatting_maps_to_productivity(self):
        assert TOOL_CONNECTION_TYPE["docs_format_text"] == "productivity"
        assert TOOL_CONNECTION_TYPE["docs_format_paragraph"] == "productivity"
        assert TOOL_CONNECTION_TYPE["docs_apply_list"] == "productivity"

    def test_slides_maps_to_productivity(self):
        assert (
            TOOL_CONNECTION_TYPE["slides_get_presentation_structure"] == "productivity"
        )
        assert TOOL_CONNECTION_TYPE["slides_edit_shape_text"] == "productivity"

    def test_sheets_maps_to_productivity(self):
        assert TOOL_CONNECTION_TYPE["sheets_get_values"] == "productivity"
        assert TOOL_CONNECTION_TYPE["sheets_find_rows"] == "productivity"
        assert TOOL_CONNECTION_TYPE["sheets_update_cell_by_lookup"] == "productivity"

    def test_calendar_maps_to_productivity(self):
        assert TOOL_CONNECTION_TYPE["gcal_list_events"] == "productivity"
        assert TOOL_CONNECTION_TYPE["gcal_create_event"] == "productivity"

    def test_summary_maps_to_marketing(self):
        assert TOOL_CONNECTION_TYPE["summary"] == "marketing"

    def test_marketing_count(self):
        marketing = [k for k, v in TOOL_CONNECTION_TYPE.items() if v == "marketing"]
        assert len(marketing) == 38

    def test_productivity_count(self):
        productivity = [
            k for k, v in TOOL_CONNECTION_TYPE.items() if v == "productivity"
        ]
        assert len(productivity) == 70

    def test_only_marketing_and_productivity_types(self):
        types = set(TOOL_CONNECTION_TYPE.values())
        assert types == {"marketing", "productivity"}


# ---------------------------------------------------------------------------
# Schema ↔ routing parity (GCLR-002)
# ---------------------------------------------------------------------------


class TestSchemaRoutingParity:
    """Every tool in tool_schemas.py must have a TOOL_CONNECTION_TYPE entry."""

    def test_tool_schemas_parity(self):
        from app.services.google_cloud.tool_schemas import TOOLS

        schema_names = {t["name"] for t in TOOLS}
        mapping_names = set(TOOL_CONNECTION_TYPE.keys())

        missing = schema_names - mapping_names
        extra = mapping_names - schema_names

        assert not missing, f"Tools in schemas but not in routing map: {missing}"
        assert not extra, f"Tools in routing map but not in schemas: {extra}"


# ---------------------------------------------------------------------------
# Prefix-based routing rules (GCLR-002)
# ---------------------------------------------------------------------------


class TestPrefixRoutingRules:
    """Verify that tool name prefixes consistently map to expected types."""

    @pytest.mark.parametrize(
        "prefix,expected",
        [
            ("gmail_", "productivity"),
            ("drive_", "productivity"),
            ("sheets_", "productivity"),
            ("docs_", "productivity"),
            ("slides_", "productivity"),
            ("gcal_", "productivity"),
            ("gsc_", "marketing"),
            ("gmc_", "marketing"),
            ("pagespeed_", "marketing"),
        ],
    )
    def test_prefix_routes_to_expected_type(self, prefix, expected):
        matching = {
            k: v for k, v in TOOL_CONNECTION_TYPE.items() if k.startswith(prefix)
        }
        assert matching, f"No tools found with prefix {prefix}"
        wrong = {k: v for k, v in matching.items() if v != expected}
        assert not wrong, f"Tools with prefix {prefix} mapped to wrong type: {wrong}"


# ---------------------------------------------------------------------------
# Deduplication: no TOOL_CONNECTION_MAPPING in client
# ---------------------------------------------------------------------------


class TestMappingDeduplication:
    """Verify the old duplicate mapping was removed."""

    def test_no_tool_connection_mapping_in_client(self):
        from app.mcp import google_cloud_client

        assert not hasattr(google_cloud_client, "TOOL_CONNECTION_MAPPING")

    def test_client_imports_from_credential_provider(self):
        from app.mcp import google_cloud_client

        assert hasattr(google_cloud_client, "TOOL_CONNECTION_TYPE")


# ---------------------------------------------------------------------------
# Runtime config defaults
# ---------------------------------------------------------------------------


class TestRuntimeDefaults:
    """Verify GDU2-001 config changes."""

    def test_default_mode_is_direct(self):
        from app.config import Settings

        s = Settings()
        assert s.google_tool_runtime_mode == "direct"


# ---------------------------------------------------------------------------
# is_default limitation documented
# ---------------------------------------------------------------------------


class TestIsDefaultDocumentation:
    """Verify the is_default limitation is documented in code."""

    def test_unset_other_defaults_has_limitation_comment(self):
        import inspect
        from app.services.google_cloud.connection_manager import (
            GoogleCloudConnectionManager,
        )

        source = inspect.getsource(GoogleCloudConnectionManager._unset_other_defaults)
        assert "KNOWN LIMITATION" in source or "GDU2-002" in source
        assert "connection_type" in source
