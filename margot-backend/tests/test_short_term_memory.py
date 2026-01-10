"""Tests for short-term memory service."""
import pytest
from app.database import get_db_session
from app.services.memory.short_term import ShortTermMemory


@pytest.mark.asyncio
async def test_create_conversation():
    """Test creating a new conversation."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        conversation_id = await memory.create_conversation(
            db=db,
            user_id="test_user_123",
            title="Test Conversation"
        )

        assert conversation_id is not None
        assert isinstance(conversation_id, str)
        print(f"✓ Created conversation: {conversation_id}")


@pytest.mark.asyncio
async def test_add_and_retrieve_messages():
    """Test adding messages and retrieving them."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        # Create conversation
        conversation_id = await memory.create_conversation(
            db=db,
            user_id="test_user_123",
            title="Message Test"
        )

        # Add user message
        msg1_id = await memory.add_message(
            db=db,
            conversation_id=conversation_id,
            role="user",
            content="Hello Margot!"
        )

        # Add assistant message
        msg2_id = await memory.add_message(
            db=db,
            conversation_id=conversation_id,
            role="assistant",
            content="Hello! How can I help you today?"
        )

        # Retrieve messages
        messages = await memory.get_recent_messages(
            db=db,
            conversation_id=conversation_id
        )

        assert len(messages) == 2
        assert messages[0]["role"] == "user"
        assert messages[0]["content"] == "Hello Margot!"
        assert messages[1]["role"] == "assistant"
        assert messages[1]["content"] == "Hello! How can I help you today?"
        print(f"✓ Added and retrieved {len(messages)} messages")


@pytest.mark.asyncio
async def test_tool_call_storage():
    """Test storing messages with tool calls."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        conversation_id = await memory.create_conversation(
            db=db,
            user_id="test_user_123"
        )

        # Assistant makes tool call
        await memory.add_message(
            db=db,
            conversation_id=conversation_id,
            role="assistant",
            content="Let me search for that.",
            tool_calls={
                "calls": [
                    {
                        "id": "call_123",
                        "type": "function",
                        "function": {
                            "name": "web_search",
                            "arguments": '{"query": "test"}'
                        }
                    }
                ]
            }
        )

        # Add tool result
        await memory.add_message(
            db=db,
            conversation_id=conversation_id,
            role="tool",
            content="Search results found",
            tool_results={
                "results": [
                    {
                        "tool_call_id": "call_123",
                        "output": "Found 5 results"
                    }
                ]
            }
        )

        messages = await memory.get_recent_messages(
            db=db,
            conversation_id=conversation_id
        )

        assert len(messages) == 2
        assert messages[0]["tool_calls"] is not None
        assert messages[1]["tool_results"] is not None
        print("✓ Tool calls and results stored correctly")


@pytest.mark.asyncio
async def test_message_limit():
    """Test message retrieval with limit."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        conversation_id = await memory.create_conversation(
            db=db,
            user_id="test_user_123"
        )

        # Add 15 messages
        for i in range(15):
            await memory.add_message(
                db=db,
                conversation_id=conversation_id,
                role="user" if i % 2 == 0 else "assistant",
                content=f"Message {i}"
            )

        # Get only 10 messages
        messages = await memory.get_recent_messages(
            db=db,
            conversation_id=conversation_id,
            limit=10
        )

        assert len(messages) == 10
        # Should get the 10 most recent messages in chronological order
        print(f"✓ Retrieved {len(messages)} messages with limit")


@pytest.mark.asyncio
async def test_get_conversation():
    """Test retrieving conversation metadata."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        conversation_id = await memory.create_conversation(
            db=db,
            user_id="test_user_123",
            title="Metadata Test",
            metadata={"source": "api", "version": "1.0"}
        )

        conversation = await memory.get_conversation(
            db=db,
            conversation_id=conversation_id
        )

        assert conversation is not None
        assert conversation["title"] == "Metadata Test"
        assert conversation["user_id"] == "test_user_123"
        assert conversation["metadata"]["source"] == "api"
        print("✓ Retrieved conversation metadata")


@pytest.mark.asyncio
async def test_list_conversations():
    """Test listing user conversations."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        # Create multiple conversations
        conv_ids = []
        for i in range(3):
            conv_id = await memory.create_conversation(
                db=db,
                user_id="test_user_list",
                title=f"Conversation {i}"
            )
            conv_ids.append(conv_id)

        # List conversations
        conversations = await memory.list_conversations(
            db=db,
            user_id="test_user_list"
        )

        assert len(conversations) >= 3
        # Should be ordered by most recent first
        print(f"✓ Listed {len(conversations)} conversations for user")


@pytest.mark.asyncio
async def test_update_message():
    """Test updating a message."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        conversation_id = await memory.create_conversation(
            db=db,
            user_id="test_user_123"
        )

        message_id = await memory.add_message(
            db=db,
            conversation_id=conversation_id,
            role="user",
            content="Original content"
        )

        # Update the message
        success = await memory.update(
            memory_id=message_id,
            db=db,
            content="Updated content"
        )

        assert success is True

        # Verify update
        messages = await memory.get_recent_messages(
            db=db,
            conversation_id=conversation_id
        )

        assert messages[0]["content"] == "Updated content"
        print("✓ Message updated successfully")


@pytest.mark.asyncio
async def test_delete_message():
    """Test deleting a message."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        conversation_id = await memory.create_conversation(
            db=db,
            user_id="test_user_123"
        )

        # Add two messages
        msg1_id = await memory.add_message(
            db=db,
            conversation_id=conversation_id,
            role="user",
            content="Message 1"
        )

        msg2_id = await memory.add_message(
            db=db,
            conversation_id=conversation_id,
            role="assistant",
            content="Message 2"
        )

        # Delete first message
        success = await memory.delete(
            memory_id=msg1_id,
            db=db
        )

        assert success is True

        # Verify deletion
        messages = await memory.get_recent_messages(
            db=db,
            conversation_id=conversation_id
        )

        assert len(messages) == 1
        assert messages[0]["content"] == "Message 2"
        print("✓ Message deleted successfully")


@pytest.mark.asyncio
async def test_conversation_not_found():
    """Test retrieving non-existent conversation."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        conversation = await memory.get_conversation(
            db=db,
            conversation_id="00000000-0000-0000-0000-000000000000"
        )

        assert conversation is None
        print("✓ Non-existent conversation returns None")


@pytest.mark.asyncio
async def test_message_with_metadata():
    """Test adding message with metadata."""
    memory = ShortTermMemory(user_id="test_user")

    async with get_db_session() as db:
        conversation_id = await memory.create_conversation(
            db=db,
            user_id="test_user_123"
        )

        await memory.add_message(
            db=db,
            conversation_id=conversation_id,
            role="assistant",
            content="Response from model",
            metadata={
                "model": "qwen3-235b",
                "tokens": 150,
                "temperature": 0.7
            }
        )

        messages = await memory.get_recent_messages(
            db=db,
            conversation_id=conversation_id
        )

        assert messages[0]["metadata"]["model"] == "qwen3-235b"
        assert messages[0]["metadata"]["tokens"] == 150
        print("✓ Message metadata stored correctly")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
