"""
Deep Research V2 - Summary Extractor

Extracts concise summaries from agent reports for cross-pollination in Round 2.
"""

import logging
import re
from typing import Dict, List, Optional, Any, Callable, Awaitable
from pydantic import BaseModel, Field

from app.services.llm_service import get_llm_service
from app.services.deep_research_v2.models import ResearchReport, AgentSummary

logger = logging.getLogger(__name__)


# =============================================================================
# SUMMARY EXTRACTOR
# =============================================================================

class SummaryExtractor:
    """
    Extract concise summaries from agent reports for cross-pollination.

    After Round 1 completes, extracts key findings from each agent's report
    to share with other agents in Round 2.
    """

    MAX_SUMMARY_WORDS = 150

    def __init__(
        self,
        model: str = "openai/gpt-4o-mini",  # Fast model for summarization
        emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
    ):
        """
        Initialize the summary extractor.

        Args:
            model: Model to use for summarization
            emit_event: Optional callback for SSE events
        """
        self.model = model
        self.emit_event = emit_event
        self.llm_service = get_llm_service()

        logger.info(f"[SUMMARY_EXTRACTOR] Initialized with model: {model}")

    async def extract_summary(
        self,
        report: ResearchReport,
        for_agents: Optional[List[int]] = None
    ) -> AgentSummary:
        """
        Extract key findings summary for sharing with other agents.

        Args:
            report: Full research report from an agent
            for_agents: IDs of agents who will receive this summary (optional)

        Returns:
            Concise summary suitable for cross-reference prompts
        """
        # Build the markdown version of the report
        report_markdown = self._format_report_for_summarization(report)

        prompt = f"""Summarize this research report in {self.MAX_SUMMARY_WORDS} words or less.

Focus on:
- 2-3 key findings that other researchers should know
- Any surprising discoveries or contradictions found
- Important entities, people, or data points

Research Report:
{report_markdown}

Output format:
**Key Findings:**
- Finding 1
- Finding 2
- Finding 3

**Notable:** [Any surprising discoveries or important entities]
"""

        try:
            response = await self.llm_service.get_completion(
                messages=[
                    {"role": "system", "content": "You are a research assistant that creates concise summaries."},
                    {"role": "user", "content": prompt},
                ],
                model=self.model,
                temperature=0.3,
                max_tokens=500,
            )

            summary_text = response.get("content", "")

        except Exception as e:
            logger.error(f"[SUMMARY_EXTRACTOR] Error extracting summary: {e}")
            # Fallback: use executive summary and key findings
            summary_text = self._generate_fallback_summary(report)

        # Extract key findings from the report
        key_findings = [f.claim for f in report.findings[:3]] if report.findings else []

        # Extract entities from findings and sources
        entities = self._extract_entities(report)

        return AgentSummary(
            agent_id=report.agent_id,
            angle_title=report.angle_title,
            key_findings=key_findings,
            word_count=len(summary_text.split()),
        )

    async def extract_all_summaries(
        self,
        reports: List[ResearchReport]
    ) -> Dict[int, AgentSummary]:
        """
        Extract summaries from all agent reports.

        Args:
            reports: List of all agent reports from Round 1

        Returns:
            Dict mapping agent_id to AgentSummary
        """
        logger.info(f"[SUMMARY_EXTRACTOR] Extracting summaries from {len(reports)} reports")

        summaries = {}
        total_words = 0

        for report in reports:
            try:
                summary = await self.extract_summary(report)
                summaries[report.agent_id] = summary
                total_words += summary.word_count

                logger.info(
                    f"[SUMMARY_EXTRACTOR] Agent {report.agent_id}: "
                    f"{summary.word_count} words, {len(summary.key_findings)} findings"
                )

            except Exception as e:
                logger.error(f"[SUMMARY_EXTRACTOR] Failed for agent {report.agent_id}: {e}")
                # Create minimal summary on failure
                summaries[report.agent_id] = AgentSummary(
                    agent_id=report.agent_id,
                    angle_title=report.angle_title,
                    key_findings=[report.executive_summary[:200]] if report.executive_summary else [],
                    word_count=0,
                )

        # Emit event
        if self.emit_event:
            await self.emit_event({
                "type": "deep_v2_summaries_extracted",
                "summary_count": len(summaries),
                "total_words": total_words,
            })

        logger.info(
            f"[SUMMARY_EXTRACTOR] Extracted {len(summaries)} summaries, "
            f"{total_words} total words"
        )

        return summaries

    def _format_report_for_summarization(self, report: ResearchReport) -> str:
        """Format a research report for summarization."""
        sections = []

        sections.append(f"# {report.title}")
        sections.append(f"\n**Angle**: {report.angle_title}")

        if report.executive_summary:
            sections.append(f"\n## Executive Summary\n{report.executive_summary}")

        if report.findings:
            sections.append("\n## Key Findings")
            for i, finding in enumerate(report.findings[:5], 1):
                sections.append(f"\n### Finding {i}: {finding.claim}")
                if finding.evidence:
                    sections.append(f"**Evidence**: {finding.evidence[:300]}")
                sections.append(f"**Confidence**: {finding.confidence.value}")

        if report.contradictions:
            sections.append("\n## Contradictions")
            for c in report.contradictions[:3]:
                sections.append(f"- {c}")

        if report.novel_insights:
            sections.append("\n## Novel Insights")
            for i in report.novel_insights[:3]:
                sections.append(f"- {i}")

        return "\n".join(sections)

    def _generate_fallback_summary(self, report: ResearchReport) -> str:
        """Generate a fallback summary without LLM."""
        lines = []

        lines.append(f"**Key Findings:**")
        for finding in report.findings[:3]:
            lines.append(f"- {finding.claim[:100]}")

        if report.novel_insights:
            lines.append(f"\n**Notable:** {report.novel_insights[0][:100]}")
        elif report.executive_summary:
            lines.append(f"\n**Notable:** {report.executive_summary[:100]}")

        return "\n".join(lines)

    def _extract_entities(self, report: ResearchReport) -> List[str]:
        """Extract mentioned entities from report."""
        entities = set()

        # Extract from findings
        for finding in report.findings:
            # Look for capitalized phrases (simple entity extraction)
            words = finding.claim.split()
            for i, word in enumerate(words):
                if word[0].isupper() and len(word) > 2:
                    # Check for multi-word entities
                    if i + 1 < len(words) and words[i + 1][0].isupper():
                        entities.add(f"{word} {words[i + 1]}")
                    else:
                        entities.add(word)

        # Extract from sources
        for source in report.sources[:5]:
            # Domain names can be entities
            if source.title:
                entities.add(source.title.split()[0])

        return list(entities)[:10]  # Max 10 entities


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================

def get_summary_extractor(
    model: str = "openai/gpt-4o-mini",
    emit_event: Optional[Callable[[dict], Awaitable[None]]] = None,
) -> SummaryExtractor:
    """Create a new SummaryExtractor instance."""
    return SummaryExtractor(model=model, emit_event=emit_event)
