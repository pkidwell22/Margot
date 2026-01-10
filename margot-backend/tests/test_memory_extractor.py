"""Comprehensive tests for Memory Extractor service."""
import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.memory.extractor import MemoryExtractor
from app.services.llm_service import LLMService


@pytest.fixture
def mock_llm_service():
    """Create a mock LLM service for testing."""
    service = MagicMock(spec=LLMService)
    service.get_completion = AsyncMock()
    return service


@pytest.fixture
def extractor(mock_llm_service):
    """Create a MemoryExtractor with mocked LLM service."""
    return MemoryExtractor(llm_service=mock_llm_service)


def test_extractor_initialization():
    """Test MemoryExtractor can be initialized."""
    extractor = MemoryExtractor()
    assert extractor is not None
    assert extractor.llm_service is not None
    print("✓ MemoryExtractor initialized successfully")


def test_format_messages():
    """Test message formatting for LLM."""
    extractor = MemoryExtractor()

    messages = [
        {"role": "user", "content": "Hello!"},
        {"role": "assistant", "content": "Hi there!"},
        {"role": "user", "content": "How are you?"},
    ]

    formatted = extractor._format_messages(messages)

    assert "User: Hello!" in formatted
    assert "Assistant: Hi there!" in formatted
    assert "User: How are you?" in formatted
    print("✓ Message formatting works correctly")


def test_format_messages_with_tools():
    """Test message formatting including tool calls."""
    extractor = MemoryExtractor()

    messages = [
        {"role": "user", "content": "Search for Python tutorials"},
        {"role": "assistant", "content": "I'll search for that", "tool_calls": ["web_search"]},
        {"role": "tool", "content": "Results", "tool_results": {"count": 10}},
    ]

    formatted = extractor._format_messages_with_tools(messages)

    assert "User: Search for Python tutorials" in formatted
    assert "Tool Call" in formatted or "Tool Result" in formatted
    print("✓ Tool message formatting works correctly")


def test_has_tool_calls():
    """Test detection of tool usage in conversations."""
    extractor = MemoryExtractor()

    # Messages with tool calls
    messages_with_tools = [
        {"role": "user", "content": "Test"},
        {"role": "assistant", "content": "Response", "tool_calls": ["search"]},
    ]

    assert extractor._has_tool_calls(messages_with_tools) is True

    # Messages without tool calls
    messages_without_tools = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi"},
    ]

    assert extractor._has_tool_calls(messages_without_tools) is False
    print("✓ Tool call detection works correctly")


@pytest.mark.asyncio
async def test_extract_semantic_memories_empty_conversation(extractor):
    """Test semantic extraction with empty or too-short conversation."""
    # Empty messages
    result = await extractor.extract_semantic_memories([])
    assert result == []

    # Single message (too short)
    result = await extractor.extract_semantic_memories([
        {"role": "user", "content": "Hi"}
    ])
    assert result == []
    print("✓ Handles empty/short conversations correctly")


@pytest.mark.asyncio
async def test_extract_semantic_memories_success(extractor, mock_llm_service):
    """Test successful semantic memory extraction."""
    # Mock LLM response
    mock_response = {
        "content": """{
            "semantic_memories": [
                {
                    "content": "User prefers Python for backend development",
                    "category": "preference",
                    "confidence": 0.95
                },
                {
                    "content": "User is building an AI assistant called Margot",
                    "category": "context",
                    "confidence": 1.0
                }
            ]
        }"""
    }
    mock_llm_service.get_completion.return_value = mock_response

    messages = [
        {"role": "user", "content": "I love using Python for my projects"},
        {"role": "assistant", "content": "Python is great for many use cases"},
        {"role": "user", "content": "I'm working on Margot, an AI assistant"},
    ]

    result = await extractor.extract_semantic_memories(messages, conversation_id="test_123")

    assert len(result) == 2
    assert result[0]["content"] == "User prefers Python for backend development"
    assert result[0]["category"] == "preference"
    assert result[0]["confidence"] == 0.95
    assert result[0]["source_conversation_id"] == "test_123"
    assert result[1]["category"] == "context"
    print("✓ Semantic memory extraction works correctly")


@pytest.mark.asyncio
async def test_extract_semantic_memories_invalid_json(extractor, mock_llm_service):
    """Test handling of invalid JSON responses."""
    # Mock invalid JSON response
    mock_response = {
        "content": "This is not valid JSON!"
    }
    mock_llm_service.get_completion.return_value = mock_response

    messages = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there"},
    ]

    result = await extractor.extract_semantic_memories(messages)

    assert result == []
    print("✓ Handles invalid JSON gracefully")


@pytest.mark.asyncio
async def test_create_episodic_summary_too_short(extractor):
    """Test episodic summary with too-short conversation."""
    # Less than 5 messages
    messages = [
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello"},
    ]

    result = await extractor.create_episodic_summary(messages, conversation_id="test")

    assert result is None
    print("✓ Skips episodic summary for short conversations")


@pytest.mark.asyncio
async def test_create_episodic_summary_success(extractor, mock_llm_service):
    """Test successful episodic summary creation."""
    # Mock LLM response
    mock_response = {
        "content": """{
            "summary": "User and assistant discussed Python development and building AI assistants",
            "key_topics": ["python", "ai_development", "margot"],
            "importance": 0.7
        }"""
    }
    mock_llm_service.get_completion.return_value = mock_response

    messages = [
        {"role": "user", "content": "Tell me about Python"},
        {"role": "assistant", "content": "Python is a versatile language"},
        {"role": "user", "content": "I'm building an AI assistant"},
        {"role": "assistant", "content": "That's exciting!"},
        {"role": "user", "content": "It's called Margot"},
    ]

    result = await extractor.create_episodic_summary(messages, conversation_id="test_456")

    assert result is not None
    assert "summary" in result
    assert "key_topics" in result
    assert "importance" in result
    assert result["importance"] == 0.7
    assert len(result["key_topics"]) == 3
    print("✓ Episodic summary creation works correctly")


@pytest.mark.asyncio
async def test_create_episodic_summary_importance_clamping(extractor, mock_llm_service):
    """Test that importance scores are clamped to valid range."""
    # Mock response with out-of-range importance
    mock_response = {
        "content": """{
            "summary": "Test conversation",
            "key_topics": ["test"],
            "importance": 1.5
        }"""
    }
    mock_llm_service.get_completion.return_value = mock_response

    messages = [
        {"role": "user", "content": "Test"},
        {"role": "assistant", "content": "Response"},
        {"role": "user", "content": "More"},
        {"role": "assistant", "content": "Even more"},
        {"role": "user", "content": "Last"},
    ]

    result = await extractor.create_episodic_summary(messages, conversation_id="test")

    assert result["importance"] == 1.0  # Clamped to maximum
    print("✓ Importance score clamping works")


@pytest.mark.asyncio
async def test_identify_workflow_patterns_no_tools(extractor):
    """Test workflow detection skips conversations without tool calls."""
    messages = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there"},
        {"role": "user", "content": "How are you?"},
        {"role": "assistant", "content": "I'm doing well"},
    ]

    result = await extractor.identify_workflow_patterns(messages)

    assert result is None
    print("✓ Skips workflow detection for conversations without tools")


@pytest.mark.asyncio
async def test_identify_workflow_patterns_too_short(extractor):
    """Test workflow detection skips short conversations."""
    messages = [
        {"role": "user", "content": "Search", "tool_calls": ["search"]},
        {"role": "assistant", "content": "Done"},
    ]

    result = await extractor.identify_workflow_patterns(messages)

    assert result is None
    print("✓ Skips workflow detection for short conversations")


@pytest.mark.asyncio
async def test_identify_workflow_patterns_success(extractor, mock_llm_service):
    """Test successful workflow pattern detection."""
    # Mock LLM response with workflow
    mock_response = {
        "content": """{
            "name": "Data Analysis Workflow",
            "description": "Search, analyze, and report on data",
            "workflow_template": {
                "steps": [
                    {"action": "search", "tool": "web_search"},
                    {"action": "analyze", "description": "Extract insights"},
                    {"action": "report", "format": "markdown"}
                ],
                "variables": ["query"],
                "expected_duration": "2 minutes"
            },
            "tags": ["analysis", "reporting"]
        }"""
    }
    mock_llm_service.get_completion.return_value = mock_response

    messages = [
        {"role": "user", "content": "Search for AI trends"},
        {"role": "assistant", "content": "Searching...", "tool_calls": ["web_search"]},
        {"role": "tool", "content": "Results", "tool_results": {"count": 10}},
        {"role": "assistant", "content": "Analyzing..."},
        {"role": "assistant", "content": "Here's the report"},
    ]

    result = await extractor.identify_workflow_patterns(messages)

    assert result is not None
    assert result["name"] == "Data Analysis Workflow"
    assert "workflow_template" in result
    assert len(result["workflow_template"]["steps"]) == 3
    assert result["tags"] == ["analysis", "reporting"]
    print("✓ Workflow pattern detection works correctly")


@pytest.mark.asyncio
async def test_identify_workflow_patterns_none_found(extractor, mock_llm_service):
    """Test workflow detection when no pattern is found."""
    # Mock LLM response indicating no workflow
    mock_response = {
        "content": '{"workflow": null}'
    }
    mock_llm_service.get_completion.return_value = mock_response

    messages = [
        {"role": "user", "content": "Random task", "tool_calls": ["tool"]},
        {"role": "assistant", "content": "Done"},
        {"role": "user", "content": "Another thing"},
        {"role": "assistant", "content": "Okay"},
        {"role": "user", "content": "Something else"},
    ]

    result = await extractor.identify_workflow_patterns(messages)

    assert result is None
    print("✓ Correctly handles no workflow pattern found")


@pytest.mark.asyncio
async def test_extraction_error_handling(extractor, mock_llm_service):
    """Test that extraction methods handle LLM errors gracefully."""
    # Mock LLM to raise exception
    mock_llm_service.get_completion.side_effect = Exception("LLM API error")

    messages = [
        {"role": "user", "content": "Test"},
        {"role": "assistant", "content": "Response"},
    ]

    # Should not raise, should return empty/None
    semantic_result = await extractor.extract_semantic_memories(messages)
    assert semantic_result == []

    episodic_result = await extractor.create_episodic_summary(
        messages + [{"role": "user", "content": "More"}] * 3,
        conversation_id="test"
    )
    assert episodic_result is None

    workflow_result = await extractor.identify_workflow_patterns(
        messages + [{"role": "user", "content": "More", "tool_calls": ["tool"]}] * 3
    )
    assert workflow_result is None

    print("✓ Error handling works correctly across all extraction methods")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
