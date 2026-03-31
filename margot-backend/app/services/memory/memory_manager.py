"""Memory Manager - orchestrates all memory layers for Margot."""

import logging
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from .short_term import ShortTermMemory
from .semantic import SemanticMemory as SemanticMemoryService
from .episodic import EpisodicMemory as EpisodicMemoryService
from .procedural import ProceduralMemory as ProceduralMemoryService
from .extractor import MemoryExtractor
from .types import MemoryCategory

logger = logging.getLogger(__name__)


def format_procedural_context(
    workflows: list[dict],
    max_chars: int = 800,
) -> str:
    """Format procedural memories as actionable playbook context.

    Each workflow rendered as:
      1. **Name** (success: XX%, confidence: HIGH/LOW)
         Description (truncated to 80 chars)
         Steps: tool1 -> tool2 -> tool3

    Returns empty string if workflows is empty.
    """
    if not workflows:
        return ""

    lines = ["## Relevant Procedures\n"]
    char_count = len(lines[0])

    for i, wf in enumerate(workflows[:3], 1):
        success_rate = wf.get("success_rate", 0) or 0
        confidence = "HIGH" if success_rate >= 0.7 else "LOW"
        pct = int(success_rate * 100)

        header = f"{i}. **{wf.get('name', 'Unnamed')}** (success: {pct}%, confidence: {confidence})"
        entry_lines = [header]

        desc = wf.get("description", "")
        if desc:
            if len(desc) > 80:
                desc = desc[:77] + "..."
            entry_lines.append(f"   {desc}")

        template = wf.get("workflow_template") or {}
        steps = template.get("steps")
        if steps and isinstance(steps, list):
            step_str = " -> ".join(str(s) for s in steps)
            entry_lines.append(f"   Steps: {step_str}")

        entry = "\n".join(entry_lines)

        if char_count + len(entry) + 1 > max_chars:
            break

        lines.append(entry)
        char_count += len(entry) + 1

    return "\n".join(lines) + "\n"


def format_episodic_context(
    episodes: list[dict],
    max_chars: int = 500,
) -> str:
    """Format past conversation summaries as reference context.

    Each episode rendered as:
      1. [Nd ago] Summary (truncated to 150 chars)
         Topics: topic1, topic2, topic3, topic4

    Returns empty string if episodes is empty.
    """
    if not episodes:
        return ""

    lines = ["## Related Past Conversations\n"]
    char_count = len(lines[0])
    now = datetime.now(timezone.utc)

    for i, ep in enumerate(episodes[:2], 1):
        # Calculate days ago
        day_label = ""
        created = ep.get("created_at", "")
        if created:
            try:
                if isinstance(created, str):
                    # Handle ISO format with or without timezone
                    dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                else:
                    dt = created
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                days = (now - dt).days
                if days == 0:
                    day_label = "today"
                elif days == 1:
                    day_label = "yesterday"
                else:
                    day_label = f"{days}d ago"
            except (ValueError, TypeError):
                day_label = ""

        summary = ep.get("summary", "")
        if len(summary) > 150:
            summary = summary[:147] + "..."

        if day_label:
            header = f"{i}. [{day_label}] {summary}"
        else:
            header = f"{i}. {summary}"

        entry_lines = [header]

        topics = ep.get("key_topics") or ep.get("topics") or []
        if topics:
            topic_str = ", ".join(str(t) for t in topics[:4])
            entry_lines.append(f"   Topics: {topic_str}")

        entry = "\n".join(entry_lines)

        if char_count + len(entry) + 1 > max_chars:
            break

        lines.append(entry)
        char_count += len(entry) + 1

    return "\n".join(lines) + "\n"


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

        # Resolve extraction model through catalog (same chain as runtime_config)
        extraction_model: str | None = None
        try:
            from app.services.models import get_model_catalog
            from app.config import settings

            catalog = get_model_catalog()
            default_profile = catalog.get_default_profile()
            extraction_model = (
                settings.memory_extraction_model
                if settings.memory_extraction_model
                else default_profile.model_id
            )
        except (RuntimeError, Exception) as e:
            logger.warning(
                "[MEMORY] Could not resolve extraction model via catalog: %s. "
                "Falling back to llm_service default.",
                e,
            )
            extraction_model = None

        # Initialize memory extractor with catalog-resolved model
        self.extractor = MemoryExtractor(extraction_model=extraction_model)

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
            try:
                episodic_results = await self.episodic.retrieve(
                    query, db, top_k=2, min_importance=0.5
                )
                # Filter by weighted_score threshold (similarity already weighted by importance)
                context["episodic"] = [
                    mem
                    for mem in episodic_results
                    if mem.get("similarity", 0) >= episodic_threshold
                ]
            except Exception as e:
                logger.warning(f"Episodic retrieval failed, falling back to []: {e}")
                context["episodic"] = []
        else:
            context["episodic"] = []

        # 4. Get applicable workflows (if enabled) with threshold filtering
        if include_procedural and has_query:
            try:
                procedural_results = await self.procedural.retrieve(
                    query, db, top_k=3, filters={"min_success_rate": 0.3}
                )
                # Filter by similarity threshold
                context["procedural"] = [
                    mem
                    for mem in procedural_results
                    if mem.get("similarity", 0) >= procedural_threshold
                ]
            except Exception as e:
                logger.warning(f"Procedural retrieval failed, falling back to []: {e}")
                context["procedural"] = []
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

        # 3. Procedural workflow creation — DISABLED (LOBSTER3-003).
        # Trace-based extraction in learning/feedback.py replaces this path.
        # The legacy LLM-conversation-based extraction lacks ground truth from
        # tool outcomes. Semantic and episodic extraction above remain active.
        logger.debug(
            "Skipping legacy procedural extraction for %s "
            "(replaced by LOBSTER3-003 trace-based pipeline)",
            conversation_id,
        )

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

        # 2. Format episodic memories (past conversations) — LOBSTER3-002
        episodic_section = format_episodic_context(context.get("episodic", []))
        if episodic_section:
            parts.append(episodic_section)

        # 3. Format procedural memories (workflows) — LOBSTER3-002
        procedural_section = format_procedural_context(context.get("procedural", []))
        if procedural_section:
            parts.append(procedural_section)

        # 4. Format short-term messages (recent conversation)
        short_term = context.get("short_term", [])
        if short_term:
            parts.append("## Recent Conversation History\n\n")
            for msg in short_term:
                role = msg["role"].capitalize()
                parts.append(f"**{role}**: {msg['content']}\n\n")

        # Add summary if no context found
        if not (semantic or episodic_section or procedural_section or short_term):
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
