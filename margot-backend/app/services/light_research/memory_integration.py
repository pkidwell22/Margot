"""
Memory Integration for Deep Research

Provides memory context and saves research results to the memory system.
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.models.research import (
    ResearchState, Perspective, Source, Finding, SourceType, ResearchPhase
)
from app.services.memory.semantic import SemanticMemory
from app.services.memory.episodic import EpisodicMemory
from app.services.memory.procedural import ProceduralMemory
from app.services.memory.types import MemoryCategory

logger = logging.getLogger(__name__)


class ResearchMemoryIntegration:
    """
    Integrates deep research with Margot's memory system.

    Responsibilities:
    1. Retrieve relevant memories to enhance research
    2. Personalize perspective selection
    3. Save research sessions for future reference
    """

    def __init__(self, user_id: str):
        """
        Initialize memory integration.

        Args:
            user_id: User identifier for memory operations
        """
        self.user_id = user_id

    async def get_research_context(
        self,
        query: str,
        db
    ) -> Dict[str, Any]:
        """
        Retrieve relevant context from memory for research.

        Returns context including:
        - Related past research topics
        - User preferences relevant to the query
        - Known facts about the user that might inform research
        - Past research patterns (what perspectives worked well)
        """
        context = {
            "related_research": [],
            "user_preferences": [],
            "relevant_facts": [],
            "suggested_perspectives": [],
            "memory_count": 0
        }

        try:
            # Get semantic memories related to the query
            semantic = SemanticMemory(user_id=self.user_id)
            semantic_results = await semantic.retrieve(
                query=query,
                db=db,
                top_k=5,
                min_confidence=0.6
            )

            for memory in semantic_results:
                context["memory_count"] += 1
                category = memory.get("category", "")

                if category == MemoryCategory.PREFERENCE.value:
                    context["user_preferences"].append({
                        "content": memory["content"],
                        "confidence": memory.get("confidence", 0.5)
                    })
                elif category == MemoryCategory.FACT.value:
                    context["relevant_facts"].append({
                        "content": memory["content"],
                        "confidence": memory.get("confidence", 0.5)
                    })
                elif category == MemoryCategory.CONTEXT.value:
                    context["related_research"].append({
                        "content": memory["content"],
                        "confidence": memory.get("confidence", 0.5)
                    })

            # Get episodic memories (past conversations that might be related)
            episodic = EpisodicMemory(user_id=self.user_id)
            episodic_results = await episodic.retrieve(
                query=query,
                db=db,
                top_k=3,
                min_importance=0.5
            )

            for memory in episodic_results:
                context["memory_count"] += 1
                # Check if it was a research-related conversation
                topics = memory.get("key_topics", [])
                if any(t.lower() in ["research", "analysis", "report"] for t in topics):
                    context["related_research"].append({
                        "summary": memory.get("summary", ""),
                        "topics": topics,
                        "importance": memory.get("importance_score", 0.5)
                    })

            # Get procedural memories for research patterns
            procedural = ProceduralMemory(user_id=self.user_id)
            procedural_results = await procedural.retrieve_by_tags(
                db=db,
                tags=["research", "analysis"],
                match_all=False,
                limit=3
            )

            for workflow in procedural_results:
                context["memory_count"] += 1
                # Extract perspective preferences from past successful workflows
                template = workflow.get("workflow_template", {})
                if "preferred_perspectives" in template:
                    context["suggested_perspectives"].extend(
                        template["preferred_perspectives"]
                    )

            logger.info(f"[MEMORY] Retrieved {context['memory_count']} memories for research")

        except Exception as e:
            logger.warning(f"[MEMORY] Failed to retrieve context: {e}")

        return context

    def format_context_for_prompt(self, context: Dict[str, Any]) -> str:
        """Format memory context for inclusion in LLM prompts."""
        if context["memory_count"] == 0:
            return ""

        parts = []

        if context["user_preferences"]:
            parts.append("User Preferences:")
            for pref in context["user_preferences"][:3]:
                parts.append(f"  - {pref['content']}")

        if context["relevant_facts"]:
            parts.append("\nRelevant Context:")
            for fact in context["relevant_facts"][:3]:
                parts.append(f"  - {fact['content']}")

        if context["related_research"]:
            parts.append("\nPast Related Research:")
            for research in context["related_research"][:2]:
                if "summary" in research:
                    parts.append(f"  - {research['summary'][:100]}...")
                else:
                    parts.append(f"  - {research['content'][:100]}...")

        if context["suggested_perspectives"]:
            unique_perspectives = list(set(context["suggested_perspectives"]))[:3]
            parts.append(f"\nUser has found these perspectives valuable: {', '.join(unique_perspectives)}")

        return "\n".join(parts)

    async def save_research_session(
        self,
        state: ResearchState,
        db
    ) -> None:
        """
        Save research session to memory for future reference.

        Creates:
        - Episodic memory summarizing the research
        - Semantic memories for key findings
        - Procedural memory for successful research patterns
        """
        try:
            # Create episodic memory for the research session
            episodic = EpisodicMemory(user_id=self.user_id)

            # Generate summary of research
            summary = self._generate_research_summary(state)

            # Extract key topics from perspectives
            topics = [p.name for p in state.plan.perspectives] if state.plan else []
            topics.append("research")

            await episodic.create_summary(
                db=db,
                conversation_id=state.conversation_id or state.id,
                summary=summary,
                key_topics=topics,
                importance_score=0.8  # Research sessions are generally important
            )

            # Save high-confidence findings as semantic memories
            semantic = SemanticMemory(user_id=self.user_id)

            for finding in state.findings.values():
                # Check confidence - it's already a string due to use_enum_values
                confidence_str = finding.confidence if isinstance(finding.confidence, str) else finding.confidence.value
                if confidence_str in ["high", "medium"] and finding.importance > 0.7:
                    await semantic.upsert(
                        db=db,
                        content=finding.content,
                        category=MemoryCategory.FACT,
                        confidence=finding.importance,
                        source_conversation_id=state.id
                    )

            # If research was successful, save the pattern
            phase_str = state.phase if isinstance(state.phase, str) else state.phase.value
            if phase_str == "complete" and state.findings_count >= 5:
                procedural = ProceduralMemory(user_id=self.user_id)

                # Extract which perspectives worked best
                successful_perspectives = []
                for task in state.subagent_tasks:
                    if task.coverage_score >= 0.7:
                        perspective_type = task.perspective.type
                        type_str = perspective_type if isinstance(perspective_type, str) else perspective_type.value
                        successful_perspectives.append(type_str)

                await procedural.create_workflow(
                    db=db,
                    name=f"Research: {state.original_query[:50]}",
                    description=f"Successful research pattern for: {state.original_query}",
                    workflow_template={
                        "query_type": self._classify_query_type(state.original_query),
                        "preferred_perspectives": successful_perspectives,
                        "sources_used": len(state.sources),
                        "findings_extracted": len(state.findings),
                        "duration_seconds": state.duration_seconds
                    },
                    tags=["research", "analysis"] + topics[:3]
                )

            logger.info(f"[MEMORY] Saved research session to memory")

        except Exception as e:
            logger.warning(f"[MEMORY] Failed to save research session: {e}")

    def _generate_research_summary(self, state: ResearchState) -> str:
        """Generate a summary of the research session."""
        parts = [
            f"Deep research on: {state.clarified_query or state.original_query}",
            f"Explored {len(state.subagent_tasks)} perspectives",
            f"Found {state.sources_count} sources and extracted {state.findings_count} findings",
        ]

        if state.plan:
            perspectives = [p.name for p in state.plan.perspectives]
            parts.append(f"Perspectives: {', '.join(perspectives)}")

        # Add top findings
        high_importance = sorted(
            state.findings.values(),
            key=lambda f: f.importance,
            reverse=True
        )[:3]

        if high_importance:
            parts.append("Key findings:")
            for f in high_importance:
                parts.append(f"  - {f.content[:80]}...")

        return "\n".join(parts)

    def _classify_query_type(self, query: str) -> str:
        """Classify the type of research query."""
        query_lower = query.lower()

        if any(w in query_lower for w in ["how to", "tutorial", "guide", "implement"]):
            return "technical"
        elif any(w in query_lower for w in ["company", "market", "industry", "business"]):
            return "business"
        elif any(w in query_lower for w in ["research", "study", "paper", "academic"]):
            return "academic"
        elif any(w in query_lower for w in ["trend", "future", "predict", "emerging"]):
            return "trends"
        else:
            return "general"
