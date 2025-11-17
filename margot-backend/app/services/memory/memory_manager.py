"""Memory Manager - orchestrates all memory layers for Margot."""
import logging
from typing import List, Dict, Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from .short_term import ShortTermMemory
from .semantic import SemanticMemory as SemanticMemoryService
from .episodic import EpisodicMemory as EpisodicMemoryService
from .procedural import ProceduralMemory as ProceduralMemoryService

logger = logging.getLogger(__name__)


class MemoryManager:
    """
    Orchestrates all memory layers for Margot.

    Inspired by Mem0 architecture with 26% accuracy improvement
    over baseline OpenAI memory.

    Memory Layers:
    1. Short-term: Current conversation context
    2. Semantic: Facts, preferences, knowledge
    3. Episodic: Past conversation summaries
    4. Procedural: Skills, workflows, procedures

    Usage:
        manager = MemoryManager(user_id="user123")

        # Add message to conversation
        await manager.add_message(db, conversation_id, "user", "Hello!")

        # Get comprehensive context for LLM
        context = await manager.get_context(db, conversation_id, query)

        # Extract and store memories from conversation
        await manager.extract_and_store_memories(db, conversation_id, messages)
    """

    def __init__(self, user_id: str):
        """
        Initialize MemoryManager with all memory layers.

        Args:
            user_id: User identifier for personalized memories
        """
        self.user_id = user_id

        # Initialize memory layers
        self.short_term = ShortTermMemory(user_id)
        self.semantic = SemanticMemoryService(user_id)
        self.episodic = EpisodicMemoryService(user_id)
        self.procedural = ProceduralMemoryService(user_id)

        logger.info(f"MemoryManager initialized for user {user_id}")

    # === Short-term Memory Operations ===

    async def create_conversation(
        self,
        db: AsyncSession,
        title: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Create a new conversation session.

        Args:
            db: Database session
            title: Optional conversation title
            metadata: Optional metadata

        Returns:
            Conversation ID
        """
        return await self.short_term.create_conversation(
            db, self.user_id, title, metadata
        )

    async def add_message(
        self,
        db: AsyncSession,
        conversation_id: str,
        role: str,
        content: str,
        metadata: Optional[Dict[str, Any]] = None,
        tool_calls: Optional[Dict[str, Any]] = None,
        tool_results: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Add message to short-term memory.

        Args:
            db: Database session
            conversation_id: Conversation ID
            role: Message role
            content: Message content
            metadata: Optional metadata
            tool_calls: Optional tool calls
            tool_results: Optional tool results

        Returns:
            Message ID
        """
        return await self.short_term.add_message(
            db, conversation_id, role, content, metadata, tool_calls, tool_results
        )

    # === Context Assembly ===

    async def get_context(
        self,
        db: AsyncSession,
        conversation_id: str,
        query: str,
        max_messages: int = 20,
        include_semantic: bool = True,
        include_episodic: bool = True,
        include_procedural: bool = True
    ) -> Dict[str, Any]:
        """
        Get comprehensive context for LLM.

        Assembles context from all memory layers:
        - Short-term: Recent messages from current conversation
        - Semantic: Relevant facts and preferences
        - Episodic: Related past conversations
        - Procedural: Applicable workflows

        Args:
            db: Database session
            conversation_id: Current conversation ID
            query: User query for semantic retrieval
            max_messages: Maximum short-term messages
            include_semantic: Include semantic memories
            include_episodic: Include episodic memories
            include_procedural: Include procedural memories

        Returns:
            Dict with all memory contexts

        Performance target: <150ms total
        """
        context = {}

        # 1. Get short-term context (recent messages)
        context["short_term"] = await self.short_term.get_recent_messages(
            db, conversation_id, max_messages
        )

        # 2. Get relevant semantic memories (if enabled)
        if include_semantic:
            context["semantic"] = await self.semantic.retrieve(
                query, db, top_k=5
            )
        else:
            context["semantic"] = []

        # 3. Get relevant episodic memories (if enabled)
        if include_episodic:
            context["episodic"] = await self.episodic.retrieve(
                query, db, top_k=3
            )
        else:
            context["episodic"] = []

        # 4. Get applicable workflows (if enabled)
        if include_procedural:
            context["procedural"] = await self.procedural.retrieve(
                query, db, top_k=2
            )
        else:
            context["procedural"] = []

        logger.debug(
            f"Assembled context: {len(context['short_term'])} messages, "
            f"{len(context['semantic'])} semantic, "
            f"{len(context['episodic'])} episodic, "
            f"{len(context['procedural'])} procedural"
        )

        return context

    # === Memory Extraction (Placeholder) ===

    async def extract_and_store_memories(
        self,
        db: AsyncSession,
        conversation_id: str,
        messages: List[Dict[str, Any]]
    ):
        """
        Extract memories from conversation and store in appropriate layers.

        This is the Mem0-style extraction pipeline:
        1. Analyze conversation for facts, preferences, entities
        2. Update semantic memory (add/update/delete/noop)
        3. Create episodic summary
        4. Identify workflow patterns for procedural memory

        Note: This is a placeholder implementation.
        Full LLM-based extraction will be implemented in future ticket.

        Args:
            db: Database session
            conversation_id: Source conversation ID
            messages: List of messages to analyze
        """
        logger.info(
            f"Memory extraction called for conversation {conversation_id} "
            f"({len(messages)} messages)"
        )

        # Extract semantic memories (placeholder - currently returns empty)
        semantic_ids = await self.semantic.extract_from_messages(
            db, messages, conversation_id
        )

        if semantic_ids:
            logger.info(f"Extracted {len(semantic_ids)} semantic memories")

        # TODO: Implement remaining extraction
        # - Generate conversation summary (episodic memory)
        # - Detect workflow patterns (procedural memory)
        # - Implement LLM-based extraction logic

        pass

    # === Utility Methods ===

    async def format_context_for_llm(
        self,
        context: Dict[str, Any],
        include_metadata: bool = False
    ) -> str:
        """
        Format assembled context for LLM prompt.

        Args:
            context: Context dict from get_context()
            include_metadata: Include metadata in output

        Returns:
            Formatted context string
        """
        parts = []

        # Format short-term messages
        if context.get("short_term"):
            parts.append("## Recent Conversation\n")
            for msg in context["short_term"]:
                parts.append(f"{msg['role']}: {msg['content']}\n")

        # Format semantic memories
        if context.get("semantic"):
            parts.append("\n## Relevant Facts & Preferences\n")
            for mem in context["semantic"]:
                parts.append(f"- {mem['content']}")
                if include_metadata:
                    parts.append(f" (category: {mem['category']}, confidence: {mem['confidence']:.2f})")
                parts.append("\n")

        # Format episodic memories
        if context.get("episodic"):
            parts.append("\n## Related Past Conversations\n")
            for mem in context["episodic"]:
                parts.append(f"- {mem['summary']}")
                if mem.get("key_topics"):
                    parts.append(f" (topics: {', '.join(mem['key_topics'])})")
                parts.append("\n")

        # Format procedural memories
        if context.get("procedural"):
            parts.append("\n## Applicable Workflows\n")
            for mem in context["procedural"]:
                parts.append(f"- {mem['name']}: {mem.get('description', 'No description')}\n")

        return "".join(parts)

    async def get_memory_stats(self, db: AsyncSession) -> Dict[str, Any]:
        """
        Get memory statistics for the user.

        Args:
            db: Database session

        Returns:
            Dict with memory counts and stats
        """
        from sqlalchemy import select, func
        from app.models.memory import (
            Conversation,
            Message,
            SemanticMemory as SemanticMemoryModel,
            EpisodicMemory as EpisodicMemoryModel,
            ProceduralMemory as ProceduralMemoryModel
        )

        stats = {}

        # Count conversations
        stmt = select(func.count(Conversation.id)).where(Conversation.user_id == self.user_id)
        result = await db.execute(stmt)
        stats["conversations"] = result.scalar()

        # Count messages
        stmt = (
            select(func.count(Message.id))
            .join(Conversation)
            .where(Conversation.user_id == self.user_id)
        )
        result = await db.execute(stmt)
        stats["messages"] = result.scalar()

        # Count semantic memories
        stmt = select(func.count(SemanticMemoryModel.id)).where(
            SemanticMemoryModel.user_id == self.user_id
        )
        result = await db.execute(stmt)
        stats["semantic_memories"] = result.scalar()

        # Count episodic memories
        stmt = select(func.count(EpisodicMemoryModel.id)).where(
            EpisodicMemoryModel.user_id == self.user_id
        )
        result = await db.execute(stmt)
        stats["episodic_memories"] = result.scalar()

        # Count procedural memories (user-specific)
        stmt = select(func.count(ProceduralMemoryModel.id)).where(
            ProceduralMemoryModel.user_id == self.user_id
        )
        result = await db.execute(stmt)
        stats["procedural_memories"] = result.scalar()

        logger.info(f"Memory stats for user {self.user_id}: {stats}")
        return stats
