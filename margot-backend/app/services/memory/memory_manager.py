"""Memory Manager - orchestrates all memory layers for Margot."""

import logging
from typing import List, Dict, Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from .short_term import ShortTermMemory
from .semantic import SemanticMemory as SemanticMemoryService
from .episodic import EpisodicMemory as EpisodicMemoryService
from .procedural import ProceduralMemory as ProceduralMemoryService
from .extractor import MemoryExtractor
from .types import MemoryCategory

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

        # Initialize memory extractor
        self.extractor = MemoryExtractor()

        logger.info(f"MemoryManager initialized for user {user_id}")

    # === Short-term Memory Operations ===

    async def create_conversation(
        self,
        db: AsyncSession,
        title: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        conversation_type: str = "main",
        conversation_id: Optional[str] = None,
    ) -> str:
        """
        Create a new conversation session.

        Args:
            db: Database session
            title: Optional conversation title
            metadata: Optional metadata
            conversation_type: Type of conversation ('main', 'coding', 'image', 'video', 'research', 'deep_research_v2')
            conversation_id: Optional client-generated UUID. If not provided,
                           backend generates one.

        Returns:
            Conversation ID
        """
        return await self.short_term.create_conversation(
            db, self.user_id, title, metadata, conversation_type, conversation_id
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
        include_procedural: bool = True,
        semantic_threshold: float = 0.7,
        episodic_threshold: float = 0.6,
        procedural_threshold: float = 0.5,
    ) -> Dict[str, Any]:
        """
        Get comprehensive context for LLM.

        Assembles context from all memory layers:
        - Short-term: Recent messages from current conversation
        - Semantic: Relevant facts and preferences (similarity >0.7)
        - Episodic: Related past conversations (similarity >0.6)
        - Procedural: Applicable workflows (similarity >0.5)

        Args:
            db: Database session
            conversation_id: Current conversation ID
            query: User query for semantic retrieval
            max_messages: Maximum short-term messages
            include_semantic: Include semantic memories
            include_episodic: Include episodic memories
            include_procedural: Include procedural memories
            semantic_threshold: Minimum similarity for semantic memories (default 0.7)
            episodic_threshold: Minimum similarity for episodic memories (default 0.6)
            procedural_threshold: Minimum similarity for procedural memories (default 0.5)

        Returns:
            Dict with all memory contexts and metadata

        Performance target: <150ms total
        """
        context = {}

        # 1. Get short-term context (recent messages)
        context["short_term"] = await self.short_term.get_recent_messages(
            db, conversation_id, max_messages
        )

        has_query = bool(query and query.strip())

        # 2. Get relevant semantic memories (if enabled) with threshold filtering
        if include_semantic and has_query:
            semantic_results = await self.semantic.retrieve(query, db, top_k=5)
            # Filter by similarity threshold
            context["semantic"] = [
                mem
                for mem in semantic_results
                if mem.get("similarity", 0) >= semantic_threshold
            ]
        else:
            context["semantic"] = []

        # 3. Get relevant episodic memories (if enabled) with threshold filtering
        if include_episodic and has_query:
            episodic_results = await self.episodic.retrieve(query, db, top_k=3)
            # Filter by weighted_score threshold (similarity already weighted by importance)
            context["episodic"] = [
                mem
                for mem in episodic_results
                if mem.get("similarity", 0) >= episodic_threshold
            ]
        else:
            context["episodic"] = []

        # 4. Get applicable workflows (if enabled) with threshold filtering
        if include_procedural and has_query:
            procedural_results = await self.procedural.retrieve(query, db, top_k=2)
            # Filter by similarity threshold
            context["procedural"] = [
                mem
                for mem in procedural_results
                if mem.get("similarity", 0) >= procedural_threshold
            ]
        else:
            context["procedural"] = []

        # Add metadata
        context["total_items"] = (
            len(context["short_term"])
            + len(context["semantic"])
            + len(context["episodic"])
            + len(context["procedural"])
        )

        logger.debug(
            f"Assembled context: {len(context['short_term'])} messages, "
            f"{len(context['semantic'])} semantic (>={semantic_threshold}), "
            f"{len(context['episodic'])} episodic (>={episodic_threshold}), "
            f"{len(context['procedural'])} procedural (>={procedural_threshold})"
        )

        return context

    # === Memory Extraction ===

    async def extract_and_store_memories(
        self,
        db: AsyncSession,
        conversation_id: str,
        messages: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, int]:
        """
        Extract memories from conversation and store in appropriate layers.

        This is the Mem0-style extraction pipeline:
        1. Analyze conversation for facts, preferences, entities (semantic)
        2. Generate conversation summary (episodic)
        3. Identify workflow patterns (procedural)

        Uses LLM (Qwen3-235B) for intelligent extraction.

        Args:
            db: Database session
            conversation_id: Source conversation ID
            messages: Optional list of messages (fetched if not provided)

        Returns:
            Dict with extraction counts:
                - semantic_memories: Number of semantic memories extracted
                - episodic_created: 1 if episodic memory created, else 0
                - procedural_created: 1 if procedural memory created, else 0

        Example:
            stats = await manager.extract_and_store_memories(db, conversation_id)
            # Returns: {"semantic_memories": 3, "episodic_created": 1, "procedural_created": 0}
        """
        # Fetch messages if not provided
        if messages is None:
            messages = await self.short_term.get_recent_messages(
                db, conversation_id, limit=100
            )

        logger.info(
            f"Extracting memories from conversation {conversation_id} "
            f"({len(messages)} messages)"
        )

        stats = {"semantic_memories": 0, "episodic_created": 0, "procedural_created": 0}

        # 1. Extract semantic memories (facts, preferences, context, entities)
        try:
            semantic_memories = await self.extractor.extract_semantic_memories(
                messages, conversation_id=conversation_id
            )

            # Store each semantic memory
            for memory in semantic_memories:
                try:
                    # Convert category string to MemoryCategory enum
                    category_str = memory.get("category", "fact")
                    category = MemoryCategory[category_str.upper()]

                    await self.semantic.upsert(
                        db=db,
                        content=memory["content"],
                        category=category,
                        confidence=memory.get("confidence", 0.8),
                        source_conversation_id=conversation_id,
                    )
                    stats["semantic_memories"] += 1

                except Exception as e:
                    logger.error(f"Failed to store semantic memory: {e}")
                    continue

            if stats["semantic_memories"] > 0:
                logger.info(f"Stored {stats['semantic_memories']} semantic memories")

        except Exception as e:
            logger.error(f"Semantic memory extraction failed: {e}")

        # 2. Create episodic summary (if conversation is substantial)
        if len(messages) >= 5:
            try:
                summary_data = await self.extractor.create_episodic_summary(
                    messages, conversation_id=conversation_id
                )

                if summary_data:
                    await self.episodic.create_summary(
                        db=db,
                        conversation_id=conversation_id,
                        summary=summary_data["summary"],
                        key_topics=summary_data.get("key_topics", []),
                        importance_score=summary_data.get("importance", 0.5),
                    )
                    stats["episodic_created"] = 1
                    logger.info(
                        f"Created episodic summary with importance "
                        f"{summary_data.get('importance', 0.5):.2f}"
                    )

            except Exception as e:
                logger.error(f"Episodic summary creation failed: {e}")

        # 3. Identify workflow patterns (if conversation has tool usage)
        try:
            workflow = await self.extractor.identify_workflow_patterns(messages)

            if workflow:
                await self.procedural.create_workflow(
                    db=db,
                    name=workflow["name"],
                    description=workflow.get("description", ""),
                    workflow_template=workflow.get("workflow_template", {}),
                    tags=workflow.get("tags", []),
                )
                stats["procedural_created"] = 1
                logger.info(f"Created procedural workflow: {workflow['name']}")

        except Exception as e:
            logger.error(f"Workflow pattern detection failed: {e}")

        # Log summary
        logger.info(
            f"Memory extraction complete for {conversation_id}: "
            f"{stats['semantic_memories']} semantic, "
            f"{stats['episodic_created']} episodic, "
            f"{stats['procedural_created']} procedural"
        )

        return stats

    async def process_conversation(
        self, db: AsyncSession, conversation_id: str
    ) -> Dict[str, int]:
        """
        Background task to extract and store memories from a conversation.

        This is a convenience wrapper around extract_and_store_memories()
        designed to be called as a background task (e.g., FastAPI BackgroundTasks).

        Args:
            db: Database session
            conversation_id: Conversation ID to process

        Returns:
            Dict with extraction statistics
        """
        return await self.extract_and_store_memories(db, conversation_id)

    # === Utility Methods ===

    async def format_context_for_llm(
        self, context: Dict[str, Any], include_metadata: bool = False
    ) -> str:
        """
        Format assembled context for LLM prompt.

        Creates a structured, well-formatted context string optimized for LLM consumption.
        Follows best practices for prompt engineering:
        - Clear section headers
        - Hierarchical structure
        - Relevance indicators (similarity scores)
        - Concise yet informative

        Args:
            context: Context dict from get_context()
            include_metadata: Include detailed metadata (similarity, confidence, etc.)

        Returns:
            Formatted context string ready for system prompt
        """
        parts = []

        # Header
        parts.append("# Memory Context\n\n")

        # 1. Format semantic memories (facts & preferences)
        semantic = context.get("semantic", [])
        if semantic:
            parts.append("## User Facts & Preferences\n\n")
            parts.append(
                "The following information has been learned about the user:\n\n"
            )
            for i, mem in enumerate(semantic, 1):
                parts.append(f"{i}. {mem['content']}")
                if include_metadata:
                    parts.append(
                        f" [{mem['category']}, "
                        f"confidence: {mem['confidence']:.2f}, "
                        f"similarity: {mem.get('similarity', 0):.2f}]"
                    )
                parts.append("\n")
            parts.append("\n")

        # 2. Format episodic memories (past conversations)
        episodic = context.get("episodic", [])
        if episodic:
            parts.append("## Related Past Conversations\n\n")
            parts.append("The user has had these relevant past conversations:\n\n")
            for i, mem in enumerate(episodic, 1):
                parts.append(f"{i}. {mem['summary']}")
                if mem.get("key_topics"):
                    parts.append(f"\n   Topics: {', '.join(mem['key_topics'])}")
                if include_metadata:
                    parts.append(
                        f"\n   [importance: {mem.get('importance_score', 0):.2f}, "
                        f"similarity: {mem.get('similarity', 0):.2f}]"
                    )
                parts.append("\n\n")

        # 3. Format procedural memories (workflows)
        procedural = context.get("procedural", [])
        if procedural:
            parts.append("## Applicable Workflows\n\n")
            parts.append("These learned workflows may be relevant:\n\n")
            for i, mem in enumerate(procedural, 1):
                parts.append(f"{i}. **{mem['name']}**")
                if mem.get("description"):
                    parts.append(f": {mem['description']}")
                if include_metadata:
                    parts.append(
                        f"\n   [success rate: {mem.get('success_rate', 1.0):.0%}, "
                        f"used {mem.get('usage_count', 0)} times, "
                        f"similarity: {mem.get('similarity', 0):.2f}]"
                    )
                parts.append("\n\n")

        # 4. Format short-term messages (recent conversation)
        short_term = context.get("short_term", [])
        if short_term:
            parts.append("## Recent Conversation History\n\n")
            for msg in short_term:
                role = msg["role"].capitalize()
                parts.append(f"**{role}**: {msg['content']}\n\n")

        # Add summary if no context found
        if not (semantic or episodic or procedural or short_term):
            parts.append("No relevant memory context found.\n")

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
            ProceduralMemory as ProceduralMemoryModel,
        )

        stats = {}

        # Count conversations
        stmt = select(func.count(Conversation.id)).where(
            Conversation.user_id == self.user_id
        )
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
