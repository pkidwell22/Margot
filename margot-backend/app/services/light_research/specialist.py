"""
Specialist Agent - Domain Expert Research Subagent

The "domain expert" that provides technical depth, proper terminology,
expert sources, and cutting-edge developments.

Model: MiniMax-M2 (excellent for code/technical content, strong reasoning)
"""

import logging
from typing import List, Any, Optional, Callable, Awaitable

from app.services.light_research.base_subagent import BaseResearchSubagent
from app.models.research import (
    SpecializedAgentType,
    SpecializedSource,
    SourceType,
    SourceCredibility,
)

logger = logging.getLogger(__name__)


class SpecialistAgent(BaseResearchSubagent):
    """
    Specialist Agent - Domain Expert

    Provides technical depth with proper terminology and expert sources.
    Uses MiniMax-M2 for strong technical and code understanding.

    Focus:
    - Expert-level sources (academic, technical)
    - Proper technical terminology
    - Nuanced understanding
    - Cutting-edge developments
    - Domain-specific forums and communities

    NOT responsible for:
    - Broad discovery (Explorer's job)
    - General credibility checks (Analyst's job)
    - Cross-source patterns (Synthesizer's job)
    """

    def __init__(
        self,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        super().__init__(
            agent_type=SpecializedAgentType.SPECIALIST,
            user_id=user_id,
            connection_id=connection_id,
            emit_event=emit_event,
        )
        # Track expert sources
        self.academic_sources: List[str] = []
        self.experts_found: List[str] = []

    def get_initial_queries(self, research_query: str) -> List[str]:
        """
        Generate technical/expert-focused search queries.

        Specialist targets academic and authoritative sources.
        """
        query = research_query.strip()

        queries = [
            f"site:arxiv.org {query}",  # Academic papers
            f"{query} research paper 2024 2025",  # Recent research
            f"{query} technical documentation",  # Official docs
            f"{query} expert analysis whitepaper",  # Expert content
            f"site:github.com {query}",  # Code implementations
        ]

        return queries[:5]

    async def _process_tool_result(
        self,
        tool_name: str,
        arguments: dict,
        result: Any
    ) -> None:
        """
        Process results with focus on technical/expert sources.

        Specialist prioritizes academic and authoritative content.
        """
        await super()._process_tool_result(tool_name, arguments, result)

        if tool_name == "web_search" and isinstance(result, dict):
            if result.get("success") and result.get("data"):
                for item in result["data"]:
                    url = item.get("url", "")
                    domain = self._extract_domain(url)

                    # Track academic sources
                    if self._is_academic_source(domain, url):
                        self.academic_sources.append(url)
                        credibility = SourceCredibility.HIGH
                        source_type = SourceType.ACADEMIC
                    else:
                        source_type = self._classify_technical_source(domain)
                        credibility = self._assess_technical_credibility(domain, source_type)

                    source = SpecializedSource(
                        url=url,
                        title=item.get("title", "Untitled"),
                        type=source_type,
                        credibility=credibility,
                        snippet=item.get("description", "")[:300],
                        domain=domain,
                        date=item.get("date"),
                    )

                    if not any(s.url == source.url for s in self.sources_found):
                        self.sources_found.append(source)

                    # Look for expert names in results
                    self._extract_experts(item)

    def _is_academic_source(self, domain: str, url: str) -> bool:
        """Check if source is academic"""
        academic_indicators = [
            "arxiv.org", "scholar.google", "pubmed", "ieee.org",
            "acm.org", "nature.com", "science.org", ".edu",
            "researchgate.net", "semanticscholar.org", "springer.com",
            "sciencedirect.com"
        ]
        combined = f"{domain} {url}".lower()
        return any(ind in combined for ind in academic_indicators)

    def _classify_technical_source(self, domain: str) -> SourceType:
        """Classify source type with technical focus"""
        domain_lower = domain.lower()

        if self._is_academic_source(domain_lower, ""):
            return SourceType.ACADEMIC
        if ".gov" in domain_lower:
            return SourceType.WEB
        if "github.com" in domain_lower or "gitlab.com" in domain_lower:
            return SourceType.GITHUB
        if "blog" in domain_lower or "medium.com" in domain_lower:
            return SourceType.WEB
        if "news.ycombinator.com" in domain_lower or "reddit.com" in domain_lower:
            return SourceType.WEB

        return SourceType.WEB

    def _assess_technical_credibility(
        self,
        domain: str,
        source_type: SourceType
    ) -> SourceCredibility:
        """Assess credibility for technical sources"""
        domain_lower = domain.lower()

        if source_type == SourceType.ACADEMIC:
            return SourceCredibility.HIGH

        # Tech company research
        high_tech = [
            "openai.com", "anthropic.com", "deepmind.com", "microsoft.com",
            "ai.google", "huggingface.co", "pytorch.org", "tensorflow.org",
            "nvidia.com", "meta.com"
        ]
        if any(h in domain_lower for h in high_tech):
            return SourceCredibility.HIGH

        # Industry analysts
        analysts = ["gartner.com", "mckinsey.com", "hbr.org", "forrester.com"]
        if any(a in domain_lower for a in analysts):
            return SourceCredibility.HIGH

        # GitHub is medium-high for technical content
        if "github.com" in domain_lower:
            return SourceCredibility.MEDIUM

        return SourceCredibility.MEDIUM

    def _extract_experts(self, item: dict) -> None:
        """
        Extract expert names from search results.

        Look for known patterns indicating expert content.
        """
        title = item.get("title", "")
        snippet = item.get("description", "")

        # Patterns that indicate expert content
        expert_patterns = [
            "says", "according to", "interview with",
            "research by", "paper by", "CEO", "CTO", "professor",
            "PhD", "researcher at"
        ]

        text = f"{title} {snippet}".lower()
        if any(pattern in text for pattern in expert_patterns):
            logger.debug(f"[SPECIALIST] Potential expert content: {title[:50]}")


async def run_specialist(
    research_query: str,
    user_id: str,
    connection_id: Optional[str] = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> dict:
    """
    Convenience function to run Specialist agent.

    Returns SubagentOutput as dict for serialization.
    """
    specialist = SpecialistAgent(
        user_id=user_id,
        connection_id=connection_id,
        emit_event=emit_event,
    )
    output = await specialist.run(research_query)
    return output.model_dump()
