"""Comprehensive tests for Freya coding subagent."""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID

from app.database import get_db_session
from app.services.coding_agent import CodingAgent, get_coding_agent
from app.services.coding_rag import CodingRAGSystem
from app.models.coding_task import (
    CodingTaskRequest,
    CodingTaskResponse,
    ReasoningDetail
)
from app.models.coding_practice import (
    PracticeCategory,
    CodingPracticeCreate
)


@pytest.mark.asyncio
async def test_coding_agent_initialization():
    """Test that CodingAgent initializes correctly."""
    agent = CodingAgent()

    assert agent.MODEL == "minimax/minimax-m2"
    assert agent.TEMPERATURE == 0.3
    assert agent.MAX_TOKENS == 8192
    assert len(agent.tools) == 11

    # Verify tool names
    tool_names = [t["function"]["name"] for t in agent.tools]
    assert "read_file" in tool_names
    assert "write_file" in tool_names
    assert "list_directory" in tool_names
    assert "search_files" in tool_names
    assert "execute_command" in tool_names
    # Git tools
    assert "git_start_task" in tool_names
    assert "git_commit" in tool_names
    assert "git_undo_last_change" in tool_names
    assert "git_status" in tool_names
    assert "git_diff" in tool_names
    assert "git_finish_task" in tool_names


@pytest.mark.asyncio
async def test_coding_agent_singleton():
    """Test that get_coding_agent returns singleton."""
    agent1 = get_coding_agent()
    agent2 = get_coding_agent()

    assert agent1 is agent2


@pytest.mark.asyncio
async def test_system_prompt_generation():
    """Test system prompt includes best practices."""
    agent = CodingAgent()

    # Create mock practices
    class MockPractice:
        title = "Test Practice"
        category = PracticeCategory.REACT_PATTERNS
        language = "typescript"
        framework = "react"
        confidence = 0.95
        success_rate = 0.9
        content = "Always use custom hooks for logic separation."

    practices = [MockPractice()]

    prompt = agent._build_system_prompt(
        task="Create a React component",
        practices=practices,
        context={"project": "test"},
        include_tests=True
    )

    # Verify prompt contains expected sections
    assert "Freya" in prompt
    assert "Test Practice" in prompt
    assert "custom hooks" in prompt
    assert "Test Generation" in prompt
    assert "read_file" in prompt
    assert "write_file" in prompt


@pytest.mark.asyncio
async def test_system_prompt_without_tests():
    """Test system prompt generation without test instructions."""
    agent = CodingAgent()

    prompt = agent._build_system_prompt(
        task="Create a simple function",
        practices=[],
        context={},
        include_tests=False
    )

    assert "Test Generation" not in prompt
    assert "Freya" in prompt


@pytest.mark.asyncio
async def test_tool_execution_read_file():
    """Test read_file tool execution."""
    agent = CodingAgent()

    # Mock Desktop Commander
    mock_dc = AsyncMock()
    mock_dc.call_tool.return_value = {
        "success": True,
        "content": "file contents here"
    }

    with patch("app.services.coding_agent.settings") as mock_settings:
        mock_settings.coding_agent_sandbox_enabled = False
        mock_settings.coding_agent_allowed_paths = []
        with patch.object(agent, '_get_desktop_commander', return_value=mock_dc):
            result = await agent._execute_tool(
                tool_name="read_file",
                arguments={"path": "/test/file.py"},
                files_modified=[],
                files_created=[],
                tests_generated=[]
            )

    assert result["success"] is True
    assert result["path"] == "/test/file.py"
    mock_dc.call_tool.assert_called_with("read_file", {"path": "/test/file.py"})


@pytest.mark.asyncio
async def test_tool_execution_write_file_new():
    """Test write_file tool execution for new file."""
    agent = CodingAgent()

    files_created = []
    files_modified = []

    # Mock Desktop Commander
    mock_dc = AsyncMock()
    mock_dc.call_tool.side_effect = [
        {"success": False},  # read_file check returns not found
        {"success": True}    # write_file succeeds
    ]

    with patch("app.services.coding_agent.settings") as mock_settings:
        mock_settings.coding_agent_sandbox_enabled = False
        mock_settings.coding_agent_allowed_paths = []
        with patch.object(agent, '_get_desktop_commander', return_value=mock_dc):
            result = await agent._execute_tool(
                tool_name="write_file",
                arguments={"path": "/test/new_file.py", "content": "print('hello')"},
                files_modified=files_modified,
                files_created=files_created,
                tests_generated=[]
            )

    assert result["success"] is True
    assert result["is_new"] is True
    assert "/test/new_file.py" in files_created
    assert len(files_modified) == 0


@pytest.mark.asyncio
async def test_tool_execution_write_file_existing():
    """Test write_file tool execution for existing file."""
    agent = CodingAgent()

    files_created = []
    files_modified = []

    # Mock Desktop Commander
    mock_dc = AsyncMock()
    mock_dc.call_tool.side_effect = [
        {"success": True, "content": "existing content"},  # read_file succeeds
        {"success": True}  # write_file succeeds
    ]

    with patch("app.services.coding_agent.settings") as mock_settings:
        mock_settings.coding_agent_sandbox_enabled = False
        mock_settings.coding_agent_allowed_paths = []
        with patch.object(agent, '_get_desktop_commander', return_value=mock_dc):
            result = await agent._execute_tool(
                tool_name="write_file",
                arguments={"path": "/test/existing.py", "content": "updated"},
                files_modified=files_modified,
                files_created=files_created,
                tests_generated=[]
            )

    assert result["success"] is True
    assert result["is_new"] is False
    assert "/test/existing.py" in files_modified
    assert len(files_created) == 0


@pytest.mark.asyncio
async def test_tool_execution_tracks_test_files():
    """Test that test files are tracked in tests_generated."""
    agent = CodingAgent()

    tests_generated = []

    # Mock Desktop Commander
    mock_dc = AsyncMock()
    mock_dc.call_tool.side_effect = [
        {"success": False},  # read_file check
        {"success": True}    # write_file
    ]

    with patch("app.services.coding_agent.settings") as mock_settings:
        mock_settings.coding_agent_sandbox_enabled = False
        mock_settings.coding_agent_allowed_paths = []
        with patch.object(agent, '_get_desktop_commander', return_value=mock_dc):
            await agent._execute_tool(
                tool_name="write_file",
                arguments={"path": "/test/test_feature.py", "content": "def test_foo(): pass"},
                files_modified=[],
                files_created=[],
                tests_generated=tests_generated
            )

    assert "/test/test_feature.py" in tests_generated


@pytest.mark.asyncio
async def test_tool_execution_execute_command():
    """Test execute_command tool execution."""
    agent = CodingAgent()

    mock_dc = AsyncMock()
    mock_dc.call_tool.return_value = {
        "success": True,
        "content": "tests passed"
    }

    with patch.object(agent, '_get_desktop_commander', return_value=mock_dc):
        result = await agent._execute_tool(
            tool_name="execute_command",
            arguments={"command": "pytest", "timeout": 60},
            files_modified=[],
            files_created=[],
            tests_generated=[]
        )

    assert result["success"] is True
    mock_dc.call_tool.assert_called_with(
        "execute_command",
        {"command": "pytest", "timeout": 60}
    )


@pytest.mark.asyncio
async def test_tool_execution_unknown_tool():
    """Test handling of unknown tool."""
    agent = CodingAgent()

    result = await agent._execute_tool(
        tool_name="unknown_tool",
        arguments={},
        files_modified=[],
        files_created=[],
        tests_generated=[]
    )

    assert result["success"] is False
    assert "Unknown tool" in result["error"]


@pytest.mark.asyncio
async def test_coding_task_request_validation():
    """Test CodingTaskRequest validation."""
    # Valid request
    request = CodingTaskRequest(
        task="Create a function to calculate fibonacci numbers",
        user_id="test-user"
    )
    assert request.max_iterations == 20
    assert request.include_tests is True

    # Custom options
    request2 = CodingTaskRequest(
        task="Refactor the authentication module",
        user_id="test-user",
        max_iterations=10,
        include_tests=False,
        language="python",
        framework="fastapi"
    )
    assert request2.max_iterations == 10
    assert request2.include_tests is False
    assert request2.language == "python"


@pytest.mark.asyncio
async def test_coding_task_request_validation_error():
    """Test CodingTaskRequest validation errors."""
    # Task too short
    with pytest.raises(ValueError):
        CodingTaskRequest(
            task="short",
            user_id="test-user"
        )

    # Max iterations out of range
    with pytest.raises(ValueError):
        CodingTaskRequest(
            task="A valid task description",
            user_id="test-user",
            max_iterations=50  # Max is 30
        )


@pytest.mark.asyncio
async def test_reasoning_detail_model():
    """Test ReasoningDetail model."""
    rd = ReasoningDetail(
        type="reasoning.text",
        format="anthropic-claude-v1",
        text="<think>Let me analyze this...</think>",
        index=0
    )

    assert rd.type == "reasoning.text"
    assert rd.text.startswith("<think>")


@pytest.mark.asyncio
async def test_coding_task_response_model():
    """Test CodingTaskResponse model."""
    from uuid import uuid4

    response = CodingTaskResponse(
        task_id=uuid4(),
        status="completed",
        iterations=3,
        files_modified=["file1.py"],
        files_created=["file2.py"],
        tests_generated=["test_file.py"],
        summary="Successfully created feature",
        reasoning_trace=["Step 1", "Step 2"],
        practices_used=[uuid4()],
        execution_time_ms=5000,
        token_usage={"prompt": 1000, "completion": 500}
    )

    assert response.status == "completed"
    assert len(response.files_modified) == 1
    assert response.execution_time_ms == 5000


@pytest.mark.asyncio
async def test_execute_coding_task_with_rag():
    """Test coding task execution retrieves practices from RAG."""
    agent = CodingAgent()
    rag = CodingRAGSystem()

    async with get_db_session() as db:
        # Create a test practice
        practice = CodingPracticeCreate(
            category=PracticeCategory.FASTAPI_PATTERNS,
            title="Async Database Operations",
            content="Always use async database operations with AsyncSession for non-blocking I/O.",
            language="python",
            framework="fastapi",
            confidence=0.95
        )

        practice_id = await rag.upsert_practice(db, practice)

        # Mock LLM to return a simple completion (no tool calls)
        mock_response = {
            "content": "Task completed successfully. I created the endpoint.",
            "usage": {"prompt_tokens": 500, "completion_tokens": 100},
            "tool_calls": None
        }

        with patch.object(agent.llm_service, 'get_completion', return_value=mock_response):
            request = CodingTaskRequest(
                task="Create a FastAPI endpoint for user registration",
                user_id="test-user",
                language="python",
                framework="fastapi",
                max_iterations=5
            )

            response = await agent.execute_coding_task(db, request)

        assert response.status == "completed"
        assert len(response.practices_used) > 0
        assert response.iterations == 1

        # Cleanup
        await rag.delete_practice(db, practice_id)


@pytest.mark.asyncio
async def test_execute_coding_task_max_iterations():
    """Test that max iterations is respected."""
    agent = CodingAgent()

    async with get_db_session() as db:
        # Mock LLM to always return tool calls (never completes)
        mock_response = {
            "content": "",
            "usage": {"prompt_tokens": 100, "completion_tokens": 50},
            "tool_calls": [
                MagicMock(
                    id="call_1",
                    function=MagicMock(
                        name="read_file",
                        arguments='{"path": "/test/file.py"}'
                    )
                )
            ]
        }

        # Mock tool execution
        mock_dc = AsyncMock()
        mock_dc.call_tool.return_value = {"success": True, "content": "file content"}

        with patch.object(agent.llm_service, 'get_completion', return_value=mock_response):
            with patch.object(agent, '_get_desktop_commander', return_value=mock_dc):
                request = CodingTaskRequest(
                    task="A task that never completes",
                    user_id="test-user",
                    max_iterations=3
                )

                response = await agent.execute_coding_task(db, request)

        assert response.status == "partial"
        assert response.iterations == 3
        assert "Max iterations" in response.error


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
