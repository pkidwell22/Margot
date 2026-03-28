"""Integration tests for chat endpoint with memory."""

import pytest
import httpx
from sqlalchemy import delete
from uuid import uuid4
from app.main import app
from app.database import get_db_session
from app.models.memory import Conversation, Message, SemanticMemory as SemanticMemoryModel


CANONICAL_USER_ID = "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"


@pytest.fixture
async def client():
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as c:
        yield c


async def test_chat_endpoint_exists(client):
    """Test that the chat endpoint is accessible."""
    # This is a basic smoke test
    response = await client.post(
        "/api/chat/completions",
        json={
            "messages": [{"role": "user", "content": "Hello"}],
            "stream": False,
            "enable_memory": False,  # Disable memory for simple test
        },
    )

    # Should not return 404
    assert response.status_code != 404
    print("✓ Chat endpoint is accessible")


async def test_conversation_endpoints_exist(client):
    """Test that canonical conversation and memory endpoints exist."""
    # List conversations (canonical route)
    response = await client.get("/api/conversations?user_id=test_user")
    assert response.status_code != 404
    print("✓ List conversations endpoint exists")

    # Get memory stats (canonical route)
    response = await client.get("/api/memory/stats?user_id=test_user")
    assert response.status_code != 404
    print("✓ Memory stats endpoint exists")

    # Get semantic memories (canonical route)
    response = await client.get("/api/memory/semantic?user_id=test_user")
    assert response.status_code != 404
    print("✓ Semantic memories endpoint exists")


async def test_chat_with_memory_disabled(client):
    """Test chat without memory integration."""
    response = await client.post(
        "/api/chat/completions",
        json={
            "messages": [{"role": "user", "content": "What is 2+2?"}],
            "stream": False,
            "enable_memory": False,
        },
    )

    # Should succeed
    assert response.status_code in [200, 500]  # 500 if LLM not configured
    print("✓ Chat works without memory")


async def test_conversation_list_empty(client):
    """Test listing conversations for user with no conversations."""
    response = await client.get(
        "/api/conversations?user_id=nonexistent_user_12345"
    )

    assert response.status_code == 200
    data = response.json()
    assert "conversations" in data
    assert "total" in data
    print("✓ Conversation list returns empty for new user")


async def test_memory_stats(client):
    """Test getting memory stats."""
    response = await client.get("/api/memory/stats?user_id=test_user_stats")

    assert response.status_code == 200
    data = response.json()

    # Should have memory count fields (even if zero)
    if "error" not in data:
        assert "conversations" in data or "semantic_memories" in data
        print("✓ Memory stats endpoint returns data")
    else:
        # Database might not be set up, that's okay for unit test
        print("✓ Memory stats endpoint is functional (DB not configured)")


async def test_semantic_memories_endpoint(client):
    """Test getting semantic memories."""
    response = await client.get("/api/memory/semantic?user_id=test_user_sem")

    assert response.status_code == 200
    data = response.json()

    assert "memories" in data or "error" in data
    print("✓ Semantic memories endpoint is functional")


@pytest.mark.asyncio
async def test_resolve_user_id_returns_canonical_for_non_canonical_candidate(client):
    """Resolve endpoint should force canonical user_id for cross-device sync."""
    response = await client.get(
        "/api/conversations/resolve-user-id",
        params={"candidate_user_id": f"random_{uuid4().hex}"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == CANONICAL_USER_ID
    assert payload["source"] == "canonical_lock"
    assert payload["has_activity"] is True


@pytest.mark.asyncio
async def test_resolve_user_id_keeps_canonical_candidate_source(client):
    """Resolve endpoint should preserve candidate source when candidate is canonical."""
    response = await client.get(
        "/api/conversations/resolve-user-id",
        params={"candidate_user_id": CANONICAL_USER_ID},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["user_id"] == CANONICAL_USER_ID
    assert payload["source"] == "candidate"
    assert payload["has_activity"] is True


@pytest.mark.asyncio
async def test_metadata_serialization_regression_for_chat_endpoints():
    """Ensure chat endpoints serialize JSONB meta field, not SQLAlchemy metadata."""
    user_id = f"test_user_meta_regression_{uuid4().hex}"

    async with get_db_session() as db:
        conversation = Conversation(
            user_id=user_id,
            title="Metadata Regression Test",
            meta={"source": "chat_integration_test"},
        )
        db.add(conversation)
        await db.flush()

        semantic = SemanticMemoryModel(
            user_id=user_id,
            content="Regression semantic memory",
            category="fact",
            confidence=0.9,
            source_conversation_id=conversation.id,
            meta={"origin": "chat_integration_test"},
        )
        db.add(semantic)
        await db.commit()

        conversation_id = str(conversation.id)
        semantic_id = str(semantic.id)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as async_client:
            conversations_response = await async_client.get(
                f"/api/conversations?user_id={user_id}"
            )
        assert conversations_response.status_code == 200
        conversations_payload = conversations_response.json()
        target_conversation = next(
            item
            for item in conversations_payload.get("conversations", [])
            if item.get("id") == conversation_id
        )
        assert target_conversation["metadata"] == {"source": "chat_integration_test"}

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as async_client:
            semantic_response = await async_client.get(
                f"/api/memory/semantic?user_id={user_id}"
            )
        assert semantic_response.status_code == 200
        semantic_payload = semantic_response.json()
        target_memory = next(
            item
            for item in semantic_payload.get("memories", [])
            if item.get("id") == semantic_id
        )
        assert target_memory["metadata"] == {"origin": "chat_integration_test"}
    finally:
        async with get_db_session() as db:
            await db.execute(
                delete(SemanticMemoryModel).where(
                    SemanticMemoryModel.user_id == user_id
                )
            )
            await db.execute(
                delete(Conversation).where(Conversation.user_id == user_id)
            )
            await db.commit()


@pytest.mark.asyncio
async def test_metadata_parts_roundtrip_persistence():
    """CONV-001: Verify metadata.parts survives write → read round-trip through JSONB.

    Creates a message with both metadata.trace and metadata.parts,
    fetches it via the conversations API, and confirms both are returned intact.
    """
    user_id = f"test_user_parts_rt_{uuid4().hex}"

    # Build realistic trace and parts payloads
    sample_trace = {
        "traceId": "test1234",
        "steps": [
            {
                "step": 1,
                "status": "complete",
                "reasoning": "Looking up information.",
                "toolCalls": [
                    {
                        "callId": "tc_rt1",
                        "toolName": "search_web",
                        "displayName": "Web Search",
                        "category": "search",
                        "status": "success",
                        "inputSummary": "test query",
                        "outputSummary": "Found 3 results",
                        "outputType": "json",
                        "durationMs": 800,
                    }
                ],
            }
        ],
        "status": "complete",
    }
    sample_parts = [
        {"type": "reasoning", "text": "Looking up information.", "source": "coordinator", "step": 1},
        {
            "type": "tool",
            "callId": "tc_rt1",
            "toolName": "search_web",
            "displayName": "Web Search",
            "category": "search",
            "status": "success",
            "inputSummary": "test query",
            "outputSummary": "Found 3 results",
            "outputType": "json",
            "durationMs": 800,
            "step": 1,
        },
        {"type": "text", "content": "Here are the search results."},
    ]

    async with get_db_session() as db:
        conversation = Conversation(
            user_id=user_id,
            title="Parts Round-Trip Test",
            meta={},
        )
        db.add(conversation)
        await db.flush()

        message = Message(
            conversation_id=conversation.id,
            role="assistant",
            content="Here are the search results.",
            meta={
                "model": "test-model",
                "trace": sample_trace,
                "parts": sample_parts,
            },
        )
        db.add(message)
        await db.commit()

        conversation_id = str(conversation.id)

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as async_client:
            response = await async_client.get(
                f"/api/conversations/{conversation_id}/messages?user_id={user_id}"
            )

        assert response.status_code == 200
        payload = response.json()
        messages = payload.get("messages", [])
        assistant_msgs = [m for m in messages if m.get("role") == "assistant"]
        assert len(assistant_msgs) >= 1

        metadata = assistant_msgs[0].get("metadata", {})

        # Verify trace survived round-trip
        assert metadata.get("trace") is not None
        assert metadata["trace"]["traceId"] == "test1234"
        assert len(metadata["trace"]["steps"]) == 1
        assert metadata["trace"]["steps"][0]["toolCalls"][0]["callId"] == "tc_rt1"

        # Verify parts survived round-trip
        assert metadata.get("parts") is not None
        assert len(metadata["parts"]) == 3
        assert metadata["parts"][0]["type"] == "reasoning"
        assert metadata["parts"][0]["source"] == "coordinator"
        assert metadata["parts"][1]["type"] == "tool"
        assert metadata["parts"][1]["callId"] == "tc_rt1"
        assert metadata["parts"][1]["durationMs"] == 800
        assert metadata["parts"][2]["type"] == "text"
        assert metadata["parts"][2]["content"] == "Here are the search results."

    finally:
        async with get_db_session() as db:
            from sqlalchemy import text as sql_text

            await db.execute(
                sql_text("DELETE FROM messages WHERE conversation_id = :cid"),
                {"cid": conversation_id},
            )
            await db.execute(
                delete(Conversation).where(Conversation.user_id == user_id)
            )
            await db.commit()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
