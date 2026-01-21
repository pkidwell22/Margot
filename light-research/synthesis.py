"""
Light Research V2 - Report Synthesis

Synthesizes research findings into a cohesive final report:
- SynthesisConfig: Configuration for synthesis
- ReportSynthesizer: Merges findings into final report with proper citation handling
"""

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict, List, Optional

try:
    from .models import (
        Citation,
        FinalReport,
        ResearchEvent,
        ResearchPhase,
        ResearchState,
        Source,
        SubtopicFindings,
        create_synthesis_started_event,
        create_research_complete_event,
    )
except ImportError:
    # Direct import for testing
    from models import (
        Citation,
        FinalReport,
        ResearchEvent,
        ResearchPhase,
        ResearchState,
        Source,
        SubtopicFindings,
        create_synthesis_started_event,
        create_research_complete_event,
    )

logger = logging.getLogger(__name__)


@dataclass
class SynthesisConfig:
    """Configuration for report synthesis"""
    # Model settings
    synthesis_model: str = "x-ai/grok-4.1-fast"

    # Output settings
    max_key_findings: int = 7
    max_sections: int = 5
    include_methodology: bool = True
    include_limitations: bool = True

    # LLM settings
    max_tokens: int = 4000
    temperature: float = 0.4


class ReportSynthesizer:
    """
    Synthesizes research findings into a final report.

    Process:
    1. Deduplicate and organize sources
    2. Build global citation index
    3. Format findings with corrected citations
    4. Generate final report using LLM
    """

    SYNTHESIS_PROMPT = """You are a research report writer. Synthesize the following research findings into a comprehensive report.

ORIGINAL QUERY: {query}

RESEARCH FINDINGS:
{formatted_findings}

SOURCES (for citation):
{sources_list}

Write a research report with:
1. Executive Summary (2-3 paragraphs)
2. Key Findings (5-7 bullet points, cite sources with [N])
3. {num_sections} main sections covering the subtopics (use citations)
4. Methodology section (brief)
5. Limitations section (brief)

Respond in this exact JSON format:
{{
    "executive_summary": "Comprehensive summary...",
    "key_findings": [
        "Finding 1 [1]",
        "Finding 2 [2][3]"
    ],
    "sections": [
        {{
            "title": "Section Title",
            "content": "Section content with citations [1]..."
        }}
    ],
    "methodology": "Brief methodology description",
    "limitations": "Brief limitations description"
}}

IMPORTANT:
- Use [N] notation to cite sources
- Ensure all major claims have citations
- Return ONLY the JSON, no other text"""

    def __init__(self, llm_service, config: SynthesisConfig):
        self.llm = llm_service
        self.config = config

    async def synthesize(
        self,
        findings: List[SubtopicFindings],
        query: str,
        state: ResearchState,
        emit_event: Optional[Callable[[ResearchEvent], Awaitable[None]]] = None,
    ) -> FinalReport:
        """
        Synthesize findings into a final report.

        Args:
            findings: List of SubtopicFindings from research
            query: Original research query
            state: Research state for tracking
            emit_event: Optional callback for progress events

        Returns:
            FinalReport with synthesized content
        """
        logger.info(f"[SYNTHESIZER] Starting synthesis for: {query[:50]}...")

        # Emit synthesis started event
        if emit_event:
            await emit_event(create_synthesis_started_event(
                total_sources=state.total_sources,
                total_facts=state.total_facts,
            ))

        state.start_synthesis()

        # Step 1: Build global source index (deduplicated)
        all_sources, url_to_index = self._build_source_index(findings)

        # Step 2: Format findings with corrected citations
        formatted_findings = self._format_findings(findings, url_to_index)

        # Step 3: Generate report using LLM
        report = await self._generate_report(
            query=query,
            formatted_findings=formatted_findings,
            all_sources=all_sources,
            url_to_index=url_to_index,
        )

        # Emit completion event
        if emit_event:
            await emit_event(create_research_complete_event(
                report=report,
                total_sources=len(all_sources),
                total_facts=state.total_facts,
                duration_seconds=state.duration_seconds,
            ))

        logger.info(f"[SYNTHESIZER] Synthesis complete: {len(report.citations)} citations")
        return report

    def _build_source_index(
        self,
        findings: List[SubtopicFindings],
    ) -> tuple[List[Source], Dict[str, int]]:
        """
        Build deduplicated source list and URL-to-index mapping.

        Returns:
            Tuple of (sources list, url_to_index dict)
        """
        seen_urls = set()
        all_sources: List[Source] = []
        url_to_index: Dict[str, int] = {}

        for finding in findings:
            for source in finding.sources:
                if source.url and source.url not in seen_urls:
                    seen_urls.add(source.url)
                    all_sources.append(source)
                    url_to_index[source.url] = len(all_sources)  # 1-indexed

        logger.info(f"[SYNTHESIZER] Built index: {len(all_sources)} unique sources")
        return all_sources, url_to_index

    def _format_findings(
        self,
        findings: List[SubtopicFindings],
        url_to_index: Dict[str, int],
    ) -> str:
        """
        Format findings for synthesis prompt with corrected citation numbers.

        CRITICAL: Replace citations in REVERSE ORDER to avoid [10] corruption
        when replacing [1] (e.g., [10] becoming [50] instead of [15]).
        """
        formatted_parts = []

        for finding in findings:
            if not finding.key_facts and not finding.summary:
                continue

            # Map local source numbers to global
            source_map = {
                i + 1: url_to_index.get(s.url, i + 1)
                for i, s in enumerate(finding.sources)
            }

            # Get content to process
            summary = finding.summary
            analysis = finding.analysis
            facts = list(finding.key_facts)

            # Update citations in text - REVERSE ORDER to avoid [10] corruption when replacing [1]
            # Example: if source_map = {1: 5, 10: 15}
            # Wrong order: [1] -> [5] makes [10] become [50]
            # Correct order: [10] -> [15] first, then [1] -> [5]
            for local, global_idx in sorted(source_map.items(), key=lambda x: x[0], reverse=True):
                summary = summary.replace(f"[{local}]", f"[{global_idx}]")
                analysis = analysis.replace(f"[{local}]", f"[{global_idx}]")
                facts = [f.replace(f"[{local}]", f"[{global_idx}]") for f in facts]

            # Build formatted section
            parts = [f"## {finding.subtopic.title}"]

            if summary:
                parts.append(f"**Summary:** {summary}")

            if facts:
                parts.append("**Key Facts:**")
                for fact in facts:
                    parts.append(f"- {fact}")

            if analysis:
                parts.append(f"**Analysis:** {analysis}")

            formatted_parts.append("\n".join(parts))

        return "\n\n---\n\n".join(formatted_parts)

    def _format_sources_list(self, sources: List[Source]) -> str:
        """Format sources for synthesis prompt"""
        lines = []
        for idx, source in enumerate(sources, 1):
            lines.append(f"[{idx}] {source.title} - {source.domain} ({source.url})")
        return "\n".join(lines)

    async def _generate_report(
        self,
        query: str,
        formatted_findings: str,
        all_sources: List[Source],
        url_to_index: Dict[str, int],
    ) -> FinalReport:
        """Generate final report using LLM"""

        sources_list = self._format_sources_list(all_sources)

        prompt = self.SYNTHESIS_PROMPT.format(
            query=query,
            formatted_findings=formatted_findings,
            sources_list=sources_list,
            num_sections=min(self.config.max_sections, 4),
        )

        messages = [
            {"role": "system", "content": "You are a research report writer. Always respond with valid JSON."},
            {"role": "user", "content": prompt},
        ]

        try:
            response = await self.llm.get_completion(
                messages=messages,
                model=self.config.synthesis_model,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )

            content = response.get("content", "")
            report_data = self._parse_report_response(content)

            # Build citations from sources
            citations = [
                Citation(
                    index=idx + 1,
                    url=source.url,
                    title=source.title,
                    domain=source.domain,
                )
                for idx, source in enumerate(all_sources)
            ]

            return FinalReport(
                query=query,
                executive_summary=report_data.get("executive_summary", ""),
                sections=report_data.get("sections", [])[:self.config.max_sections],
                key_findings=report_data.get("key_findings", [])[:self.config.max_key_findings],
                citations=citations,
                methodology=report_data.get("methodology", "") if self.config.include_methodology else "",
                limitations=report_data.get("limitations", "") if self.config.include_limitations else "",
            )

        except Exception as e:
            logger.error(f"[SYNTHESIZER] Report generation error: {e}")
            # Return minimal report on error
            return FinalReport(
                query=query,
                executive_summary=f"Research on '{query}' gathered {len(all_sources)} sources but synthesis failed: {str(e)}",
                sections=[],
                key_findings=[],
                citations=[
                    Citation(
                        index=idx + 1,
                        url=source.url,
                        title=source.title,
                        domain=source.domain,
                    )
                    for idx, source in enumerate(all_sources)
                ],
            )

    def _parse_report_response(self, content: str) -> Dict[str, Any]:
        """Parse LLM synthesis response"""
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # Try to find JSON in markdown code block
        json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        # Try to find any JSON object
        json_match = re.search(r'\{.*\}', content, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass

        logger.warning("[SYNTHESIZER] Could not parse synthesis response")
        return {
            "executive_summary": content[:500] if content else "",
            "sections": [],
            "key_findings": [],
        }


# Factory function

def create_synthesizer(llm_service, config: SynthesisConfig) -> ReportSynthesizer:
    """Create a ReportSynthesizer instance"""
    return ReportSynthesizer(llm_service, config)
