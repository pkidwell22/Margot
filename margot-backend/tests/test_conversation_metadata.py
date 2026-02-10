"""Tests for conversation metadata auto-update trigger."""

import pytest
import asyncio
from datetime import datetime
from uuid import UUID
from sqlalchemy import text
from app.database import get_db_session
from app.services.memory.short_term import ShortTermMemory


@pytest.fixture
def test_user_id():
    """Return a test user ID."""
    return "test_user_metadata_trigger"


@pytest.mark.asyncio
async def test_message_count_increments(test_user_id):
    """Test that message_count increments on message insert."""
    memory = ShortTermMemory(user_id=test_user_id)

    # Create conversation and add first message
    async with get_db_session() as db:
        conv_id = await memory.create_conversation(
            db=db, user_id=test_user_id, title="Test Count Increment"
        )
        await db.commit()

        # Get initial count using the same session
        result = await db.execute(
            text("SELECT message_count FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        row = result.fetchone()
        initial_count = row[0]

        # Add message
        await memory.add_message(
            db=db, conversation_id=conv_id, role="user", content="Test message 1"
        )
        await db.commit()

        # Verify count incremented
        result = await db.execute(
            text("SELECT message_count FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        row = result.fetchone()
        new_count = row[0]

        assert new_count == initial_count + 1

        # Add another message
        await memory.add_message(
            db=db, conversation_id=conv_id, role="assistant", content="Test response"
        )
        await db.commit()

        # Verify count incremented again
        result = await db.execute(
            text("SELECT message_count FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        row = result.fetchone()
        final_count = row[0]

        assert final_count == initial_count + 2


@pytest.mark.asyncio
async def test_last_message_at_updates(test_user_id):
    """Test that last_message_at updates on new message."""
    memory = ShortTermMemory(user_id=test_user_id)

    async with get_db_session() as db:
        # Create conversation
        conv_id = await memory.create_conversation(
            db=db, user_id=test_user_id, title="Test Timestamp Update"
        )
        await db.commit()

        # Get initial timestamp
        result = await db.execute(
            text("SELECT last_message_at FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        row = result.fetchone()
        initial_time = row[0]

        # Wait a moment to ensure timestamp difference
        await asyncio.sleep(0.2)

        # Add message
        await memory.add_message(
            db=db,
            conversation_id=conv_id,
            role="user",
            content="Test message with timestamp",
        )
        await db.commit()

        # Verify timestamp updated
        result = await db.execute(
            text("SELECT last_message_at FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        row = result.fetchone()
        new_time = row[0]

        assert new_time > initial_time


@pytest.mark.asyncio
async def test_updated_at_updates(test_user_id):
    """Test that updated_at updates when message is added."""
    memory = ShortTermMemory(user_id=test_user_id)

    async with get_db_session() as db:
        # Create conversation
        conv_id = await memory.create_conversation(
            db=db, user_id=test_user_id, title="Test Updated At"
        )
        await db.commit()

        # Get initial updated_at
        result = await db.execute(
            text("SELECT updated_at FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        row = result.fetchone()
        initial_updated = row[0]

        # Wait a moment
        await asyncio.sleep(0.2)

        # Add message
        await memory.add_message(
            db=db,
            conversation_id=conv_id,
            role="user",
            content="Trigger updated_at change",
        )
        await db.commit()

        # Verify updated_at changed
        result = await db.execute(
            text("SELECT updated_at FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        row = result.fetchone()
        new_updated = row[0]

        assert new_updated > initial_updated


@pytest.mark.asyncio
async def test_trigger_with_multiple_messages(test_user_id):
    """Test trigger handles multiple rapid message inserts."""
    memory = ShortTermMemory(user_id=test_user_id)

    async with get_db_session() as db:
        # Create conversation
        conv_id = await memory.create_conversation(
            db=db, user_id=test_user_id, title="Test Multiple Messages"
        )
        await db.commit()

        # Add multiple messages rapidly
        messages = [
            ("user", "Message 1"),
            ("assistant", "Response 1"),
            ("user", "Message 2"),
            ("assistant", "Response 2"),
            ("user", "Message 3"),
        ]

        for role, content in messages:
            await memory.add_message(
                db=db, conversation_id=conv_id, role=role, content=content
            )

        await db.commit()

        # Verify final count
        result = await db.execute(
            text("SELECT message_count FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        row = result.fetchone()
        final_count = row[0]

        assert final_count == len(messages)


@pytest.mark.asyncio
async def test_preview_text_tracks_latest_user_or_assistant_message(test_user_id):
    """Trigger should keep preview_text in sync with latest user/assistant message."""
    memory = ShortTermMemory(user_id=test_user_id)

    async with get_db_session() as db:
        conv_id = await memory.create_conversation(
            db=db, user_id=test_user_id, title="Test Preview Updates"
        )
        await db.commit()

        # User message sets preview.
        await memory.add_message(
            db=db, conversation_id=conv_id, role="user", content="First user preview"
        )
        await db.commit()

        result = await db.execute(
            text("SELECT preview_text FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        assert result.fetchone()[0] == "First user preview"

        # Tool/system message should not overwrite preview.
        await memory.add_message(
            db=db,
            conversation_id=conv_id,
            role="tool",
            content="Tool output that should not replace preview",
        )
        await db.commit()

        result = await db.execute(
            text("SELECT preview_text FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        assert result.fetchone()[0] == "First user preview"

        # Assistant message should update preview to latest assistant content.
        await memory.add_message(
            db=db,
            conversation_id=conv_id,
            role="assistant",
            content="Latest assistant preview",
        )
        await db.commit()

        result = await db.execute(
            text("SELECT preview_text FROM conversations WHERE id = :conv_id"),
            {"conv_id": UUID(conv_id)},
        )
        assert result.fetchone()[0] == "Latest assistant preview"


@pytest.mark.asyncio
async def test_new_columns_exist(test_user_id):
    """Test that all new columns exist and have proper defaults."""
    memory = ShortTermMemory(user_id=test_user_id)

    async with get_db_session() as db:
        # Create conversation
        conv_id = await memory.create_conversation(
            db=db, user_id=test_user_id, title="Test New Columns"
        )
        await db.commit()

        # Verify all new columns exist with proper defaults
        result = await db.execute(
            text("""
                SELECT is_pinned, pin_order, last_message_at, message_count, token_count, preview_text
                FROM conversations WHERE id = :conv_id
            """),
            {"conv_id": UUID(conv_id)},
        )
        row = result.fetchone()

        assert row is not None
        assert row[0] == False  # is_pinned
        assert row[1] is None  # pin_order
        assert row[2] is not None  # last_message_at
        assert isinstance(row[2], datetime)
        assert row[3] == 0  # message_count
        assert row[4] == 0  # token_count
        assert row[5] is None  # preview_text


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
