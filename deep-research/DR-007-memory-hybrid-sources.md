# DR-007: Memory & Hybrid Source Integration

## Overview

Integrate Margot's unique advantages: the memory system for personalization and hybrid sources (Google Drive, Gmail, GA4) for comprehensive research. This is what differentiates Margot from other deep research implementations.

## Estimated Time: 1 hour

## Dependencies
- DR-004: Parallel Orchestration
- DR-003: Research Subagent
- Existing Memory System (already implemented)
- Existing Google Cloud Integration (already implemented)

## Key Differentiators

1. **Memory-Augmented Research**: Inject past research sessions, user preferences, and known facts
2. **Hybrid Source Access**: Search user's Drive, Gmail alongside web
3. **Personalized Perspectives**: Weight perspectives based on user history
4. **Context Persistence**: Save research sessions to memory for future reference

## Files to Create/Modify

### 1. `app/services/deep_research/memory_integration.py`

```python
"""
Memory Integration for Deep Research

Provides memory context and saves research results to the memory system.
"""

import logging
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.models.research import (
    ResearchState, Perspective, Source, Finding, SourceType
)
from app.services.memory.manager import MemoryManager
from app.services.memory.semantic import SemanticMemory
from app.services.memory.episodic import EpisodicMemory
from app.services.memory.procedural import ProceduralMemory
from app.models.memory import MemoryCategory

logger = logging.getLogger(__name__)


class ResearchMemoryIntegration:
    """
    Integrates deep research with Margot's memory system.
    
    Responsibilities:
    1. Retrieve relevant memories to enhance research
    2. Personalize perspective selection
    3. Save research sessions for future reference
    """
    
    def __init__(
        self,
        memory_manager: MemoryManager,
        user_id: str
    ):
        self.memory = memory_manager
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
            parts.append(f"\nUser has found these perspectives valuable: {', '.join(context['suggested_perspectives'][:3])}")
        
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
                if finding.confidence.value in ["high", "medium"] and finding.importance > 0.7:
                    await semantic.upsert(
                        db=db,
                        content=finding.content,
                        category=MemoryCategory.FACT,
                        confidence=finding.importance,
                        source_conversation_id=state.id
                    )
            
            # If research was successful, save the pattern
            if state.phase.value == "complete" and state.findings_count >= 5:
                procedural = ProceduralMemory(user_id=self.user_id)
                
                # Extract which perspectives worked best
                successful_perspectives = []
                for task in state.subagent_tasks:
                    if task.coverage_score >= 0.7:
                        successful_perspectives.append(task.perspective.type.value)
                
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
```

### 2. `app/services/deep_research/hybrid_sources.py`

```python
"""
Hybrid Source Integration

Enables research from multiple source types:
- Web search (default)
- Google Drive
- Gmail
- GA4/Analytics
"""

import logging
import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime

from app.models.research import Source, SourceType
from app.services.search_service import SearchService
from app.mcp.google_cloud_client import GoogleCloudMCPClient

logger = logging.getLogger(__name__)


class HybridSourceProvider:
    """
    Provides search across multiple source types.
    
    Supported sources:
    - Web (Firecrawl)
    - Google Drive
    - Gmail
    - GA4 (for analytics queries)
    """
    
    def __init__(
        self,
        search_service: SearchService,
        gcloud_client: Optional[GoogleCloudMCPClient] = None,
        user_id: Optional[str] = None
    ):
        self.search = search_service
        self.gcloud = gcloud_client
        self.user_id = user_id
    
    async def search_all(
        self,
        query: str,
        sources: List[SourceType],
        max_results_per_source: int = 5
    ) -> List[Source]:
        """
        Search across multiple source types in parallel.
        
        Args:
            query: Search query
            sources: List of source types to search
            max_results_per_source: Max results from each source
        
        Returns:
            Combined list of sources from all types
        """
        tasks = []
        
        for source_type in sources:
            if source_type == SourceType.WEB:
                tasks.append(self._search_web(query, max_results_per_source))
            elif source_type == SourceType.GOOGLE_DRIVE:
                tasks.append(self._search_drive(query, max_results_per_source))
            elif source_type == SourceType.GMAIL:
                tasks.append(self._search_gmail(query, max_results_per_source))
            elif source_type == SourceType.GA4:
                tasks.append(self._search_analytics(query, max_results_per_source))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        all_sources = []
        for result in results:
            if isinstance(result, Exception):
                logger.warning(f"[HYBRID] Source search failed: {result}")
            elif isinstance(result, list):
                all_sources.extend(result)
        
        return all_sources
    
    async def _search_web(
        self,
        query: str,
        max_results: int
    ) -> List[Source]:
        """Search web using Firecrawl."""
        try:
            results = await self.search.search_web(
                query=query,
                num_results=max_results
            )
            
            sources = []
            for r in results:
                sources.append(Source(
                    type=SourceType.WEB,
                    title=r.get("title", "Untitled"),
                    url=r.get("url"),
                    domain=self._extract_domain(r.get("url", "")),
                    snippet=r.get("snippet"),
                    relevance_score=0.7  # Default web relevance
                ))
            
            return sources
            
        except Exception as e:
            logger.warning(f"[HYBRID] Web search failed: {e}")
            return []
    
    async def _search_drive(
        self,
        query: str,
        max_results: int
    ) -> List[Source]:
        """Search Google Drive."""
        if not self.gcloud or not self.user_id:
            return []
        
        try:
            # Use Drive search tool
            result = await self.gcloud.call_tool(
                tool_name="drive_search_files",
                arguments={
                    "query": f"fullText contains '{query}'",
                    "max_results": max_results
                },
                user_id=self.user_id
            )
            
            sources = []
            files = result.get("files", [])
            
            for f in files:
                sources.append(Source(
                    type=SourceType.GOOGLE_DRIVE,
                    title=f.get("name", "Untitled"),
                    url=f.get("webViewLink"),
                    snippet=f.get("description", ""),
                    relevance_score=0.8,  # Drive files are often highly relevant
                    metadata={
                        "file_id": f.get("id"),
                        "mime_type": f.get("mimeType"),
                        "modified_time": f.get("modifiedTime")
                    }
                ))
            
            logger.info(f"[HYBRID] Found {len(sources)} Drive files for: {query[:30]}...")
            return sources
            
        except Exception as e:
            logger.warning(f"[HYBRID] Drive search failed: {e}")
            return []
    
    async def _search_gmail(
        self,
        query: str,
        max_results: int
    ) -> List[Source]:
        """Search Gmail."""
        if not self.gcloud or not self.user_id:
            return []
        
        try:
            # Use Gmail search tool
            result = await self.gcloud.call_tool(
                tool_name="gmail_search_messages",
                arguments={
                    "query": query,
                    "max_results": max_results
                },
                user_id=self.user_id
            )
            
            sources = []
            messages = result.get("messages", [])
            
            for m in messages:
                sources.append(Source(
                    type=SourceType.GMAIL,
                    title=m.get("subject", "No Subject"),
                    snippet=m.get("snippet", ""),
                    relevance_score=0.75,
                    author=m.get("from", {}).get("email"),
                    publish_date=datetime.fromisoformat(m.get("date", "").replace("Z", "+00:00"))
                    if m.get("date") else None,
                    metadata={
                        "message_id": m.get("id"),
                        "thread_id": m.get("threadId"),
                        "labels": m.get("labels", [])
                    }
                ))
            
            logger.info(f"[HYBRID] Found {len(sources)} emails for: {query[:30]}...")
            return sources
            
        except Exception as e:
            logger.warning(f"[HYBRID] Gmail search failed: {e}")
            return []
    
    async def _search_analytics(
        self,
        query: str,
        max_results: int
    ) -> List[Source]:
        """
        Get relevant analytics insights.
        
        This is special - instead of searching, we interpret the query
        and run appropriate GA4 reports.
        """
        if not self.gcloud or not self.user_id:
            return []
        
        # Only process analytics-related queries
        analytics_keywords = ["traffic", "revenue", "conversion", "visitors", 
                             "analytics", "performance", "metrics", "sales"]
        
        if not any(kw in query.lower() for kw in analytics_keywords):
            return []
        
        try:
            # Get summary report
            result = await self.gcloud.call_tool(
                tool_name="gcloud_run_ga4_report",
                arguments={
                    "property_id": "[CLIENT_PROPERTY_ID]",  # Gate Depot default
                    "date_ranges": [{"start_date": "30daysAgo", "end_date": "today"}],
                    "dimensions": ["date"],
                    "metrics": ["sessions", "totalRevenue", "transactions"]
                },
                user_id=self.user_id
            )
            
            sources = []
            
            # Create a source from the analytics data
            if result.get("rows"):
                total_sessions = sum(int(r.get("sessions", 0)) for r in result["rows"])
                total_revenue = sum(float(r.get("totalRevenue", 0)) for r in result["rows"])
                total_transactions = sum(int(r.get("transactions", 0)) for r in result["rows"])
                
                sources.append(Source(
                    type=SourceType.GA4,
                    title="GA4 Analytics Summary (Last 30 Days)",
                    snippet=f"Sessions: {total_sessions:,}, Revenue: ${total_revenue:,.2f}, Transactions: {total_transactions:,}",
                    relevance_score=0.9,
                    metadata={
                        "property_id": "[CLIENT_PROPERTY_ID]",
                        "date_range": "30daysAgo - today",
                        "sessions": total_sessions,
                        "revenue": total_revenue,
                        "transactions": total_transactions
                    }
                ))
            
            logger.info(f"[HYBRID] Retrieved GA4 analytics for: {query[:30]}...")
            return sources
            
        except Exception as e:
            logger.warning(f"[HYBRID] Analytics retrieval failed: {e}")
            return []
    
    def _extract_domain(self, url: str) -> str:
        """Extract domain from URL."""
        try:
            from urllib.parse import urlparse
            parsed = urlparse(url)
            domain = parsed.netloc
            if domain.startswith("www."):
                domain = domain[4:]
            return domain
        except:
            return ""


# ============================================================================
# ENHANCED SUBAGENT WITH HYBRID SOURCES
# ============================================================================

async def create_hybrid_subagent(
    perspective,
    task,
    llm_service,
    search_service,
    gcloud_client=None,
    user_id=None,
    include_drive=False,
    include_gmail=False
):
    """
    Factory to create a subagent with hybrid source capabilities.
    
    Returns a configured ResearchSubagent that can search across
    multiple source types based on the perspective.
    """
    from app.services.deep_research.subagent import ResearchSubagent
    
    # Determine which sources are appropriate for this perspective
    sources = [SourceType.WEB]  # Always include web
    
    if include_drive:
        # Drive is good for internal context perspectives
        if perspective.type.value in ["industry", "technical", "historical"]:
            sources.append(SourceType.GOOGLE_DRIVE)
    
    if include_gmail:
        # Gmail is good for communication/business perspectives
        if perspective.type.value in ["industry", "user"]:
            sources.append(SourceType.GMAIL)
    
    # Create hybrid provider
    hybrid = HybridSourceProvider(
        search_service=search_service,
        gcloud_client=gcloud_client,
        user_id=user_id
    )
    
    # Create subagent with hybrid search capability
    subagent = ResearchSubagent(
        task=task,
        llm_service=llm_service,
        search_service=search_service,  # Still pass for backward compatibility
    )
    
    # Inject hybrid search method (monkey patch for now)
    original_search = subagent._execute_searches
    
    async def hybrid_search(queries, emit_event, research_id):
        # First, do regular web search
        web_sources = await original_search(queries, emit_event, research_id)
        
        # Then search other sources if enabled
        if len(sources) > 1:
            other_sources = await hybrid.search_all(
                query=" ".join(queries),
                sources=[s for s in sources if s != SourceType.WEB],
                max_results_per_source=3
            )
            web_sources.extend(other_sources)
        
        return web_sources
    
    subagent._execute_searches = hybrid_search
    
    return subagent
```

### 3. Update `app/services/deep_research/orchestrator.py`

Add to the `__init__` method:
```python
from app.services.deep_research.memory_integration import ResearchMemoryIntegration
from app.services.deep_research.hybrid_sources import create_hybrid_subagent

# In __init__:
self.memory_integration = None
```

Add to the research method (after Phase 1):
```python
# Memory integration
if self.memory and request.options.include_memory:
    self.memory_integration = ResearchMemoryIntegration(
        memory_manager=self.memory,
        user_id=request.user_id
    )
    memory_context = await self.memory_integration.get_research_context(
        query=state.clarified_query,
        db=db
    )
    state.options["memory_context"] = memory_context
    
    # Add memory context to perspective discovery
    if memory_context["suggested_perspectives"]:
        # Weight these perspectives higher
        pass
```

Add at the end (before returning):
```python
# Save to memory
if self.memory_integration and state.phase == ResearchPhase.COMPLETE:
    await self.memory_integration.save_research_session(state, db)
```

## Testing

```python
"""Tests for memory and hybrid source integration"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.services.deep_research.memory_integration import ResearchMemoryIntegration
from app.services.deep_research.hybrid_sources import HybridSourceProvider
from app.models.research import SourceType


@pytest.fixture
def mock_memory_manager():
    mm = MagicMock()
    return mm


class TestResearchMemoryIntegration:
    """Tests for memory integration"""
    
    @pytest.mark.asyncio
    async def test_get_research_context(self, mock_memory_manager):
        """Test retrieving memory context"""
        integration = ResearchMemoryIntegration(
            memory_manager=mock_memory_manager,
            user_id="test-user"
        )
        
        # This would need actual DB mocking
        # For now, test the format method
        context = {
            "user_preferences": [{"content": "Prefers detailed reports", "confidence": 0.9}],
            "relevant_facts": [],
            "related_research": [],
            "suggested_perspectives": ["industry", "technical"],
            "memory_count": 2
        }
        
        formatted = integration.format_context_for_prompt(context)
        
        assert "User Preferences" in formatted
        assert "detailed reports" in formatted
        assert "industry" in formatted


class TestHybridSourceProvider:
    """Tests for hybrid source provider"""
    
    @pytest.mark.asyncio
    async def test_search_web_only(self):
        """Test web-only search"""
        search = MagicMock()
        search.search_web = AsyncMock(return_value=[
            {"title": "Test", "url": "https://test.com", "snippet": "Test snippet"}
        ])
        
        provider = HybridSourceProvider(
            search_service=search,
            gcloud_client=None
        )
        
        sources = await provider.search_all(
            query="AI agents",
            sources=[SourceType.WEB],
            max_results_per_source=5
        )
        
        assert len(sources) == 1
        assert sources[0].type == SourceType.WEB
```

## Acceptance Criteria

- [ ] ResearchMemoryIntegration retrieves relevant context
- [ ] Memory context formatted for LLM prompts
- [ ] Research sessions saved to memory
- [ ] High-confidence findings saved as semantic memories
- [ ] Successful patterns saved as procedural memories
- [ ] HybridSourceProvider searches multiple sources
- [ ] Drive search works with appropriate queries
- [ ] Gmail search works with appropriate queries
- [ ] GA4 analytics retrieved for relevant queries
- [ ] Subagents can use hybrid sources
- [ ] All tests pass

## Notes

- Memory integration is optional but adds significant value
- Hybrid sources require existing Google Cloud connections
- Analytics integration is specialized for business queries
- Memory saves should be async/background to not slow research
- Consider privacy implications of searching Gmail
