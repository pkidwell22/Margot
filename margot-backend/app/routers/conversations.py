"""API routes for conversation management."""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from typing import Optional, List
import uuid
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.services.conversation_service import ConversationService
from app.models.conversation import (
    ConversationBulkDeleteResponse,
    ConversationBulkExportRequest,
    ConversationBulkRequest,
    ConversationPinReorderRequest,
    ConversationPinReorderResponse,
    ConversationUpdate,
    ConversationResponse,
    ConversationListResponse,
    ConversationListItem,
)


router = APIRouter(prefix="/conversations", tags=["conversations"])
CANONICAL_USER_ID = "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"


def get_conversation_service() -> ConversationService:
    """Dependency for ConversationService."""
    return ConversationService()


@router.get("/resolve-user-id")
async def resolve_user_id(
    candidate_user_id: Optional[str] = Query(
        None,
        description="Preferred user_id from client; server enforces canonical user_id for cross-client sync",
    ),
):
    """Return the canonical user_id used for cross-device conversation/task sync."""

    candidate = (candidate_user_id or "").strip()
    source = "candidate" if candidate == CANONICAL_USER_ID else "canonical_lock"

    return {
        "user_id": CANONICAL_USER_ID,
        "source": source,
        "has_activity": True,
    }


@router.post("/{conversation_id}/generate-title")
async def generate_title(
    conversation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """
    Generate title for conversation from first messages.

    This endpoint:
    1. Gets first 1-2 messages
    2. Uses LLM to generate concise title
    3. Updates conversation in database
    4. Returns new title

    Typically called after first assistant response.
    """
    try:
        title = await service.generate_title(db, conversation_id)
        return {"title": title}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/retitle-recent")
async def retitle_recent_conversations(
    user_id: str = Query(..., description="User ID for authorization"),
    days: int = Query(30, ge=1, le=365, description="Lookback window in days"),
    limit: int = Query(200, ge=1, le=500, description="Maximum conversations to scan"),
    force: bool = Query(
        False,
        description="Retitle all recent non-manual conversations, not just generic titles",
    ),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """Backfill better titles for recent conversations while preserving manual renames."""

    try:
        result = await service.retitle_recent_conversations(
            db=db,
            user_id=user_id,
            days=days,
            limit=limit,
            force=force,
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/reorder-pins", response_model=ConversationPinReorderResponse)
async def reorder_pinned_conversations(
    payload: ConversationPinReorderRequest,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """Reorder pinned conversations for a user and persist deterministic pin_order."""
    try:
        return await service.reorder_pinned_conversations(
            db=db,
            user_id=user_id,
            ordered_ids=payload.ordered_ids,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/bulk", response_model=ConversationBulkDeleteResponse)
async def bulk_delete_conversations(
    payload: ConversationBulkRequest,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """Delete multiple conversations with deterministic safety checks."""
    try:
        return await service.bulk_delete_conversations(
            db=db,
            user_id=user_id,
            ids=payload.ids,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/bulk-export")
async def bulk_export_conversations(
    payload: ConversationBulkExportRequest,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """Export selected conversations as a zip archive."""
    try:
        archive_bytes, filename = await service.bulk_export_conversations(
            db=db,
            user_id=user_id,
            ids=payload.ids,
            format=payload.format,
        )
        return Response(
            content=archive_bytes,
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/{conversation_id}", response_model=ConversationResponse)
async def update_conversation(
    conversation_id: uuid.UUID,
    updates: ConversationUpdate,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """
    Update conversation metadata.

    Allows updating:
    - title: User can edit auto-generated title
    - is_pinned: Pin/unpin conversation
    """
    try:
        return await service.update_conversation(db, conversation_id, updates, user_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("", response_model=ConversationListResponse)
async def list_conversations(
    user_id: str = Query(..., description="User ID"),
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(20, ge=1, le=100, description="Items per page"),
    sort: str = Query(
        "recent", pattern="^(recent|created|pinned)$", description="Sort order"
    ),
    pinned_only: bool = Query(False, description="Only show pinned conversations"),
    cursor: Optional[str] = Query(
        None, description="Cursor for keyset pagination (recent sort)"
    ),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """
    List conversations with pagination and filtering.

    Query params:
    - page: Page number (1-indexed)
    - limit: Items per page (1-100)
    - sort: Sort order ("recent", "created", "pinned")
    - pinned_only: Only show pinned conversations
    - cursor: Optional cursor token for keyset pagination. If provided, page is ignored.

    Returns paginated list with metadata.
    """
    try:
        return await service.list_conversations(
            db=db,
            user_id=user_id,
            page=page,
            limit=limit,
            sort=sort,
            pinned_only=pinned_only,
            cursor=cursor,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/search", response_model=List[ConversationListItem])
async def search_conversations(
    user_id: str = Query(..., description="User ID"),
    q: str = Query(..., min_length=1, description="Search query"),
    limit: int = Query(20, ge=1, le=100, description="Max results"),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """
    Search conversations by title and content.

    Uses full-text search on:
    - Conversation titles
    - Message content

    Results ranked by relevance and recency.
    """
    return await service.search_conversations(
        db=db, user_id=user_id, query=q, limit=limit
    )


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: uuid.UUID,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """Get full conversation details."""
    try:
        return await service.get_conversation(db, conversation_id, user_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{conversation_id}/messages")
async def get_conversation_messages(
    conversation_id: uuid.UUID,
    user_id: str = Query(..., description="User ID for authorization"),
    limit: int = Query(50, ge=1, le=200, description="Messages per page"),
    before: Optional[str] = Query(
        None, description="Load messages before this ISO timestamp"
    ),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """Get paginated messages for a conversation."""
    try:
        before_dt = None
        if before:
            before_dt = datetime.fromisoformat(before.replace("Z", "+00:00"))

        return await service.get_conversation_messages(
            db,
            conversation_id,
            user_id,
            limit=limit,
            before=before_dt,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/{conversation_id}/export")
async def export_conversation(
    conversation_id: uuid.UUID,
    user_id: str = Query(..., description="User ID for authorization"),
    format: str = Query(
        "json", pattern="^(json|markdown)$", description="Export format"
    ),
    db: AsyncSession = Depends(get_db),
    service: ConversationService = Depends(get_conversation_service),
):
    """
    Export conversation in specified format.

    Formats:
    - json: Structured JSON with metadata and messages
    - markdown: Human-readable markdown document

    Returns plain text (not JSON-wrapped).
    """
    try:
        content = await service.export_conversation(
            db=db, conversation_id=conversation_id, user_id=user_id, format=format
        )

        media_type = "application/json" if format == "json" else "text/markdown"

        return Response(content=content, media_type=media_type)

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.delete("/{conversation_id}")
async def delete_conversation(
    conversation_id: uuid.UUID,
    user_id: str = Query(..., description="User ID for authorization"),
    db: AsyncSession = Depends(get_db),
):
    """
    Delete conversation and all associated messages.

    This is a hard delete - cannot be undone.
    """
    from sqlalchemy import select, delete
    from app.models.memory import Conversation, Message

    # Verify conversation exists and user has access
    stmt = (
        select(Conversation)
        .where(Conversation.id == conversation_id)
        .where(Conversation.user_id == user_id)
    )
    result = await db.execute(stmt)
    conversation = result.scalar_one_or_none()

    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Delete messages (cascade should handle this, but being explicit)
    delete_messages_stmt = delete(Message).where(
        Message.conversation_id == conversation_id
    )
    await db.execute(delete_messages_stmt)

    # Clear source_conversation_id references in semantic_memories (preserve memories, just unlink)
    from sqlalchemy import update
    from app.models.memory import SemanticMemory

    update_memories_stmt = (
        update(SemanticMemory)
        .where(SemanticMemory.source_conversation_id == conversation_id)
        .values(source_conversation_id=None)
    )
    await db.execute(update_memories_stmt)

    # Delete conversation
    delete_conv_stmt = delete(Conversation).where(Conversation.id == conversation_id)
    await db.execute(delete_conv_stmt)

    await db.commit()

    return {"status": "deleted", "conversation_id": str(conversation_id)}
