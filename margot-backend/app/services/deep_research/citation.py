"""
Citation Agent

Verifies that all claims in the report are properly sourced.
Extracts claims, matches them to sources, and formats citations.
"""

import logging
import re
from typing import List, Optional

from app.models.research import (
    ResearchState, Citation, Source
)
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)


class CitationAgent:
    """
    Verifies and formats citations for the research report.

    Process:
    1. Extract factual claims from report sections
    2. Match each claim to supporting sources
    3. Verify claim accuracy against source content
    4. Format proper citations
    5. Flag unsupported claims
    """

    def __init__(
        self,
        llm_service: LLMService,
        similarity_threshold: float = 0.7
    ):
        self.llm = llm_service
        self.similarity_threshold = similarity_threshold

    async def verify_citations(self, state: ResearchState) -> List[Citation]:
        """
        Verify all claims in the report have proper citations.

        Returns list of Citation objects.
        """
        logger.info(f"[CITATION] Verifying citations for report with {len(state.report_sections)} sections")

        citations = []

        # Extract claims from each section
        for section in state.report_sections:
            section_claims = await self._extract_claims(section.content)

            for claim in section_claims:
                citation = await self._verify_claim(claim, state)
                if citation:
                    citations.append(citation)

        # Log summary
        verified = sum(1 for c in citations if c.verified)
        logger.info(f"[CITATION] Verified {verified}/{len(citations)} claims")

        return citations

    async def _extract_claims(self, content: str) -> List[str]:
        """Extract factual claims from content that need citations."""
        prompt = f"""Extract factual claims from this text that should be cited.

Text:
{content}

A claim worth citing is:
- A specific statistic or number
- A factual statement about an entity (company, person, technology)
- A finding or research result
- A quote or attributed statement

Do NOT include:
- General introductory statements
- Opinions or subjective assessments
- Common knowledge facts
- Transitional phrases

List each claim on a new line, one claim per line.
If no claims need citation, respond with: NONE

Claims:"""

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=500
            )

            content = response.get("content", "").strip()

            if content == "NONE" or not content:
                return []

            claims = []
            for line in content.split("\n"):
                line = line.strip()
                if line and len(line) > 10:
                    # Clean up numbering/bullets
                    line = re.sub(r'^[\d\.\)\-\*\u2022]+\s*', '', line)
                    claims.append(line)

            return claims[:10]  # Limit to prevent overwhelming

        except Exception as e:
            logger.warning(f"[CITATION] Failed to extract claims: {e}")
            return []

    async def _verify_claim(
        self,
        claim: str,
        state: ResearchState
    ) -> Optional[Citation]:
        """Verify a claim and match it to a source."""

        # Find the most relevant source for this claim
        best_source = None
        best_score = 0.0
        best_quote = None

        # Check findings first (they have source references)
        for finding in state.findings.values():
            similarity = self._calculate_similarity(claim, finding.content)
            if similarity > best_score:
                best_score = similarity
                # Get the first source for this finding
                if finding.source_ids:
                    source_id = finding.source_ids[0]
                    if source_id in state.sources:
                        best_source = state.sources[source_id]
                        best_quote = finding.content

        # Also check sources directly
        for source in state.sources.values():
            if source.snippet:
                similarity = self._calculate_similarity(claim, source.snippet)
                if similarity > best_score:
                    best_score = similarity
                    best_source = source
                    best_quote = source.snippet

        # Only create citation if we found a good match
        if best_source and best_score >= self.similarity_threshold:
            return Citation(
                claim=claim,
                source_id=best_source.id,
                source_title=best_source.title,
                source_url=best_source.url,
                quote=best_quote[:200] if best_quote else None,
                verified=True,
                citation_text=self._format_citation(best_source)
            )
        elif best_source and best_score >= 0.5:
            # Partial match - citation exists but needs verification
            return Citation(
                claim=claim,
                source_id=best_source.id,
                source_title=best_source.title,
                source_url=best_source.url,
                quote=best_quote[:200] if best_quote else None,
                verified=False,  # Needs manual verification
                citation_text=self._format_citation(best_source)
            )

        # No match found
        logger.warning(f"[CITATION] No source found for claim: {claim[:50]}...")
        return Citation(
            claim=claim,
            source_id="",
            source_title="[No source found]",
            source_url=None,
            verified=False,
            citation_text="[Citation needed]"
        )

    def _calculate_similarity(self, text1: str, text2: str) -> float:
        """
        Calculate text similarity using word overlap.

        This is a simple implementation. For production, use embeddings.
        """
        # Tokenize and normalize
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())

        # Remove common stop words
        stop_words = {'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been',
                      'being', 'have', 'has', 'had', 'do', 'does', 'did', 'will',
                      'would', 'could', 'should', 'may', 'might', 'must', 'shall',
                      'to', 'of', 'in', 'for', 'on', 'with', 'at', 'by', 'from',
                      'as', 'into', 'through', 'during', 'before', 'after', 'and',
                      'but', 'or', 'if', 'then', 'than', 'that', 'this', 'these'}

        words1 = words1 - stop_words
        words2 = words2 - stop_words

        if not words1 or not words2:
            return 0.0

        # Jaccard similarity
        intersection = words1 & words2
        union = words1 | words2

        return len(intersection) / len(union) if union else 0.0

    def _format_citation(self, source: Source) -> str:
        """Format a source as a citation."""
        if source.author:
            citation = f"{source.author}. "
        else:
            citation = ""

        citation += f'"{source.title}." '

        if source.domain:
            citation += f"{source.domain}"

        if source.publish_date:
            citation += f", {source.publish_date.strftime('%B %d, %Y')}"

        if source.url:
            citation += f". {source.url}"

        return citation
