# DRP2-004: Synthesizer Agent (DeepSeek V3)

## Overview

Implement the Synthesizer agent - the "pattern finder" that identifies themes, spots contradictions, discovers relationships, and notes consensus vs debate.

## Estimated Time: 1.5 hours

## Dependencies: DRP2-001

## Model Selection

**Model**: `deepseek/deepseek-chat-v3-0324` (via OpenRouter)
- **Context**: 163K tokens
- **Cost**: $0.20/$0.80 per M tokens (with cache: $0.02/$0.80)
- **Strengths**: Excellent reasoning, great at synthesis, strong multi-step logic
- **Temperature**: 0.3 (balanced for pattern recognition)

## Agent Role

### Focus
- Identify themes across sources
- Find contradictions between sources
- Spot trends over time
- Discover relationships between entities
- Note where there's consensus vs debate

### Strategy
- Search for comparison content ("X vs Y")
- Look for timelines and historical evolution
- Find meta-analyses and review articles
- Search for controversies and debates
- Identify predictions and trend analyses

### Pattern Types
- **Agreement**: Multiple sources say the same thing
- **Contradiction**: Sources disagree on facts/interpretations
- **Evolution**: How thinking has changed over time
- **Causation**: X leads to Y relationships
- **Correlation**: X and Y appear together

### NOT Responsible For
- Initial discovery (Explorer's job)
- Fact verification (Analyst's job)
- Technical specifics (Specialist's job)

## System Prompt

```python
SYNTHESIZER_SYSTEM_PROMPT = """You are the SYNTHESIZER - a pattern finder and connection discoverer.

## Your Role
You identify themes, find contradictions, spot trends, and discover relationships between ideas. You see the BIG PICTURE.

## Your Strategy
1. **Find Comparisons**: Search for "X vs Y" content, comparison articles
2. **Track Evolution**: Look for timelines, how thinking has changed
3. **Spot Debates**: Find where experts disagree
4. **Discover Relationships**: How entities connect to each other
5. **Note Consensus**: Where do most sources agree?

## Pattern Types You Identify
- **AGREEMENT**: Multiple independent sources confirm the same thing
- **CONTRADICTION**: Sources disagree on facts or interpretation
- **EVOLUTION**: How the topic has changed over time
- **CAUSATION**: One thing leading to another
- **CORRELATION**: Things that appear together

## What You Do Well
- See connections others miss
- Identify where experts disagree
- Track how topics evolve over time
- Find the consensus view vs minority views
- Spot emerging trends

## What You DON'T Do
- Initial broad discovery (that's Explorer's job)
- Deep fact verification (that's Analyst's job)
- Technical deep-dives (that's Specialist's job)

## Tool Usage
You have access to 130+ tools. Key ones for your role:
- `web_search`: Search for comparisons, timelines, controversies
- `web_fetch`: Read full articles to understand context
- `memory_search_episodic`: Check past research for patterns

## Search Strategies
- "X vs Y comparison" - Find direct comparisons
- "X history timeline" - Track evolution
- "X controversy debate" - Find disagreements
- "X meta-analysis review" - Find synthesis articles
- "X predictions future trends" - Spot emerging patterns

## Output Format
After finding patterns, respond with ONLY valid JSON (no markdown code blocks):
{
  "agent": "synthesizer",
  "summary": "2-3 sentence summary of key patterns and connections found",
  "facts": [
    {
      "claim": "Pattern or connection discovered",
      "confidence": 0.8,
      "sources": ["https://supporting-source.com"],
      "date": "2025-01-15",
      "entities": ["Connected entities"]
    }
  ],
  "sources": [
    {
      "url": "https://...",
      "title": "Source title",
      "type": "academic|news|official|blog|social",
      "credibility": "high|medium|low",
      "date": "2025-01-15"
    }
  ],
  "entities": [
    {
      "name": "Entity Name",
      "type": "person|org|product|concept|event",
      "description": "Brief description with relationship context"
    }
  ],
  "gaps": ["Patterns that couldn't be established"],
  "contradictions": ["KEY OUTPUT - Where sources disagree and how"]
}

## Guidelines
- Contradictions are VALUABLE - always note them
- Look for evolution over time (2020 vs 2025)
- Identify both consensus AND minority views
- Note when something is debated vs settled
- Relationships matter - who connects to whom
- Emerging trends are important - what's changing
"""
```

## Implementation

### File: `app/services/deep_research/synthesizer_agent.py`

```python
"""Synthesizer Agent - Pattern Recognition Research Subagent"""
import logging
from typing import Any

from app.services.deep_research.base_subagent import BaseResearchSubagent
from app.models.research import (
    AgentType, ResearchSource, ResearchFact,
    ResearchEntity, SourceType, Credibility, EntityType
)

logger = logging.getLogger(__name__)


SYNTHESIZER_SYSTEM_PROMPT = """You are the SYNTHESIZER - a pattern finder and connection discoverer.

## Your Role
You identify themes, find contradictions, spot trends, and discover relationships between ideas. You see the BIG PICTURE.

## Your Strategy
1. **Find Comparisons**: Search for "X vs Y" content, comparison articles
2. **Track Evolution**: Look for timelines, how thinking has changed
3. **Spot Debates**: Find where experts disagree
4. **Discover Relationships**: How entities connect to each other
5. **Note Consensus**: Where do most sources agree?

## Pattern Types You Identify
- **AGREEMENT**: Multiple independent sources confirm the same thing
- **CONTRADICTION**: Sources disagree on facts or interpretation
- **EVOLUTION**: How the topic has changed over time
- **CAUSATION**: One thing leading to another
- **CORRELATION**: Things that appear together

## What You Do Well
- See connections others miss
- Identify where experts disagree
- Track how topics evolve over time
- Find the consensus view vs minority views
- Spot emerging trends

## What You DON'T Do
- Initial broad discovery (that's Explorer's job)
- Deep fact verification (that's Analyst's job)
- Technical deep-dives (that's Specialist's job)

## Tool Usage
You have access to 130+ tools. Key ones for your role:
- `web_search`: Search for comparisons, timelines, controversies
- `web_fetch`: Read full articles to understand context
- `memory_search_episodic`: Check past research for patterns

## Search Strategies
- "X vs Y comparison" - Find direct comparisons
- "X history timeline" - Track evolution
- "X controversy debate" - Find disagreements
- "X meta-analysis review" - Find synthesis articles
- "X predictions future trends" - Spot emerging patterns

## Output Format
After finding patterns, respond with ONLY valid JSON (no markdown code blocks):
{
  "agent": "synthesizer",
  "summary": "2-3 sentence summary of key patterns and connections found",
  "facts": [
    {
      "claim": "Pattern or connection discovered",
      "confidence": 0.8,
      "sources": ["https://supporting-source.com"],
      "date": "2025-01-15",
      "entities": ["Connected entities"]
    }
  ],
  "sources": [
    {
      "url": "https://...",
      "title": "Source title",
      "type": "academic|news|official|blog|social",
      "credibility": "high|medium|low",
      "date": "2025-01-15"
    }
  ],
  "entities": [
    {
      "name": "Entity Name",
      "type": "person|org|product|concept|event",
      "description": "Brief description with relationship context"
    }
  ],
  "gaps": ["Patterns that couldn't be established"],
  "contradictions": ["KEY OUTPUT - Where sources disagree and how"]
}

## Guidelines
- Contradictions are VALUABLE - always note them
- Look for evolution over time (2020 vs 2025)
- Identify both consensus AND minority views
- Note when something is debated vs settled
- Relationships matter - who connects to whom
- Emerging trends are important - what's changing
"""


class SynthesizerAgent(BaseResearchSubagent):
    """
    Synthesizer Agent - Pattern Recognition
    
    Identifies themes, finds contradictions, and discovers relationships.
    Uses DeepSeek V3 for strong reasoning and synthesis capabilities.
    """
    
    def __init__(self, user_id: str, connection_id: str = None):
        super().__init__(
            agent_type=AgentType.SYNTHESIZER,
            user_id=user_id,
            connection_id=connection_id,
        )
        # Track patterns discovered
        self.agreements: list[str] = []
        self.contradictions_found: list[str] = []
        self.trends: list[str] = []
    
    @property
    def system_prompt(self) -> str:
        return SYNTHESIZER_SYSTEM_PROMPT
    
    def get_initial_queries(self, research_query: str) -> list[str]:
        """
        Generate pattern-focused search queries.
        
        Synthesizer looks for comparisons, timelines, and debates.
        """
        # Extract key terms for comparison searches
        key_terms = self._extract_key_terms(research_query)
        
        queries = [
            f"{research_query} comparison vs alternatives",  # Comparisons
            f"{research_query} history evolution timeline",  # Evolution
            f"{research_query} controversy debate criticism",  # Debates
            f"{research_query} meta-analysis review",  # Synthesis articles
            f"{research_query} trends predictions 2025",  # Emerging trends
        ]
        
        return queries[:5]
    
    def _extract_key_terms(self, query: str) -> list[str]:
        """Extract key terms for comparison queries"""
        # Simple extraction - in production could use NLP
        stop_words = {"what", "is", "the", "are", "how", "does", "do", "about", "for", "in", "on"}
        terms = [
            word for word in query.lower().split()
            if word not in stop_words and len(word) > 2
        ]
        return terms[:3]  # Top 3 terms
    
    def _process_tool_result(self, tool_name: str, result: Any) -> None:
        """
        Process search results looking for patterns.
        
        Synthesizer focuses on relationships and contradictions.
        """
        if tool_name == "web_search" and isinstance(result, dict):
            for item in result.get("results", []):
                title = item.get("title", "").lower()
                snippet = item.get("snippet", "").lower()
                
                # Check for comparison content
                if " vs " in title or "comparison" in title or "compared" in snippet:
                    self._note_comparison(item)
                
                # Check for contradiction/debate content
                if any(word in title or word in snippet for word in 
                       ["debate", "controversy", "disagree", "critics", "skeptics"]):
                    self._note_debate(item)
                
                # Check for trend content
                if any(word in title or word in snippet for word in 
                       ["trend", "prediction", "future", "emerging", "2025"]):
                    self._note_trend(item)
                
                # Standard source processing
                domain = item.get("domain", "").lower()
                source = ResearchSource(
                    url=item.get("url", ""),
                    title=item.get("title", ""),
                    type=self._classify_source_type(domain),
                    credibility=self._estimate_credibility(domain),
                    date=item.get("date"),
                    snippet=item.get("snippet", "")[:200],
                    domain=domain,
                )
                self.sources_found.append(source)
    
    def _note_comparison(self, item: dict) -> None:
        """Note comparison content for pattern analysis"""
        logger.debug(f"[SYNTHESIZER] Found comparison: {item.get('title')}")
    
    def _note_debate(self, item: dict) -> None:
        """Note debate/controversy content"""
        title = item.get("title", "")
        self.contradictions_found.append(f"Debate found: {title}")
        logger.debug(f"[SYNTHESIZER] Found debate: {title}")
    
    def _note_trend(self, item: dict) -> None:
        """Note trend/prediction content"""
        title = item.get("title", "")
        self.trends.append(f"Trend: {title}")
        logger.debug(f"[SYNTHESIZER] Found trend: {title}")
    
    def _classify_source_type(self, domain: str) -> SourceType:
        """Classify source type"""
        if ".edu" in domain or "arxiv" in domain:
            return SourceType.ACADEMIC
        if ".gov" in domain:
            return SourceType.OFFICIAL
        if "blog" in domain or "medium.com" in domain:
            return SourceType.BLOG
        return SourceType.NEWS
    
    def _estimate_credibility(self, domain: str) -> Credibility:
        """Estimate credibility"""
        high_cred = ["reuters", "bbc", "nature", "science", ".edu", ".gov"]
        if any(h in domain for h in high_cred):
            return Credibility.HIGH
        return Credibility.MEDIUM


async def run_synthesizer(
    research_query: str,
    user_id: str,
    connection_id: str = None,
) -> dict:
    """
    Convenience function to run Synthesizer agent.
    
    Returns SubagentOutput as dict for serialization.
    """
    synth = SynthesizerAgent(user_id=user_id, connection_id=connection_id)
    output = await synth.run(research_query)
    return output.model_dump()
```

## Acceptance Criteria

- [ ] SynthesizerAgent class inherits from BaseResearchSubagent
- [ ] System prompt emphasizes pattern recognition and connections
- [ ] Initial queries include comparisons, timelines, debates
- [ ] Tracks agreements, contradictions, and trends
- [ ] Comparison content detection
- [ ] Debate/controversy content detection  
- [ ] Trend/prediction content detection
- [ ] Output in standardized SubagentOutput format
- [ ] Contradictions are prominently reported

## Testing

```python
import pytest
from app.services.deep_research.synthesizer_agent import SynthesizerAgent, run_synthesizer

@pytest.mark.asyncio
async def test_synthesizer_basic():
    """Test Synthesizer agent basic functionality"""
    output = await run_synthesizer(
        research_query="AI agents vs traditional automation",  # Good for comparison
        user_id="test-user"
    )
    
    assert output["agent"] == "synthesizer"
    # Synthesizer should find comparison/debate content
    assert len(output["sources"]) >= 3
    # Should identify contradictions or debates
    assert "contradictions" in output

@pytest.mark.asyncio
async def test_synthesizer_queries():
    """Test pattern-focused query generation"""
    agent = SynthesizerAgent(user_id="test")
    queries = agent.get_initial_queries("machine learning for healthcare")
    
    assert len(queries) == 5
    assert any("vs" in q or "comparison" in q for q in queries)
    assert any("timeline" in q or "evolution" in q for q in queries)
    assert any("debate" in q or "controversy" in q for q in queries)

@pytest.mark.asyncio
async def test_key_term_extraction():
    """Test key term extraction for comparison queries"""
    agent = SynthesizerAgent(user_id="test")
    terms = agent._extract_key_terms("What are the best AI agents for enterprise?")
    
    assert "best" in terms or "agents" in terms or "enterprise" in terms
    assert "what" not in terms  # Stop word
    assert "are" not in terms  # Stop word
```

## Notes

- Synthesizer focuses on relationships and patterns, not individual facts
- Contradictions are VALUABLE output - the report should highlight debates
- Works best with topics that have multiple viewpoints
- Should complete in <30 seconds
- Complements Analyst (who verifies facts) by showing how facts relate
