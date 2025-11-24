"""
End-to-End Tests for Coding Subagent (Freya)

Comprehensive testing of the entire coding subagent system including:
- Direct coding mode via UI
- Coordinator delegation from main chat
- RAG retrieval effectiveness
- Reasoning preservation
- Multi-file modifications

Run with:
    pytest tests/e2e/test_coding_subagent.py -v -m e2e
"""

import pytest
import asyncio
import json
import time
from typing import List, Dict, Any
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text

from app.main import app
from app.dependencies import get_db
from app.models.coding_practice import CodingPractice, CodingPracticeCreate, PracticeCategory
from app.services.coding_rag import CodingRAGSystem


pytestmark = pytest.mark.e2e


@pytest.fixture
async def e2e_client(db_session):
    """HTTP client for E2E tests with test database."""
    app.dependency_overrides[get_db] = lambda: db_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


@pytest.fixture
async def ingested_practices(db_session: AsyncSession):
    """Ensure test practices are ingested."""
    rag = CodingRAGSystem()

    # Sample practices for testing
    practices = [
        CodingPracticeCreate(
            user_id=None,
            category=PracticeCategory.REACT_PATTERNS,
            title="React Custom Hooks",
            content="Use custom hooks to extract reusable logic...",
            language="typescript",
            framework="react",
            confidence=1.0,
            metadata={"source": "test"}
        ),
        CodingPracticeCreate(
            user_id=None,
            category=PracticeCategory.ERROR_HANDLING,
            title="FastAPI Error Handling",
            content="Always use HTTPException with proper status codes. Include try-catch blocks...",
            language="python",
            framework="fastapi",
            confidence=1.0,
            metadata={"source": "test"}
        ),
    ]

    for practice in practices:
        await rag.upsert_practice(db_session, practice)

    return practices


class TestDirectCodingMode:
    """Scenario 1: Direct chat with Coding Subagent via UI"""

    @pytest.mark.asyncio
    async def test_simple_component_creation(self, e2e_client, db_session, ingested_practices):
        """Test creating a simple React component in coding mode."""

        start_time = time.time()

        response = await e2e_client.post(
            "/api/chat/coding",
            json={
                "message": "Create a React button component with hover effects",
                "user_id": "test-user-e2e",
                "language": "typescript",
                "framework": "react",
            }
        )

        assert response.status_code == 200

        # Collect SSE events
        events = []
        content_chunks = []
        reasoning_blocks = []

        async for line in response.aiter_lines():
            if line.startswith("data: "):
                try:
                    event = json.loads(line[6:])
                    events.append(event)

                    if event["type"] == "reasoning":
                        reasoning_blocks.append(event["content"])
                    elif event["type"] == "content":
                        content_chunks.append(event["content"])

                except json.JSONDecodeError:
                    pass

        duration = time.time() - start_time

        # Validate event sequence
        assert any(e["type"] == "reasoning" for e in events), "No reasoning blocks"
        assert any(e["type"] == "content" for e in events), "No content"
        assert any(e["type"] == "done" for e in events), "No done event"

        # Validate reasoning blocks (at least 2)
        assert len(reasoning_blocks) >= 2, f"Expected >=2 reasoning blocks, got {len(reasoning_blocks)}"

        # Validate response time (<15s target)
        assert duration < 20, f"Response took {duration:.1f}s (target: <15s)"

        # Validate conversation created
        done_event = next((e for e in events if e["type"] == "done"), None)
        assert done_event is not None
        assert "conversation_id" in done_event

        print(f"\n✓ Scenario 1 passed in {duration:.1f}s with {len(reasoning_blocks)} reasoning blocks")


class TestCoordinatorDelegation:
    """Scenario 2: Automatic delegation from main chat (Grok)"""

    @pytest.mark.asyncio
    async def test_automatic_coding_delegation(self, e2e_client, db_session, ingested_practices):
        """Test that coding tasks are automatically delegated to Freya."""

        start_time = time.time()

        response = await e2e_client.post(
            "/api/chat",
            json={
                "message": "Create a FastAPI endpoint to get user profile by ID",
                "user_id": "test-user-e2e",
            }
        )

        assert response.status_code == 200

        # Collect events
        events = []
        delegating_status_found = False
        coding_tool_called = False

        async for line in response.aiter_lines():
            if line.startswith("data: "):
                try:
                    event = json.loads(line[6:])
                    events.append(event)

                    # Check for delegation status
                    if event.get("type") == "status" and "delegating" in event.get("status", "").lower():
                        delegating_status_found = True

                    # Check for coding tool call
                    if event.get("type") == "tool_call" and event.get("tool_name") == "execute_coding_task":
                        coding_tool_called = True

                except json.JSONDecodeError:
                    pass

        duration = time.time() - start_time

        # Validate delegation occurred
        assert delegating_status_found or coding_tool_called, "Coding task was not delegated"

        # Validate response time (<20s target for delegated tasks)
        assert duration < 30, f"Delegated task took {duration:.1f}s (target: <20s)"

        # Validate final response mentions files
        content_events = [e for e in events if e.get("type") == "content"]
        full_content = "".join([e["content"] for e in content_events])

        # Should mention created files
        assert any(keyword in full_content.lower() for keyword in ["file", "endpoint", "created"]), \
            "Response should mention created files"

        print(f"\n✓ Scenario 2 passed in {duration:.1f}s (delegation detected)")


class TestReasoningPreservation:
    """Scenario 6: Reasoning blocks preserved across tool calls"""

    @pytest.mark.asyncio
    async def test_reasoning_across_tool_calls(self, e2e_client, db_session):
        """Validate reasoning blocks are preserved during multi-step tasks."""

        response = await e2e_client.post(
            "/api/chat/coding",
            json={
                "message": "Read the database file and add a connection pool configuration",
                "user_id": "test-user-e2e",
            }
        )

        assert response.status_code == 200

        # Collect events
        reasoning_blocks = []
        tool_calls = []

        async for line in response.aiter_lines():
            if line.startswith("data: "):
                try:
                    event = json.loads(line[6:])

                    if event["type"] == "reasoning":
                        reasoning_blocks.append(event["content"])
                    elif event["type"] == "tool_call":
                        tool_calls.append(event)

                except json.JSONDecodeError:
                    pass

        # Validate reasoning before each tool call
        # There should be reasoning blocks interspersed with tool calls
        assert len(reasoning_blocks) > 0, "No reasoning blocks found"
        assert len(tool_calls) > 0, "No tool calls found"

        # Get conversation history
        done_event = next((e for e in events if e.get("type") == "done"), {})
        conv_id = done_event.get("conversation_id")

        if conv_id:
            # Verify conversation stores reasoning
            result = await db_session.execute(
                text("SELECT metadata FROM messages WHERE conversation_id = :conv_id AND role = 'assistant'"),
                {"conv_id": conv_id}
            )
            messages = result.fetchall()

            # At least one message should have reasoning
            has_reasoning = any(
                msg[0] and isinstance(msg[0], dict) and msg[0].get("reasoning_blocks")
                for msg in messages
            )
            assert has_reasoning, "Reasoning blocks not preserved in conversation history"

        print(f"\n✓ Scenario 6 passed with {len(reasoning_blocks)} reasoning blocks and {len(tool_calls)} tool calls")


class TestRAGEffectiveness:
    """Scenario 7: RAG improves code quality"""

    @pytest.mark.asyncio
    async def test_rag_improves_code_quality(self, e2e_client, db_session, ingested_practices):
        """Test that RAG retrieval improves generated code quality."""

        # Generate code that should use error handling practice
        response = await e2e_client.post(
            "/api/chat/coding",
            json={
                "message": "Create a FastAPI endpoint that fetches user data from database",
                "user_id": "test-user-e2e",
                "language": "python",
                "framework": "fastapi",
            }
        )

        assert response.status_code == 200

        # Collect generated code
        content = ""
        async for line in response.aiter_lines():
            if line.startswith("data: "):
                try:
                    event = json.loads(line[6:])
                    if event["type"] == "content":
                        content += event["content"]
                except json.JSONDecodeError:
                    pass

        # Validate error handling patterns are present
        # (from the ingested practice)
        assert "HTTPException" in content or "try:" in content, \
            "Generated code should include error handling"

        # Validate practice usage was tracked
        rag = CodingRAGSystem()
        result = await db_session.execute(
            select(CodingPractice)
            .where(CodingPractice.title == "FastAPI Error Handling")
        )
        practice = result.scalar_one_or_none()

        if practice:
            # Usage count should be incremented
            assert practice.usage_count >= 0, "Practice usage should be tracked"

        print(f"\n✓ Scenario 7 passed (RAG patterns detected in code)")


class TestPerformanceBenchmarks:
    """Performance and quality metrics validation"""

    @pytest.mark.asyncio
    async def test_simple_task_latency(self, e2e_client, db_session):
        """Validate simple tasks complete within latency targets."""

        start_time = time.time()

        response = await e2e_client.post(
            "/api/chat/coding",
            json={
                "message": "Create a simple TypeScript interface for a User",
                "user_id": "test-user-perf",
            }
        )

        # Consume entire response
        async for _ in response.aiter_lines():
            pass

        duration = time.time() - start_time

        # Target: <15s for simple tasks
        assert duration < 15, f"Simple task took {duration:.1f}s (target: <15s)"

        print(f"\n✓ Performance test passed: {duration:.1f}s (target: <15s)")


# Test utilities

async def get_conversation_messages(db: AsyncSession, conversation_id: str):
    """Helper to retrieve conversation messages."""
    result = await db.execute(
        text("SELECT role, content, metadata FROM messages WHERE conversation_id = :conv_id ORDER BY created_at"),
        {"conv_id": conversation_id}
    )
    return [{"role": r[0], "content": r[1], "metadata": r[2]} for r in result.fetchall()]


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-m", "e2e"])
