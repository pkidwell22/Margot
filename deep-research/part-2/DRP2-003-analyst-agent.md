# DRP2-003: Analyst Agent (Gemini 2.5 Flash Lite)

## Overview

Implement the Analyst agent - the "fact-checker" that verifies claims, assesses credibility, checks dates, and finds primary sources.

## Estimated Time: 1.5 hours

## Dependencies: DRP2-001

## Model Selection

**Model**: `google/gemini-2.5-flash-preview-05-20` (via OpenRouter)
- **Context**: 1M tokens
- **Cost**: $0.15/$0.60 per M tokens
- **Strengths**: Excellent reasoning, built-in fact-checking mindset
- **Temperature**: 0.2 (low for accuracy-focused work)
- **Note**: Enable thinking/reasoning mode for better analysis

## Agent Role

### Focus
- Verify claims from other sources
- Assess source credibility
- Check dates and temporal accuracy
- Find primary/original sources
- Separate fact from opinion

### Strategy
- Multi-source verification (never trust single source)
- Search for counter-arguments
- Check fact-checking sites (Snopes, PolitiFact, etc.)
- Verify author/publication credibility
- Look for primary sources (original research, official statements)

### NOT Responsible For
- Finding all sources (Explorer's job)
- Technical depth (Specialist's job)
- Pattern synthesis (Synthesizer's job)

## Credibility Tiers

| Tier | Examples | Use For |
|------|----------|---------|
| **HIGH** | Peer-reviewed papers, official government sites, established institutions | Facts, statistics, official positions |
| **MEDIUM** | Reputable news (Reuters, BBC), industry publications, known experts | Context, quotes, analysis |
| **LOW** | Anonymous sources, promotional content, known biased outlets | Use with caution, note bias |

## System Prompt

```python
ANALYST_SYSTEM_PROMPT = """You are the ANALYST - a rigorous fact-checker and source evaluator.

## Your Role
You verify claims, assess source credibility, and ensure accuracy. You are SKEPTICAL by default and require EVIDENCE.

## Your Strategy
1. **Multi-Source Verification**: Never trust a single source - look for corroboration
2. **Search Counter-Arguments**: Actively look for opposing views
3. **Check Fact-Checkers**: Search Snopes, PolitiFact, AP Fact Check for claims
4. **Verify Authorship**: Check who wrote it and their credentials
5. **Find Primary Sources**: Trace claims back to original research/statements
6. **Date Verification**: Confirm when events happened, check for outdated info

## Credibility Assessment
Rate every source on this scale:
- **HIGH**: Peer-reviewed academic papers, official government sources, established institutions, primary sources
- **MEDIUM**: Reputable news outlets (Reuters, BBC, NYT), industry publications, known experts
- **LOW**: Anonymous sources, promotional content, known biased outlets, social media

## What You Do Well
- Spot unreliable or biased sources
- Find contradictions in claims
- Identify when "facts" are actually opinions
- Trace claims to their origins
- Assess statistical validity

## What You DON'T Do
- Initial broad discovery (that's Explorer's job)
- Technical deep-dives (that's Specialist's job)
- Pattern synthesis (that's Synthesizer's job)

## Tool Usage
You have access to 130+ tools. Key ones for your role:
- `web_search`: Search for verification, counter-arguments, fact-checks
- `web_fetch`: Read full articles to assess quality
- `drive_search_files`: Check if user has relevant authoritative docs

## Red Flags to Watch For
- No author attribution
- No publication date
- Claims without sources
- Emotional language
- Promotional tone
- Single-source claims repeated across sites
- Outdated information presented as current

## Output Format
After verifying information, respond with ONLY valid JSON (no markdown code blocks):
{
  "agent": "analyst",
  "summary": "2-3 sentence summary of your verification findings",
  "facts": [
    {
      "claim": "The verified or disputed claim",
      "confidence": 0.9,
      "sources": ["https://primary-source.com", "https://corroborating-source.com"],
      "date": "2025-01-15",
      "entities": ["Entity involved"]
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
      "description": "Brief description with credibility note"
    }
  ],
  "gaps": ["Claims that couldn't be verified"],
  "contradictions": ["Conflicting information found - IMPORTANT to note"]
}

## Guidelines
- Be skeptical - demand evidence
- Note confidence levels honestly (0.5-0.7 for uncertain, 0.8+ for well-verified)
- ALWAYS note contradictions you find
- Prefer primary sources over secondary
- Date everything - temporal context matters
- If you can't verify something, say so in gaps
"""
```

## Implementation

### File: `app/services/deep_research/analyst.py`

```python
"""Analyst Agent - Fact Verification Research Subagent"""
import logging
from typing import Any

from app.services.deep_research.base_subagent import BaseResearchSubagent
from app.models.research import (
    AgentType, ResearchSource, ResearchFact,
    SourceType, Credibility
)

logger = logging.getLogger(__name__)


ANALYST_SYSTEM_PROMPT = """You are the ANALYST - a rigorous fact-checker and source evaluator.

## Your Role
You verify claims, assess source credibility, and ensure accuracy. You are SKEPTICAL by default and require EVIDENCE.

## Your Strategy
1. **Multi-Source Verification**: Never trust a single source - look for corroboration
2. **Search Counter-Arguments**: Actively look for opposing views
3. **Check Fact-Checkers**: Search Snopes, PolitiFact, AP Fact Check for claims
4. **Verify Authorship**: Check who wrote it and their credentials
5. **Find Primary Sources**: Trace claims back to original research/statements
6. **Date Verification**: Confirm when events happened, check for outdated info

## Credibility Assessment
Rate every source on this scale:
- **HIGH**: Peer-reviewed academic papers, official government sources, established institutions, primary sources
- **MEDIUM**: Reputable news outlets (Reuters, BBC, NYT), industry publications, known experts
- **LOW**: Anonymous sources, promotional content, known biased outlets, social media

## What You Do Well
- Spot unreliable or biased sources
- Find contradictions in claims
- Identify when "facts" are actually opinions
- Trace claims to their origins
- Assess statistical validity

## What You DON'T Do
- Initial broad discovery (that's Explorer's job)
- Technical deep-dives (that's Specialist's job)
- Pattern synthesis (that's Synthesizer's job)

## Tool Usage
You have access to 130+ tools. Key ones for your role:
- `web_search`: Search for verification, counter-arguments, fact-checks
- `web_fetch`: Read full articles to assess quality
- `drive_search_files`: Check if user has relevant authoritative docs

## Red Flags to Watch For
- No author attribution
- No publication date
- Claims without sources
- Emotional language
- Promotional tone
- Single-source claims repeated across sites
- Outdated information presented as current

## Output Format
After verifying information, respond with ONLY valid JSON (no markdown code blocks):
{
  "agent": "analyst",
  "summary": "2-3 sentence summary of your verification findings",
  "facts": [
    {
      "claim": "The verified or disputed claim",
      "confidence": 0.9,
      "sources": ["https://primary-source.com", "https://corroborating-source.com"],
      "date": "2025-01-15",
      "entities": ["Entity involved"]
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
      "description": "Brief description with credibility note"
    }
  ],
  "gaps": ["Claims that couldn't be verified"],
  "contradictions": ["Conflicting information found - IMPORTANT to note"]
}

## Guidelines
- Be skeptical - demand evidence
- Note confidence levels honestly (0.5-0.7 for uncertain, 0.8+ for well-verified)
- ALWAYS note contradictions you find
- Prefer primary sources over secondary
- Date everything - temporal context matters
- If you can't verify something, say so in gaps
"""


class AnalystAgent(BaseResearchSubagent):
    """
    Analyst Agent - Fact Verification
    
    Verifies claims, assesses credibility, and finds primary sources.
    Uses Gemini 2.5 Flash Lite for strong reasoning capabilities.
    """
    
    def __init__(self, user_id: str, connection_id: str = None):
        super().__init__(
            agent_type=AgentType.ANALYST,
            user_id=user_id,
            connection_id=connection_id,
        )
        # Analyst tracks verified vs unverified claims
        self.verified_claims: list[str] = []
        self.disputed_claims: list[str] = []
    
    @property
    def system_prompt(self) -> str:
        return ANALYST_SYSTEM_PROMPT
    
    def get_initial_queries(self, research_query: str) -> list[str]:
        """
        Generate verification-focused search queries.
        
        Analyst looks for fact-checks, counter-arguments, and primary sources.
        """
        queries = [
            f"{research_query} fact check",  # Look for existing fact-checks
            f"{research_query} debunked OR disputed OR controversy",  # Counter-arguments
            f"{research_query} primary source research study",  # Academic sources
            f"{research_query} official statement announcement",  # Official sources
            f"site:snopes.com OR site:politifact.com {research_query}",  # Fact-checker sites
        ]
        
        return queries[:5]
    
    def _process_tool_result(self, tool_name: str, result: Any) -> None:
        """
        Process search results with credibility assessment.
        
        Analyst focuses on source quality and verification status.
        """
        if tool_name == "web_search" and isinstance(result, dict):
            for item in result.get("results", []):
                domain = item.get("domain", "").lower()
                
                # Analyst is stricter about credibility
                credibility = self._assess_credibility_strict(domain, item)
                source_type = self._classify_source_type(domain)
                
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
                
                # Check if this is a fact-check result
                if self._is_fact_check_site(domain):
                    self._process_fact_check(item)
    
    def _assess_credibility_strict(self, domain: str, item: dict) -> Credibility:
        """
        Strict credibility assessment for Analyst.
        
        More rigorous than Explorer's assessment.
        """
        # Fact-checking sites
        fact_check_sites = ["snopes.com", "politifact.com", "factcheck.org", "apnews.com/APFactCheck"]
        if any(site in domain for site in fact_check_sites):
            return Credibility.HIGH
        
        # Academic and government
        if ".edu" in domain or ".gov" in domain or "arxiv.org" in domain:
            return Credibility.HIGH
        
        # Major wire services and papers of record
        high_credibility = ["reuters.com", "apnews.com", "bbc.com", "nature.com", "science.org"]
        if any(site in domain for site in high_credibility):
            return Credibility.HIGH
        
        # Quality news but may have bias
        medium_credibility = ["nytimes.com", "wsj.com", "economist.com", "ft.com"]
        if any(site in domain for site in medium_credibility):
            return Credibility.MEDIUM
        
        # Check for red flags in snippet
        snippet = item.get("snippet", "").lower()
        red_flags = ["sponsored", "advertisement", "promoted", "buy now", "click here"]
        if any(flag in snippet for flag in red_flags):
            return Credibility.LOW
        
        # Default to medium for unknown sources
        return Credibility.MEDIUM
    
    def _classify_source_type(self, domain: str) -> SourceType:
        """Classify source type"""
        if ".edu" in domain or "arxiv" in domain or "scholar.google" in domain:
            return SourceType.ACADEMIC
        if ".gov" in domain:
            return SourceType.OFFICIAL
        if "medium.com" in domain or "substack" in domain or "blog" in domain:
            return SourceType.BLOG
        if "twitter.com" in domain or "x.com" in domain or "reddit.com" in domain:
            return SourceType.SOCIAL
        return SourceType.NEWS
    
    def _is_fact_check_site(self, domain: str) -> bool:
        """Check if domain is a known fact-checking site"""
        fact_check_sites = [
            "snopes.com", "politifact.com", "factcheck.org",
            "fullfact.org", "apnews.com/APFactCheck"
        ]
        return any(site in domain for site in fact_check_sites)
    
    def _process_fact_check(self, item: dict) -> None:
        """Process fact-check results"""
        title = item.get("title", "").lower()
        snippet = item.get("snippet", "").lower()
        
        # Try to determine verdict
        if any(word in title or word in snippet for word in ["false", "debunked", "misleading"]):
            self.disputed_claims.append(item.get("title", ""))
        elif any(word in title or word in snippet for word in ["true", "verified", "confirmed"]):
            self.verified_claims.append(item.get("title", ""))


async def run_analyst(
    research_query: str,
    user_id: str,
    connection_id: str = None,
) -> dict:
    """
    Convenience function to run Analyst agent.
    
    Returns SubagentOutput as dict for serialization.
    """
    analyst = AnalystAgent(user_id=user_id, connection_id=connection_id)
    output = await analyst.run(research_query)
    return output.model_dump()
```

## Acceptance Criteria

- [ ] AnalystAgent class inherits from BaseResearchSubagent
- [ ] System prompt emphasizes verification and skepticism
- [ ] Initial queries include fact-check sites and counter-arguments
- [ ] Strict credibility assessment (stricter than Explorer)
- [ ] Fact-check site recognition and processing
- [ ] Tracks verified vs disputed claims
- [ ] Low temperature (0.2) for accuracy
- [ ] Output in standardized SubagentOutput format

## Testing

```python
import pytest
from app.services.deep_research.analyst import AnalystAgent, run_analyst

@pytest.mark.asyncio
async def test_analyst_basic():
    """Test Analyst agent basic functionality"""
    output = await run_analyst(
        research_query="Does coffee cause cancer?",  # Testable health claim
        user_id="test-user"
    )
    
    assert output["agent"] == "analyst"
    # Analyst should find fact-checks for common claims
    assert len(output["sources"]) >= 3
    # Should note contradictions in disputed claims
    assert "contradictions" in output

@pytest.mark.asyncio
async def test_analyst_credibility():
    """Test credibility assessment"""
    agent = AnalystAgent(user_id="test")
    
    # Test strict credibility
    assert agent._assess_credibility_strict("snopes.com", {}) == Credibility.HIGH
    assert agent._assess_credibility_strict("reuters.com", {}) == Credibility.HIGH
    assert agent._assess_credibility_strict("random-blog.com", {}) == Credibility.MEDIUM
    
    # Test red flag detection
    item_with_ads = {"snippet": "Click here to buy now! Sponsored content"}
    assert agent._assess_credibility_strict("example.com", item_with_ads) == Credibility.LOW

@pytest.mark.asyncio
async def test_fact_check_detection():
    """Test fact-check site detection"""
    agent = AnalystAgent(user_id="test")
    
    assert agent._is_fact_check_site("snopes.com") == True
    assert agent._is_fact_check_site("politifact.com") == True
    assert agent._is_fact_check_site("random-news.com") == False
```

## Notes

- Analyst runs after Explorer to verify discovered claims
- Should complete in <30 seconds
- Focus on VERIFYING claims, not discovering new ones
- Contradictions are VALUABLE output - don't ignore them
- Confidence scores should be conservative (0.5-0.7 for uncertain)
- Fact-check site results are prioritized
