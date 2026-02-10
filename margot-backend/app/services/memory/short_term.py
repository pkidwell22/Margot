"""Short-term memory service - working memory for current conversation."""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime
import uuid

from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import Conversation, Message
from .base import BaseMemory

logger = logging.getLogger(__name__)


class ShortTermMemory(BaseMemory):
    """
    Short-term (working) memory service.

    Manages current conversation context:
    - Create and manage conversation sessions
    - Add messages to conversations
    - Retrieve recent conversation history
    - Maintain context window for LLM

    Storage: PostgreSQL (conversations + messages tables)
    Retention: Until conversation ends
    """

    async def get_or_create_conversation(
        self,
        db: AsyncSession,
        user_id: str,
        title: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        conversation_type: str = "main",
        conversation_id: Optional[str] = None,
    ) -> str:
        """
        Get existing conversation or create a new one.

        Args:
            db: Database session
            user_id: User identifier
            title: Optional conversation title
            metadata: Optional metadata
            conversation_type: Type of conversation ('main', 'coding', 'image', 'video', 'research', 'deep_research_v2')
            conversation_id: Optional client-generated UUID. If not provided,
                           backend generates one.

        Returns:
            Conversation ID
        """
        # If conversation_id provided, check if it already exists
        if conversation_id:
            try:
                uuid_obj = uuid.UUID(conversation_id)
                # Check if conversation exists
                stmt = select(Conversation).where(Conversation.id == uuid_obj)
                result = await db.execute(stmt)
                existing = result.scalar_one_or_none()

                if existing:
                    logger.debug(f"Found existing conversation {conversation_id}")
                    return str(existing.id)
            except ValueError:
                logger.warning(
                    f"Invalid UUID provided: {conversation_id}, generating new one"
                )
                conversation_id = None

        # Create new conversation
        conv_kwargs = {
            "user_id": user_id,
            "title": title,
            "meta": metadata or {},
            "conversation_type": conversation_type,
        }

        if conversation_id:
            conv_kwargs["id"] = uuid.UUID(conversation_id)

        conversation = Conversation(**conv_kwargs)

        db.add(conversation)
        await db.flush()

        logger.info(
            f"Created {conversation_type} conversation {conversation.id} for user {user_id}"
        )
        return str(conversation.id)

    async def create_conversation(
        self,
        db: AsyncSession,
        user_id: str,
        title: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        conversation_type: str = "main",
        conversation_id: Optional[str] = None,
    ) -> str:
        """
        Create a new conversation session (alias for get_or_create_conversation).

        Args:
            db: Database session
            user_id: User identifier
            title: Optional conversation title
            metadata: Optional metadata
            conversation_type: Type of conversation ('main', 'coding', 'image', 'video', 'research', 'deep_research_v2')
            conversation_id: Optional client-generated UUID. If not provided,
                           backend generates one.

        Returns:
            Conversation ID
        """
        return await self.get_or_create_conversation(
            db, user_id, title, metadata, conversation_type, conversation_id
        )

    async def add_message(
        self,
        db: AsyncSession,
        conversation_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        tool_calls: Optional[Dict[str, Any]] = None,
        tool_results: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Add a message to a conversation.

        Args:
            db: Database session
            conversation_id: Conversation ID
            role: Message role ('user', 'assistant', 'system', 'tool')
            content: Message content
            metadata: Optional metadata
            tool_calls: Optional tool call data
            tool_results: Optional tool result data

        Returns:
            Message ID
        """
        message = Message(
            conversation_id=uuid.UUID(conversation_id),
            role=role,
            content=content,
            meta=metadata or {},
            tool_calls=tool_calls,
            tool_results=tool_results,
        )

        db.add(message)
        await db.flush()

        # Update conversation updated_at
        stmt = select(Conversation).where(Conversation.id == uuid.UUID(conversation_id))
        result = await db.execute(stmt)
        conversation = result.scalar_one_or_none()

        if conversation:
            conversation.updated_at = datetime.utcnow()

        logger.debug(f"Added {role} message to conversation {conversation_id}")
        return str(message.id)

    async def get_recent_messages(
        self, db: AsyncSession, conversation_id: str, limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Get recent messages from a conversation.

        Args:
            db: Database session
            conversation_id: Conversation ID
            limit: Maximum number of messages to return

        Returns:
            List of message dictionaries in chronological order
        """
        stmt = (
            select(Message)
            .where(Message.conversation_id == uuid.UUID(conversation_id))
            .order_by(desc(Message.created_at))
            .limit(limit)
        )

        result = await db.execute(stmt)
        messages = result.scalars().all()

        # Reverse to get chronological order (oldest first)
        messages = list(reversed(messages))

        return [
            {
                "id": str(msg.id),
                "role": msg.role,
                "content": msg.content,
                "created_at": msg.created_at.isoformat(),
                "metadata": msg.meta,
                "tool_calls": msg.tool_calls,
                "tool_results": msg.tool_results,
            }
            for msg in messages
        ]

    async def get_conversation(
        self, db: AsyncSession, conversation_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get conversation metadata.

        Args:
            db: Database session
            conversation_id: Conversation ID

        Returns:
            Conversation dictionary or None if not found
        """
        stmt = select(Conversation).where(Conversation.id == uuid.UUID(conversation_id))
        result = await db.execute(stmt)
        conversation = result.scalar_one_or_none()

        if not conversation:
            return None

        return {
            "id": str(conversation.id),
            "user_id": conversation.user_id,
            "title": conversation.title,
            "created_at": conversation.created_at.isoformat(),
            "updated_at": conversation.updated_at.isoformat(),
            "metadata": conversation.meta,
        }

    async def list_conversations(
        self, db: AsyncSession, user_id: str, limit: int = 50, offset: int = 0
    ) -> List[Dict[str, Any]]:
        """
        List conversations for a user.

        Args:
            db: Database session
            user_id: User identifier
            limit: Maximum number of conversations
            offset: Offset for pagination

        Returns:
            List of conversation dictionaries
        """
        stmt = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(desc(Conversation.updated_at))
            .limit(limit)
            .offset(offset)
        )

        result = await db.execute(stmt)
        conversations = result.scalars().all()

        return [
            {
                "id": str(conv.id),
                "user_id": conv.user_id,
                "title": conv.title,
                "created_at": conv.created_at.isoformat(),
                "updated_at": conv.updated_at.isoformat(),
                "metadata": conv.meta,
            }
            for conv in conversations
        ]

    # BaseMemory interface implementation
    async def retrieve(
        self,
        query: str,
        db: AsyncSession,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve messages (not typically used for short-term memory).

        For short-term memory, use get_recent_messages instead.
        """
        # Not typically used for short-term memory
        # Short-term memory is retrieved by conversation_id
        return []

    async def add(self, db: AsyncSession, **kwargs) -> str:
        """Add a message (wrapper for add_message)."""
        return await self.add_message(db, **kwargs)

    async def update(self, memory_id: str, db: AsyncSession, **kwargs) -> bool:
        """
        Update a message.

        Args:
            memory_id: Message ID
            db: Database session
            **kwargs: Fields to update

        Returns:
            True if successful
        """
        stmt = select(Message).where(Message.id == uuid.UUID(memory_id))
        result = await db.execute(stmt)
        message = result.scalar_one_or_none()

        if not message:
            return False

        # Update allowed fields
        for key, value in kwargs.items():
            if hasattr(message, key) and key not in [
                "id",
                "conversation_id",
                "created_at",
            ]:
                setattr(message, key, value)

        await db.flush()
        logger.info(f"Updated message {memory_id}")
        return True

    async def delete(self, memory_id: str, db: AsyncSession) -> bool:
        """
        Delete a message.

        Args:
            memory_id: Message ID
            db: Database session

        Returns:
            True if successful
        """
        stmt = select(Message).where(Message.id == uuid.UUID(memory_id))
        result = await db.execute(stmt)
        message = result.scalar_one_or_none()

        if not message:
            return False

        await db.delete(message)
        await db.flush()
        logger.info(f"Deleted message {memory_id}")
        return True
