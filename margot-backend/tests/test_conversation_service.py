"""Tests for conversation service."""
import pytest
import json
from uuid import UUID
from sqlalchemy import text
from app.database import get_db_session
from app.services.conversation_service import ConversationService
from app.models.conversation import ConversationUpdate
from app.services.memory.short_term import ShortTermMemory


@pytest.fixture
def test_user_id():
    """Return a test user ID."""
    return "test_user_conversation_service"


@pytest.fixture
def conversation_service():
    """Return a ConversationService instance."""
    return ConversationService()


@pytest.fixture
async def test_conversation(test_user_id):
    """Create a test conversation with messages."""
    async with get_db_session() as db:
        memory = ShortTermMemory(user_id=test_user_id)

        # Create conversation
        conv_id = await memory.create_conversation(
            db=db,
            user_id=test_user_id,
            title="Test Conversation"
        )

        # Add some messages
        await memory.add_message(
            db=db,
            conversation_id=conv_id,
            role="user",
            content="What is the weather today?"
        )

        await memory.add_message(
            db=db,
            conversation_id=conv_id,
            role="assistant",
            content="I can help you check the weather. What city are you in?"
        )

        await db.commit()

    return {"id": UUID(conv_id), "user_id": test_user_id}


@pytest.mark.asyncio
async def test_generate_title(conversation_service, test_conversation):
    """Test title generation."""
    async with get_db_session() as db:
        title = await conversation_service.generate_title(
            db=db,
            conversation_id=test_conversation["id"]
        )

        assert title is not None
        assert len(title) <= 50
        assert title != "New Conversation"
        print(f"Generated title: {title}")


@pytest.mark.asyncio
async def test_update_conversation_title(conversation_service, test_conversation):
    """Test updating conversation title."""
    async with get_db_session() as db:
        updated = await conversation_service.update_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            updates=ConversationUpdate(title="Custom Title"),
            user_id=test_conversation["user_id"]
        )

        assert updated.title == "Custom Title"


@pytest.mark.asyncio
async def test_pin_conversation(conversation_service, test_conversation):
    """Test pinning conversation."""
    async with get_db_session() as db:
        updated = await conversation_service.update_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            updates=ConversationUpdate(is_pinned=True),
            user_id=test_conversation["user_id"]
        )

        assert updated.is_pinned is True


@pytest.mark.asyncio
async def test_unpin_conversation(conversation_service, test_conversation):
    """Test unpinning conversation."""
    async with get_db_session() as db:
        # First pin it
        await conversation_service.update_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            updates=ConversationUpdate(is_pinned=True),
            user_id=test_conversation["user_id"]
        )

        # Then unpin it
        updated = await conversation_service.update_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            updates=ConversationUpdate(is_pinned=False),
            user_id=test_conversation["user_id"]
        )

        assert updated.is_pinned is False


@pytest.mark.asyncio
async def test_list_conversations_pagination(conversation_service, test_user_id):
    """Test pagination works correctly."""
    async with get_db_session() as db:
        result = await conversation_service.list_conversations(
            db=db,
            user_id=test_user_id,
            page=1,
            limit=10
        )

        assert "conversations" in result
        assert "total" in result
        assert "page" in result
        assert "limit" in result
        assert "has_more" in result
        assert result["page"] == 1
        assert result["limit"] == 10
        assert len(result["conversations"]) <= 10


@pytest.mark.asyncio
async def test_list_conversations_sorting(conversation_service, test_user_id):
    """Test different sorting options."""
    async with get_db_session() as db:
        # Test recent sort (default)
        result_recent = await conversation_service.list_conversations(
            db=db,
            user_id=test_user_id,
            sort="recent"
        )

        # Test created sort
        result_created = await conversation_service.list_conversations(
            db=db,
            user_id=test_user_id,
            sort="created"
        )

        # Test pinned sort
        result_pinned = await conversation_service.list_conversations(
            db=db,
            user_id=test_user_id,
            sort="pinned"
        )

        assert "conversations" in result_recent
        assert "conversations" in result_created
        assert "conversations" in result_pinned


@pytest.mark.asyncio
async def test_list_pinned_conversations(conversation_service, test_user_id, test_conversation):
    """Test pinned-only filter."""
    async with get_db_session() as db:
        # Pin the test conversation
        await conversation_service.update_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            updates=ConversationUpdate(is_pinned=True),
            user_id=test_user_id
        )

        await db.commit()

        # List only pinned
        result = await conversation_service.list_conversations(
            db=db,
            user_id=test_user_id,
            pinned_only=True
        )

        # All results should be pinned
        for conv in result["conversations"]:
            assert conv.is_pinned is True


@pytest.mark.asyncio
async def test_search_conversations(conversation_service, test_user_id):
    """Test full-text search."""
    async with get_db_session() as db:
        results = await conversation_service.search_conversations(
            db=db,
            user_id=test_user_id,
            query="weather"
        )

        # Should find conversations with "weather" in messages
        assert isinstance(results, list)


@pytest.mark.asyncio
async def test_get_conversation(conversation_service, test_conversation):
    """Test getting single conversation."""
    async with get_db_session() as db:
        conversation = await conversation_service.get_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            user_id=test_conversation["user_id"]
        )

        assert conversation is not None
        assert conversation.id == test_conversation["id"]
        assert conversation.user_id == test_conversation["user_id"]


@pytest.mark.asyncio
async def test_get_conversation_not_found(conversation_service, test_user_id):
    """Test getting non-existent conversation."""
    from uuid import uuid4

    async with get_db_session() as db:
        with pytest.raises(ValueError, match="Conversation not found"):
            await conversation_service.get_conversation(
                db=db,
                conversation_id=uuid4(),
                user_id=test_user_id
            )


@pytest.mark.asyncio
async def test_export_json(conversation_service, test_conversation):
    """Test JSON export."""
    async with get_db_session() as db:
        exported = await conversation_service.export_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            user_id=test_conversation["user_id"],
            format="json"
        )

        # Verify it's valid JSON
        data = json.loads(exported)
        assert "conversation" in data
        assert "messages" in data
        assert isinstance(data["messages"], list)
        assert len(data["messages"]) > 0


@pytest.mark.asyncio
async def test_export_markdown(conversation_service, test_conversation):
    """Test Markdown export."""
    async with get_db_session() as db:
        exported = await conversation_service.export_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            user_id=test_conversation["user_id"],
            format="markdown"
        )

        # Verify it's markdown format
        assert exported.startswith("#")  # Markdown title
        assert "##" in exported  # Message headers
        assert "User" in exported or "Assistant" in exported


@pytest.mark.asyncio
async def test_update_nonexistent_conversation(conversation_service, test_user_id):
    """Test updating a conversation that doesn't exist."""
    from uuid import uuid4

    async with get_db_session() as db:
        with pytest.raises(ValueError, match="Conversation not found or access denied"):
            await conversation_service.update_conversation(
                db=db,
                conversation_id=uuid4(),
                updates=ConversationUpdate(title="Should Fail"),
                user_id=test_user_id
            )


@pytest.mark.asyncio
async def test_update_wrong_user(conversation_service, test_conversation):
    """Test updating conversation as wrong user."""
    async with get_db_session() as db:
        with pytest.raises(ValueError, match="Conversation not found or access denied"):
            await conversation_service.update_conversation(
                db=db,
                conversation_id=test_conversation["id"],
                updates=ConversationUpdate(title="Should Fail"),
                user_id="wrong_user_id"
            )


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
