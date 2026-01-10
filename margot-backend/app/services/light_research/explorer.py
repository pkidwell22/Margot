"""
Explorer Agent - Broad Discovery Research Subagent

The "scout" that casts a wide net to discover diverse sources,
identify key entities, and map the research landscape.

Model: GLM-4.6 (fast, broad search, good multilingual)
"""

import logging
from typing import List, Optional, Callable, Awaitable

from app.services.light_research.base_subagent import BaseResearchSubagent
from app.models.research import (
    SpecializedAgentType,
    SpecializedSource,
    SpecializedFact,
    SpecializedEntity,
    SourceType,
    SourceCredibility,
    EntityType,
)

logger = logging.getLogger(__name__)


class ExplorerAgent(BaseResearchSubagent):
    """
    Explorer Agent - Broad Discovery

    Casts a wide net to find diverse sources and map the research landscape.
    Uses GLM-4.6 for fast, broad searching with good multilingual support.

    Focus:
    - Discover diverse sources across types (academic, news, blogs, etc.)
    - Identify key entities (people, organizations, products)
    - Map the research landscape
    - Find unexpected connections and angles

    NOT responsible for:
    - Deep fact-checking (Analyst's job)
    - Finding contradictions (Synthesizer's job)
    - Technical deep-dives (Specialist's job)
    """

    def __init__(
        self,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        super().__init__(
            agent_type=SpecializedAgentType.EXPLORER,
            user_id=user_id,
            connection_id=connection_id,
            emit_event=emit_event,
        )

    def get_initial_queries(self, research_query: str) -> List[str]:
        """
        Generate diverse initial search queries.

        Explorer starts with broad queries covering different angles:
        - Original query
        - Recent news angle
        - Key players/organizations
        - People/experts in the field
        - Trends and analysis
        """
        # Clean the query
        query = research_query.strip()

        # Generate diverse starting queries
        queries = [
            query,  # Original
            f"{query} latest news 2025",  # Recent news
            f"{query} companies organizations leading",  # Key players
            f"who is {query} experts researchers",  # People
            f"{query} trends analysis overview",  # Analysis
        ]

        return queries[:5]

    async def _process_tool_result(
        self,
        tool_name: str,
        arguments: dict,
        result: any
    ) -> None:
        """
        Process web search results to extract and classify sources.

        Explorer focuses on discovering and cataloging diverse sources.
        """
        # Call parent implementation first
        await super()._process_tool_result(tool_name, arguments, result)

        # Additional Explorer-specific processing
        if tool_name == "web_search" and isinstance(result, dict):
            if result.get("success") and result.get("data"):
                for item in result["data"]:
                    # Enhanced source classification
                    url = item.get("url", "")
                    domain = self._extract_domain(url)
                    source_type = self._classify_source_type(domain)
                    credibility = self._estimate_source_credibility(domain, source_type)

                    # Create enhanced source with classification
                    source = SpecializedSource(
                        url=url,
                        title=item.get("title", "Untitled"),
                        type=source_type,
                        credibility=credibility,
                        snippet=item.get("description", "")[:300],
                        domain=domain,
                        date=item.get("date"),
                    )

                    # Avoid duplicates
                    if not any(s.url == source.url for s in self.sources_found):
                        self.sources_found.append(source)

                        # Log discovery
                        logger.debug(
                            f"[EXPLORER] Found: {source.title[:50]}... "
                            f"({source_type.value}, {credibility.value})"
                        )

    def _classify_source_type(self, domain: str) -> SourceType:
        """Classify source type based on domain patterns"""
        domain_lower = domain.lower()

        # Academic sources
        academic_patterns = [
            "arxiv.org", "scholar.google", ".edu", "nature.com",
            "science.org", "ieee.org", "acm.org", "springer.com",
            "sciencedirect.com", "pubmed", "researchgate.net",
        ]
        for pattern in academic_patterns:
            if pattern in domain_lower:
                return SourceType.ACADEMIC

        # Official/Government sources
        official_patterns = [".gov", "who.int", "un.org", ".mil"]
        for pattern in official_patterns:
            if pattern in domain_lower:
                return SourceType.WEB  # Using WEB as proxy for OFFICIAL

        # News sources
        news_patterns = [
            "reuters.com", "bbc.com", "nytimes.com", "wsj.com",
            "theguardian.com", "washingtonpost.com", "cnn.com",
            "apnews.com", "bloomberg.com", "forbes.com", "techcrunch.com",
            "theverge.com", "wired.com", "arstechnica.com",
        ]
        for pattern in news_patterns:
            if pattern in domain_lower:
                return SourceType.WEB

        # Blog/Social patterns
        if any(p in domain_lower for p in ["blog", "medium.com", "substack"]):
            return SourceType.WEB

        if any(p in domain_lower for p in ["twitter.com", "x.com", "linkedin.com", "reddit.com"]):
            return SourceType.WEB

        # GitHub
        if "github.com" in domain_lower:
            return SourceType.GITHUB

        return SourceType.WEB

    def _estimate_source_credibility(
        self,
        domain: str,
        source_type: SourceType
    ) -> SourceCredibility:
        """Estimate source credibility based on domain and type"""
        domain_lower = domain.lower()

        # High credibility sources
        high_credibility = [
            ".gov", ".edu", "nature.com", "science.org", "arxiv.org",
            "ieee.org", "who.int", "un.org", "reuters.com", "apnews.com",
            "bbc.com", "nytimes.com", "wsj.com", "bloomberg.com",
        ]
        for pattern in high_credibility:
            if pattern in domain_lower:
                return SourceCredibility.HIGH

        # Academic sources are generally high credibility
        if source_type == SourceType.ACADEMIC:
            return SourceCredibility.HIGH

        # Medium credibility
        medium_credibility = [
            "techcrunch.com", "theverge.com", "wired.com", "forbes.com",
            "medium.com", "github.com", "stackoverflow.com",
        ]
        for pattern in medium_credibility:
            if pattern in domain_lower:
                return SourceCredibility.MEDIUM

        # Low credibility
        low_credibility = [
            "reddit.com", "twitter.com", "x.com", "facebook.com",
            "tiktok.com", "quora.com",
        ]
        for pattern in low_credibility:
            if pattern in domain_lower:
                return SourceCredibility.LOW

        return SourceCredibility.MEDIUM


async def run_explorer(
    research_query: str,
    user_id: str,
    connection_id: Optional[str] = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> dict:
    """
    Convenience function to run Explorer agent.

    Args:
        research_query: The research topic/question
        user_id: User ID for authorization
        connection_id: Optional Google Cloud connection ID
        emit_event: Optional callback for SSE events

    Returns:
        SubagentOutput as dict for serialization
    """
    explorer = ExplorerAgent(
        user_id=user_id,
        connection_id=connection_id,
        emit_event=emit_event,
    )
    output = await explorer.run(research_query)
    return output.model_dump()
