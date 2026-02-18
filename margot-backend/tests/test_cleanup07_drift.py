"""CLEANUP-07: Regression tests for loose-wire and drift rewiring.

Test 1: ChatRequest no longer declares include_drive / include_gmail fields.
Test 2: Light research path passes request.connection_id (not None).
Test 3: Google Cloud fallback tool names match tool_access.py allowlist.
Test 4: GitHub fallback tool names match tool_access.py allowlist.
Test 5: Dead config keys removed from Settings.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ─────────────────────────────────────────────────────────────────────────────
# Test 1: ChatRequest fields removed
# ─────────────────────────────────────────────────────────────────────────────


class TestChatRequestFieldsRemoved:
    """Verify include_drive and include_gmail are no longer on ChatRequest."""

    def test_include_drive_not_on_chat_request(self):
        from app.routers.chat import ChatRequest

        fields = ChatRequest.model_fields
        assert "include_drive" not in fields, (
            "include_drive should be removed from ChatRequest (CLEANUP-07 A1)"
        )

    def test_include_gmail_not_on_chat_request(self):
        from app.routers.chat import ChatRequest

        fields = ChatRequest.model_fields
        assert "include_gmail" not in fields, (
            "include_gmail should be removed from ChatRequest (CLEANUP-07 A1)"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Test 2: Light research wires connection_id
# ─────────────────────────────────────────────────────────────────────────────


class TestLightResearchConnectionId:
    """Verify light research path passes request.connection_id, not None."""

    @patch("app.services.light_research.orchestrator_v2.LightResearchOrchestrator")
    def test_light_research_passes_connection_id(self, mock_orchestrator_cls):
        """Regression: CLEANUP-07 A2 — connection_id must be wired, not None."""
        from fastapi.testclient import TestClient
        from app.main import app

        client = TestClient(app)

        fake_report = MagicMock()
        fake_report.to_markdown.return_value = "# Mock Light Research Report"
        fake_state = MagicMock()
        fake_state.duration_seconds = 1.23

        fake_result = MagicMock()
        fake_result.report = fake_report
        fake_result.state = fake_state
        fake_result.all_sources = []
        fake_result.all_facts = []

        mock_orch = MagicMock()
        mock_orch.run_parallel = AsyncMock(return_value=fake_result)
        mock_orchestrator_cls.return_value = mock_orch

        response = client.post(
            "/api/chat/completions",
            json={
                "messages": [{"role": "user", "content": "Research AI trends"}],
                "use_light_research": True,
                "connection_id": "test-conn-123",
                "stream": True,
                "enable_memory": False,
            },
        )

        assert response.status_code == 200
        assert mock_orchestrator_cls.called, (
            "LightResearchOrchestrator was not instantiated"
        )

        kwargs = mock_orchestrator_cls.call_args.kwargs
        assert kwargs.get("connection_id") == "test-conn-123", (
            f"Expected connection_id='test-conn-123', got: {kwargs.get('connection_id')}"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Test 3: Google Cloud fallback names match tool_access.py allowlist
# ─────────────────────────────────────────────────────────────────────────────


class TestGoogleCloudFallbackNames:
    """Verify Google Cloud fallback tool names match tool_access.py allowlist."""

    def test_fallback_names_in_allowlist(self):
        from app.mcp.tool_definitions import get_google_cloud_tools
        from app.services.deep_research_v2.tool_access import TOOL_ACCESS_CONFIG

        tools = get_google_cloud_tools()
        tool_names = {t["function"]["name"] for t in tools}

        # TOOL_ACCESS_CONFIG is {tool_name: {"allowed": bool, ...}}
        allowed_names = {
            name
            for name, config in TOOL_ACCESS_CONFIG.items()
            if config.get("allowed", False)
        }

        for name in tool_names:
            assert name in allowed_names, (
                f"Fallback tool '{name}' not in tool_access.py allowlist. "
                f"CLEANUP-07 B1 requires names to match."
            )

    def test_expected_tool_names(self):
        from app.mcp.tool_definitions import get_google_cloud_tools

        tools = get_google_cloud_tools()
        names = {t["function"]["name"] for t in tools}

        expected = {
            "gmail_search_messages",
            "gmail_get_message",
            "drive_search_files",
            "drive_read_file_content",
            "gcloud_run_ga4_report",
        }
        assert names == expected


# ─────────────────────────────────────────────────────────────────────────────
# Test 4: GitHub fallback names match tool_access.py allowlist
# ─────────────────────────────────────────────────────────────────────────────


class TestGitHubFallbackNames:
    """Verify GitHub fallback tool names match tool_access.py allowlist."""

    def test_fallback_names_in_allowlist(self):
        from app.mcp.tool_definitions import get_github_tools
        from app.services.deep_research_v2.tool_access import TOOL_ACCESS_CONFIG

        tools = get_github_tools()
        tool_names = {t["function"]["name"] for t in tools}

        # TOOL_ACCESS_CONFIG is {tool_name: {"allowed": bool, ...}}
        allowed_names = {
            name
            for name, config in TOOL_ACCESS_CONFIG.items()
            if config.get("allowed", False)
        }

        for name in tool_names:
            assert name in allowed_names, (
                f"Fallback tool '{name}' not in tool_access.py allowlist. "
                f"CLEANUP-07 B2 requires names to match."
            )

    def test_expected_tool_names(self):
        from app.mcp.tool_definitions import get_github_tools

        tools = get_github_tools()
        names = {t["function"]["name"] for t in tools}

        expected = {
            "github_search_repositories",
            "github_search_code",
            "github_get_repository",
        }
        assert names == expected


# ─────────────────────────────────────────────────────────────────────────────
# Test 5: Dead config keys removed
# ─────────────────────────────────────────────────────────────────────────────


class TestDeadConfigKeysRemoved:
    """Verify dead config keys are no longer on Settings."""

    @pytest.mark.parametrize(
        "field_name",
        [
            "moonshot_api_key",
            "programmable_search_engine",
            "google_api_key",
            "cohere_api_key",
            "enable_prompt_caching",
            "prompt_cache_ttl",
        ],
    )
    def test_dead_field_removed(self, field_name):
        from app.config import Settings

        fields = Settings.model_fields
        assert field_name not in fields, (
            f"Dead config field '{field_name}' should be removed (CLEANUP-07 C1)"
        )

    def test_anthropic_api_key_retained(self):
        """anthropic_api_key must remain — used via os.getenv() in browser_control."""
        from app.config import Settings

        assert "anthropic_api_key" in Settings.model_fields
