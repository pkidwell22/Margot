"""Conversation service for managing chat history."""

import logging
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta, timezone
import uuid
import json
import base64
import io
import re
import zipfile

from sqlalchemy import select, desc, func, or_, and_, text, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import Conversation, Message, SemanticMemory
from app.models.conversation import (
    ConversationListItem,
    ConversationResponse,
    ConversationUpdate,
)
from app.services.llm_service import LLMService, get_llm_service
from app.services.title_generator import generate_conversation_title, is_generic_title

logger = logging.getLogger(__name__)


class ConversationService:
    """
    Service for managing conversations and chat history.

    Provides business logic for:
    - Auto-generating conversation titles
    - Updating conversation metadata
    - Listing and filtering conversations
    - Searching conversation content
    - Exporting conversations
    """

    def __init__(self, llm_service: Optional[LLMService] = None):
        """Initialize conversation service."""
        self.llm_service = llm_service or get_llm_service()

    async def generate_title(
        self, db: AsyncSession, conversation_id: uuid.UUID, max_length: int = 50
    ) -> str:
        """
        Generate conversation title from first messages.

        Strategy:
        1. Get first 1-2 messages (user + assistant)
        2. Use LLM to generate concise title
        3. Truncate to max_length
        4. Update conversation in database

        Args:
            db: Database session
            conversation_id: Conversation to generate title for
            max_length: Maximum title length (default 50)

        Returns:
            Generated title string
        """
        # Get first messages
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at)
            .limit(2)
        )
        result = await db.execute(stmt)
        messages = result.scalars().all()

        if not messages:
            return "New Conversation"

        # Build prompt for title generation
        user_msg = next((m for m in messages if m.role == "user"), None)
        assistant_msg = next((m for m in messages if m.role == "assistant"), None)

        if not user_msg:
            return "New Conversation"

        prompt = self._build_title_prompt(user_msg, assistant_msg)

        try:
            # Generate title using LLM
            response = await self.llm_service.get_completion(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=20,
                temperature=0.7,
            )

            # Clean and truncate
            title = response["content"].strip().strip("\"'")
            if len(title) > max_length:
                title = title[: max_length - 3] + "..."

            # Update in database
            await self._update_title(db, conversation_id, title)

            logger.info(f"Generated title for conversation {conversation_id}: {title}")
            return title

        except Exception as e:
            logger.error(f"Title generation failed: {e}")
            # Fallback: Use truncated first message
            fallback = user_msg.content[:max_length]
            if len(user_msg.content) > max_length:
                fallback = fallback[: max_length - 3] + "..."

            await self._update_title(db, conversation_id, fallback)
            return fallback

    async def retitle_recent_conversations(
        self,
        db: AsyncSession,
        user_id: str,
        *,
        days: int = 30,
        limit: int = 200,
        force: bool = False,
    ) -> Dict[str, Any]:
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)

        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .where(Conversation.last_message_at >= cutoff)
            .order_by(desc(Conversation.last_message_at))
            .limit(limit)
        )
        result = await db.execute(stmt)
        conversations = result.scalars().all()

        scanned = 0
        updated = 0
        skipped_manual = 0
        skipped_specific = 0
        skipped_too_short = 0
        failed = 0

        for conversation in conversations:
            scanned += 1
            meta = dict(getattr(conversation, "meta", {}) or {})
            if meta.get("title_is_manual"):
                skipped_manual += 1
                continue

            current_title = getattr(conversation, "title", None)
            if not force and not is_generic_title(current_title):
                skipped_specific += 1
                continue

            messages = await self.get_conversation_messages_for_title_refresh(
                db, conversation.id, limit=4
            )
            if len(messages) < 2:
                skipped_too_short += 1
                continue

            title = await generate_conversation_title(messages)
            if not title:
                failed += 1
                continue

            if title == current_title:
                continue

            conversation.title = title
            conversation.updated_at = datetime.utcnow()
            conversation.meta = {
                **meta,
                "title_is_manual": False,
                "title_source": "auto_backfill",
                "title_generated_at": datetime.now(timezone.utc).isoformat(),
            }
            updated += 1

        await db.flush()

        return {
            "scanned": scanned,
            "updated": updated,
            "skipped_manual": skipped_manual,
            "skipped_specific": skipped_specific,
            "skipped_too_short": skipped_too_short,
            "failed": failed,
            "days": days,
            "limit": limit,
            "force": force,
        }

    def _build_title_prompt(
        self, user_msg: Message, assistant_msg: Optional[Message] = None
    ) -> str:
        """Build prompt for title generation."""
        prompt = f"""Generate a concise, descriptive title (max 50 characters) for this conversation.
The title should capture the main topic or intent.
Do not use quotes around the title.

User: {user_msg.content[:200]}"""

        if assistant_msg:
            prompt += f"\nAssistant: {assistant_msg.content[:200]}"

        prompt += "\n\nTitle:"
        return prompt

    async def get_conversation_messages_for_title_refresh(
        self, db: AsyncSession, conversation_id: uuid.UUID, limit: int = 4
    ) -> List[Dict[str, Any]]:
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .where(Message.role.in_(["user", "assistant"]))
            .order_by(Message.created_at)
            .limit(limit)
        )
        result = await db.execute(stmt)
        messages = result.scalars().all()

        return [
            {
                "role": getattr(msg, "role", "user"),
                "content": getattr(msg, "content", ""),
            }
            for msg in messages
            if getattr(msg, "content", "")
        ]

    async def _update_title(
        self, db: AsyncSession, conversation_id: uuid.UUID, title: str
    ):
        """Update conversation title in database."""
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        result = await db.execute(stmt)
        conversation = result.scalar_one_or_none()

        if conversation:
            conversation.title = title
            conversation.updated_at = datetime.utcnow()
            await db.flush()

    def _encode_recent_cursor(
        self, last_message_at: datetime, conversation_id: uuid.UUID
    ) -> str:
        """Encode deterministic cursor payload for recent ordering."""
        normalized_ts = last_message_at
        if normalized_ts.tzinfo is not None:
            normalized_ts = normalized_ts.astimezone(timezone.utc).replace(tzinfo=None)

        payload = json.dumps(
            {
                "id": str(conversation_id),
                "last_message_at": normalized_ts.isoformat(timespec="microseconds"),
            },
            separators=(",", ":"),
            sort_keys=True,
        )
        return (
            base64.urlsafe_b64encode(payload.encode("utf-8"))
            .decode("utf-8")
            .rstrip("=")
        )

    def _decode_recent_cursor(self, cursor: str) -> tuple[datetime, uuid.UUID]:
        """Decode recent cursor payload to (timestamp, conversation_id)."""
        try:
            padded = cursor + "=" * (-len(cursor) % 4)
            decoded = base64.urlsafe_b64decode(padded.encode("utf-8")).decode("utf-8")
            data = json.loads(decoded)

            cursor_ts = datetime.fromisoformat(data["last_message_at"])
            if cursor_ts.tzinfo is not None:
                cursor_ts = cursor_ts.astimezone(timezone.utc).replace(tzinfo=None)

            cursor_id = uuid.UUID(data["id"])
            return cursor_ts, cursor_id
        except Exception as exc:
            raise ValueError("Invalid cursor format") from exc

    def _normalize_bulk_ids(
        self, ids: list[uuid.UUID], max_selection_size: int = 50
    ) -> list[uuid.UUID]:
        """Validate and normalize bulk operation IDs while preserving input order."""
        if not ids:
            raise ValueError("ids must not be empty")

        if len(ids) > max_selection_size:
            raise ValueError(
                f"Cannot operate on more than {max_selection_size} conversations"
            )

        unique_ids = list(dict.fromkeys(ids))
        if len(unique_ids) != len(ids):
            raise ValueError("ids contains duplicates")

        return unique_ids

    def _sanitize_archive_name_component(self, value: str, max_length: int = 48) -> str:
        """Sanitize archive filename components for deterministic export file naming."""
        normalized = re.sub(r"[^A-Za-z0-9._-]+", "-", value.strip().lower())
        normalized = re.sub(r"-{2,}", "-", normalized).strip("-._")

        if not normalized:
            return "conversation"

        return normalized[:max_length]

    def _derive_list_status(
        self,
        *,
        message_count: int,
        created_at: datetime,
        last_message_role: Optional[str],
        last_message_meta: Optional[Dict[str, Any]],
    ) -> Optional[str]:
        meta = last_message_meta or {}

        if meta.get("streamInterrupted"):
            reason = str(meta.get("streamInterruptionReason") or "")
            if reason == "internal_error":
                return "failed"
            return "interrupted"

        if message_count <= 1 and created_at >= datetime.utcnow() - timedelta(
            minutes=15
        ):
            return "new"

        if last_message_role == "user" and meta.get("awaitingUserInput") is True:
            return "needs_input"

        return None

    async def update_conversation(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        updates: ConversationUpdate,
        user_id: str,
    ) -> ConversationResponse:
        """
        Update conversation metadata.

        Allows updating:
        - title (user-edited)
        - is_pinned (pin/unpin)

        Args:
            db: Database session
            conversation_id: Conversation to update
            updates: Fields to update
            user_id: User making the update (for authorization)

        Returns:
            Updated conversation

        Raises:
            ValueError: If conversation not found or access denied
        """
        stmt = (
            select(Conversation)
            .where(Conversation.id == conversation_id)
            .where(Conversation.user_id == user_id)
        )
        result = await db.execute(stmt)
        conversation = result.scalar_one_or_none()

        if not conversation:
            raise ValueError("Conversation not found or access denied")

        # Apply updates
        if updates.title is not None:
            conversation.title = updates.title
            current_meta = dict(conversation.meta or {})
            conversation.meta = {
                **current_meta,
                "title_is_manual": True,
                "title_source": "manual",
                "title_generated_at": None,
            }

        if updates.is_pinned is not None:
            if updates.is_pinned and not conversation.is_pinned:
                max_pin_order_stmt = select(func.max(Conversation.pin_order)).where(
                    Conversation.user_id == user_id,
                    Conversation.is_pinned == True,
                )
                max_pin_order_result = await db.execute(max_pin_order_stmt)
                max_pin_order = max_pin_order_result.scalar()

                conversation.is_pinned = True
                conversation.pin_order = (
                    (max_pin_order + 1) if max_pin_order is not None else 0
                )
            elif not updates.is_pinned and conversation.is_pinned:
                conversation.is_pinned = False
                conversation.pin_order = None
            elif updates.is_pinned and conversation.pin_order is None:
                # Defensive repair path for legacy pinned rows missing pin_order.
                max_pin_order_stmt = select(func.max(Conversation.pin_order)).where(
                    Conversation.user_id == user_id,
                    Conversation.is_pinned == True,
                )
                max_pin_order_result = await db.execute(max_pin_order_stmt)
                max_pin_order = max_pin_order_result.scalar()
                conversation.pin_order = (
                    (max_pin_order + 1) if max_pin_order is not None else 0
                )

        conversation.updated_at = datetime.utcnow()
        await db.flush()

        logger.info(f"Updated conversation {conversation_id}")

        # Return response model
        return ConversationResponse(
            id=conversation.id,
            user_id=conversation.user_id,
            title=conversation.title,
            is_pinned=conversation.is_pinned,
            metadata=conversation.meta,
            conversation_type=conversation.conversation_type,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            last_message_at=conversation.last_message_at,
            message_count=conversation.message_count,
            token_count=conversation.token_count,
            preview_text=conversation.preview_text,
            pin_order=conversation.pin_order,
        )

    async def list_conversations(
        self,
        db: AsyncSession,
        user_id: str,
        page: int = 1,
        limit: int = 20,
        sort: str = "recent",
        pinned_only: bool = False,
        cursor: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        List conversations with pagination and filtering.

        Args:
            db: Database session
            user_id: User to list conversations for
            page: Page number (1-indexed)
            limit: Items per page
            sort: Sort order ("recent", "created", "pinned")
            pinned_only: Only show pinned conversations
            cursor: Optional cursor for keyset pagination (recent sort only)

        Returns:
            Dict with conversations, total, pagination info
        """
        offset = (page - 1) * limit

        if cursor and sort != "recent":
            raise ValueError("Cursor pagination currently supports sort=recent only")

        # Build base query
        stmt = select(Conversation).where(Conversation.user_id == user_id)

        if pinned_only:
            stmt = stmt.where(Conversation.is_pinned == True)

        # Apply deterministic sorting
        if sort == "pinned":
            stmt = stmt.order_by(
                desc(Conversation.is_pinned),
                Conversation.pin_order.asc().nullslast(),
                desc(Conversation.last_message_at),
                desc(Conversation.id),
            )
        elif sort == "created":
            stmt = stmt.order_by(
                desc(Conversation.created_at),
                desc(Conversation.id),
            )
        else:  # "recent" (default)
            stmt = stmt.order_by(
                desc(Conversation.last_message_at),
                desc(Conversation.id),
            )

        # Apply pagination (cursor mode for recent sort, offset mode otherwise)
        if cursor:
            cursor_ts, cursor_id = self._decode_recent_cursor(cursor)
            stmt = stmt.where(
                or_(
                    Conversation.last_message_at < cursor_ts,
                    and_(
                        Conversation.last_message_at == cursor_ts,
                        Conversation.id < cursor_id,
                    ),
                )
            )
            stmt = stmt.limit(limit + 1)

            result = await db.execute(stmt)
            raw_conversations = result.scalars().all()
            has_more = len(raw_conversations) > limit
            conversations = raw_conversations[:limit]
        else:
            stmt = stmt.offset(offset).limit(limit)
            result = await db.execute(stmt)
            conversations = result.scalars().all()

        # Get total count
        count_stmt = (
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.user_id == user_id)
        )
        if pinned_only:
            count_stmt = count_stmt.where(Conversation.is_pinned == True)

        total_result = await db.execute(count_stmt)
        total = total_result.scalar()

        if not cursor:
            has_more = (page * limit) < total

        next_cursor = None
        if sort == "recent" and has_more and conversations:
            last_item = conversations[-1]
            next_cursor = self._encode_recent_cursor(
                last_message_at=last_item.last_message_at,
                conversation_id=last_item.id,
            )

        latest_message_map: Dict[uuid.UUID, tuple[str, Dict[str, Any]]] = {}
        conversation_ids = [conversation.id for conversation in conversations]
        if conversation_ids:
            latest_message_stmt = (
                select(Message.conversation_id, Message.role, Message.meta)
                .where(Message.conversation_id.in_(conversation_ids))
                .order_by(
                    Message.conversation_id,
                    desc(Message.created_at),
                    desc(Message.id),
                )
                .distinct(Message.conversation_id)
            )
            latest_message_result = await db.execute(latest_message_stmt)
            for conversation_id, role, meta in latest_message_result.all():
                latest_message_map[conversation_id] = (role, meta or {})

        # Convert to response models
        conversation_items = [
            ConversationListItem(
                id=c.id,
                title=c.title,
                preview_text=c.preview_text,
                is_pinned=c.is_pinned,
                pin_order=c.pin_order,
                last_message_at=c.last_message_at,
                message_count=c.message_count,
                token_count=c.token_count,
                created_at=c.created_at,
                conversation_type=c.conversation_type,
                status=self._derive_list_status(
                    message_count=c.message_count,
                    created_at=c.created_at,
                    last_message_role=latest_message_map.get(c.id, (None, {}))[0],
                    last_message_meta=latest_message_map.get(c.id, (None, {}))[1],
                ),
            )
            for c in conversations
        ]

        return {
            "conversations": conversation_items,
            "total": total,
            "page": page,
            "limit": limit,
            "has_more": has_more,
            "next_cursor": next_cursor,
        }

    async def reorder_pinned_conversations(
        self,
        db: AsyncSession,
        user_id: str,
        ordered_ids: list[uuid.UUID],
    ) -> Dict[str, Any]:
        """Persist a deterministic pinned conversation order for the user."""
        if not ordered_ids:
            raise ValueError("ordered_ids must not be empty")

        unique_ids = list(dict.fromkeys(ordered_ids))
        if len(unique_ids) != len(ordered_ids):
            raise ValueError("ordered_ids contains duplicates")

        pinned_stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .where(Conversation.is_pinned == True)
            .order_by(
                Conversation.pin_order.asc().nullslast(),
                desc(Conversation.last_message_at),
                desc(Conversation.id),
            )
        )
        pinned_result = await db.execute(pinned_stmt)
        pinned_conversations = pinned_result.scalars().all()

        pinned_by_id = {
            conversation.id: conversation for conversation in pinned_conversations
        }
        missing = [
            conversation_id
            for conversation_id in unique_ids
            if conversation_id not in pinned_by_id
        ]
        if missing:
            missing_ids = ", ".join(str(conversation_id) for conversation_id in missing)
            raise ValueError(
                f"Cannot reorder unpinned or unknown conversations: {missing_ids}"
            )

        ordered_set = set(unique_ids)
        remaining_ids = [
            conversation.id
            for conversation in pinned_conversations
            if conversation.id not in ordered_set
        ]
        final_order = [*unique_ids, *remaining_ids]

        for index, conversation_id in enumerate(final_order):
            conversation = pinned_by_id[conversation_id]
            conversation.pin_order = index
            conversation.updated_at = datetime.utcnow()

        await db.flush()

        return {
            "ordered_ids": final_order,
            "updated_count": len(final_order),
        }

    async def bulk_delete_conversations(
        self,
        db: AsyncSession,
        user_id: str,
        ids: list[uuid.UUID],
    ) -> Dict[str, Any]:
        """Delete multiple conversations for a user with deterministic safety checks."""
        ordered_ids = self._normalize_bulk_ids(ids)

        conversations_result = await db.execute(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .where(Conversation.id.in_(ordered_ids))
        )
        conversations = conversations_result.scalars().all()
        conversations_by_id = {
            conversation.id: conversation for conversation in conversations
        }

        missing_ids = [
            conversation_id
            for conversation_id in ordered_ids
            if conversation_id not in conversations_by_id
        ]
        if missing_ids:
            missing_ids_text = ", ".join(
                str(conversation_id) for conversation_id in missing_ids
            )
            raise ValueError(f"Unknown conversations: {missing_ids_text}")

        pinned_ids = [
            conversation_id
            for conversation_id in ordered_ids
            if conversations_by_id[conversation_id].is_pinned
        ]
        if pinned_ids:
            pinned_ids_text = ", ".join(
                str(conversation_id) for conversation_id in pinned_ids
            )
            raise ValueError(
                f"Cannot bulk-delete pinned conversations. Unpin first: {pinned_ids_text}"
            )

        await db.execute(
            update(SemanticMemory)
            .where(SemanticMemory.source_conversation_id.in_(ordered_ids))
            .values(source_conversation_id=None)
        )

        await db.execute(
            delete(Message).where(Message.conversation_id.in_(ordered_ids))
        )

        await db.execute(
            delete(Conversation).where(
                and_(Conversation.user_id == user_id, Conversation.id.in_(ordered_ids))
            )
        )

        await db.flush()

        return {
            "deleted_ids": ordered_ids,
            "deleted_count": len(ordered_ids),
        }

    async def bulk_export_conversations(
        self,
        db: AsyncSession,
        user_id: str,
        ids: list[uuid.UUID],
        format: str = "json",
    ) -> tuple[bytes, str]:
        """Export multiple conversations as a deterministic zip archive."""
        ordered_ids = self._normalize_bulk_ids(ids)

        if format not in {"json", "markdown"}:
            raise ValueError("Unsupported export format. Use json or markdown")

        conversations_result = await db.execute(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .where(Conversation.id.in_(ordered_ids))
        )
        conversations = conversations_result.scalars().all()
        conversations_by_id = {
            conversation.id: conversation for conversation in conversations
        }

        missing_ids = [
            conversation_id
            for conversation_id in ordered_ids
            if conversation_id not in conversations_by_id
        ]
        if missing_ids:
            missing_ids_text = ", ".join(
                str(conversation_id) for conversation_id in missing_ids
            )
            raise ValueError(f"Unknown conversations: {missing_ids_text}")

        archive_buffer = io.BytesIO()
        export_extension = "json" if format == "json" else "md"

        with zipfile.ZipFile(archive_buffer, mode="w") as archive:
            for position, conversation_id in enumerate(ordered_ids, start=1):
                conversation = conversations_by_id[conversation_id]
                export_content = await self.export_conversation(
                    db=db,
                    conversation_id=conversation_id,
                    user_id=user_id,
                    format=format,
                )

                base_title = conversation.title or "conversation"
                safe_title = self._sanitize_archive_name_component(base_title)
                archive_name = (
                    f"{position:02d}-{safe_title}-{conversation_id}.{export_extension}"
                )

                zip_info = zipfile.ZipInfo(
                    filename=archive_name,
                    date_time=(1980, 1, 1, 0, 0, 0),
                )
                zip_info.compress_type = zipfile.ZIP_DEFLATED

                archive.writestr(zip_info, export_content.encode("utf-8"))

        archive_buffer.seek(0)
        filename = f"conversations-export-{len(ordered_ids)}.zip"
        return archive_buffer.read(), filename

    async def search_conversations(
        self, db: AsyncSession, user_id: str, query: str, limit: int = 20
    ) -> List[ConversationListItem]:
        """
        Search conversations by title and content.

        Uses PostgreSQL full-text search on:
        - Conversation title
        - Message content (via join)

        Args:
            db: Database session
            user_id: User to search for
            query: Search query
            limit: Max results

        Returns:
            List of matching conversations
        """
        # Use raw SQL for full-text search with ranking
        sql = text("""
            WITH ranked AS (
                SELECT
                    c.id,
                    c.title,
                    c.preview_text,
                    c.is_pinned,
                    c.pin_order,
                    c.last_message_at,
                    c.message_count,
                    c.created_at,
                    c.conversation_type,
                    MAX(
                        ts_rank(
                            to_tsvector('english', COALESCE(c.title, '')),
                            plainto_tsquery('english', :query)
                        ) +
                        ts_rank(
                            to_tsvector('english', COALESCE(m.content, '')),
                            plainto_tsquery('english', :query)
                        )
                    ) AS rank
                FROM conversations c
                LEFT JOIN messages m ON m.conversation_id = c.id
                WHERE c.user_id = :user_id
                  AND (
                    to_tsvector('english', COALESCE(c.title, '')) @@ plainto_tsquery('english', :query)
                    OR to_tsvector('english', COALESCE(m.content, '')) @@ plainto_tsquery('english', :query)
                  )
                GROUP BY
                    c.id,
                    c.title,
                    c.preview_text,
                    c.is_pinned,
                    c.pin_order,
                    c.last_message_at,
                    c.message_count,
                    c.created_at,
                    c.conversation_type
            )
            SELECT
                id,
                title,
                preview_text,
                is_pinned,
                pin_order,
                last_message_at,
                message_count,
                created_at,
                conversation_type
            FROM ranked
            ORDER BY rank DESC, last_message_at DESC, id DESC
            LIMIT :limit
        """)

        result = await db.execute(
            sql, {"user_id": user_id, "query": query, "limit": limit}
        )
        rows = result.fetchall()

        return [
            ConversationListItem(
                id=row.id,
                title=row.title,
                preview_text=row.preview_text,
                is_pinned=row.is_pinned,
                pin_order=row.pin_order,
                last_message_at=row.last_message_at,
                message_count=row.message_count,
                created_at=row.created_at,
                conversation_type=row.conversation_type,
            )
            for row in rows
        ]

    async def get_conversation(
        self, db: AsyncSession, conversation_id: uuid.UUID, user_id: str
    ) -> ConversationResponse:
        """
        Get full conversation details.

        Args:
            db: Database session
            conversation_id: Conversation ID
            user_id: User ID (for authorization)

        Returns:
            Conversation details

        Raises:
            ValueError: If conversation not found
        """
        stmt = (
            select(Conversation)
            .where(Conversation.id == conversation_id)
            .where(Conversation.user_id == user_id)
        )
        result = await db.execute(stmt)
        conversation = result.scalar_one_or_none()

        if not conversation:
            raise ValueError("Conversation not found")

        return ConversationResponse(
            id=conversation.id,
            user_id=conversation.user_id,
            title=conversation.title,
            is_pinned=conversation.is_pinned,
            metadata=conversation.meta,
            conversation_type=conversation.conversation_type,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            last_message_at=conversation.last_message_at,
            message_count=conversation.message_count,
            token_count=conversation.token_count,
            preview_text=conversation.preview_text,
            pin_order=conversation.pin_order,
        )

    async def get_conversation_messages(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        user_id: str,
        *,
        limit: int = 50,
        before: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        """
        Get all messages for a conversation.

        Args:
            db: Database session
            conversation_id: Conversation ID
            user_id: User ID (for authorization)

        Returns:
            Paginated message payload ordered chronologically

        Raises:
            ValueError: If conversation not found or user unauthorized
        """
        # Verify conversation belongs to user
        stmt = (
            select(Conversation)
            .where(Conversation.id == conversation_id)
            .where(Conversation.user_id == user_id)
        )
        result = await db.execute(stmt)
        conversation = result.scalar_one_or_none()

        if not conversation:
            raise ValueError("Conversation not found or unauthorized")

        effective_limit = max(1, min(limit, 200))

        # Get page of messages for conversation
        msg_stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(desc(Message.created_at), desc(Message.id))
            .limit(effective_limit + 1)
        )
        if before is not None:
            msg_stmt = msg_stmt.where(Message.created_at < before)

        msg_result = await db.execute(msg_stmt)
        messages = msg_result.scalars().all()

        has_more = len(messages) > effective_limit
        page_messages = messages[:effective_limit]
        page_messages.reverse()

        next_cursor = None
        if has_more and page_messages:
            next_cursor = page_messages[0].created_at.isoformat()

        # Format messages for response
        # Include metadata (contains image data for Nano Banana generations)
        # Note: The model field is 'meta' (mapped to 'metadata' column in DB)
        return {
            "conversation_id": str(conversation_id),
            "messages": [
                {
                    "role": msg.role,
                    "content": msg.content,
                    "timestamp": msg.created_at.isoformat(),
                    "metadata": dict(msg.meta) if msg.meta else None,
                }
                for msg in page_messages
            ],
            "has_more": has_more,
            "next_cursor": next_cursor,
            "total_count": conversation.message_count,
        }

    async def export_conversation(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        user_id: str,
        format: str = "json",
    ) -> str:
        """
        Export conversation in specified format.

        Args:
            db: Database session
            conversation_id: Conversation to export
            user_id: User requesting export (authorization)
            format: Export format ("json" or "markdown")

        Returns:
            Formatted conversation string

        Raises:
            ValueError: If conversation not found
        """
        # Get conversation metadata
        conversation = await self.get_conversation(db, conversation_id, user_id)

        # Get all messages
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at)
        )
        result = await db.execute(stmt)
        messages = result.scalars().all()

        if format == "markdown":
            return self._export_as_markdown(conversation, messages)
        else:  # json
            return self._export_as_json(conversation, messages)

    def _export_as_json(
        self, conversation: ConversationResponse, messages: List[Message]
    ) -> str:
        """Export as JSON."""
        export_data = {
            "conversation": {
                "id": str(conversation.id),
                "title": conversation.title,
                "created_at": conversation.created_at.isoformat(),
                "message_count": conversation.message_count,
            },
            "messages": [
                {
                    "role": m.role,
                    "content": m.content,
                    "created_at": m.created_at.isoformat(),
                }
                for m in messages
            ],
        }

        return json.dumps(export_data, indent=2)

    def _export_as_markdown(
        self, conversation: ConversationResponse, messages: List[Message]
    ) -> str:
        """Export as Markdown."""
        lines = [
            f"# {conversation.title or 'Conversation'}",
            f"",
            f"**Created:** {conversation.created_at.strftime('%Y-%m-%d %H:%M')}",
            f"**Messages:** {conversation.message_count}",
            f"",
            "---",
            "",
        ]

        for msg in messages:
            role = msg.role.title()
            timestamp = msg.created_at.strftime("%H:%M")
            lines.append(f"## {role} ({timestamp})")
            lines.append("")
            lines.append(msg.content)
            lines.append("")

        return "\n".join(lines)


# === Standalone utility functions for title generation ===


async def update_conversation_title(
    db: AsyncSession, conversation_id: str, title: str
) -> bool:
    """
    Update a conversation's title.

    Args:
        db: Database session
        conversation_id: Conversation ID
        title: New title

    Returns:
        True if successful, False otherwise
    """
    try:
        conversation_result = await db.execute(
            select(Conversation).where(Conversation.id == uuid.UUID(conversation_id))
        )
        conversation = conversation_result.scalar_one_or_none()
        if not conversation:
            return False

        conversation.title = title
        conversation.updated_at = datetime.utcnow()
        current_meta = dict(conversation.meta or {})
        conversation.meta = {
            **current_meta,
            "title_is_manual": False,
            "title_source": "auto",
        }
        await db.commit()
        return True
    except Exception as e:
        logger.error(f"Failed to update conversation title: {e}")
        await db.rollback()
        return False


async def get_conversation_message_count(db: AsyncSession, conversation_id: str) -> int:
    """
    Get the total message count for a conversation.

    Args:
        db: Database session
        conversation_id: Conversation ID

    Returns:
        Number of messages in the conversation
    """
    result = await db.execute(
        select(func.count(Message.id)).where(
            Message.conversation_id == uuid.UUID(conversation_id)
        )
    )
    return result.scalar() or 0


async def get_conversation_messages_for_title(
    db: AsyncSession, conversation_id: str, limit: int = 10
) -> List[Dict[str, Any]]:
    """
    Get messages from a conversation for title generation.

    Args:
        db: Database session
        conversation_id: Conversation ID
        limit: Maximum number of messages to retrieve

    Returns:
        List of message dicts with role and content
    """
    stmt = (
        select(Message)
        .where(Message.conversation_id == uuid.UUID(conversation_id))
        .order_by(Message.created_at)
        .limit(limit)
    )
    result = await db.execute(stmt)
    messages = result.scalars().all()

    return [{"role": msg.role, "content": msg.content} for msg in messages]
