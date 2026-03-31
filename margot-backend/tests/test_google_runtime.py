"""Tests for DCR-002: Google Tool Runtime abstraction."""

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.google_cloud.compat_runtime import (
    ShadowGoogleRuntime,
    SubprocessGoogleRuntime,
)
from app.services.google_cloud.runtime import (
    MUTATING_TOOLS,
    DirectGoogleRuntime,
    GoogleRuntimeMode,
    _strip_gcloud_prefix,
)
from app.services.google_cloud.runtime_selector import (
    _is_auth_error,
    _should_use_subprocess_for_tool,
    execute_with_fallback,
    get_google_runtime,
    reset_runtime,
)


def _mock_settings(**overrides):
    """Create a mock settings object with all required runtime fields."""
    defaults = {
        "google_tool_runtime_mode": "subprocess",
        "google_tool_fallback_enabled": True,
        "google_tool_direct_allowlist": "",
        "google_tool_subprocess_forced": "",
        "google_tool_canary_enabled": False,
        "google_tool_canary_percentage": 0,
    }
    defaults.update(overrides)
    mock = MagicMock()
    for k, v in defaults.items():
        setattr(mock, k, v)
    return mock


# --- GoogleRuntimeMode ---


class TestGoogleRuntimeMode:
    def test_valid_modes(self):
        assert GoogleRuntimeMode("subprocess") == GoogleRuntimeMode.SUBPROCESS
        assert GoogleRuntimeMode("direct") == GoogleRuntimeMode.DIRECT
        assert GoogleRuntimeMode("shadow") == GoogleRuntimeMode.SHADOW

    def test_invalid_mode(self):
        with pytest.raises(ValueError):
            GoogleRuntimeMode("invalid")


# --- _strip_gcloud_prefix ---


class TestStripPrefix:
    def test_strips_prefix(self):
        assert _strip_gcloud_prefix("gcloud_run_ga4_report") == "run_ga4_report"

    def test_no_prefix(self):
        assert _strip_gcloud_prefix("run_ga4_report") == "run_ga4_report"


# --- DirectGoogleRuntime ---


class TestDirectGoogleRuntime:
    def test_raises_not_implemented_for_unregistered(self):
        rt = DirectGoogleRuntime()
        with pytest.raises(NotImplementedError, match="run_ga4_report"):
            asyncio.get_event_loop().run_until_complete(
                rt.call_tool("gcloud_run_ga4_report", {}, "user1")
            )

    def test_dispatches_to_registered_handler(self):
        rt = DirectGoogleRuntime()
        handler = AsyncMock(return_value={"success": True, "content": "{}"})
        rt.register_handler("run_ga4_report", handler)

        result = asyncio.get_event_loop().run_until_complete(
            rt.call_tool("gcloud_run_ga4_report", {"prop": "123"}, "user1", "conn1")
        )

        handler.assert_called_once_with(
            arguments={"prop": "123"},
            user_id="user1",
            connection_id="conn1",
        )
        assert result == {"success": True, "content": "{}"}

    def test_registered_tools_property(self):
        rt = DirectGoogleRuntime()
        assert rt.registered_tools == set()
        rt.register_handler("foo", AsyncMock())
        rt.register_handler("bar", AsyncMock())
        assert rt.registered_tools == {"foo", "bar"}


# --- SubprocessGoogleRuntime ---


class TestSubprocessGoogleRuntime:
    @patch("app.mcp.google_cloud_client.get_google_cloud_client")
    def test_list_tools_filters_banned(self, mock_get_client):
        """Subprocess mode must filter BANNED_TOOLS, not expose all tools."""
        from app.services.google_cloud.tool_definitions import BANNED_TOOLS

        # get_google_cloud_client is async, returns a sync client object
        mock_client = MagicMock()
        mock_client.get_tools_for_llm.return_value = [
            {"type": "function", "function": {"name": "gcloud_run_report", "description": "", "parameters": {}}},
            {"type": "function", "function": {"name": "gcloud_run_ga4_report", "description": "", "parameters": {}}},
            {"type": "function", "function": {"name": "gcloud_get_account_summaries", "description": "", "parameters": {}}},
            {"type": "function", "function": {"name": "gcloud_list_gsc_sites", "description": "", "parameters": {}}},
        ]

        async def _get_client():
            return mock_client

        mock_get_client.side_effect = _get_client

        rt = SubprocessGoogleRuntime()
        tools = asyncio.get_event_loop().run_until_complete(rt.list_tools_for_llm())

        tool_names = {t["function"]["name"] for t in tools}
        for banned in BANNED_TOOLS:
            assert f"gcloud_{banned}" not in tool_names, f"Banned tool {banned} was exposed"

        # Non-banned tools should still be present
        assert "gcloud_run_ga4_report" in tool_names
        assert "gcloud_list_gsc_sites" in tool_names

    @patch("app.mcp.google_cloud_client.get_google_cloud_client")
    def test_call_tool_delegates_to_client(self, mock_get_client):
        mock_client = AsyncMock()
        mock_client.call_tool.return_value = {"success": True, "content": "{}"}
        mock_get_client.return_value = mock_client

        rt = SubprocessGoogleRuntime()
        result = asyncio.get_event_loop().run_until_complete(
            rt.call_tool("gcloud_test", {"key": "val"}, "user1", "conn1")
        )

        mock_client.call_tool.assert_called_once_with(
            "gcloud_test",
            {"key": "val", "user_id": "user1", "connection_id": "conn1"},
        )
        assert result == {"success": True, "content": "{}"}


# --- ShadowGoogleRuntime ---


class TestShadowGoogleRuntime:
    def test_always_returns_subprocess_result(self):
        sub_rt = AsyncMock(spec=SubprocessGoogleRuntime)
        sub_rt.call_tool.return_value = {"success": True, "content": '{"from": "sub"}'}

        dir_rt = DirectGoogleRuntime()
        handler = AsyncMock(
            return_value={"success": True, "content": '{"from": "direct"}'}
        )
        dir_rt.register_handler("test_tool", handler)

        shadow = ShadowGoogleRuntime(sub_rt, dir_rt)
        result = asyncio.get_event_loop().run_until_complete(
            shadow.call_tool("gcloud_test_tool", {}, "user1")
        )

        assert result == {"success": True, "content": '{"from": "sub"}'}
        handler.assert_called_once()

    def test_skips_direct_for_mutating_tools(self):
        sub_rt = AsyncMock(spec=SubprocessGoogleRuntime)
        sub_rt.call_tool.return_value = {"success": True, "content": "{}"}

        dir_rt = DirectGoogleRuntime()
        handler = AsyncMock()
        dir_rt.register_handler("gmail_send_message", handler)

        shadow = ShadowGoogleRuntime(sub_rt, dir_rt)
        result = asyncio.get_event_loop().run_until_complete(
            shadow.call_tool("gcloud_gmail_send_message", {}, "user1")
        )

        assert result == {"success": True, "content": "{}"}
        handler.assert_not_called()  # Mutating tool NOT dual-run

    def test_skips_unregistered_tools(self):
        sub_rt = AsyncMock(spec=SubprocessGoogleRuntime)
        sub_rt.call_tool.return_value = {"success": True, "content": "{}"}

        dir_rt = DirectGoogleRuntime()
        shadow = ShadowGoogleRuntime(sub_rt, dir_rt)

        result = asyncio.get_event_loop().run_until_complete(
            shadow.call_tool("gcloud_unknown_tool", {}, "user1")
        )

        assert result == {"success": True, "content": "{}"}

    def test_handles_direct_failure_gracefully(self):
        sub_rt = AsyncMock(spec=SubprocessGoogleRuntime)
        sub_rt.call_tool.return_value = {"success": True, "content": "{}"}

        dir_rt = DirectGoogleRuntime()
        handler = AsyncMock(side_effect=Exception("direct boom"))
        dir_rt.register_handler("test_tool", handler)

        shadow = ShadowGoogleRuntime(sub_rt, dir_rt)
        result = asyncio.get_event_loop().run_until_complete(
            shadow.call_tool("gcloud_test_tool", {}, "user1")
        )

        assert result == {"success": True, "content": "{}"}


# --- execute_with_fallback ---


class TestExecuteWithFallback:
    def test_returns_result_on_success(self):
        runtime = AsyncMock()
        runtime.call_tool.return_value = {"success": True, "content": "ok"}

        result = asyncio.get_event_loop().run_until_complete(
            execute_with_fallback(runtime, "gcloud_test", {}, "user1")
        )
        assert result == {"success": True, "content": "ok"}

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_falls_back_on_exception(self, mock_settings_raw):
        mock_s = _mock_settings(google_tool_fallback_enabled=True)
        for attr in dir(mock_s):
            if not attr.startswith("_"):
                setattr(mock_settings_raw, attr, getattr(mock_s, attr))

        direct_rt = DirectGoogleRuntime()
        direct_rt.register_handler(
            "test_tool", AsyncMock(side_effect=Exception("boom"))
        )

        import app.services.google_cloud.runtime_selector as sel

        mock_sub_rt = AsyncMock()
        mock_sub_rt.call_tool.return_value = {"success": True, "content": "fallback"}
        sel._subprocess_instance = mock_sub_rt

        result = asyncio.get_event_loop().run_until_complete(
            execute_with_fallback(direct_rt, "gcloud_test_tool", {}, "user1")
        )
        assert result == {"success": True, "content": "fallback"}

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_falls_back_on_success_false_result(self, mock_settings_raw):
        """Fallback triggers when handler returns {"success": false} (not just exceptions)."""
        mock_s = _mock_settings(google_tool_fallback_enabled=True)
        for attr in dir(mock_s):
            if not attr.startswith("_"):
                setattr(mock_settings_raw, attr, getattr(mock_s, attr))

        direct_rt = DirectGoogleRuntime()
        direct_rt.register_handler(
            "test_tool",
            AsyncMock(
                return_value={
                    "success": False,
                    "content": json.dumps({"error": "API 500"}),
                }
            ),
        )

        import app.services.google_cloud.runtime_selector as sel

        mock_sub_rt = AsyncMock()
        mock_sub_rt.call_tool.return_value = {"success": True, "content": "fallback"}
        sel._subprocess_instance = mock_sub_rt

        result = asyncio.get_event_loop().run_until_complete(
            execute_with_fallback(direct_rt, "gcloud_test_tool", {}, "user1")
        )
        assert result == {"success": True, "content": "fallback"}

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_no_fallback_for_auth_errors(self, mock_settings_raw):
        """Auth errors should NOT trigger fallback — they need the reauth UI."""
        mock_s = _mock_settings(google_tool_fallback_enabled=True)
        for attr in dir(mock_s):
            if not attr.startswith("_"):
                setattr(mock_settings_raw, attr, getattr(mock_s, attr))

        auth_error_result = {
            "success": False,
            "content": json.dumps(
                {"error_type": "refresh_failed", "error": "Token expired"}
            ),
        }
        direct_rt = DirectGoogleRuntime()
        direct_rt.register_handler(
            "test_tool", AsyncMock(return_value=auth_error_result)
        )

        import app.services.google_cloud.runtime_selector as sel

        mock_sub_rt = AsyncMock()
        sel._subprocess_instance = mock_sub_rt

        result = asyncio.get_event_loop().run_until_complete(
            execute_with_fallback(direct_rt, "gcloud_test_tool", {}, "user1")
        )
        # Should return auth error, NOT fall back
        assert result == auth_error_result
        mock_sub_rt.call_tool.assert_not_called()

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_no_fallback_when_disabled(self, mock_settings_raw):
        mock_s = _mock_settings(google_tool_fallback_enabled=False)
        for attr in dir(mock_s):
            if not attr.startswith("_"):
                setattr(mock_settings_raw, attr, getattr(mock_s, attr))

        direct_rt = DirectGoogleRuntime()
        direct_rt.register_handler(
            "test_tool", AsyncMock(side_effect=Exception("boom"))
        )

        with pytest.raises(Exception, match="boom"):
            asyncio.get_event_loop().run_until_complete(
                execute_with_fallback(
                    direct_rt, "gcloud_test_tool", {}, "user1"
                )
            )

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_no_fallback_for_mutating_tools(self, mock_settings_raw):
        mock_s = _mock_settings(google_tool_fallback_enabled=True)
        for attr in dir(mock_s):
            if not attr.startswith("_"):
                setattr(mock_settings_raw, attr, getattr(mock_s, attr))

        direct_rt = DirectGoogleRuntime()
        direct_rt.register_handler(
            "gmail_send_message", AsyncMock(side_effect=Exception("boom"))
        )

        with pytest.raises(Exception, match="boom"):
            asyncio.get_event_loop().run_until_complete(
                execute_with_fallback(
                    direct_rt, "gcloud_gmail_send_message", {}, "user1"
                )
            )

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_no_fallback_when_already_subprocess(self, mock_settings_raw):
        mock_s = _mock_settings(google_tool_fallback_enabled=True)
        for attr in dir(mock_s):
            if not attr.startswith("_"):
                setattr(mock_settings_raw, attr, getattr(mock_s, attr))

        sub_rt = SubprocessGoogleRuntime()
        with patch(
            "app.mcp.google_cloud_client.get_google_cloud_client",
            side_effect=Exception("subprocess boom"),
        ):
            with pytest.raises(Exception, match="subprocess boom"):
                asyncio.get_event_loop().run_until_complete(
                    execute_with_fallback(sub_rt, "gcloud_test", {}, "user1")
                )


# --- _should_use_subprocess_for_tool ---


class TestToolOverrides:
    def test_subprocess_forced(self):
        with patch(
            "app.services.google_cloud.runtime_selector.settings",
            _mock_settings(google_tool_subprocess_forced="run_ga4_report,list_gsc_sites"),
        ):
            assert _should_use_subprocess_for_tool("run_ga4_report") is True
            assert _should_use_subprocess_for_tool("list_gsc_sites") is True
            assert _should_use_subprocess_for_tool("other_tool") is False

    def test_direct_allowlist_restricts(self):
        with patch(
            "app.services.google_cloud.runtime_selector.settings",
            _mock_settings(google_tool_direct_allowlist="run_ga4_report,gmc_products_list"),
        ):
            # In allowlist → NOT forced to subprocess
            assert _should_use_subprocess_for_tool("run_ga4_report") is False
            # NOT in allowlist → forced to subprocess
            assert _should_use_subprocess_for_tool("other_tool") is True

    def test_empty_lists_allow_all(self):
        with patch(
            "app.services.google_cloud.runtime_selector.settings",
            _mock_settings(),
        ):
            assert _should_use_subprocess_for_tool("any_tool") is False

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_subprocess_forced_overrides_in_execute(self, mock_settings_raw):
        """When a tool is in subprocess_forced, execute_with_fallback routes to subprocess."""
        mock_s = _mock_settings(google_tool_subprocess_forced="test_tool")
        for attr in dir(mock_s):
            if not attr.startswith("_"):
                setattr(mock_settings_raw, attr, getattr(mock_s, attr))

        direct_rt = DirectGoogleRuntime()
        direct_handler = AsyncMock(return_value={"success": True, "content": "direct"})
        direct_rt.register_handler("test_tool", direct_handler)

        import app.services.google_cloud.runtime_selector as sel

        mock_sub_rt = AsyncMock()
        mock_sub_rt.call_tool.return_value = {"success": True, "content": "subprocess"}
        sel._subprocess_instance = mock_sub_rt

        result = asyncio.get_event_loop().run_until_complete(
            execute_with_fallback(direct_rt, "gcloud_test_tool", {}, "user1")
        )

        assert result == {"success": True, "content": "subprocess"}
        direct_handler.assert_not_called()
        mock_sub_rt.call_tool.assert_called_once()


# --- _is_auth_error ---


class TestIsAuthError:
    def test_detects_refresh_failed(self):
        result = {
            "success": False,
            "content": json.dumps({"error_type": "refresh_failed"}),
        }
        assert _is_auth_error(result) is True

    def test_detects_no_connection(self):
        result = {
            "success": False,
            "content": json.dumps({"error_type": "no_connection"}),
        }
        assert _is_auth_error(result) is True

    def test_ignores_api_errors(self):
        result = {
            "success": False,
            "content": json.dumps({"error": "HttpError 500"}),
        }
        assert _is_auth_error(result) is False

    def test_handles_non_json_content(self):
        result = {"success": False, "content": "plain text error"}
        assert _is_auth_error(result) is False


# --- get_google_runtime ---


class TestGetGoogleRuntime:
    def setup_method(self):
        reset_runtime()

    def teardown_method(self):
        reset_runtime()

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_subprocess_mode(self, mock_settings):
        mock_settings.google_tool_runtime_mode = "subprocess"
        runtime = get_google_runtime()
        assert isinstance(runtime, SubprocessGoogleRuntime)

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_direct_mode(self, mock_settings):
        mock_settings.google_tool_runtime_mode = "direct"
        runtime = get_google_runtime()
        assert isinstance(runtime, DirectGoogleRuntime)

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_shadow_mode(self, mock_settings):
        mock_settings.google_tool_runtime_mode = "shadow"
        runtime = get_google_runtime()
        assert isinstance(runtime, ShadowGoogleRuntime)

    @patch("app.services.google_cloud.runtime_selector.settings")
    def test_singleton(self, mock_settings):
        mock_settings.google_tool_runtime_mode = "subprocess"
        rt1 = get_google_runtime()
        rt2 = get_google_runtime()
        assert rt1 is rt2


# --- MUTATING_TOOLS ---


class TestMutatingTools:
    def test_all_mutating_tools_are_productivity(self):
        """All mutating tools should be productivity (not marketing)."""
        marketing_prefixes = (
            "run_",
            "get_account",
            "get_property",
            "find_ga4",
            "list_ga4",
            "get_ga4",
            "list_data",
            "get_data",
            "list_google_ads",
            "find_google_ads",
            "get_custom",
            "list_custom",
            "list_conversion",
            "get_conversion",
            "list_key",
            "get_key",
            "list_measurement",
            "get_measurement",
            "query_gsc",
            "list_gsc",
            "get_gsc",
            "gsc_",
            "find_gsc",
            "gmc_",
            "find_gmc",
            "summary",
        )
        for tool in MUTATING_TOOLS:
            assert not any(
                tool.startswith(p) for p in marketing_prefixes
            ), f"Mutating tool {tool} looks like a marketing tool"

    def test_mutating_tools_not_empty(self):
        assert len(MUTATING_TOOLS) > 0
