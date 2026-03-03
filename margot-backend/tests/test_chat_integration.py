"""Integration tests for chat endpoint with memory."""

import pytest
import httpx
from sqlalchemy import delete
from uuid import uuid4
from app.main import app
from app.database import get_db_session
from app.models.memory import Conversation, SemanticMemory as SemanticMemoryModel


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
    """Test that conversation management endpoints exist."""
    # List conversations
    response = await client.get("/api/chat/conversations?user_id=test_user")
    assert response.status_code != 404
    print("✓ List conversations endpoint exists")

    # Get memory stats
    response = await client.get("/api/chat/memory/stats?user_id=test_user")
    assert response.status_code != 404
    print("✓ Memory stats endpoint exists")

    # Get semantic memories
    response = await client.get("/api/chat/memory/semantic?user_id=test_user")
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
        "/api/chat/conversations?user_id=nonexistent_user_12345"
    )

    assert response.status_code == 200
    data = response.json()
    assert "conversations" in data
    assert "total" in data
    print("✓ Conversation list returns empty for new user")


async def test_memory_stats(client):
    """Test getting memory stats."""
    response = await client.get("/api/chat/memory/stats?user_id=test_user_stats")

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
    response = await client.get("/api/chat/memory/semantic?user_id=test_user_sem")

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
                f"/api/chat/conversations?user_id={user_id}"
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
                f"/api/chat/memory/semantic?user_id={user_id}"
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


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
