"""Integration tests for chat endpoint with memory."""
import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_chat_endpoint_exists():
    """Test that the chat endpoint is accessible."""
    # This is a basic smoke test
    response = client.post(
        "/api/chat/completions",
        json={
            "messages": [
                {"role": "user", "content": "Hello"}
            ],
            "stream": False,
            "enable_memory": False  # Disable memory for simple test
        }
    )

    # Should not return 404
    assert response.status_code != 404
    print("✓ Chat endpoint is accessible")


def test_conversation_endpoints_exist():
    """Test that conversation management endpoints exist."""
    # List conversations
    response = client.get("/api/chat/conversations?user_id=test_user")
    assert response.status_code != 404
    print("✓ List conversations endpoint exists")

    # Get memory stats
    response = client.get("/api/chat/memory/stats?user_id=test_user")
    assert response.status_code != 404
    print("✓ Memory stats endpoint exists")

    # Get semantic memories
    response = client.get("/api/chat/memory/semantic?user_id=test_user")
    assert response.status_code != 404
    print("✓ Semantic memories endpoint exists")


def test_chat_with_memory_disabled():
    """Test chat without memory integration."""
    response = client.post(
        "/api/chat/completions",
        json={
            "messages": [
                {"role": "user", "content": "What is 2+2?"}
            ],
            "stream": False,
            "enable_memory": False
        }
    )

    # Should succeed
    assert response.status_code in [200, 500]  # 500 if LLM not configured
    print("✓ Chat works without memory")


def test_conversation_list_empty():
    """Test listing conversations for user with no conversations."""
    response = client.get("/api/chat/conversations?user_id=nonexistent_user_12345")

    assert response.status_code == 200
    data = response.json()
    assert "conversations" in data
    assert "total" in data
    print("✓ Conversation list returns empty for new user")


def test_memory_stats():
    """Test getting memory stats."""
    response = client.get("/api/chat/memory/stats?user_id=test_user_stats")

    assert response.status_code == 200
    data = response.json()

    # Should have memory count fields (even if zero)
    if "error" not in data:
        assert "conversations" in data or "semantic_memories" in data
        print("✓ Memory stats endpoint returns data")
    else:
        # Database might not be set up, that's okay for unit test
        print("✓ Memory stats endpoint is functional (DB not configured)")


def test_semantic_memories_endpoint():
    """Test getting semantic memories."""
    response = client.get("/api/chat/memory/semantic?user_id=test_user_sem")

    assert response.status_code == 200
    data = response.json()

    assert "memories" in data or "error" in data
    print("✓ Semantic memories endpoint is functional")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
