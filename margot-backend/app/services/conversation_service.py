"""Conversation service for managing chat history."""
import logging
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid
import json

from sqlalchemy import select, desc, func, or_, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import Conversation, Message
from app.models.conversation import (
    ConversationListItem,
    ConversationResponse,
    ConversationUpdate
)
from app.services.llm_service import LLMService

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
        self.llm_service = llm_service or LLMService()

    async def generate_title(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        max_length: int = 50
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
        user_msg = next((m for m in messages if m.role == 'user'), None)
        assistant_msg = next((m for m in messages if m.role == 'assistant'), None)

        if not user_msg:
            return "New Conversation"

        prompt = self._build_title_prompt(user_msg, assistant_msg)

        try:
            # Generate title using LLM
            response = await self.llm_service.get_completion(
                messages=[{"role": "user", "content": prompt}],
                max_tokens=20,
                temperature=0.7
            )

            # Clean and truncate
            title = response['content'].strip().strip('"\'')
            if len(title) > max_length:
                title = title[:max_length-3] + "..."

            # Update in database
            await self._update_title(db, conversation_id, title)

            logger.info(f"Generated title for conversation {conversation_id}: {title}")
            return title

        except Exception as e:
            logger.error(f"Title generation failed: {e}")
            # Fallback: Use truncated first message
            fallback = user_msg.content[:max_length]
            if len(user_msg.content) > max_length:
                fallback = fallback[:max_length-3] + "..."

            await self._update_title(db, conversation_id, fallback)
            return fallback

    def _build_title_prompt(
        self,
        user_msg: Message,
        assistant_msg: Optional[Message] = None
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

    async def _update_title(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        title: str
    ):
        """Update conversation title in database."""
        stmt = (
            select(Conversation)
            .where(Conversation.id == conversation_id)
        )
        result = await db.execute(stmt)
        conversation = result.scalar_one_or_none()

        if conversation:
            conversation.title = title
            conversation.updated_at = datetime.utcnow()
            await db.flush()

    async def update_conversation(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        updates: ConversationUpdate,
        user_id: str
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

        if updates.is_pinned is not None:
            conversation.is_pinned = updates.is_pinned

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
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            last_message_at=conversation.last_message_at,
            message_count=conversation.message_count,
            token_count=conversation.token_count,
            preview_text=conversation.preview_text
        )

    async def list_conversations(
        self,
        db: AsyncSession,
        user_id: str,
        page: int = 1,
        limit: int = 20,
        sort: str = "recent",
        pinned_only: bool = False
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

        Returns:
            Dict with conversations, total, pagination info
        """
        offset = (page - 1) * limit

        # Build base query
        stmt = select(Conversation).where(Conversation.user_id == user_id)

        if pinned_only:
            stmt = stmt.where(Conversation.is_pinned == True)

        # Apply sorting
        if sort == "pinned":
            stmt = stmt.order_by(desc(Conversation.is_pinned), desc(Conversation.last_message_at))
        elif sort == "created":
            stmt = stmt.order_by(desc(Conversation.created_at))
        else:  # "recent" (default)
            stmt = stmt.order_by(desc(Conversation.last_message_at))

        # Apply pagination
        stmt = stmt.offset(offset).limit(limit)

        # Execute query
        result = await db.execute(stmt)
        conversations = result.scalars().all()

        # Get total count
        count_stmt = select(func.count()).select_from(Conversation).where(Conversation.user_id == user_id)
        if pinned_only:
            count_stmt = count_stmt.where(Conversation.is_pinned == True)

        total_result = await db.execute(count_stmt)
        total = total_result.scalar()

        # Convert to response models
        conversation_items = [
            ConversationListItem(
                id=c.id,
                title=c.title,
                preview_text=c.preview_text,
                is_pinned=c.is_pinned,
                last_message_at=c.last_message_at,
                message_count=c.message_count,
                created_at=c.created_at
            )
            for c in conversations
        ]

        return {
            "conversations": conversation_items,
            "total": total,
            "page": page,
            "limit": limit,
            "has_more": (page * limit) < total
        }

    async def search_conversations(
        self,
        db: AsyncSession,
        user_id: str,
        query: str,
        limit: int = 20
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
            SELECT DISTINCT ON (c.id)
                c.id,
                c.title,
                c.preview_text,
                c.is_pinned,
                c.last_message_at,
                c.message_count,
                c.created_at,
                ts_rank(
                    to_tsvector('english', COALESCE(c.title, '')),
                    plainto_tsquery('english', :query)
                ) +
                ts_rank(
                    to_tsvector('english', COALESCE(m.content, '')),
                    plainto_tsquery('english', :query)
                ) AS rank
            FROM conversations c
            LEFT JOIN messages m ON m.conversation_id = c.id
            WHERE c.user_id = :user_id
              AND (
                to_tsvector('english', COALESCE(c.title, '')) @@ plainto_tsquery('english', :query)
                OR to_tsvector('english', COALESCE(m.content, '')) @@ plainto_tsquery('english', :query)
              )
            ORDER BY c.id, rank DESC, c.last_message_at DESC
            LIMIT :limit
        """)

        result = await db.execute(
            sql,
            {"user_id": user_id, "query": query, "limit": limit}
        )
        rows = result.fetchall()

        return [
            ConversationListItem(
                id=row.id,
                title=row.title,
                preview_text=row.preview_text,
                is_pinned=row.is_pinned,
                last_message_at=row.last_message_at,
                message_count=row.message_count,
                created_at=row.created_at
            )
            for row in rows
        ]

    async def get_conversation(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        user_id: str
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
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
            last_message_at=conversation.last_message_at,
            message_count=conversation.message_count,
            token_count=conversation.token_count,
            preview_text=conversation.preview_text
        )

    async def get_conversation_messages(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        user_id: str
    ) -> List[Dict[str, Any]]:
        """
        Get all messages for a conversation.

        Args:
            db: Database session
            conversation_id: Conversation ID
            user_id: User ID (for authorization)

        Returns:
            List of messages with role, content, and timestamp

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

        # Get all messages for conversation
        msg_stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at)
        )
        msg_result = await db.execute(msg_stmt)
        messages = msg_result.scalars().all()

        # Format messages for response
        # Include metadata (contains image data for Nano Banana generations)
        # Note: The model field is 'meta' (mapped to 'metadata' column in DB)
        return [
            {
                "role": msg.role,
                "content": msg.content,
                "timestamp": msg.created_at.isoformat(),
                "metadata": dict(msg.meta) if msg.meta else None
            }
            for msg in messages
        ]

    async def export_conversation(
        self,
        db: AsyncSession,
        conversation_id: uuid.UUID,
        user_id: str,
        format: str = "json"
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
        self,
        conversation: ConversationResponse,
        messages: List[Message]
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
            ]
        }

        return json.dumps(export_data, indent=2)

    def _export_as_markdown(
        self,
        conversation: ConversationResponse,
        messages: List[Message]
    ) -> str:
        """Export as Markdown."""
        lines = [
            f"# {conversation.title or 'Conversation'}",
            f"",
            f"**Created:** {conversation.created_at.strftime('%Y-%m-%d %H:%M')}",
            f"**Messages:** {conversation.message_count}",
            f"",
            "---",
            ""
        ]

        for msg in messages:
            role = msg.role.title()
            timestamp = msg.created_at.strftime('%H:%M')
            lines.append(f"## {role} ({timestamp})")
            lines.append("")
            lines.append(msg.content)
            lines.append("")

        return "\n".join(lines)


# === Standalone utility functions for title generation ===

async def update_conversation_title(
    db: AsyncSession,
    conversation_id: str,
    title: str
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
        result = await db.execute(
            update(Conversation)
            .where(Conversation.id == uuid.UUID(conversation_id))
            .values(title=title, updated_at=datetime.utcnow())
        )
        await db.commit()
        return result.rowcount > 0
    except Exception as e:
        logger.error(f"Failed to update conversation title: {e}")
        await db.rollback()
        return False


async def get_conversation_message_count(
    db: AsyncSession,
    conversation_id: str
) -> int:
    """
    Get the total message count for a conversation.

    Args:
        db: Database session
        conversation_id: Conversation ID

    Returns:
        Number of messages in the conversation
    """
    result = await db.execute(
        select(func.count(Message.id))
        .where(Message.conversation_id == uuid.UUID(conversation_id))
    )
    return result.scalar() or 0


async def get_conversation_messages_for_title(
    db: AsyncSession,
    conversation_id: str,
    limit: int = 10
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

    return [
        {"role": msg.role, "content": msg.content}
        for msg in messages
    ]
