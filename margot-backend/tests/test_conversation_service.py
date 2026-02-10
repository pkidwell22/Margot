"""Tests for conversation service."""

import pytest
import json
import io
import zipfile
from datetime import datetime
from uuid import UUID, uuid4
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


async def _create_conversation_with_message(
    db,
    user_id: str,
    title: str,
    message: str,
    conversation_type: str = "main",
) -> UUID:
    """Create a conversation and add a single user message."""
    memory = ShortTermMemory(user_id=user_id)
    conversation_id = await memory.create_conversation(
        db=db,
        user_id=user_id,
        title=title,
        conversation_type=conversation_type,
    )
    await memory.add_message(
        db=db,
        conversation_id=conversation_id,
        role="user",
        content=message,
    )
    return UUID(conversation_id)


@pytest.fixture
async def test_conversation(test_user_id):
    """Create a test conversation with messages."""
    async with get_db_session() as db:
        memory = ShortTermMemory(user_id=test_user_id)

        # Create conversation
        conv_id = await memory.create_conversation(
            db=db, user_id=test_user_id, title="Test Conversation"
        )

        # Add some messages
        await memory.add_message(
            db=db,
            conversation_id=conv_id,
            role="user",
            content="What is the weather today?",
        )

        await memory.add_message(
            db=db,
            conversation_id=conv_id,
            role="assistant",
            content="I can help you check the weather. What city are you in?",
        )

        await db.commit()

    return {"id": UUID(conv_id), "user_id": test_user_id}


@pytest.mark.asyncio
async def test_generate_title(conversation_service, test_conversation):
    """Test title generation."""
    async with get_db_session() as db:
        title = await conversation_service.generate_title(
            db=db, conversation_id=test_conversation["id"]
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
            user_id=test_conversation["user_id"],
        )

        assert updated.title == "Custom Title"


@pytest.mark.asyncio
async def test_pin_conversation(conversation_service, test_conversation):
    """Test pinning conversation."""
    async with get_db_session() as db:
        updated = await conversation_service.update_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            updates=ConversationUpdate(title=None, is_pinned=True),
            user_id=test_conversation["user_id"],
        )

        assert updated.is_pinned is True
        assert updated.pin_order is not None


@pytest.mark.asyncio
async def test_unpin_conversation(conversation_service, test_conversation):
    """Test unpinning conversation."""
    async with get_db_session() as db:
        # First pin it
        await conversation_service.update_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            updates=ConversationUpdate(title=None, is_pinned=True),
            user_id=test_conversation["user_id"],
        )

        # Then unpin it
        updated = await conversation_service.update_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            updates=ConversationUpdate(title=None, is_pinned=False),
            user_id=test_conversation["user_id"],
        )

        assert updated.is_pinned is False
        assert updated.pin_order is None


@pytest.mark.asyncio
async def test_pinning_assigns_bottom_pin_order(conversation_service):
    """Newly pinned conversations should append to the end of pinned order."""
    user_id = f"test_user_pin_order_append_{uuid4().hex}"

    async with get_db_session() as db:
        first_conversation = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Pin Order One",
            message="pin order one",
        )
        second_conversation = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Pin Order Two",
            message="pin order two",
        )
        await db.commit()

        first_pinned = await conversation_service.update_conversation(
            db=db,
            conversation_id=first_conversation,
            updates=ConversationUpdate(title=None, is_pinned=True),
            user_id=user_id,
        )
        second_pinned = await conversation_service.update_conversation(
            db=db,
            conversation_id=second_conversation,
            updates=ConversationUpdate(title=None, is_pinned=True),
            user_id=user_id,
        )

        assert first_pinned.pin_order is not None
        assert second_pinned.pin_order is not None
        assert second_pinned.pin_order > first_pinned.pin_order


@pytest.mark.asyncio
async def test_reorder_pinned_conversations_persists_deterministic_order(
    conversation_service,
):
    """Pinned reorder should persist requested order with sequential pin_order values."""
    user_id = f"test_user_pin_reorder_{uuid4().hex}"

    async with get_db_session() as db:
        conversation_a = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Reorder A",
            message="reorder a",
        )
        conversation_b = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Reorder B",
            message="reorder b",
        )
        conversation_c = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Reorder C",
            message="reorder c",
        )
        await db.commit()

        await conversation_service.update_conversation(
            db=db,
            conversation_id=conversation_a,
            updates=ConversationUpdate(title=None, is_pinned=True),
            user_id=user_id,
        )
        await conversation_service.update_conversation(
            db=db,
            conversation_id=conversation_b,
            updates=ConversationUpdate(title=None, is_pinned=True),
            user_id=user_id,
        )
        await conversation_service.update_conversation(
            db=db,
            conversation_id=conversation_c,
            updates=ConversationUpdate(title=None, is_pinned=True),
            user_id=user_id,
        )

        requested_order = [conversation_c, conversation_a, conversation_b]
        reorder_result = await conversation_service.reorder_pinned_conversations(
            db=db,
            user_id=user_id,
            ordered_ids=requested_order,
        )

        assert reorder_result["ordered_ids"] == requested_order
        assert reorder_result["updated_count"] == 3

        pinned_rows = await db.execute(
            text(
                """
                SELECT id, pin_order
                FROM conversations
                WHERE user_id = :user_id AND is_pinned = TRUE
                ORDER BY pin_order ASC
                """
            ),
            {"user_id": user_id},
        )
        ordered_rows = pinned_rows.fetchall()

        assert [UUID(str(row.id)) for row in ordered_rows] == requested_order
        assert [row.pin_order for row in ordered_rows] == [0, 1, 2]


@pytest.mark.asyncio
async def test_bulk_delete_conversations_removes_selected_unpinned_conversations(
    conversation_service,
):
    """Bulk delete should remove only selected unpinned conversations."""
    user_id = f"test_user_bulk_delete_success_{uuid4().hex}"

    async with get_db_session() as db:
        keep_conversation = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Keep Conversation",
            message="keep me",
        )
        delete_conversation_a = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Delete Conversation A",
            message="delete a",
        )
        delete_conversation_b = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Delete Conversation B",
            message="delete b",
        )
        await db.commit()

        delete_result = await conversation_service.bulk_delete_conversations(
            db=db,
            user_id=user_id,
            ids=[delete_conversation_b, delete_conversation_a],
        )

        assert delete_result["deleted_ids"] == [
            delete_conversation_b,
            delete_conversation_a,
        ]
        assert delete_result["deleted_count"] == 2

        remaining_rows = await db.execute(
            text(
                """
                SELECT id
                FROM conversations
                WHERE user_id = :user_id
                """
            ),
            {"user_id": user_id},
        )
        remaining_ids = {UUID(str(row.id)) for row in remaining_rows.fetchall()}

        assert keep_conversation in remaining_ids
        assert delete_conversation_a not in remaining_ids
        assert delete_conversation_b not in remaining_ids


@pytest.mark.asyncio
async def test_bulk_delete_conversations_supports_cross_page_selection(
    conversation_service,
):
    """Bulk delete should work for IDs selected from different pagination slices."""
    user_id = f"test_user_bulk_delete_cross_page_{uuid4().hex}"

    async with get_db_session() as db:
        for index in range(7):
            await _create_conversation_with_message(
                db,
                user_id=user_id,
                title=f"Paged Conversation {index + 1}",
                message=f"paged message {index + 1}",
            )
        await db.commit()

        first_page = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=3,
            sort="recent",
        )
        second_page = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=2,
            limit=3,
            sort="recent",
        )

        assert len(first_page["conversations"]) == 3
        assert len(second_page["conversations"]) == 3

        selected_ids = [
            first_page["conversations"][1].id,
            second_page["conversations"][0].id,
            second_page["conversations"][2].id,
        ]

        delete_result = await conversation_service.bulk_delete_conversations(
            db=db,
            user_id=user_id,
            ids=selected_ids,
        )

        assert delete_result["deleted_ids"] == selected_ids
        assert delete_result["deleted_count"] == len(selected_ids)

        refreshed_page = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=10,
            sort="recent",
        )
        remaining_ids = {
            conversation.id for conversation in refreshed_page["conversations"]
        }

        assert refreshed_page["total"] == 4
        for conversation_id in selected_ids:
            assert conversation_id not in remaining_ids


@pytest.mark.asyncio
async def test_reorder_pinned_conversations_rejects_stale_order_after_unpin(
    conversation_service,
):
    """Reorder should fail deterministically if another client unpinned an included ID."""
    user_id = f"test_user_pin_reorder_stale_{uuid4().hex}"

    async with get_db_session() as db:
        conversation_a = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Stale Reorder A",
            message="stale reorder a",
        )
        conversation_b = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Stale Reorder B",
            message="stale reorder b",
        )
        conversation_c = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Stale Reorder C",
            message="stale reorder c",
        )
        await db.commit()

        for conversation_id in (conversation_a, conversation_b, conversation_c):
            await conversation_service.update_conversation(
                db=db,
                conversation_id=conversation_id,
                updates=ConversationUpdate(title=None, is_pinned=True),
                user_id=user_id,
            )

        stale_requested_order = [conversation_c, conversation_a, conversation_b]

        await conversation_service.update_conversation(
            db=db,
            conversation_id=conversation_b,
            updates=ConversationUpdate(title=None, is_pinned=False),
            user_id=user_id,
        )

        with pytest.raises(
            ValueError, match="Cannot reorder unpinned or unknown conversations"
        ):
            await conversation_service.reorder_pinned_conversations(
                db=db,
                user_id=user_id,
                ordered_ids=stale_requested_order,
            )

        pinned_rows = await db.execute(
            text(
                """
                SELECT id
                FROM conversations
                WHERE user_id = :user_id AND is_pinned = TRUE
                ORDER BY pin_order ASC NULLS LAST, id ASC
                """
            ),
            {"user_id": user_id},
        )
        remaining_pinned_ids = [UUID(str(row.id)) for row in pinned_rows.fetchall()]

        assert remaining_pinned_ids == [conversation_a, conversation_c]


@pytest.mark.asyncio
async def test_reorder_pinned_conversations_appends_unmentioned_items_in_existing_order(
    conversation_service,
):
    """Partial reorder requests should append untouched pinned conversations deterministically."""
    user_id = f"test_user_pin_reorder_partial_{uuid4().hex}"

    async with get_db_session() as db:
        conversation_a = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Partial Reorder A",
            message="partial reorder a",
        )
        conversation_b = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Partial Reorder B",
            message="partial reorder b",
        )
        conversation_c = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Partial Reorder C",
            message="partial reorder c",
        )
        conversation_d = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Partial Reorder D",
            message="partial reorder d",
        )
        await db.commit()

        for conversation_id in (
            conversation_a,
            conversation_b,
            conversation_c,
            conversation_d,
        ):
            await conversation_service.update_conversation(
                db=db,
                conversation_id=conversation_id,
                updates=ConversationUpdate(title=None, is_pinned=True),
                user_id=user_id,
            )

        reorder_result = await conversation_service.reorder_pinned_conversations(
            db=db,
            user_id=user_id,
            ordered_ids=[conversation_c, conversation_a],
        )

        assert reorder_result["ordered_ids"] == [
            conversation_c,
            conversation_a,
            conversation_b,
            conversation_d,
        ]
        assert reorder_result["updated_count"] == 4

        pinned_rows = await db.execute(
            text(
                """
                SELECT id, pin_order
                FROM conversations
                WHERE user_id = :user_id AND is_pinned = TRUE
                ORDER BY pin_order ASC
                """
            ),
            {"user_id": user_id},
        )
        ordered_rows = pinned_rows.fetchall()

        assert [UUID(str(row.id)) for row in ordered_rows] == [
            conversation_c,
            conversation_a,
            conversation_b,
            conversation_d,
        ]
        assert [row.pin_order for row in ordered_rows] == [0, 1, 2, 3]


@pytest.mark.asyncio
async def test_bulk_delete_conversations_rejects_pinned_items(conversation_service):
    """Bulk delete should reject pinned conversations until they are unpinned."""
    user_id = f"test_user_bulk_delete_pinned_{uuid4().hex}"

    async with get_db_session() as db:
        pinned_conversation = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Pinned Conversation",
            message="pinned delete guard",
        )
        regular_conversation = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Regular Conversation",
            message="regular delete guard",
        )
        await db.commit()

        await conversation_service.update_conversation(
            db=db,
            conversation_id=pinned_conversation,
            updates=ConversationUpdate(title=None, is_pinned=True),
            user_id=user_id,
        )

        with pytest.raises(ValueError, match="Cannot bulk-delete pinned conversations"):
            await conversation_service.bulk_delete_conversations(
                db=db,
                user_id=user_id,
                ids=[regular_conversation, pinned_conversation],
            )

        remaining_rows = await db.execute(
            text(
                """
                SELECT id
                FROM conversations
                WHERE user_id = :user_id
                """
            ),
            {"user_id": user_id},
        )
        remaining_ids = {UUID(str(row.id)) for row in remaining_rows.fetchall()}

        assert pinned_conversation in remaining_ids
        assert regular_conversation in remaining_ids


@pytest.mark.asyncio
async def test_bulk_delete_conversations_rejects_duplicate_ids(conversation_service):
    """Bulk delete should reject duplicate IDs to avoid ambiguous actions."""
    user_id = f"test_user_bulk_delete_duplicates_{uuid4().hex}"

    async with get_db_session() as db:
        conversation_id = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Duplicate Guard",
            message="duplicate guard",
        )
        await db.commit()

        with pytest.raises(ValueError, match="ids contains duplicates"):
            await conversation_service.bulk_delete_conversations(
                db=db,
                user_id=user_id,
                ids=[conversation_id, conversation_id],
            )


@pytest.mark.asyncio
async def test_bulk_export_conversations_returns_deterministic_archive(
    conversation_service,
):
    """Bulk export should return deterministic zip ordering and metadata."""
    user_id = f"test_user_bulk_export_{uuid4().hex}"

    async with get_db_session() as db:
        alpha_conversation = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Alpha Conversation",
            message="alpha payload",
        )
        beta_conversation = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Beta Conversation",
            message="beta payload",
        )
        await db.commit()

        (
            archive_bytes,
            archive_name,
        ) = await conversation_service.bulk_export_conversations(
            db=db,
            user_id=user_id,
            ids=[beta_conversation, alpha_conversation],
            format="json",
        )

        assert archive_name == "conversations-export-2.zip"
        assert archive_bytes

        with zipfile.ZipFile(io.BytesIO(archive_bytes), "r") as archive:
            archive_names = archive.namelist()
            assert len(archive_names) == 2
            assert archive_names[0].startswith(
                f"01-beta-conversation-{beta_conversation}"
            )
            assert archive_names[1].startswith(
                f"02-alpha-conversation-{alpha_conversation}"
            )

            first_export = json.loads(archive.read(archive_names[0]).decode("utf-8"))
            second_export = json.loads(archive.read(archive_names[1]).decode("utf-8"))

            assert first_export["conversation"]["id"] == str(beta_conversation)
            assert second_export["conversation"]["id"] == str(alpha_conversation)

            first_info = archive.getinfo(archive_names[0])
            assert first_info.date_time == (1980, 1, 1, 0, 0, 0)


@pytest.mark.asyncio
async def test_update_conversation_preserves_conversation_type(conversation_service):
    """Updating metadata should not reset conversation_type."""
    user_id = "test_user_update_conversation_type"

    async with get_db_session() as db:
        conversation_id = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Coding Conversation",
            message="update conversation type token",
            conversation_type="coding",
        )
        await db.commit()

        updated = await conversation_service.update_conversation(
            db=db,
            conversation_id=conversation_id,
            updates=ConversationUpdate(title="Updated Coding Conversation"),
            user_id=user_id,
        )

        assert updated.conversation_type.value == "coding"


@pytest.mark.asyncio
async def test_list_conversations_pagination(conversation_service, test_user_id):
    """Test pagination works correctly."""
    async with get_db_session() as db:
        result = await conversation_service.list_conversations(
            db=db, user_id=test_user_id, page=1, limit=10
        )

        assert "conversations" in result
        assert "total" in result
        assert "page" in result
        assert "limit" in result
        assert "has_more" in result
        assert "next_cursor" in result
        assert result["page"] == 1
        assert result["limit"] == 10
        assert len(result["conversations"]) <= 10


@pytest.mark.asyncio
async def test_list_conversations_sorting(conversation_service, test_user_id):
    """Test different sorting options."""
    async with get_db_session() as db:
        # Test recent sort (default)
        result_recent = await conversation_service.list_conversations(
            db=db, user_id=test_user_id, sort="recent"
        )

        # Test created sort
        result_created = await conversation_service.list_conversations(
            db=db, user_id=test_user_id, sort="created"
        )

        # Test pinned sort
        result_pinned = await conversation_service.list_conversations(
            db=db, user_id=test_user_id, sort="pinned"
        )

        assert "conversations" in result_recent
        assert "conversations" in result_created
        assert "conversations" in result_pinned


@pytest.mark.asyncio
async def test_list_conversations_recent_order_has_id_tiebreaker(conversation_service):
    """Recent sorting should be deterministic with id tie-breakers."""
    user_id = "test_user_recent_tiebreak"

    async with get_db_session() as db:
        conv_a = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Recent Tie A",
            message="recent tie-break token",
        )
        conv_b = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Recent Tie B",
            message="recent tie-break token",
        )

        tie_ts = datetime(2026, 1, 1, 12, 0, 0)
        await db.execute(
            text("UPDATE conversations SET last_message_at = :ts WHERE id = :id"),
            {"ts": tie_ts, "id": conv_a},
        )
        await db.execute(
            text("UPDATE conversations SET last_message_at = :ts WHERE id = :id"),
            {"ts": tie_ts, "id": conv_b},
        )
        await db.commit()

        result = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=10,
            sort="recent",
        )

        ids = [str(c.id) for c in result["conversations"]]
        assert len(ids) >= 2

        expected_rows = await db.execute(
            text(
                """
                SELECT id
                FROM conversations
                WHERE user_id = :user_id
                ORDER BY last_message_at DESC, id DESC
                LIMIT 10
                """
            ),
            {"user_id": user_id},
        )
        expected_ids = [str(row.id) for row in expected_rows.fetchall()]

        assert ids == expected_ids


@pytest.mark.asyncio
async def test_list_conversations_created_order_has_id_tiebreaker(conversation_service):
    """Created sorting should be deterministic with id tie-breakers."""
    user_id = "test_user_created_tiebreak"

    async with get_db_session() as db:
        conv_a = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Created Tie A",
            message="created tie-break token",
        )
        conv_b = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Created Tie B",
            message="created tie-break token",
        )

        tie_ts = datetime(2026, 1, 2, 12, 0, 0)
        await db.execute(
            text("UPDATE conversations SET created_at = :ts WHERE id = :id"),
            {"ts": tie_ts, "id": conv_a},
        )
        await db.execute(
            text("UPDATE conversations SET created_at = :ts WHERE id = :id"),
            {"ts": tie_ts, "id": conv_b},
        )
        await db.commit()

        result = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=10,
            sort="created",
        )

        ids = [str(c.id) for c in result["conversations"]]
        assert len(ids) >= 2

        expected_rows = await db.execute(
            text(
                """
                SELECT id
                FROM conversations
                WHERE user_id = :user_id
                ORDER BY created_at DESC, id DESC
                LIMIT 10
                """
            ),
            {"user_id": user_id},
        )
        expected_ids = [str(row.id) for row in expected_rows.fetchall()]

        assert ids == expected_ids


@pytest.mark.asyncio
async def test_list_conversations_includes_conversation_type_and_pin_order(
    conversation_service,
):
    """List response should preserve conversation_type and expose pin_order."""
    user_id = "test_user_conversation_contract"

    async with get_db_session() as db:
        coding_conv = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Coding Conversation",
            message="contract token coding",
            conversation_type="coding",
        )
        await db.commit()

        result = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=20,
            sort="recent",
        )

        item = next((c for c in result["conversations"] if c.id == coding_conv), None)
        assert item is not None
        assert item.conversation_type.value == "coding"
        assert hasattr(item, "pin_order")
        assert item.pin_order is None


@pytest.mark.asyncio
async def test_list_conversations_accepts_all_supported_conversation_types(
    conversation_service,
):
    """List response should validate newer conversation types without raising 400 errors."""
    user_id = "test_user_conversation_type_compat"

    async with get_db_session() as db:
        conversation_types = [
            "main",
            "coding",
            "image",
            "video",
            "research",
            "deep_research_v2",
        ]

        for conversation_type in conversation_types:
            await _create_conversation_with_message(
                db,
                user_id=user_id,
                title=f"Type {conversation_type}",
                message=f"contract token {conversation_type}",
                conversation_type=conversation_type,
            )

        await db.commit()

        result = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=50,
            sort="recent",
        )

        returned_types = {
            item.conversation_type.value for item in result["conversations"]
        }
        for expected_type in conversation_types:
            assert expected_type in returned_types


@pytest.mark.asyncio
async def test_recent_cursor_pagination_returns_next_slice(conversation_service):
    """Cursor-based pagination should return deterministic next slice for recent sort."""
    user_id = f"test_user_recent_cursor_pagination_{uuid4().hex}"

    async with get_db_session() as db:
        conv_oldest = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Cursor Oldest",
            message="cursor pagination oldest",
        )
        conv_middle = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Cursor Middle",
            message="cursor pagination middle",
        )
        conv_newest = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Cursor Newest",
            message="cursor pagination newest",
        )

        await db.execute(
            text("UPDATE conversations SET last_message_at = :ts WHERE id = :id"),
            {"ts": datetime(2026, 1, 1, 9, 0, 0), "id": conv_oldest},
        )
        await db.execute(
            text("UPDATE conversations SET last_message_at = :ts WHERE id = :id"),
            {"ts": datetime(2026, 1, 2, 9, 0, 0), "id": conv_middle},
        )
        await db.execute(
            text("UPDATE conversations SET last_message_at = :ts WHERE id = :id"),
            {"ts": datetime(2026, 1, 3, 9, 0, 0), "id": conv_newest},
        )
        await db.commit()

        first_page = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=2,
            sort="recent",
        )

        first_page_ids = [str(c.id) for c in first_page["conversations"]]
        assert first_page_ids == [str(conv_newest), str(conv_middle)]
        assert first_page["has_more"] is True
        assert first_page["next_cursor"] is not None

        second_page = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=99,  # ignored when cursor is present
            limit=2,
            sort="recent",
            cursor=first_page["next_cursor"],
        )

        second_page_ids = [str(c.id) for c in second_page["conversations"]]
        assert second_page_ids == [str(conv_oldest)]
        assert second_page["has_more"] is False
        assert second_page["next_cursor"] is None


@pytest.mark.asyncio
async def test_recent_cursor_is_deterministic_for_identical_requests(
    conversation_service,
):
    """next_cursor should be stable for identical recent page requests."""
    user_id = f"test_user_recent_cursor_deterministic_{uuid4().hex}"

    async with get_db_session() as db:
        await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Cursor Deterministic A",
            message="cursor deterministic a",
        )
        await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Cursor Deterministic B",
            message="cursor deterministic b",
        )
        await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Cursor Deterministic C",
            message="cursor deterministic c",
        )
        await db.commit()

        result_one = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=2,
            sort="recent",
        )
        result_two = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=2,
            sort="recent",
        )

        assert result_one["next_cursor"] == result_two["next_cursor"]


@pytest.mark.asyncio
async def test_cursor_requires_recent_sort(conversation_service):
    """Cursor pagination should reject unsupported sort modes."""
    user_id = f"test_user_cursor_sort_guard_{uuid4().hex}"

    async with get_db_session() as db:
        result = await conversation_service.list_conversations(
            db=db,
            user_id=user_id,
            page=1,
            limit=2,
            sort="recent",
        )

        with pytest.raises(ValueError, match="sort=recent"):
            await conversation_service.list_conversations(
                db=db,
                user_id=user_id,
                page=1,
                limit=2,
                sort="created",
                cursor=result["next_cursor"] or "invalid",
            )


@pytest.mark.asyncio
async def test_list_pinned_conversations(
    conversation_service, test_user_id, test_conversation
):
    """Test pinned-only filter."""
    async with get_db_session() as db:
        # Pin the test conversation
        await conversation_service.update_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            updates=ConversationUpdate(title=None, is_pinned=True),
            user_id=test_user_id,
        )

        await db.commit()

        # List only pinned
        result = await conversation_service.list_conversations(
            db=db, user_id=test_user_id, pinned_only=True
        )

        # All results should be pinned
        for conv in result["conversations"]:
            assert conv.is_pinned is True


@pytest.mark.asyncio
async def test_search_conversations(conversation_service, test_user_id):
    """Test full-text search."""
    async with get_db_session() as db:
        results = await conversation_service.search_conversations(
            db=db, user_id=test_user_id, query="weather"
        )

        # Should find conversations with "weather" in messages
        assert isinstance(results, list)


@pytest.mark.asyncio
async def test_search_conversations_returns_type_and_deterministic_order(
    conversation_service,
):
    """Search results should include conversation_type and deterministic ordering."""
    user_id = f"test_user_search_contract_{uuid4().hex}"
    query = "deterministic search token"

    async with get_db_session() as db:
        conv_a = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title=f"{query} alpha",
            message=query,
            conversation_type="image",
        )
        conv_b = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title=f"{query} beta",
            message=query,
            conversation_type="coding",
        )

        tie_ts = datetime(2026, 1, 3, 12, 0, 0)
        await db.execute(
            text("UPDATE conversations SET last_message_at = :ts WHERE id = :id"),
            {"ts": tie_ts, "id": conv_a},
        )
        await db.execute(
            text("UPDATE conversations SET last_message_at = :ts WHERE id = :id"),
            {"ts": tie_ts, "id": conv_b},
        )
        await db.commit()

        results = await conversation_service.search_conversations(
            db=db,
            user_id=user_id,
            query=query,
            limit=10,
        )

        ids = [str(c.id) for c in results]
        assert len(ids) >= 2

        conv_types = {str(c.id): c.conversation_type.value for c in results}
        assert conv_types[str(conv_a)] == "image"
        assert conv_types[str(conv_b)] == "coding"

        # With matching rank and timestamp, id DESC should decide order.
        pair_positions = {
            conv_id: ids.index(conv_id) for conv_id in [str(conv_a), str(conv_b)]
        }
        if conv_a.int > conv_b.int:
            assert pair_positions[str(conv_a)] < pair_positions[str(conv_b)]
        else:
            assert pair_positions[str(conv_b)] < pair_positions[str(conv_a)]


@pytest.mark.asyncio
async def test_get_conversation(conversation_service, test_conversation):
    """Test getting single conversation."""
    async with get_db_session() as db:
        conversation = await conversation_service.get_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            user_id=test_conversation["user_id"],
        )

        assert conversation is not None
        assert conversation.id == test_conversation["id"]
        assert conversation.user_id == test_conversation["user_id"]


@pytest.mark.asyncio
async def test_get_conversation_preserves_conversation_type(conversation_service):
    """Get conversation should return stored conversation_type."""
    user_id = "test_user_get_conversation_type"

    async with get_db_session() as db:
        conversation_id = await _create_conversation_with_message(
            db,
            user_id=user_id,
            title="Image Conversation",
            message="conversation type token",
            conversation_type="image",
        )
        await db.commit()

        conversation = await conversation_service.get_conversation(
            db=db,
            conversation_id=conversation_id,
            user_id=user_id,
        )

        assert conversation.conversation_type.value == "image"


@pytest.mark.asyncio
async def test_get_conversation_not_found(conversation_service, test_user_id):
    """Test getting non-existent conversation."""
    from uuid import uuid4

    async with get_db_session() as db:
        with pytest.raises(ValueError, match="Conversation not found"):
            await conversation_service.get_conversation(
                db=db, conversation_id=uuid4(), user_id=test_user_id
            )


@pytest.mark.asyncio
async def test_export_json(conversation_service, test_conversation):
    """Test JSON export."""
    async with get_db_session() as db:
        exported = await conversation_service.export_conversation(
            db=db,
            conversation_id=test_conversation["id"],
            user_id=test_conversation["user_id"],
            format="json",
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
            format="markdown",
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
                user_id=test_user_id,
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
                user_id="wrong_user_id",
            )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
