"""
Tests for DRP3-003: Read-Only Tool Access Layer

Tests the ReadOnlyToolFilter and ToolExecutionGuard classes that ensure
research agents can only use read-only tools.
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from app.services.deep_research_v2.tool_access import (
    ReadOnlyToolFilter,
    ToolExecutionGuard,
    ToolResult,
    BlockedAttempt,
    TOOL_ACCESS_CONFIG,
    get_read_only_filter,
    get_allowed_tool_names,
    get_blocked_tool_names,
)


# =============================================================================
# FIXTURES
# =============================================================================

@pytest.fixture
def tool_filter():
    """Create a fresh ReadOnlyToolFilter instance."""
    return ReadOnlyToolFilter()


@pytest.fixture
def tool_guard(tool_filter):
    """Create a ToolExecutionGuard with filter."""
    return ToolExecutionGuard(tool_filter)


@pytest.fixture
def sample_tools():
    """Sample tool definitions in OpenAI format."""
    return [
        {"type": "function", "function": {"name": "web_search", "description": "Search web"}},
        {"type": "function", "function": {"name": "write_file", "description": "Write to file"}},
        {"type": "function", "function": {"name": "read_file", "description": "Read from file"}},
        {"type": "function", "function": {"name": "gmail_send_message", "description": "Send email"}},
        {"type": "function", "function": {"name": "gmail_search_messages", "description": "Search emails"}},
    ]


@pytest.fixture
def simple_format_tools():
    """Sample tools in simple format."""
    return [
        {"name": "web_search"},
        {"name": "write_file"},
        {"name": "read_file"},
    ]


# =============================================================================
# READ-ONLY TOOL FILTER TESTS
# =============================================================================

class TestReadOnlyToolFilter:
    """Test the ReadOnlyToolFilter class."""

    def test_initialization(self, tool_filter):
        """Test filter initializes with correct tool counts."""
        assert len(tool_filter.allowed_tools) > 0
        assert len(tool_filter.blocked_tools) > 0

    def test_allows_web_search(self, tool_filter):
        """Web search should be allowed."""
        assert tool_filter.is_allowed("web_search")
        assert tool_filter.is_allowed("web_fetch")

    def test_allows_read_file(self, tool_filter):
        """Read file should be allowed."""
        assert tool_filter.is_allowed("read_file")
        assert tool_filter.is_allowed("list_directory")
        assert tool_filter.is_allowed("search_files")

    def test_blocks_write_file(self, tool_filter):
        """Write file should be blocked."""
        assert not tool_filter.is_allowed("write_file")
        assert not tool_filter.is_allowed("create_directory")
        assert not tool_filter.is_allowed("delete_file")

    def test_blocks_gmail_send(self, tool_filter):
        """Gmail send should be blocked."""
        assert not tool_filter.is_allowed("gmail_send_message")
        assert not tool_filter.is_allowed("gmail_reply_to_message")

    def test_allows_gmail_read(self, tool_filter):
        """Gmail read operations should be allowed."""
        assert tool_filter.is_allowed("gmail_search_messages")
        assert tool_filter.is_allowed("gmail_get_message")
        assert tool_filter.is_allowed("gmail_list_messages")

    def test_blocks_calendar_write(self, tool_filter):
        """Calendar write operations should be blocked."""
        assert not tool_filter.is_allowed("gcal_create_event")
        assert not tool_filter.is_allowed("gcal_update_event")
        assert not tool_filter.is_allowed("gcal_delete_event")

    def test_allows_calendar_read(self, tool_filter):
        """Calendar read operations should be allowed."""
        assert tool_filter.is_allowed("gcal_list_events")
        assert tool_filter.is_allowed("gcal_get_event")
        assert tool_filter.is_allowed("gcal_list_calendars")

    def test_blocks_sheets_write(self, tool_filter):
        """Sheets write operations should be blocked."""
        assert not tool_filter.is_allowed("sheets_update_values")
        assert not tool_filter.is_allowed("sheets_append_values")
        assert not tool_filter.is_allowed("sheets_create_spreadsheet")

    def test_allows_sheets_read(self, tool_filter):
        """Sheets read operations should be allowed."""
        assert tool_filter.is_allowed("sheets_get_values")
        assert tool_filter.is_allowed("sheets_get_metadata")

    def test_blocks_command_execution(self, tool_filter):
        """Command execution should be blocked."""
        assert not tool_filter.is_allowed("start_process")
        assert not tool_filter.is_allowed("execute_command")
        assert not tool_filter.is_allowed("run_command")

    def test_blocks_github_write(self, tool_filter):
        """GitHub write operations should be blocked."""
        assert not tool_filter.is_allowed("github_create_issue")
        assert not tool_filter.is_allowed("github_create_pull_request")
        assert not tool_filter.is_allowed("github_create_file")

    def test_allows_github_read(self, tool_filter):
        """GitHub read operations should be allowed."""
        assert tool_filter.is_allowed("github_search_repositories")
        assert tool_filter.is_allowed("github_search_code")
        assert tool_filter.is_allowed("github_get_file_contents")

    def test_filter_openai_format_tools(self, tool_filter, sample_tools):
        """Test filtering OpenAI format tool list."""
        filtered = tool_filter.filter_tools(sample_tools)

        # Should have web_search, read_file, gmail_search_messages
        assert len(filtered) == 3

        tool_names = [t["function"]["name"] for t in filtered]
        assert "web_search" in tool_names
        assert "read_file" in tool_names
        assert "gmail_search_messages" in tool_names
        assert "write_file" not in tool_names
        assert "gmail_send_message" not in tool_names

    def test_filter_simple_format_tools(self, tool_filter, simple_format_tools):
        """Test filtering simple format tool list."""
        filtered = tool_filter.filter_tools(simple_format_tools)

        assert len(filtered) == 2

        tool_names = [t["name"] for t in filtered]
        assert "web_search" in tool_names
        assert "read_file" in tool_names
        assert "write_file" not in tool_names

    def test_filter_empty_list(self, tool_filter):
        """Filtering empty list returns empty list."""
        filtered = tool_filter.filter_tools([])
        assert filtered == []

    def test_get_blocked_reason(self, tool_filter):
        """Get blocked reason for blocked tools."""
        reason = tool_filter.get_blocked_reason("write_file")
        assert reason is not None
        assert "Write" in reason or "blocked" in reason.lower()

    def test_get_blocked_reason_not_in_allowlist(self, tool_filter):
        """Unknown tools return 'not in allowlist' reason."""
        reason = tool_filter.get_blocked_reason("unknown_tool")
        assert reason is not None
        assert "allowlist" in reason.lower()

    def test_get_blocked_reason_allowed_tool(self, tool_filter):
        """Allowed tools return None for blocked reason."""
        reason = tool_filter.get_blocked_reason("web_search")
        assert reason is None

    def test_get_allowed_tools_by_category(self, tool_filter):
        """Get allowed tools grouped by category."""
        by_category = tool_filter.get_allowed_tools_by_category()

        assert "web" in by_category
        assert "gmail" in by_category
        assert "filesystem" in by_category

        assert "web_search" in by_category["web"]
        assert "gmail_search_messages" in by_category["gmail"]
        assert "read_file" in by_category["filesystem"]

    def test_get_statistics(self, tool_filter):
        """Get filter statistics."""
        stats = tool_filter.get_statistics()

        assert "total_allowed" in stats
        assert "total_blocked" in stats
        assert "allowed_by_category" in stats
        assert "allowed_tools" in stats
        assert "blocked_tools" in stats

        assert stats["total_allowed"] > 0
        assert stats["total_blocked"] > 0
        assert isinstance(stats["allowed_tools"], list)
        assert isinstance(stats["blocked_tools"], list)

    def test_custom_config(self):
        """Test filter with custom config."""
        custom_config = {
            "custom_read": {"allowed": True, "access": "read", "category": "custom"},
            "custom_write": {"allowed": False, "access": "blocked", "reason": "Write", "category": "custom"},
        }

        filter = ReadOnlyToolFilter(config=custom_config)

        assert filter.is_allowed("custom_read")
        assert not filter.is_allowed("custom_write")
        assert len(filter.allowed_tools) == 1
        assert len(filter.blocked_tools) == 1


# =============================================================================
# TOOL EXECUTION GUARD TESTS
# =============================================================================

class TestToolExecutionGuard:
    """Test the ToolExecutionGuard class."""

    @pytest.mark.asyncio
    async def test_execute_allowed_tool(self, tool_guard):
        """Execute allowed tool successfully."""
        async def mock_tool(**kwargs):
            return {"result": "success", "query": kwargs.get("query")}

        result = await tool_guard.execute_if_allowed(
            tool_name="web_search",
            tool_func=mock_tool,
            arguments={"query": "test search"}
        )

        assert result.success is True
        assert result.data["result"] == "success"
        assert result.data["query"] == "test search"
        assert result.error is None

    @pytest.mark.asyncio
    async def test_block_disallowed_tool(self, tool_guard):
        """Block execution of disallowed tool."""
        async def mock_tool(**kwargs):
            return {"result": "should not be called"}

        result = await tool_guard.execute_if_allowed(
            tool_name="write_file",
            tool_func=mock_tool,
            arguments={"path": "/test", "content": "test"}
        )

        assert result.success is False
        assert result.data is None
        assert "not available" in result.error
        assert "Write" in result.error or "write_file" in result.error

    @pytest.mark.asyncio
    async def test_blocked_attempts_logged(self, tool_guard):
        """Blocked attempts are logged."""
        async def mock_tool(**kwargs):
            return {}

        # Initially no blocked attempts
        assert len(tool_guard.get_blocked_attempts()) == 0

        # Try to execute blocked tool
        await tool_guard.execute_if_allowed(
            tool_name="write_file",
            tool_func=mock_tool,
            arguments={"path": "/test"}
        )

        # Should have one blocked attempt
        attempts = tool_guard.get_blocked_attempts()
        assert len(attempts) == 1
        assert attempts[0].tool_name == "write_file"
        assert attempts[0].arguments == {"path": "/test"}

    @pytest.mark.asyncio
    async def test_multiple_blocked_attempts(self, tool_guard):
        """Multiple blocked attempts are logged."""
        async def mock_tool(**kwargs):
            return {}

        await tool_guard.execute_if_allowed("write_file", mock_tool)
        await tool_guard.execute_if_allowed("gmail_send_message", mock_tool)
        await tool_guard.execute_if_allowed("execute_command", mock_tool)

        attempts = tool_guard.get_blocked_attempts()
        assert len(attempts) == 3

        tool_names = [a.tool_name for a in attempts]
        assert "write_file" in tool_names
        assert "gmail_send_message" in tool_names
        assert "execute_command" in tool_names

    @pytest.mark.asyncio
    async def test_clear_blocked_attempts(self, tool_guard):
        """Clear blocked attempts log."""
        async def mock_tool(**kwargs):
            return {}

        await tool_guard.execute_if_allowed("write_file", mock_tool)
        assert len(tool_guard.get_blocked_attempts()) == 1

        tool_guard.clear_blocked_attempts()
        assert len(tool_guard.get_blocked_attempts()) == 0

    @pytest.mark.asyncio
    async def test_handle_tool_execution_error(self, tool_guard):
        """Handle errors during tool execution."""
        async def failing_tool(**kwargs):
            raise ValueError("Tool execution failed")

        result = await tool_guard.execute_if_allowed(
            tool_name="web_search",
            tool_func=failing_tool,
        )

        assert result.success is False
        assert "Tool execution failed" in result.error

    @pytest.mark.asyncio
    async def test_unknown_tool_blocked(self, tool_guard):
        """Unknown tools are blocked."""
        async def mock_tool(**kwargs):
            return {"result": "should not be called"}

        result = await tool_guard.execute_if_allowed(
            tool_name="completely_unknown_tool",
            tool_func=mock_tool,
        )

        assert result.success is False
        assert "not available" in result.error


# =============================================================================
# CONVENIENCE FUNCTION TESTS
# =============================================================================

class TestConvenienceFunctions:
    """Test module-level convenience functions."""

    def test_get_read_only_filter(self):
        """get_read_only_filter returns new instance."""
        filter1 = get_read_only_filter()
        filter2 = get_read_only_filter()

        assert isinstance(filter1, ReadOnlyToolFilter)
        assert isinstance(filter2, ReadOnlyToolFilter)
        # Each call returns new instance
        assert filter1 is not filter2

    def test_get_allowed_tool_names(self):
        """get_allowed_tool_names returns sorted list."""
        names = get_allowed_tool_names()

        assert isinstance(names, list)
        assert len(names) > 0
        assert "web_search" in names
        assert "read_file" in names
        # Should be sorted
        assert names == sorted(names)

    def test_get_blocked_tool_names(self):
        """get_blocked_tool_names returns sorted list."""
        names = get_blocked_tool_names()

        assert isinstance(names, list)
        assert len(names) > 0
        assert "write_file" in names
        assert "gmail_send_message" in names
        # Should be sorted
        assert names == sorted(names)


# =============================================================================
# TOOL ACCESS CONFIG TESTS
# =============================================================================

class TestToolAccessConfig:
    """Test the TOOL_ACCESS_CONFIG dictionary."""

    def test_all_tools_have_required_fields(self):
        """All tools in config have required fields."""
        for tool_name, settings in TOOL_ACCESS_CONFIG.items():
            assert "allowed" in settings, f"{tool_name} missing 'allowed'"
            assert "access" in settings, f"{tool_name} missing 'access'"
            assert "category" in settings, f"{tool_name} missing 'category'"

    def test_blocked_tools_have_reason(self):
        """Blocked tools should have a reason."""
        for tool_name, settings in TOOL_ACCESS_CONFIG.items():
            if not settings.get("allowed"):
                assert "reason" in settings, f"{tool_name} blocked without reason"

    def test_no_write_tools_allowed(self):
        """No tools with 'write' in name should be allowed."""
        for tool_name, settings in TOOL_ACCESS_CONFIG.items():
            if "write" in tool_name.lower():
                assert not settings.get("allowed"), f"{tool_name} should not be allowed"

    def test_no_delete_tools_allowed(self):
        """No tools with 'delete' in name should be allowed."""
        for tool_name, settings in TOOL_ACCESS_CONFIG.items():
            if "delete" in tool_name.lower():
                assert not settings.get("allowed"), f"{tool_name} should not be allowed"

    def test_no_create_tools_allowed(self):
        """No tools with 'create' in name should be allowed (except read context)."""
        for tool_name, settings in TOOL_ACCESS_CONFIG.items():
            if "create" in tool_name.lower():
                assert not settings.get("allowed"), f"{tool_name} should not be allowed"

    def test_no_send_tools_allowed(self):
        """No tools with 'send' in name should be allowed."""
        for tool_name, settings in TOOL_ACCESS_CONFIG.items():
            if "send" in tool_name.lower():
                assert not settings.get("allowed"), f"{tool_name} should not be allowed"

    def test_no_update_tools_allowed(self):
        """No tools with 'update' in name should be allowed."""
        for tool_name, settings in TOOL_ACCESS_CONFIG.items():
            if "update" in tool_name.lower():
                assert not settings.get("allowed"), f"{tool_name} should not be allowed"

    def test_no_execute_tools_allowed(self):
        """No tools with 'execute' in name should be allowed."""
        for tool_name, settings in TOOL_ACCESS_CONFIG.items():
            if "execute" in tool_name.lower():
                assert not settings.get("allowed"), f"{tool_name} should not be allowed"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
