"""
Synthesis Service

Combines research findings into a coherent, well-structured report.
Generates report sections based on the research outline and findings.
"""

import logging
from typing import List, Dict, Optional, AsyncGenerator

from app.models.research import (
    ResearchState, ResearchPhase, ReportSection, Finding,
    ResearchEvent, ResearchEventType
)
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)


class SynthesisService:
    """
    Synthesizes research findings into a structured report.

    Process:
    1. Analyze findings across all perspectives
    2. Cross-reference and identify agreements/contradictions
    3. Generate each report section with relevant findings
    4. Create executive summary
    5. Compile final report with proper structure
    """

    def __init__(self, llm_service: LLMService):
        self.llm = llm_service

    async def generate_report(
        self,
        state: ResearchState
    ) -> AsyncGenerator[ResearchEvent, None]:
        """
        Generate the research report section by section.

        Yields ResearchEvent for each section generated.
        """
        logger.info(f"[SYNTHESIS] Generating report with {state.findings_count} findings")

        # Get outline from plan or generate default
        outline = state.plan.outline if state.plan else self._default_outline()

        # Prepare findings by perspective
        findings_by_perspective = self._group_findings_by_perspective(state)

        # Generate each section
        sections = []
        for i, section_title in enumerate(outline):
            section = await self._generate_section(
                section_title=section_title,
                section_index=i,
                state=state,
                findings_by_perspective=findings_by_perspective,
                previous_sections=sections
            )

            if section:
                sections.append(section)
                state.report_sections.append(section)

                yield ResearchEvent(
                    event_type=ResearchEventType.REPORT_SECTION,
                    research_id=state.id,
                    phase=ResearchPhase.WRITING,
                    progress_percent=80 + int((i / len(outline)) * 10),
                    data={
                        "section": {
                            "id": section.id,
                            "title": section.title,
                            "content": section.content[:500] + "..." if len(section.content) > 500 else section.content,
                            "order": section.order
                        }
                    }
                )

        # Compile final report
        final_report = self._compile_report(sections, state)
        state.final_report = final_report

        logger.info(f"[SYNTHESIS] Report complete: {len(sections)} sections, {len(final_report)} chars")

    def _default_outline(self) -> List[str]:
        """Default report outline if none provided."""
        return [
            "Executive Summary",
            "Introduction",
            "Key Findings",
            "Detailed Analysis",
            "Conclusions & Recommendations"
        ]

    def _group_findings_by_perspective(
        self,
        state: ResearchState
    ) -> Dict[str, List[Finding]]:
        """Group findings by their source perspective."""
        grouped: Dict[str, List[Finding]] = {}

        for finding in state.findings.values():
            perspective_id = finding.perspective_id
            if perspective_id not in grouped:
                grouped[perspective_id] = []
            grouped[perspective_id].append(finding)

        return grouped

    async def _generate_section(
        self,
        section_title: str,
        section_index: int,
        state: ResearchState,
        findings_by_perspective: Dict[str, List[Finding]],
        previous_sections: List[ReportSection]
    ) -> Optional[ReportSection]:
        """Generate a single report section."""

        # Determine which findings are most relevant for this section
        relevant_findings = self._select_relevant_findings(
            section_title,
            findings_by_perspective,
            state
        )

        if not relevant_findings and section_index > 1:
            # Skip sections with no relevant findings (except intro sections)
            return None

        # Build prompt for section generation
        prompt = self._build_section_prompt(
            section_title=section_title,
            section_index=section_index,
            relevant_findings=relevant_findings,
            state=state,
            previous_sections=previous_sections
        )

        try:
            response = await self.llm.get_completion(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.4,
                max_tokens=1000
            )

            content = response.get("content", "")

            # Extract finding IDs used
            finding_ids = [f.id for f in relevant_findings]

            return ReportSection(
                title=section_title,
                content=content.strip(),
                order=section_index,
                finding_ids=finding_ids
            )

        except Exception as e:
            logger.error(f"[SYNTHESIS] Failed to generate section '{section_title}': {e}")
            return None

    def _select_relevant_findings(
        self,
        section_title: str,
        findings_by_perspective: Dict[str, List[Finding]],
        state: ResearchState
    ) -> List[Finding]:
        """Select findings most relevant to a section."""
        section_lower = section_title.lower()

        # Special handling for certain section types
        if "executive" in section_lower or "summary" in section_lower:
            # Return highest importance findings across all perspectives
            all_findings = []
            for findings in findings_by_perspective.values():
                all_findings.extend(findings)
            return sorted(all_findings, key=lambda f: f.importance, reverse=True)[:5]

        if "introduction" in section_lower:
            # Return findings that provide context
            all_findings = list(state.findings.values())
            return all_findings[:3]

        if "conclusion" in section_lower or "recommendation" in section_lower:
            # Return high-confidence findings
            all_findings = list(state.findings.values())
            # Access confidence as string since use_enum_values=True
            high_conf = [f for f in all_findings if f.confidence in ["high", "medium"]]
            return sorted(high_conf, key=lambda f: f.importance, reverse=True)[:6]

        # For perspective-specific sections, try to match
        for task in state.subagent_tasks:
            if task.perspective.name.lower() in section_lower:
                return findings_by_perspective.get(task.perspective.id, [])

        # Default: return all findings sorted by importance
        all_findings = list(state.findings.values())
        return sorted(all_findings, key=lambda f: f.importance, reverse=True)[:8]

    def _build_section_prompt(
        self,
        section_title: str,
        section_index: int,
        relevant_findings: List[Finding],
        state: ResearchState,
        previous_sections: List[ReportSection]
    ) -> str:
        """Build the prompt for generating a section."""

        # Format findings
        findings_text = ""
        for i, finding in enumerate(relevant_findings[:10], 1):
            sources = [state.sources.get(sid) for sid in finding.source_ids if sid in state.sources]
            source_refs = ", ".join([s.domain or "unknown" for s in sources if s])
            # Access confidence as string since use_enum_values=True
            confidence = finding.confidence if isinstance(finding.confidence, str) else finding.confidence.value
            findings_text += f"{i}. {finding.content}\n   Sources: {source_refs}\n   Confidence: {confidence}\n\n"

        # Format previous sections for context
        context = ""
        if previous_sections:
            context = "Previous sections covered:\n"
            for s in previous_sections[-2:]:
                context += f"- {s.title}\n"

        # Customize prompt based on section type
        section_lower = section_title.lower()

        if "executive" in section_lower or "summary" in section_lower:
            instructions = """Write a concise executive summary (150-250 words) that:
- Provides key takeaways for busy readers
- Highlights the most important findings
- Gives actionable insights
- Uses professional, clear language"""

        elif "introduction" in section_lower:
            instructions = f"""Write an introduction (150-200 words) that:
- Explains what "{state.original_query}" is about
- Sets the scope of the research
- Previews what the report will cover
- Provides necessary background context"""

        elif "conclusion" in section_lower:
            instructions = """Write conclusions (200-300 words) that:
- Synthesize the main findings
- Identify key patterns and implications
- Provide actionable recommendations
- Suggest areas for further research if applicable"""

        else:
            instructions = f"""Write the "{section_title}" section (250-400 words) that:
- Presents relevant findings clearly
- Synthesizes information from multiple sources
- Identifies patterns and connections
- Provides analysis, not just facts
- Uses subheadings if helpful"""

        return f"""Generate the "{section_title}" section for a research report.

Research Query: "{state.clarified_query or state.original_query}"

{context}

Relevant Findings:
{findings_text if findings_text else "No specific findings for this section. Write based on general context."}

{instructions}

Important:
- Write in professional, objective tone
- Reference sources by domain name in parentheses
- Don't use phrases like "according to the findings" - present information directly
- Use markdown formatting (headers, bullets, bold) where appropriate
- Don't include section title in your response (it will be added automatically)

Write the section content:"""

    def _compile_report(
        self,
        sections: List[ReportSection],
        state: ResearchState
    ) -> str:
        """Compile all sections into final report."""
        report_parts = []

        # Title
        report_parts.append(f"# {state.clarified_query or state.original_query}\n")
        report_parts.append(f"*Research conducted on {state.started_at.strftime('%B %d, %Y')}*\n")
        report_parts.append(f"*{state.sources_count} sources analyzed across {len(state.subagent_tasks)} perspectives*\n\n")
        report_parts.append("---\n\n")

        # Table of Contents
        report_parts.append("## Table of Contents\n\n")
        for i, section in enumerate(sections, 1):
            anchor = section.title.lower().replace(' ', '-').replace('&', 'and')
            report_parts.append(f"{i}. [{section.title}](#{anchor})\n")
        report_parts.append("\n---\n\n")

        # Sections
        for section in sections:
            report_parts.append(f"## {section.title}\n\n")
            report_parts.append(section.content)
            report_parts.append("\n\n")

        # Sources
        report_parts.append("## Sources\n\n")
        seen_domains = set()
        for source in sorted(state.sources.values(), key=lambda s: s.relevance_score, reverse=True):
            if source.domain and source.domain not in seen_domains:
                seen_domains.add(source.domain)
                title_truncated = source.title[:60] if source.title else "Untitled"
                report_parts.append(f"- [{title_truncated}]({source.url}) - {source.domain}\n")

        return "".join(report_parts)
