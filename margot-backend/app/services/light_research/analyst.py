"""
Analyst Agent - Fact Verification Research Subagent

The "fact-checker" that verifies claims, assesses credibility,
checks dates, and finds primary sources.

Model: Gemini 2.5 Flash (excellent reasoning, fact-checking mindset)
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


class AnalystAgent(BaseResearchSubagent):
    """
    Analyst Agent - Fact Verification

    Verifies claims, assesses credibility, and finds primary sources.
    Uses Gemini 2.5 Flash for strong reasoning capabilities.

    Focus:
    - Verify claims from other sources
    - Assess source credibility (stricter than Explorer)
    - Check dates and temporal accuracy
    - Find primary/original sources
    - Separate fact from opinion

    NOT responsible for:
    - Initial discovery (Explorer's job)
    - Technical depth (Specialist's job)
    - Pattern synthesis (Synthesizer's job)
    """

    def __init__(
        self,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        super().__init__(
            agent_type=SpecializedAgentType.ANALYST,
            user_id=user_id,
            connection_id=connection_id,
            emit_event=emit_event,
        )
        # Track verification status
        self.verified_claims: List[str] = []
        self.disputed_claims: List[str] = []

    def get_initial_queries(self, research_query: str) -> List[str]:
        """
        Generate verification-focused search queries.

        Analyst looks for fact-checks, counter-arguments, and primary sources.
        """
        query = research_query.strip()

        queries = [
            f"{query} fact check",  # Look for existing fact-checks
            f"{query} debunked OR disputed OR controversy",  # Counter-arguments
            f"{query} primary source research study",  # Academic sources
            f"{query} official statement announcement",  # Official sources
            f"site:snopes.com OR site:politifact.com {query}",  # Fact-checker sites
        ]

        return queries[:5]

    async def _process_tool_result(
        self,
        tool_name: str,
        arguments: dict,
        result: Any
    ) -> None:
        """
        Process search results with strict credibility assessment.

        Analyst focuses on source quality and verification status.
        """
        await super()._process_tool_result(tool_name, arguments, result)

        if tool_name == "web_search" and isinstance(result, dict):
            if result.get("success") and result.get("data"):
                for item in result["data"]:
                    url = item.get("url", "")
                    domain = self._extract_domain(url)

                    # Analyst uses stricter credibility assessment
                    credibility = self._assess_credibility_strict(domain, item)
                    source_type = self._classify_analyst_source_type(domain)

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

                    # Check if this is a fact-check result
                    if self._is_fact_check_site(domain):
                        self._process_fact_check(item)

    def _assess_credibility_strict(self, domain: str, item: dict) -> SourceCredibility:
        """
        Strict credibility assessment for Analyst.

        More rigorous than Explorer's assessment.
        """
        domain_lower = domain.lower()

        # Fact-checking sites - highest trust
        fact_check_sites = [
            "snopes.com", "politifact.com", "factcheck.org",
            "fullfact.org", "apnews.com"
        ]
        if any(site in domain_lower for site in fact_check_sites):
            return SourceCredibility.HIGH

        # Academic and government
        if ".edu" in domain_lower or ".gov" in domain_lower or "arxiv.org" in domain_lower:
            return SourceCredibility.HIGH

        # Major wire services and papers of record
        high_credibility = [
            "reuters.com", "apnews.com", "bbc.com",
            "nature.com", "science.org", "who.int", "un.org"
        ]
        if any(site in domain_lower for site in high_credibility):
            return SourceCredibility.HIGH

        # Quality news but may have editorial bias
        medium_credibility = [
            "nytimes.com", "wsj.com", "economist.com", "ft.com",
            "washingtonpost.com", "theguardian.com"
        ]
        if any(site in domain_lower for site in medium_credibility):
            return SourceCredibility.MEDIUM

        # Check for red flags in snippet
        snippet = item.get("description", "").lower()
        red_flags = ["sponsored", "advertisement", "promoted", "buy now", "click here"]
        if any(flag in snippet for flag in red_flags):
            return SourceCredibility.LOW

        return SourceCredibility.MEDIUM

    def _classify_analyst_source_type(self, domain: str) -> SourceType:
        """Classify source type for Analyst"""
        domain_lower = domain.lower()

        if ".edu" in domain_lower or "arxiv" in domain_lower or "scholar.google" in domain_lower:
            return SourceType.ACADEMIC
        if ".gov" in domain_lower:
            return SourceType.WEB  # Using WEB as proxy for OFFICIAL
        if "blog" in domain_lower or "medium.com" in domain_lower or "substack" in domain_lower:
            return SourceType.WEB
        if "twitter.com" in domain_lower or "x.com" in domain_lower or "reddit.com" in domain_lower:
            return SourceType.WEB

        return SourceType.WEB

    def _is_fact_check_site(self, domain: str) -> bool:
        """Check if domain is a known fact-checking site"""
        fact_check_sites = [
            "snopes.com", "politifact.com", "factcheck.org",
            "fullfact.org", "apnews.com"
        ]
        return any(site in domain.lower() for site in fact_check_sites)

    def _process_fact_check(self, item: dict) -> None:
        """Process fact-check results to track verified/disputed claims"""
        title = item.get("title", "").lower()
        snippet = item.get("description", "").lower()

        # Try to determine verdict
        if any(word in title or word in snippet for word in ["false", "debunked", "misleading", "pants on fire"]):
            self.disputed_claims.append(item.get("title", ""))
            self.contradictions.append(f"Disputed: {item.get('title', '')[:100]}")
        elif any(word in title or word in snippet for word in ["true", "verified", "confirmed", "mostly true"]):
            self.verified_claims.append(item.get("title", ""))


async def run_analyst(
    research_query: str,
    user_id: str,
    connection_id: Optional[str] = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> dict:
    """
    Convenience function to run Analyst agent.

    Returns SubagentOutput as dict for serialization.
    """
    analyst = AnalystAgent(
        user_id=user_id,
        connection_id=connection_id,
        emit_event=emit_event,
    )
    output = await analyst.run(research_query)
    return output.model_dump()
