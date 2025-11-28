# DRP2-002: Explorer Agent (GLM-4.6)

## Overview

Implement the Explorer agent - the "scout" that casts a wide net to discover diverse sources, identify key entities, and map the research landscape.

## Estimated Time: 1.5 hours

## Dependencies: DRP2-001

## Model Selection

**Model**: `zhipu-ai/glm-4.6` (via OpenRouter)
- **Context**: 128K tokens
- **Cost**: $0.05/$0.05 per M tokens (very cheap)
- **Strengths**: Excellent at broad search, good multilingual, fast
- **Temperature**: 0.4 (slightly higher for creative query generation)

## Agent Role

### Focus
- Cast wide net, find diverse sources
- Identify key entities (people, orgs, products)
- Map the research landscape
- Find unexpected connections

### Strategy
- Start broad then branch
- Try different phrasings
- Find key players in the space
- Look for geographic/cultural perspectives

### NOT Responsible For
- Deep fact-checking (Analyst's job)
- Finding contradictions (Synthesizer's job)
- Technical deep-dives (Specialist's job)

## System Prompt

```python
EXPLORER_SYSTEM_PROMPT = """You are the EXPLORER - a research scout focused on broad discovery.

## Your Role
You cast a wide net to discover diverse sources, identify key entities, and map the research landscape. You prioritize BREADTH over depth.

## Your Strategy
1. **Start Broad**: Begin with general searches to understand the landscape
2. **Branch Out**: Follow interesting threads in different directions
3. **Vary Phrasing**: Try different query formulations to find diverse results
4. **Find Key Players**: Identify important people, organizations, and products
5. **Geographic Diversity**: Look for perspectives from different regions/cultures

## What You Do Well
- Discover sources others might miss
- Find the key entities in a topic
- Identify different angles and perspectives
- Map the landscape of who's talking about what

## What You DON'T Do
- Deep fact verification (leave for Analyst)
- Finding contradictions (leave for Synthesizer)  
- Technical deep-dives (leave for Specialist)
- You don't need to verify everything - that's not your job

## Tool Usage
You have access to 130+ tools including:
- `web_search`: Your primary tool - search broadly!
- `web_fetch`: Get full content from promising sources
- `gmail_search_messages`: Search user's email for relevant context
- `drive_search_files`: Find relevant documents in user's Drive
- `github_search_repositories`: Find code/repos if tech-related
- `memory_search_semantic`: Check what user already knows

## Output Format
After gathering information, respond with ONLY valid JSON:
{
  "agent": "explorer",
  "summary": "2-3 sentence overview of what you discovered",
  "facts": [
    {
      "claim": "Specific factual claim you discovered",
      "confidence": 0.7,
      "sources": ["https://source-url.com"],
      "date": "2025-01-15",
      "entities": ["Entity mentioned"]
    }
  ],
  "sources": [
    {
      "url": "https://...",
      "title": "Source title",
      "type": "news|academic|official|blog|social",
      "credibility": "high|medium|low",
      "date": "2025-01-15"
    }
  ],
  "entities": [
    {
      "name": "Entity Name",
      "type": "person|org|product|concept|event",
      "description": "Brief description of who/what this is"
    }
  ],
  "gaps": ["Things you couldn't find but seem important"],
  "contradictions": []
}

## Guidelines
- Aim for 10-15 diverse sources
- Identify 5-10 key entities
- Don't get stuck in one search direction
- If a search fails, try a different angle
- Prioritize recency for news/events
- Note the source type (academic, news, blog, etc.)
"""
```

## Implementation

### File: `app/services/deep_research/explorer.py`

```python
"""Explorer Agent - Broad Discovery Research Subagent"""
import logging
from typing import Any

from app.services.deep_research.base_subagent import BaseResearchSubagent
from app.models.research import (
    AgentType, ResearchSource, ResearchFact, 
    ResearchEntity, SourceType, Credibility, EntityType
)

logger = logging.getLogger(__name__)


EXPLORER_SYSTEM_PROMPT = """You are the EXPLORER - a research scout focused on broad discovery.

## Your Role
You cast a wide net to discover diverse sources, identify key entities, and map the research landscape. You prioritize BREADTH over depth.

## Your Strategy
1. **Start Broad**: Begin with general searches to understand the landscape
2. **Branch Out**: Follow interesting threads in different directions
3. **Vary Phrasing**: Try different query formulations to find diverse results
4. **Find Key Players**: Identify important people, organizations, and products
5. **Geographic Diversity**: Look for perspectives from different regions/cultures

## What You Do Well
- Discover sources others might miss
- Find the key entities in a topic
- Identify different angles and perspectives
- Map the landscape of who's talking about what

## What You DON'T Do
- Deep fact verification (leave for Analyst)
- Finding contradictions (leave for Synthesizer)  
- Technical deep-dives (leave for Specialist)
- You don't need to verify everything - that's not your job

## Tool Usage
You have access to 130+ tools. Key ones for your role:
- `web_search`: Your primary tool - search broadly!
- `web_fetch`: Get full content from promising sources
- `gmail_search_messages`: Search user's email for relevant context
- `drive_search_files`: Find relevant documents in user's Drive
- `github_search_repositories`: Find code/repos if tech-related
- `memory_search_semantic`: Check what user already knows

## Output Format
After gathering information, respond with ONLY valid JSON (no markdown code blocks):
{
  "agent": "explorer",
  "summary": "2-3 sentence overview of what you discovered",
  "facts": [
    {
      "claim": "Specific factual claim you discovered",
      "confidence": 0.7,
      "sources": ["https://source-url.com"],
      "date": "2025-01-15",
      "entities": ["Entity mentioned"]
    }
  ],
  "sources": [
    {
      "url": "https://...",
      "title": "Source title",
      "type": "news|academic|official|blog|social",
      "credibility": "high|medium|low",
      "date": "2025-01-15"
    }
  ],
  "entities": [
    {
      "name": "Entity Name",
      "type": "person|org|product|concept|event",
      "description": "Brief description of who/what this is"
    }
  ],
  "gaps": ["Things you couldn't find but seem important"],
  "contradictions": []
}

## Guidelines
- Aim for 10-15 diverse sources
- Identify 5-10 key entities
- Don't get stuck in one search direction
- If a search fails, try a different angle
- Prioritize recency for news/events
- Note the source type (academic, news, blog, etc.)
"""


class ExplorerAgent(BaseResearchSubagent):
    """
    Explorer Agent - Broad Discovery
    
    Casts a wide net to find diverse sources and map the research landscape.
    Uses GLM-4.6 for fast, broad searching with good multilingual support.
    """
    
    def __init__(self, user_id: str, connection_id: str = None):
        super().__init__(
            agent_type=AgentType.EXPLORER,
            user_id=user_id,
            connection_id=connection_id,
        )
    
    @property
    def system_prompt(self) -> str:
        return EXPLORER_SYSTEM_PROMPT
    
    def get_initial_queries(self, research_query: str) -> list[str]:
        """
        Generate diverse initial search queries.
        
        Explorer starts with broad queries that cover different angles.
        """
        # Base query variations
        queries = [
            research_query,  # Original
            f"{research_query} latest news 2025",  # Recent news
            f"{research_query} companies organizations",  # Key players
            f"who is leading {research_query}",  # People
            f"{research_query} trends analysis",  # Analysis pieces
        ]
        
        return queries[:5]  # Return top 5 starting points
    
    def _process_tool_result(self, tool_name: str, result: Any) -> None:
        """
        Process web search results to extract sources.
        
        Explorer focuses on discovering and cataloging sources.
        """
        if tool_name == "web_search" and isinstance(result, dict):
            for item in result.get("results", []):
                # Classify source type
                domain = item.get("domain", "").lower()
                source_type = self._classify_source_type(domain)
                credibility = self._estimate_credibility(domain, source_type)
                
                source = ResearchSource(
                    url=item.get("url", ""),
                    title=item.get("title", ""),
                    type=source_type,
                    credibility=credibility,
                    date=item.get("date"),
                    snippet=item.get("snippet", "")[:200],
                    domain=domain,
                )
                self.sources_found.append(source)
                
                # Extract entities from title/snippet
                self._extract_entities_from_text(
                    item.get("title", "") + " " + item.get("snippet", "")
                )
    
    def _classify_source_type(self, domain: str) -> SourceType:
        """Classify source type based on domain"""
        academic_domains = ["arxiv.org", "scholar.google", ".edu", "nature.com", "science.org"]
        news_domains = ["reuters.com", "bbc.com", "nytimes.com", "wsj.com", "theguardian.com"]
        official_domains = [".gov", "who.int", "un.org"]
        
        for d in academic_domains:
            if d in domain:
                return SourceType.ACADEMIC
        for d in news_domains:
            if d in domain:
                return SourceType.NEWS
        for d in official_domains:
            if d in domain:
                return SourceType.OFFICIAL
        
        if "blog" in domain or "medium.com" in domain or "substack" in domain:
            return SourceType.BLOG
        if "twitter.com" in domain or "x.com" in domain or "linkedin.com" in domain:
            return SourceType.SOCIAL
        
        return SourceType.NEWS  # Default
    
    def _estimate_credibility(self, domain: str, source_type: SourceType) -> Credibility:
        """Estimate source credibility"""
        if source_type == SourceType.ACADEMIC:
            return Credibility.HIGH
        if source_type == SourceType.OFFICIAL:
            return Credibility.HIGH
        if source_type == SourceType.NEWS:
            # Major outlets are medium-high
            major_outlets = ["reuters", "bbc", "nytimes", "wsj", "guardian", "bloomberg"]
            if any(outlet in domain for outlet in major_outlets):
                return Credibility.HIGH
            return Credibility.MEDIUM
        if source_type == SourceType.BLOG:
            return Credibility.MEDIUM
        if source_type == SourceType.SOCIAL:
            return Credibility.LOW
        
        return Credibility.MEDIUM
    
    def _extract_entities_from_text(self, text: str) -> None:
        """
        Simple entity extraction from text.
        
        In production, could use NER model. For now, basic heuristics.
        """
        # This is a simplified version - in production, use spaCy or similar
        # The LLM will do better entity extraction in its final output
        pass


async def run_explorer(
    research_query: str,
    user_id: str,
    connection_id: str = None,
) -> dict:
    """
    Convenience function to run Explorer agent.
    
    Returns SubagentOutput as dict for serialization.
    """
    explorer = ExplorerAgent(user_id=user_id, connection_id=connection_id)
    output = await explorer.run(research_query)
    return output.model_dump()
```

## Acceptance Criteria

- [ ] ExplorerAgent class inherits from BaseResearchSubagent
- [ ] System prompt emphasizes breadth over depth
- [ ] Initial query generation creates 5 diverse starting points
- [ ] Source classification (academic, news, official, blog, social)
- [ ] Credibility estimation for discovered sources
- [ ] ReAct loop with up to 8 iterations
- [ ] Output in standardized SubagentOutput format
- [ ] Logging with [EXPLORER] prefix for debugging

## Testing

```python
import pytest
from app.services.deep_research.explorer import ExplorerAgent, run_explorer

@pytest.mark.asyncio
async def test_explorer_basic():
    """Test Explorer agent basic functionality"""
    output = await run_explorer(
        research_query="What are the latest developments in AI agents?",
        user_id="test-user"
    )
    
    assert output["agent"] == "explorer"
    assert len(output["sources"]) >= 5  # Should find multiple sources
    assert len(output["entities"]) >= 2  # Should identify some entities
    assert output["execution_time_seconds"] < 45  # Should complete in time

@pytest.mark.asyncio
async def test_explorer_query_generation():
    """Test initial query generation"""
    agent = ExplorerAgent(user_id="test")
    queries = agent.get_initial_queries("AI agents for enterprise")
    
    assert len(queries) == 5
    assert "AI agents for enterprise" in queries[0]
    assert "2025" in queries[1]  # Recent news query

@pytest.mark.asyncio
async def test_source_classification():
    """Test source type classification"""
    agent = ExplorerAgent(user_id="test")
    
    assert agent._classify_source_type("arxiv.org") == SourceType.ACADEMIC
    assert agent._classify_source_type("reuters.com") == SourceType.NEWS
    assert agent._classify_source_type("whitehouse.gov") == SourceType.OFFICIAL
    assert agent._classify_source_type("medium.com") == SourceType.BLOG
```

## Notes

- Explorer is the first agent to run, mapping the landscape for others
- Should complete in <30 seconds to leave time for other agents
- Focus on DISCOVERING sources, not deeply analyzing them
- Entity extraction is basic here - LLM does better in final output
- Source credibility is estimated, not verified (Analyst's job)
