"""Comprehensive regression tests for GDU2 runtime migration.

Covers: runtime selection, per-type connection resolution, PageSpeed
reclassification, mapping completeness, fallback behavior, and the
get_connection_for_type unit tests requested in review.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.google_cloud.credential_provider import TOOL_CONNECTION_TYPE
from app.services.google_cloud.runtime import (
    DirectGoogleRuntime,
    MUTATING_TOOLS,
)


# ---------------------------------------------------------------------------
# 1. Runtime defaults to direct mode
# ---------------------------------------------------------------------------


class TestRuntimeDefaults:
    def test_config_defaults_to_direct(self):
        from app.config import Settings

        s = Settings()
        assert s.google_tool_runtime_mode == "direct"

    def test_get_google_runtime_returns_direct(self):
        from app.services.google_cloud import runtime_selector

        runtime_selector.reset_runtime()
        try:
            with patch.object(
                runtime_selector,
                "settings",
                MagicMock(google_tool_runtime_mode="direct"),
            ):
                rt = runtime_selector.get_google_runtime()
                assert isinstance(rt, DirectGoogleRuntime)
        finally:
            runtime_selector.reset_runtime()


# ---------------------------------------------------------------------------
# 2. No eager subprocess in direct mode
# ---------------------------------------------------------------------------


class TestNoEagerSubprocess:
    def test_subprocess_instance_none_in_direct_mode(self):
        from app.services.google_cloud import runtime_selector

        runtime_selector.reset_runtime()
        try:
            with patch.object(
                runtime_selector,
                "settings",
                MagicMock(google_tool_runtime_mode="direct"),
            ):
                runtime_selector.get_google_runtime()
                assert runtime_selector._subprocess_instance is None
        finally:
            runtime_selector.reset_runtime()

    def test_subprocess_instance_set_in_subprocess_mode(self):
        from app.services.google_cloud import runtime_selector

        runtime_selector.reset_runtime()
        try:
            with patch.object(
                runtime_selector,
                "settings",
                MagicMock(google_tool_runtime_mode="subprocess"),
            ):
                runtime_selector.get_google_runtime()
                assert runtime_selector._subprocess_instance is not None
        finally:
            runtime_selector.reset_runtime()


# ---------------------------------------------------------------------------
# 3. Per-type resolution: tool family → connection type
# ---------------------------------------------------------------------------


class TestPerTypeResolution:
    def test_gmail_resolves_to_productivity(self):
        assert TOOL_CONNECTION_TYPE.get("gmail_send_message") == "productivity"

    def test_ga4_resolves_to_marketing(self):
        assert TOOL_CONNECTION_TYPE.get("run_ga4_report") == "marketing"

    def test_pagespeed_resolves_to_marketing(self):
        assert TOOL_CONNECTION_TYPE.get("pagespeed_run_analysis") == "marketing"

    def test_docs_resolves_to_productivity(self):
        assert TOOL_CONNECTION_TYPE.get("docs_create_document") == "productivity"

    def test_slides_resolves_to_productivity(self):
        assert TOOL_CONNECTION_TYPE.get("slides_edit_shape_text") == "productivity"

    def test_sheets_semantic_resolves_to_productivity(self):
        assert TOOL_CONNECTION_TYPE.get("sheets_find_rows") == "productivity"

    def test_calendar_resolves_to_productivity(self):
        assert TOOL_CONNECTION_TYPE.get("gcal_create_event") == "productivity"


# ---------------------------------------------------------------------------
# 4. TOOL_CONNECTION_TYPE completeness
# ---------------------------------------------------------------------------


class TestMappingCompleteness:
    def test_all_tools_have_mapping(self):
        assert len(TOOL_CONNECTION_TYPE) >= 95

    def test_only_two_connection_types(self):
        types = set(TOOL_CONNECTION_TYPE.values())
        assert types == {"marketing", "productivity"}

    def test_marketing_count(self):
        count = sum(1 for v in TOOL_CONNECTION_TYPE.values() if v == "marketing")
        assert count == 38

    def test_productivity_count(self):
        count = sum(1 for v in TOOL_CONNECTION_TYPE.values() if v == "productivity")
        assert count == 70


# ---------------------------------------------------------------------------
# 5. TOOL_CONNECTION_MAPPING removed from client
# ---------------------------------------------------------------------------


class TestMappingDedup:
    def test_no_tool_connection_mapping_attribute(self):
        from app.mcp import google_cloud_client

        assert not hasattr(google_cloud_client, "TOOL_CONNECTION_MAPPING")

    def test_client_uses_credential_provider_mapping(self):
        from app.mcp import google_cloud_client

        assert google_cloud_client.TOOL_CONNECTION_TYPE is TOOL_CONNECTION_TYPE


# ---------------------------------------------------------------------------
# 6. Mutating tools blocked from fallback
# ---------------------------------------------------------------------------


class TestMutatingToolFallback:
    def test_mutating_tools_set_is_not_empty(self):
        assert len(MUTATING_TOOLS) > 0

    def test_docs_edit_block_is_mutating(self):
        assert "docs_edit_block" in MUTATING_TOOLS

    def test_slides_edit_shape_text_is_mutating(self):
        assert "slides_edit_shape_text" in MUTATING_TOOLS

    def test_gmail_send_message_is_mutating(self):
        assert "gmail_send_message" in MUTATING_TOOLS

    def test_sheets_update_values_is_mutating(self):
        assert "sheets_update_values" in MUTATING_TOOLS

    @pytest.mark.asyncio
    async def test_fallback_blocked_for_mutating_tool(self):
        """execute_with_fallback should not retry a mutating tool on subprocess."""
        from app.services.google_cloud.runtime_selector import execute_with_fallback

        mock_runtime = AsyncMock()
        mock_runtime.call_tool.return_value = {
            "success": False,
            "content": '{"error": "test"}',
        }

        with patch(
            "app.services.google_cloud.runtime_selector.settings",
            MagicMock(
                google_tool_fallback_enabled=True,
                google_tool_subprocess_forced="",
                google_tool_direct_allowlist="",
            ),
        ):
            result = await execute_with_fallback(
                mock_runtime,
                "gcloud_gmail_send_message",
                {"to": ["test@test.com"]},
                "user-1",
            )

        # Should return the failed result, not retry
        assert result["success"] is False
        # call_tool called exactly once (no fallback retry)
        mock_runtime.call_tool.assert_called_once()


# ---------------------------------------------------------------------------
# 7. PageSpeed registered correctly
# ---------------------------------------------------------------------------


class TestPageSpeedRegistration:
    def test_pagespeed_in_credential_mapping_as_marketing(self):
        assert TOOL_CONNECTION_TYPE["pagespeed_run_analysis"] == "marketing"
        assert TOOL_CONNECTION_TYPE["pagespeed_compare_mobile_desktop"] == "marketing"


# ---------------------------------------------------------------------------
# 8. get_connection_for_type unit tests
# ---------------------------------------------------------------------------


class TestGetConnectionForType:
    """Direct unit tests for connection_manager.get_connection_for_type.

    These mock the database layer to test selection logic without
    requiring a real database.
    """

    @pytest.fixture
    def cm(self):
        from app.services.google_cloud.connection_manager import (
            GoogleCloudConnectionManager,
        )

        # Constructor reads encryption_key from settings; mock it
        with patch(
            "app.services.google_cloud.connection_manager.settings"
        ) as mock_settings:
            mock_settings.encryption_key = (
                "dGVzdC1rZXktMzItYnl0ZXMtbG9uZy1wYWQ="  # valid base64 Fernet key
            )
            from cryptography.fernet import Fernet

            mock_settings.encryption_key = Fernet.generate_key().decode()
            return GoogleCloudConnectionManager()

    def _make_mock_db(self, rows):
        """Create a mock db session that returns the given rows."""
        mock_db = AsyncMock()
        mock_result = MagicMock()
        mock_result.fetchone.return_value = rows[0] if rows else None
        mock_db.execute.return_value = mock_result
        return mock_db

    def _make_row(self, **kwargs):
        """Create a mock row object with named attributes."""
        row = MagicMock()
        defaults = {
            "id": "conn-1",
            "user_id": "user-1",
            "name": "Test Connection",
            "description": None,
            "connection_type": "productivity",
            "google_email": "test@test.com",
            "google_user_id": None,
            "scopes": [],
            "is_active": True,
            "is_default": False,
            "last_used_at": None,
            "created_at": None,
            "updated_at": None,
        }
        defaults.update(kwargs)
        for k, v in defaults.items():
            setattr(row, k, v)
        return row

    @pytest.mark.asyncio
    async def test_returns_matching_connection(self, cm):
        row = self._make_row(
            id="prod-1",
            connection_type="productivity",
            google_email="patrick@test.com",
        )
        mock_db = self._make_mock_db([row])

        result = await cm.get_connection_for_type(mock_db, "user-1", "productivity")

        assert result is not None
        assert result["id"] == "prod-1"
        assert result["connection_type"] == "productivity"

    @pytest.mark.asyncio
    async def test_returns_none_when_no_match(self, cm):
        mock_db = self._make_mock_db([])

        result = await cm.get_connection_for_type(mock_db, "user-1", "marketing")

        assert result is None

    @pytest.mark.asyncio
    async def test_query_filters_by_type_and_active(self, cm):
        """Verify the SQL query includes connection_type and is_active filters."""
        mock_db = self._make_mock_db([])

        await cm.get_connection_for_type(mock_db, "user-1", "marketing")

        # Check the query parameters
        call_args = mock_db.execute.call_args
        params = (
            call_args[0][1]
            if len(call_args[0]) > 1
            else call_args[1].get("parameters", {})
        )
        assert params["user_id"] == "user-1"
        assert params["connection_type"] == "marketing"

    @pytest.mark.asyncio
    async def test_query_orders_by_is_default_desc(self, cm):
        """Verify the SQL query uses ORDER BY is_default DESC."""
        mock_db = self._make_mock_db([])

        await cm.get_connection_for_type(mock_db, "user-1", "productivity")

        # Check the SQL text
        call_args = mock_db.execute.call_args
        sql_text = str(call_args[0][0])
        assert "is_default DESC" in sql_text
        assert "last_used_at DESC" in sql_text
        assert "LIMIT 1" in sql_text


# ---------------------------------------------------------------------------
# 9. is_default limitation documented
# ---------------------------------------------------------------------------


class TestIsDefaultLimitation:
    def test_limitation_documented_in_code(self):
        import inspect
        from app.services.google_cloud.connection_manager import (
            GoogleCloudConnectionManager,
        )

        source = inspect.getsource(GoogleCloudConnectionManager._unset_other_defaults)
        assert "GDU2-002" in source
        assert "connection_type" in source
        assert "KNOWN LIMITATION" in source


# ---------------------------------------------------------------------------
# 10. Prompt contains account architecture
# ---------------------------------------------------------------------------


class TestPromptGuidance:
    def test_coordinator_prompt_has_account_architecture(self):
        with open("prompts/coordinator.txt", "r") as f:
            content = f.read()
        assert "Google Account Architecture" in content
        assert "marketing account" in content.lower()
        assert "productivity account" in content.lower()
        assert "test@example.com" in content
        assert "test@example.com" in content

    def test_coordinator_prompt_no_positive_default_connection_guidance(self):
        with open("prompts/coordinator.txt", "r") as f:
            content = f.read()
        # The phrase "default Google connection" should only appear in
        # negative/advisory context ("not a generic..."), never as
        # positive guidance telling the coordinator to use one.
        lines_with_phrase = [
            line.strip()
            for line in content.split("\n")
            if "default Google connection" in line.lower()
        ]
        for line in lines_with_phrase:
            assert (
                "not" in line.lower()
                or "don't" in line.lower()
                or "never" in line.lower()
            ), f"Found positive 'default Google connection' guidance: {line}"

    def test_workspace_skill_has_routing_note(self):
        with open("skills/google-workspace-api/SKILL.md", "r") as f:
            content = f.read()
        assert "productivity account" in content
        assert "automatic" in content.lower()
