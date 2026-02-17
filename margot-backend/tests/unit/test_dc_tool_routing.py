"""
Tests for CLEANUP-07-FOLLOWUP: Desktop Commander Naming Unification

Verifies that DC tool naming is consistent across:
- tool_definitions.py (fallback definitions use unprefixed names)
- tool_access.py (allowlist uses unprefixed names)
- tool_router.py (routes both unprefixed and dc_-prefixed names)
- desktop_commander_client.py (receives unprefixed names)
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from app.mcp.tool_definitions import get_desktop_commander_tools
from app.services.deep_research_v2.tool_access import (
    TOOL_ACCESS_CONFIG,
    ReadOnlyToolFilter,
)
from app.mcp.tool_router import TOOL_PREFIXES, execute_tool


# =============================================================================
# FALLBACK DEFINITION TESTS
# =============================================================================

class TestFallbackDefinitions:
    """Verify fallback DC tool definitions use unprefixed names."""

    def test_fallback_definitions_use_unprefixed_names(self):
        """No dc_ prefix in fallback definitions."""
        tools = get_desktop_commander_tools()
        for tool in tools:
            name = tool["function"]["name"]
            assert not name.startswith("dc_"), (
                f"Fallback tool '{name}' still has dc_ prefix"
            )

    def test_fallback_definitions_match_allowlist(self):
        """Every fallback name exists in TOOL_ACCESS_CONFIG allowed set."""
        tools = get_desktop_commander_tools()
        tool_names = [t["function"]["name"] for t in tools]

        allowed = {
            name for name, cfg in TOOL_ACCESS_CONFIG.items()
            if cfg.get("allowed") and cfg.get("category") == "filesystem"
        }

        for name in tool_names:
            assert name in allowed, (
                f"Fallback tool '{name}' not in allowlist. "
                f"Allowed filesystem tools: {sorted(allowed)}"
            )

    def test_fallback_count_matches_allowlist(self):
        """Fallback definitions cover all allowed filesystem tools."""
        tools = get_desktop_commander_tools()
        fallback_names = {t["function"]["name"] for t in tools}

        allowed = {
            name for name, cfg in TOOL_ACCESS_CONFIG.items()
            if cfg.get("allowed") and cfg.get("category") == "filesystem"
        }

        assert fallback_names == allowed, (
            f"Mismatch: fallback={sorted(fallback_names)}, "
            f"allowlist={sorted(allowed)}"
        )

    def test_fallback_definitions_are_valid_openai_format(self):
        """Each fallback definition has valid OpenAI tool format."""
        tools = get_desktop_commander_tools()
        for tool in tools:
            assert tool["type"] == "function"
            func = tool["function"]
            assert "name" in func
            assert "description" in func
            assert "parameters" in func
            assert func["parameters"]["type"] == "object"
            assert "properties" in func["parameters"]
            assert "required" in func["parameters"]


# =============================================================================
# FILTER INTEGRATION TESTS
# =============================================================================

class TestFilterIntegration:
    """Verify ReadOnlyToolFilter passes unprefixed DC tools."""

    def test_filter_passes_unprefixed_dc_tools(self):
        """ReadOnlyToolFilter does not drop DC fallback definitions."""
        tool_filter = ReadOnlyToolFilter()
        dc_tools = get_desktop_commander_tools()

        filtered = tool_filter.filter_tools(dc_tools)
        filtered_names = {t["function"]["name"] for t in filtered}
        input_names = {t["function"]["name"] for t in dc_tools}

        assert filtered_names == input_names, (
            f"Filter dropped DC tools: {input_names - filtered_names}"
        )

    def test_filter_would_have_dropped_dc_prefixed(self):
        """Confirm dc_ prefixed names would be dropped (proving the fix matters)."""
        tool_filter = ReadOnlyToolFilter()
        fake_dc_tool = {
            "type": "function",
            "function": {"name": "dc_read_file", "description": "test"},
        }

        filtered = tool_filter.filter_tools([fake_dc_tool])
        assert len(filtered) == 0, "dc_read_file should NOT be in allowlist"


# =============================================================================
# ROUTING TESTS
# =============================================================================

class TestRouting:
    """Verify tool_router routes DC tools correctly."""

    def test_unprefixed_name_routes_to_dc(self):
        """read_file should resolve to desktop_commander in TOOL_PREFIXES."""
        assert TOOL_PREFIXES.get("read_file") == "desktop_commander"

    def test_all_allowed_dc_tools_in_prefix_map(self):
        """All 5 allowlisted DC tools have exact-match routing entries."""
        expected = [
            "read_file", "list_directory", "search_files",
            "get_file_info", "directory_tree",
        ]
        for name in expected:
            assert TOOL_PREFIXES.get(name) == "desktop_commander", (
                f"'{name}' not in TOOL_PREFIXES or not mapped to desktop_commander"
            )

    def test_dc_prefix_backward_compat_preserved(self):
        """dc_ prefix rule still exists for backward compatibility."""
        assert "dc_" in TOOL_PREFIXES
        assert TOOL_PREFIXES["dc_"] == "desktop_commander"

    @pytest.mark.asyncio
    async def test_unprefixed_name_executes_via_router(self):
        """read_file routes to DC via execute_tool (mocked DC client)."""
        with patch(
            "app.mcp.tool_router._execute_desktop_commander_tool",
            new_callable=AsyncMock,
        ) as mock_dc:
            mock_dc.return_value = {"success": True, "content": "file data"}

            result = await execute_tool(
                tool_name="read_file",
                arguments={"path": "/tmp/test.txt"},
                user_id="test_user",
            )

            mock_dc.assert_called_once_with("read_file", {"path": "/tmp/test.txt"})
            assert result["success"] is True

    @pytest.mark.asyncio
    async def test_dc_prefixed_name_executes_via_router(self):
        """dc_list_directory routes to DC via execute_tool (mocked DC client)."""
        with patch(
            "app.mcp.tool_router._execute_desktop_commander_tool",
            new_callable=AsyncMock,
        ) as mock_dc:
            mock_dc.return_value = {"success": True, "entries": []}

            result = await execute_tool(
                tool_name="dc_list_directory",
                arguments={"path": "/tmp"},
                user_id="test_user",
            )

            mock_dc.assert_called_once_with("dc_list_directory", {"path": "/tmp"})
            assert result["success"] is True

    @pytest.mark.asyncio
    async def test_all_allowed_dc_tools_route_correctly(self):
        """All 5 allowlisted DC tools route + receive unprefixed name."""
        dc_tools = [
            "read_file", "list_directory", "search_files",
            "get_file_info", "directory_tree",
        ]

        for tool_name in dc_tools:
            with patch(
                "app.mcp.tool_router._execute_desktop_commander_tool",
                new_callable=AsyncMock,
            ) as mock_dc:
                mock_dc.return_value = {"success": True}

                await execute_tool(
                    tool_name=tool_name,
                    arguments={"path": "/tmp"},
                    user_id="test_user",
                )

                mock_dc.assert_called_once_with(tool_name, {"path": "/tmp"})


# =============================================================================
# PREFIX STRIPPING TESTS
# =============================================================================

class TestPrefixStripping:
    """Verify dc_ prefix is stripped before sending to MCP client."""

    @pytest.mark.asyncio
    async def test_dc_prefixed_name_strips_prefix(self):
        """dc_list_directory strips to list_directory before MCP call."""
        with patch(
            "app.mcp.desktop_commander_client.DesktopCommanderClient"
        ) as MockClientClass:
            mock_client = MagicMock()
            mock_client.call_tool = AsyncMock(
                return_value={"success": True, "entries": []}
            )
            MockClientClass.return_value = mock_client

            from app.mcp.tool_router import _execute_desktop_commander_tool

            await _execute_desktop_commander_tool(
                "dc_list_directory", {"path": "/tmp"}
            )

            mock_client.call_tool.assert_called_once_with(
                tool_name="list_directory",
                arguments={"path": "/tmp"},
            )

    @pytest.mark.asyncio
    async def test_unprefixed_name_sent_unchanged(self):
        """read_file sent to MCP client as-is (no stripping needed)."""
        with patch(
            "app.mcp.desktop_commander_client.DesktopCommanderClient"
        ) as MockClientClass:
            mock_client = MagicMock()
            mock_client.call_tool = AsyncMock(
                return_value={"success": True, "content": "data"}
            )
            MockClientClass.return_value = mock_client

            from app.mcp.tool_router import _execute_desktop_commander_tool

            await _execute_desktop_commander_tool(
                "read_file", {"path": "/tmp/test.txt"}
            )

            mock_client.call_tool.assert_called_once_with(
                tool_name="read_file",
                arguments={"path": "/tmp/test.txt"},
            )


# =============================================================================
# RESEARCHER AGENT INTEGRATION TEST
# =============================================================================

class TestResearcherIntegration:
    """Verify researcher agents can see DC tools after filtering."""

    def test_researcher_can_see_dc_tools(self):
        """ResearcherAgent.get_available_tools() includes DC tools after filtering."""
        from app.services.deep_research_v2.researcher_agent import ResearcherAgent
        from app.services.deep_research_v2.models import AngleAssignment
        from app.services.deep_research_v2.config import RESEARCHER_CONFIGS

        angle = AngleAssignment(
            angle_id=1,
            title="Test Angle",
            description="Testing DC tool visibility in researcher agent context",
            key_questions=["What tools are available?", "Are DC tools visible?"],
            assigned_agent="test-model",
            suggested_search_types=["web"],
        )

        config = RESEARCHER_CONFIGS["agent_1"]
        agent = ResearcherAgent(
            agent_id=1,
            config=config,
            angle=angle,
            user_id="test_user",
            connection_id=None,
            emit_event=AsyncMock(),
        )

        tools = agent.get_available_tools()
        tool_names = {
            t["function"]["name"]
            for t in tools
            if isinstance(t, dict) and "function" in t
        }

        # All 5 allowed DC tools should be present
        expected_dc = {"read_file", "list_directory", "search_files",
                       "get_file_info", "directory_tree"}
        assert expected_dc.issubset(tool_names), (
            f"Missing DC tools: {expected_dc - tool_names}"
        )


# =============================================================================
# RUNTIME PROBE TEST
# =============================================================================

class TestRuntimeProbe:
    """Verify fallback names are accepted by DC client's call_tool."""

    @pytest.mark.asyncio
    async def test_fallback_names_executable_by_dc_client(self):
        """Each fallback DC tool name must be accepted by DC client's call_tool."""
        from app.mcp.desktop_commander_client import DesktopCommanderClient

        tools = get_desktop_commander_tools()
        tool_names = [t["function"]["name"] for t in tools]

        client = DesktopCommanderClient()
        client._initialized = True  # Skip real MCP init
        client._request_lock = asyncio.Lock()

        for name in tool_names:
            with patch.object(
                client, "_send_request", new_callable=AsyncMock
            ) as mock_send:
                mock_send.return_value = {
                    "id": 1,
                    "result": {
                        "content": [{"type": "text", "text": "ok"}]
                    },
                }
                result = await client.call_tool(name, {"path": "/tmp"})
                # Verify call_tool accepted the name and forwarded it
                assert result["success"] is True, (
                    f"DC client rejected tool name '{name}'"
                )
                call_params = mock_send.call_args[0][0]["params"]
                assert call_params["name"] == name, (
                    f"Expected MCP to receive '{name}', "
                    f"got '{call_params['name']}'"
                )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
