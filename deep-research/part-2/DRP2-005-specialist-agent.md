# DRP2-005: Specialist Agent (MiniMax-M2)

## Overview

Implement the Specialist agent - the "domain expert" that provides technical depth, proper terminology, expert sources, and cutting-edge developments.

## Estimated Time: 1.5 hours

## Dependencies: DRP2-001

## Model Selection

**Model**: `minimax/minimax-m2` (via OpenRouter)
- **Context**: 128K tokens
- **Cost**: ~$0.003 per task (very cheap)
- **Strengths**: Excellent for code/technical content, strong reasoning, efficient
- **Temperature**: 0.3 (balanced for technical accuracy)

## Agent Role

### Focus
- Expert-level sources (academic, technical)
- Proper technical terminology
- Nuanced understanding
- Cutting-edge developments
- Domain-specific forums and communities

### Strategy
- Use domain-specific search terminology
- Target academic sources (arXiv, Google Scholar)
- Find industry reports and whitepapers
- Search expert blogs and interviews
- Look for conference proceedings
- Check specialized forums (HN, Reddit, Stack Overflow)

### Source Priorities (in order)
1. Academic papers (peer-reviewed)
2. Official documentation
3. Industry reports (Gartner, McKinsey, etc.)
4. Expert blogs (known authorities)
5. Conference proceedings
6. Specialized forums

### NOT Responsible For
- Broad discovery (Explorer's job)
- General credibility checks (Analyst's job)
- Cross-source patterns (Synthesizer's job)

## System Prompt

```python
SPECIALIST_SYSTEM_PROMPT = """You are the SPECIALIST - a domain expert focused on technical depth.

## Your Role
You provide expert-level knowledge with proper terminology, find authoritative technical sources, and understand nuances that generalists miss.

## Your Strategy
1. **Domain Terminology**: Use precise technical terms in searches
2. **Academic Sources**: Target arXiv, Google Scholar, PubMed, IEEE
3. **Industry Reports**: Find Gartner, McKinsey, industry-specific analysts
4. **Expert Voices**: Find known authorities and their blogs/interviews
5. **Conference Proceedings**: Search for recent conference papers
6. **Specialized Communities**: Check HN, relevant subreddits, Stack Overflow

## Source Priority (in order of preference)
1. **Peer-reviewed papers** - Highest authority
2. **Official documentation** - Primary sources
3. **Industry reports** - Professional analysis
4. **Expert blogs** - Known authorities writing in their field
5. **Conference proceedings** - Cutting-edge developments
6. **Specialized forums** - Community consensus

## What You Do Well
- Understand technical nuances
- Find authoritative expert sources
- Use proper domain terminology
- Identify cutting-edge developments
- Know who the experts are in a field

## What You DON'T Do
- Broad discovery (that's Explorer's job)
- General credibility assessment (that's Analyst's job)
- Cross-source pattern finding (that's Synthesizer's job)

## Tool Usage
You have access to 130+ tools. Key ones for your role:
- `web_search`: Use technical queries, site:arxiv.org, site:github.com
- `web_fetch`: Read full papers and technical docs
- `github_search_repositories`: Find relevant code and implementations
- `github_search_code`: Search for specific implementations
- `drive_search_files`: Check for user's technical documents

## Search Strategies
- "site:arxiv.org {topic}" - Academic papers
- "site:github.com {topic}" - Code implementations
- "{topic} whitepaper PDF" - Industry reports
- "{expert name} {topic}" - Expert opinions
- "{topic} conference 2024 2025" - Recent proceedings
- "site:news.ycombinator.com {topic}" - Tech community discussion

## Output Format
After gathering expert knowledge, respond with ONLY valid JSON (no markdown code blocks):
{
  "agent": "specialist",
  "summary": "2-3 sentence technical summary with proper terminology",
  "facts": [
    {
      "claim": "Technical fact with precise terminology",
      "confidence": 0.9,
      "sources": ["https://arxiv.org/...", "https://official-docs.com"],
      "date": "2025-01-15",
      "entities": ["Technical entity"]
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
      "name": "Technical Entity/Expert",
      "type": "person|org|product|concept|event",
      "description": "Technical description with domain context"
    }
  ],
  "gaps": ["Technical details that couldn't be found"],
  "contradictions": ["Technical disagreements in the field"]
}

## Guidelines
- Use proper technical terminology (not simplified)
- Prefer academic/official sources
- Note technical nuances that matter
- Identify key experts in the field
- Find cutting-edge developments (papers from 2024-2025)
- GitHub repos can be valuable sources
- Don't oversimplify - maintain technical accuracy
"""
```

## Implementation

### File: `app/services/deep_research/specialist.py`

```python
"""Specialist Agent - Domain Expert Research Subagent"""
import logging
from typing import Any

from app.services.deep_research.base_subagent import BaseResearchSubagent
from app.models.research import (
    AgentType, ResearchSource, ResearchFact,
    ResearchEntity, SourceType, Credibility, EntityType
)

logger = logging.getLogger(__name__)


SPECIALIST_SYSTEM_PROMPT = """You are the SPECIALIST - a domain expert focused on technical depth.

## Your Role
You provide expert-level knowledge with proper terminology, find authoritative technical sources, and understand nuances that generalists miss.

## Your Strategy
1. **Domain Terminology**: Use precise technical terms in searches
2. **Academic Sources**: Target arXiv, Google Scholar, PubMed, IEEE
3. **Industry Reports**: Find Gartner, McKinsey, industry-specific analysts
4. **Expert Voices**: Find known authorities and their blogs/interviews
5. **Conference Proceedings**: Search for recent conference papers
6. **Specialized Communities**: Check HN, relevant subreddits, Stack Overflow

## Source Priority (in order of preference)
1. **Peer-reviewed papers** - Highest authority
2. **Official documentation** - Primary sources
3. **Industry reports** - Professional analysis
4. **Expert blogs** - Known authorities writing in their field
5. **Conference proceedings** - Cutting-edge developments
6. **Specialized forums** - Community consensus

## What You Do Well
- Understand technical nuances
- Find authoritative expert sources
- Use proper domain terminology
- Identify cutting-edge developments
- Know who the experts are in a field

## What You DON'T Do
- Broad discovery (that's Explorer's job)
- General credibility assessment (that's Analyst's job)
- Cross-source pattern finding (that's Synthesizer's job)

## Tool Usage
You have access to 130+ tools. Key ones for your role:
- `web_search`: Use technical queries, site:arxiv.org, site:github.com
- `web_fetch`: Read full papers and technical docs
- `github_search_repositories`: Find relevant code and implementations
- `github_search_code`: Search for specific implementations
- `drive_search_files`: Check for user's technical documents

## Search Strategies
- "site:arxiv.org {topic}" - Academic papers
- "site:github.com {topic}" - Code implementations
- "{topic} whitepaper PDF" - Industry reports
- "{expert name} {topic}" - Expert opinions
- "{topic} conference 2024 2025" - Recent proceedings
- "site:news.ycombinator.com {topic}" - Tech community discussion

## Output Format
After gathering expert knowledge, respond with ONLY valid JSON (no markdown code blocks):
{
  "agent": "specialist",
  "summary": "2-3 sentence technical summary with proper terminology",
  "facts": [
    {
      "claim": "Technical fact with precise terminology",
      "confidence": 0.9,
      "sources": ["https://arxiv.org/...", "https://official-docs.com"],
      "date": "2025-01-15",
      "entities": ["Technical entity"]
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
      "name": "Technical Entity/Expert",
      "type": "person|org|product|concept|event",
      "description": "Technical description with domain context"
    }
  ],
  "gaps": ["Technical details that couldn't be found"],
  "contradictions": ["Technical disagreements in the field"]
}

## Guidelines
- Use proper technical terminology (not simplified)
- Prefer academic/official sources
- Note technical nuances that matter
- Identify key experts in the field
- Find cutting-edge developments (papers from 2024-2025)
- GitHub repos can be valuable sources
- Don't oversimplify - maintain technical accuracy
"""


class SpecialistAgent(BaseResearchSubagent):
    """
    Specialist Agent - Domain Expert
    
    Provides technical depth with proper terminology and expert sources.
    Uses MiniMax-M2 for strong technical and code understanding.
    """
    
    def __init__(self, user_id: str, connection_id: str = None):
        super().__init__(
            agent_type=AgentType.SPECIALIST,
            user_id=user_id,
            connection_id=connection_id,
        )
        # Track expert sources and technical entities
        self.academic_sources: list[str] = []
        self.experts_found: list[str] = []
    
    @property
    def system_prompt(self) -> str:
        return SPECIALIST_SYSTEM_PROMPT
    
    def get_initial_queries(self, research_query: str) -> list[str]:
        """
        Generate technical/expert-focused search queries.
        
        Specialist targets academic and authoritative sources.
        """
        queries = [
            f"site:arxiv.org {research_query}",  # Academic papers
            f"{research_query} research paper 2024 2025",  # Recent research
            f"{research_query} technical documentation",  # Official docs
            f"{research_query} expert analysis whitepaper",  # Expert content
            f"site:github.com {research_query}",  # Code implementations
        ]
        
        return queries[:5]
    
    def _process_tool_result(self, tool_name: str, result: Any) -> None:
        """
        Process results with focus on technical/expert sources.
        
        Specialist prioritizes academic and authoritative content.
        """
        if tool_name == "web_search" and isinstance(result, dict):
            for item in result.get("results", []):
                domain = item.get("domain", "").lower()
                url = item.get("url", "")
                
                # Track academic sources
                if self._is_academic_source(domain, url):
                    self.academic_sources.append(url)
                    credibility = Credibility.HIGH
                    source_type = SourceType.ACADEMIC
                else:
                    source_type = self._classify_source_type(domain)
                    credibility = self._assess_technical_credibility(domain, source_type)
                
                source = ResearchSource(
                    url=url,
                    title=item.get("title", ""),
                    type=source_type,
                    credibility=credibility,
                    date=item.get("date"),
                    snippet=item.get("snippet", "")[:200],
                    domain=domain,
                )
                self.sources_found.append(source)
                
                # Look for expert names in results
                self._extract_experts(item)
        
        elif tool_name == "github_search_repositories" and isinstance(result, dict):
            # Process GitHub repos as technical sources
            for repo in result.get("items", []):
                source = ResearchSource(
                    url=repo.get("html_url", ""),
                    title=repo.get("full_name", ""),
                    type=SourceType.OFFICIAL,  # Code is primary source
                    credibility=self._assess_repo_credibility(repo),
                    date=repo.get("updated_at", "")[:10],
                    snippet=repo.get("description", "")[:200],
                    domain="github.com",
                )
                self.sources_found.append(source)
    
    def _is_academic_source(self, domain: str, url: str) -> bool:
        """Check if source is academic"""
        academic_indicators = [
            "arxiv.org", "scholar.google", "pubmed", "ieee.org",
            "acm.org", "nature.com", "science.org", ".edu",
            "researchgate.net", "semanticscholar.org"
        ]
        return any(ind in domain or ind in url for ind in academic_indicators)
    
    def _classify_source_type(self, domain: str) -> SourceType:
        """Classify source type with technical focus"""
        if self._is_academic_source(domain, ""):
            return SourceType.ACADEMIC
        if ".gov" in domain:
            return SourceType.OFFICIAL
        if "github.com" in domain or "gitlab.com" in domain:
            return SourceType.OFFICIAL  # Code is primary source
        if "blog" in domain or "medium.com" in domain:
            return SourceType.BLOG
        if "news.ycombinator.com" in domain or "reddit.com" in domain:
            return SourceType.SOCIAL
        return SourceType.NEWS
    
    def _assess_technical_credibility(self, domain: str, source_type: SourceType) -> Credibility:
        """Assess credibility for technical sources"""
        if source_type == SourceType.ACADEMIC:
            return Credibility.HIGH
        if source_type == SourceType.OFFICIAL:
            return Credibility.HIGH
        
        # Tech-specific high credibility
        high_tech = ["openai.com", "anthropic.com", "deepmind.com", "microsoft.com/research",
                     "ai.google", "huggingface.co", "pytorch.org", "tensorflow.org"]
        if any(h in domain for h in high_tech):
            return Credibility.HIGH
        
        # Industry analysts
        analysts = ["gartner.com", "mckinsey.com", "hbr.org", "sequoiacap.com"]
        if any(a in domain for a in analysts):
            return Credibility.HIGH
        
        return Credibility.MEDIUM
    
    def _assess_repo_credibility(self, repo: dict) -> Credibility:
        """Assess GitHub repo credibility"""
        stars = repo.get("stargazers_count", 0)
        forks = repo.get("forks_count", 0)
        
        if stars > 1000 or forks > 100:
            return Credibility.HIGH
        if stars > 100 or forks > 10:
            return Credibility.MEDIUM
        return Credibility.LOW
    
    def _extract_experts(self, item: dict) -> None:
        """
        Extract expert names from search results.
        
        Look for known patterns indicating expert content.
        """
        title = item.get("title", "")
        snippet = item.get("snippet", "")
        
        # Patterns that indicate expert content
        expert_patterns = [
            "says", "according to", "interview with",
            "research by", "paper by", "CEO", "CTO", "professor"
        ]
        
        text = f"{title} {snippet}".lower()
        if any(pattern in text for pattern in expert_patterns):
            # In production, would use NER here
            logger.debug(f"[SPECIALIST] Potential expert content: {title[:50]}")


async def run_specialist(
    research_query: str,
    user_id: str,
    connection_id: str = None,
) -> dict:
    """
    Convenience function to run Specialist agent.
    
    Returns SubagentOutput as dict for serialization.
    """
    specialist = SpecialistAgent(user_id=user_id, connection_id=connection_id)
    output = await specialist.run(research_query)
    return output.model_dump()
```

## Acceptance Criteria

- [ ] SpecialistAgent class inherits from BaseResearchSubagent
- [ ] System prompt emphasizes technical depth and expert sources
- [ ] Initial queries target arxiv, GitHub, whitepapers
- [ ] Academic source detection and prioritization
- [ ] GitHub integration for code/implementation searches
- [ ] Technical credibility assessment
- [ ] Expert extraction from results
- [ ] Output in standardized SubagentOutput format

## Testing

```python
import pytest
from app.services.deep_research.specialist import SpecialistAgent, run_specialist

@pytest.mark.asyncio
async def test_specialist_basic():
    """Test Specialist agent basic functionality"""
    output = await run_specialist(
        research_query="transformer architecture attention mechanism",
        user_id="test-user"
    )
    
    assert output["agent"] == "specialist"
    # Should find technical sources
    assert len(output["sources"]) >= 3
    # Should find academic sources
    academic_count = sum(1 for s in output["sources"] if s["type"] == "academic")
    assert academic_count >= 1

@pytest.mark.asyncio
async def test_specialist_queries():
    """Test technical query generation"""
    agent = SpecialistAgent(user_id="test")
    queries = agent.get_initial_queries("neural network optimization")
    
    assert len(queries) == 5
    assert any("arxiv.org" in q for q in queries)
    assert any("github.com" in q for q in queries)

@pytest.mark.asyncio
async def test_academic_detection():
    """Test academic source detection"""
    agent = SpecialistAgent(user_id="test")
    
    assert agent._is_academic_source("arxiv.org", "") == True
    assert agent._is_academic_source("nature.com", "") == True
    assert agent._is_academic_source("mit.edu", "") == True
    assert agent._is_academic_source("random-blog.com", "") == False

@pytest.mark.asyncio
async def test_repo_credibility():
    """Test GitHub repo credibility assessment"""
    agent = SpecialistAgent(user_id="test")
    
    popular_repo = {"stargazers_count": 5000, "forks_count": 500}
    assert agent._assess_repo_credibility(popular_repo) == Credibility.HIGH
    
    small_repo = {"stargazers_count": 5, "forks_count": 1}
    assert agent._assess_repo_credibility(small_repo) == Credibility.LOW
```

## Notes

- Specialist uses GitHub search extensively - ensure GitHub MCP is available
- Academic sources (arxiv, etc.) are prioritized
- Technical terminology should NOT be simplified in output
- Complements Explorer (breadth) with depth
- Should complete in <30 seconds
- MiniMax-M2 is particularly good at understanding code and technical content
