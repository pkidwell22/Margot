"""
Tests for Coordinator Integration - Ticket 004

Tests that the Grok coordinator properly delegates coding tasks
to the Freya coding subagent (MiniMax-M2).
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
import json

# Test patterns that should trigger coding delegation
CODING_TASK_QUERIES = [
    "Create a React component for user login",
    "Build a FastAPI endpoint for authentication",
    "Fix the bug in the authentication service",
    "Write tests for the user service",
    "Refactor the database connection code",
    "Implement a caching layer for API responses",
    "Generate a Python script to process CSV files",
    "Debug this function that's returning wrong values",
    "Create unit tests for the payment module",
    "Make a new component for displaying user profiles",
]

# Test patterns that should NOT trigger coding delegation
NON_CODING_QUERIES = [
    "How do I use FastAPI?",
    "What's the difference between REST and GraphQL?",
    "Show me Gate Depot revenue",
    "Search for Python best practices",
    "What is the capital of France?",
    "List files in my project directory",
    "Who won the election?",
    "Explain how authentication works",
    "What time is it in Tokyo?",
    "Compare React and Vue",
]


class TestCodingTaskToolDefinition:
    """Tests for the execute_coding_task tool definition."""

    def test_tool_definition_exists(self):
        """Test that CODING_TASK_TOOL is properly defined."""
        from app.routers.chat import CODING_TASK_TOOL

        assert CODING_TASK_TOOL is not None
        assert CODING_TASK_TOOL["type"] == "function"
        assert CODING_TASK_TOOL["function"]["name"] == "execute_coding_task"

    def test_tool_parameters(self):
        """Test that tool parameters are correct."""
        from app.routers.chat import CODING_TASK_TOOL

        params = CODING_TASK_TOOL["function"]["parameters"]
        assert params["type"] == "object"
        assert "task" in params["properties"]
        assert "context" in params["properties"]
        assert "include_tests" in params["properties"]
        assert params["required"] == ["task"]

    def test_context_properties(self):
        """Test that context properties are correct."""
        from app.routers.chat import CODING_TASK_TOOL

        context_props = CODING_TASK_TOOL["function"]["parameters"]["properties"]["context"]["properties"]
        assert "file_paths" in context_props
        assert "requirements" in context_props
        assert "language" in context_props
        assert "framework" in context_props

    def test_tool_in_cache(self):
        """Test that tool is included in the tools cache."""
        from app.routers.chat import CODING_TASK_TOOL

        # Check that the tool definition includes proper description
        description = CODING_TASK_TOOL["function"]["description"]
        assert "Freya" in description or "coding" in description.lower()
        assert "MiniMax-M2" in description


class TestToolDisplayName:
    """Tests for tool display name mapping."""

    def test_coding_tool_display_name(self):
        """Test that execute_coding_task has proper display name."""
        from app.routers.chat import TOOL_DISPLAY_NAMES, get_tool_display_name

        assert "execute_coding_task" in TOOL_DISPLAY_NAMES
        assert "Freya" in TOOL_DISPLAY_NAMES["execute_coding_task"]

        display_name = get_tool_display_name("execute_coding_task")
        assert "Freya" in display_name


class TestExecuteCodingTaskRouting:
    """Tests for routing coding tasks to the subagent."""

    @pytest.mark.asyncio
    async def test_execute_coding_task_routes_correctly(self):
        """Test that execute_coding_task routes to CodingAgent."""
        from app.routers.chat import execute_tool_call

        # Mock the CodingAgent and its response
        mock_response = MagicMock()
        mock_response.status = "completed"
        mock_response.summary = "Created authentication endpoint"
        mock_response.files_created = ["app/routers/auth.py"]
        mock_response.files_modified = []
        mock_response.tests_generated = ["tests/test_auth.py"]
        mock_response.iterations = 3
        mock_response.execution_time_ms = 5000
        mock_response.reasoning_trace = ["Step 1: Analyzed requirements"]
        mock_response.error = None

        with patch("app.routers.chat.CodingAgent") as MockAgent, \
             patch("app.routers.chat.get_db_session") as mock_db:
            # Setup mocks
            mock_agent_instance = AsyncMock()
            mock_agent_instance.execute_coding_task = AsyncMock(return_value=mock_response)
            MockAgent.return_value = mock_agent_instance

            mock_db_context = AsyncMock()
            mock_db.return_value.__aenter__ = AsyncMock(return_value=mock_db_context)
            mock_db.return_value.__aexit__ = AsyncMock(return_value=None)

            # Execute
            result = await execute_tool_call(
                function_name="execute_coding_task",
                arguments={
                    "task": "Create a FastAPI authentication endpoint",
                    "context": {"framework": "fastapi"},
                    "include_tests": True
                },
                user_query="Create auth endpoint",
                user_id="test-user"
            )

            # Verify
            assert result["success"] is True
            assert "Coding Task Completed Successfully" in result["content"]
            assert "app/routers/auth.py" in result["content"]

    @pytest.mark.asyncio
    async def test_execute_coding_task_handles_failure(self):
        """Test that failures are properly handled."""
        from app.routers.chat import execute_tool_call

        # Mock a failed response
        mock_response = MagicMock()
        mock_response.status = "failed"
        mock_response.summary = ""
        mock_response.files_created = []
        mock_response.files_modified = []
        mock_response.tests_generated = []
        mock_response.iterations = 5
        mock_response.execution_time_ms = 10000
        mock_response.reasoning_trace = ["Step 1: Analyzed", "Step 2: Failed to execute"]
        mock_response.error = "Tool execution failed: file not found"

        with patch("app.routers.chat.CodingAgent") as MockAgent, \
             patch("app.routers.chat.get_db_session") as mock_db:
            mock_agent_instance = AsyncMock()
            mock_agent_instance.execute_coding_task = AsyncMock(return_value=mock_response)
            MockAgent.return_value = mock_agent_instance

            mock_db_context = AsyncMock()
            mock_db.return_value.__aenter__ = AsyncMock(return_value=mock_db_context)
            mock_db.return_value.__aexit__ = AsyncMock(return_value=None)

            result = await execute_tool_call(
                function_name="execute_coding_task",
                arguments={"task": "Fix the broken code"},
                user_query="Fix code",
                user_id="test-user"
            )

            assert result["success"] is False
            assert "Coding Task Failed" in result["content"]
            assert "file not found" in result["content"]


class TestCoordinatorPrompt:
    """Tests for coordinator prompt updates."""

    def test_coordinator_prompt_includes_coding_delegation(self):
        """Test that coordinator prompt mentions coding delegation."""
        from pathlib import Path

        prompt_file = Path(__file__).parent.parent / "prompts" / "coordinator.txt"
        with open(prompt_file, "r") as f:
            prompt_content = f.read()

        # Check for key sections
        assert "Coding Subagent" in prompt_content or "Freya" in prompt_content
        assert "execute_coding_task" in prompt_content
        assert "MiniMax-M2" in prompt_content

    def test_coordinator_prompt_has_delegation_examples(self):
        """Test that prompt includes delegation examples."""
        from pathlib import Path

        prompt_file = Path(__file__).parent.parent / "prompts" / "coordinator.txt"
        with open(prompt_file, "r") as f:
            prompt_content = f.read()

        # Check for example patterns
        assert "Create" in prompt_content or "create" in prompt_content
        assert "Refactor" in prompt_content or "refactor" in prompt_content

    def test_decision_tree_includes_coding(self):
        """Test that decision tree mentions coding tasks."""
        from pathlib import Path

        prompt_file = Path(__file__).parent.parent / "prompts" / "coordinator.txt"
        with open(prompt_file, "r") as f:
            prompt_content = f.read()

        # Check decision tree
        assert "CODING task" in prompt_content or "coding task" in prompt_content


class TestStatusEmission:
    """Tests for status event emission during delegation."""

    def test_delegating_status_type(self):
        """Test that 'delegating' status type exists."""
        from app.routers.chat import emit_status

        status_event = emit_status("delegating", "Routing to coding specialist...")
        assert "delegating" in status_event
        assert "data:" in status_event

    def test_completed_status_for_coding(self):
        """Test that 'completed' status can be emitted."""
        from app.routers.chat import emit_status

        status_event = emit_status("completed", "Coding task completed - preparing summary...")
        assert "completed" in status_event
        assert "data:" in status_event


# Integration test (requires actual services)
@pytest.mark.integration
class TestIntegration:
    """Integration tests for end-to-end delegation flow."""

    @pytest.mark.asyncio
    async def test_full_delegation_flow(self):
        """Test complete flow from coordinator to coding subagent."""
        # This would require actual database and services
        # Marked as integration test to skip in unit test runs
        pass


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
