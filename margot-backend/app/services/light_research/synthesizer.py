"""
Synthesizer Agent - Pattern Recognition Research Subagent

The "pattern finder" that identifies themes, spots contradictions,
discovers relationships, and notes consensus vs debate.

Model: DeepSeek V3 (excellent reasoning, strong multi-step logic)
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


class SynthesizerAgent(BaseResearchSubagent):
    """
    Synthesizer Agent - Pattern Recognition

    Identifies themes, finds contradictions, and discovers relationships.
    Uses DeepSeek V3 for strong reasoning and synthesis capabilities.

    Focus:
    - Identify themes across sources
    - Find contradictions between sources
    - Spot trends over time
    - Discover relationships between entities
    - Note where there's consensus vs debate

    NOT responsible for:
    - Initial discovery (Explorer's job)
    - Fact verification (Analyst's job)
    - Technical specifics (Specialist's job)
    """

    def __init__(
        self,
        user_id: str,
        connection_id: Optional[str] = None,
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        super().__init__(
            agent_type=SpecializedAgentType.SYNTHESIZER,
            user_id=user_id,
            connection_id=connection_id,
            emit_event=emit_event,
        )
        # Track patterns discovered
        self.agreements: List[str] = []
        self.trends_found: List[str] = []

    def get_initial_queries(self, research_query: str) -> List[str]:
        """
        Generate pattern-focused search queries.

        Synthesizer looks for comparisons, timelines, and debates.
        """
        query = research_query.strip()

        queries = [
            f"{query} comparison vs alternatives",  # Comparisons
            f"{query} history evolution timeline",  # Evolution
            f"{query} controversy debate criticism",  # Debates
            f"{query} meta-analysis review",  # Synthesis articles
            f"{query} trends predictions 2025",  # Emerging trends
        ]

        return queries[:5]

    async def _process_tool_result(
        self,
        tool_name: str,
        arguments: dict,
        result: Any
    ) -> None:
        """
        Process search results looking for patterns.

        Synthesizer focuses on relationships and contradictions.
        """
        await super()._process_tool_result(tool_name, arguments, result)

        if tool_name == "web_search" and isinstance(result, dict):
            if result.get("success") and result.get("data"):
                for item in result["data"]:
                    title = item.get("title", "").lower()
                    snippet = item.get("description", "").lower()

                    # Check for comparison content
                    if " vs " in title or "comparison" in title or "compared" in snippet:
                        self._note_comparison(item)

                    # Check for contradiction/debate content
                    debate_words = ["debate", "controversy", "disagree", "critics", "skeptics", "disputed"]
                    if any(word in title or word in snippet for word in debate_words):
                        self._note_debate(item)

                    # Check for trend content
                    trend_words = ["trend", "prediction", "future", "emerging", "2025", "outlook"]
                    if any(word in title or word in snippet for word in trend_words):
                        self._note_trend(item)

                    # Standard source processing
                    url = item.get("url", "")
                    domain = self._extract_domain(url)

                    source = SpecializedSource(
                        url=url,
                        title=item.get("title", "Untitled"),
                        type=self._classify_source_type_synth(domain),
                        credibility=self._estimate_credibility_synth(domain),
                        snippet=item.get("description", "")[:300],
                        domain=domain,
                        date=item.get("date"),
                    )

                    if not any(s.url == source.url for s in self.sources_found):
                        self.sources_found.append(source)

    def _note_comparison(self, item: dict) -> None:
        """Note comparison content for pattern analysis"""
        logger.debug(f"[SYNTHESIZER] Found comparison: {item.get('title', '')[:50]}")

    def _note_debate(self, item: dict) -> None:
        """Note debate/controversy content"""
        title = item.get("title", "")
        self.contradictions.append(f"Debate: {title[:100]}")
        logger.debug(f"[SYNTHESIZER] Found debate: {title[:50]}")

    def _note_trend(self, item: dict) -> None:
        """Note trend/prediction content"""
        title = item.get("title", "")
        self.trends_found.append(f"Trend: {title[:100]}")
        logger.debug(f"[SYNTHESIZER] Found trend: {title[:50]}")

    def _classify_source_type_synth(self, domain: str) -> SourceType:
        """Classify source type for Synthesizer"""
        domain_lower = domain.lower()

        if ".edu" in domain_lower or "arxiv" in domain_lower:
            return SourceType.ACADEMIC
        if ".gov" in domain_lower:
            return SourceType.WEB
        if "blog" in domain_lower or "medium.com" in domain_lower:
            return SourceType.WEB

        return SourceType.WEB

    def _estimate_credibility_synth(self, domain: str) -> SourceCredibility:
        """Estimate credibility for Synthesizer"""
        domain_lower = domain.lower()

        high_cred = ["reuters", "bbc", "nature", "science", ".edu", ".gov", "arxiv"]
        if any(h in domain_lower for h in high_cred):
            return SourceCredibility.HIGH

        return SourceCredibility.MEDIUM


async def run_synthesizer(
    research_query: str,
    user_id: str,
    connection_id: Optional[str] = None,
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> dict:
    """
    Convenience function to run Synthesizer agent.

    Returns SubagentOutput as dict for serialization.
    """
    synth = SynthesizerAgent(
        user_id=user_id,
        connection_id=connection_id,
        emit_event=emit_event,
    )
    output = await synth.run(research_query)
    return output.model_dump()
