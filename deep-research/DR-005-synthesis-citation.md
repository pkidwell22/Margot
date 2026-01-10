# DR-005: Synthesis & Citation Agent

## Overview

Implement the synthesis service that combines findings into a coherent report, and the citation agent that verifies all claims are properly sourced. This is what transforms raw research into professional output.

## Estimated Time: 1.5 hours

## Dependencies
- DR-001: Research State Machine & Models
- DR-004: Parallel Orchestration (for ResearchState)

## Key Insight from Stanford STORM

> "The writing stage generates the full-length article with citations based on the outline 
> generated in the pre-writing stage and the information collected in the simulated 
> conversation. We use a data structure similar to a 'reference collection' of URLs to 
> citations, which is then used by a 'writer' with access to the reference during writing."

## Files to Create

### 1. `app/services/deep_research/synthesis.py`

```python
"""
Synthesis Service

Combines research findings into a coherent, well-structured report.
Generates report sections based on the research outline and findings.
"""

import logging
from typing import List, Dict, Any, AsyncGenerator, Optional
from datetime import datetime

from app.models.research import (
    ResearchState, ResearchPhase, ReportSection, Finding,
    Source, ResearchEvent, ResearchEventType, Perspective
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
        grouped = {}
        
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
            high_conf = [f for f in all_findings if f.confidence.value in ["high", "medium"]]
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
            findings_text += f"{i}. {finding.content}\n   Sources: {source_refs}\n   Confidence: {finding.confidence.value}\n\n"
        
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
            report_parts.append(f"{i}. [{section.title}](#{section.title.lower().replace(' ', '-')})\n")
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
                report_parts.append(f"- [{source.title[:60]}]({source.url}) - {source.domain}\n")
        
        return "".join(report_parts)
```

### 2. `app/services/deep_research/citation.py`

```python
"""
Citation Agent

Verifies that all claims in the report are properly sourced.
Extracts claims, matches them to sources, and formats citations.
"""

import logging
from typing import List, Dict, Optional
import re

from app.models.research import (
    ResearchState, Citation, Source, Finding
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
                    line = re.sub(r'^[\d\.\)\-\*\•]+\s*', '', line)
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


# ============================================================================
# ENHANCED CITATION WITH EMBEDDINGS (OPTIONAL)
# ============================================================================

class EmbeddingCitationAgent(CitationAgent):
    """
    Citation agent that uses embeddings for better semantic matching.
    
    Requires embedding service to be configured.
    """
    
    def __init__(
        self,
        llm_service: LLMService,
        embedding_service: Optional['EmbeddingService'] = None,
        similarity_threshold: float = 0.7
    ):
        super().__init__(llm_service, similarity_threshold)
        self.embeddings = embedding_service
    
    async def _calculate_similarity_embedding(
        self,
        text1: str,
        text2: str
    ) -> float:
        """Calculate similarity using embeddings."""
        if not self.embeddings:
            return self._calculate_similarity(text1, text2)
        
        try:
            # Get embeddings
            emb1 = await self.embeddings.embed(text1)
            emb2 = await self.embeddings.embed(text2)
            
            # Cosine similarity
            import numpy as np
            dot_product = np.dot(emb1, emb2)
            norm1 = np.linalg.norm(emb1)
            norm2 = np.linalg.norm(emb2)
            
            return float(dot_product / (norm1 * norm2))
            
        except Exception as e:
            logger.warning(f"[CITATION] Embedding similarity failed: {e}")
            return self._calculate_similarity(text1, text2)
```

## Testing

```python
"""Tests for synthesis and citation services"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime

from app.services.deep_research.synthesis import SynthesisService
from app.services.deep_research.citation import CitationAgent
from app.models.research import (
    ResearchState, ResearchPlan, Perspective, PerspectiveType,
    SubagentTask, Finding, Source, SourceType, FindingConfidence,
    ReportSection
)


@pytest.fixture
def mock_llm():
    llm = MagicMock()
    llm.get_completion = AsyncMock(return_value={
        "content": "This is generated content for the section."
    })
    return llm


@pytest.fixture
def research_state():
    state = ResearchState(
        user_id="test-user",
        original_query="What are AI agents?"
    )
    
    # Add some findings
    state.add_finding(Finding(
        id="f1",
        content="AI agents can improve efficiency by 90%",
        source_ids=["s1"],
        perspective_id="p1",
        confidence=FindingConfidence.HIGH,
        importance=0.9
    ))
    
    state.add_finding(Finding(
        id="f2",
        content="Major companies like OpenAI and Anthropic lead the field",
        source_ids=["s2"],
        perspective_id="p1",
        confidence=FindingConfidence.MEDIUM,
        importance=0.7
    ))
    
    # Add sources
    state.add_source(Source(
        id="s1",
        type=SourceType.WEB,
        title="AI Agent Research Paper",
        url="https://example.com/paper",
        domain="example.com",
        snippet="Research shows AI agents improve efficiency by 90%"
    ))
    
    state.add_source(Source(
        id="s2",
        type=SourceType.WEB,
        title="Industry Analysis",
        url="https://tech.com/analysis",
        domain="tech.com",
        snippet="OpenAI and Anthropic are leading companies"
    ))
    
    # Add plan
    state.plan = ResearchPlan(
        original_query="What are AI agents?",
        perspectives=[],
        outline=["Executive Summary", "Key Findings", "Conclusions"]
    )
    
    return state


class TestSynthesisService:
    """Tests for SynthesisService"""
    
    @pytest.mark.asyncio
    async def test_generate_report(self, mock_llm, research_state):
        """Test report generation"""
        synthesis = SynthesisService(mock_llm)
        
        events = []
        async for event in synthesis.generate_report(research_state):
            events.append(event)
        
        assert len(events) > 0
        assert research_state.final_report is not None
        assert "Executive Summary" in research_state.final_report
    
    def test_group_findings_by_perspective(self, mock_llm, research_state):
        """Test finding grouping"""
        synthesis = SynthesisService(mock_llm)
        
        grouped = synthesis._group_findings_by_perspective(research_state)
        
        assert "p1" in grouped
        assert len(grouped["p1"]) == 2


class TestCitationAgent:
    """Tests for CitationAgent"""
    
    @pytest.mark.asyncio
    async def test_verify_citations(self, mock_llm, research_state):
        """Test citation verification"""
        # Mock claim extraction
        mock_llm.get_completion = AsyncMock(return_value={
            "content": "AI agents improve efficiency by 90%\nOpenAI leads the field"
        })
        
        agent = CitationAgent(mock_llm, similarity_threshold=0.5)
        
        # Add a report section
        research_state.report_sections.append(ReportSection(
            title="Findings",
            content="AI agents improve efficiency by 90%. OpenAI leads the field.",
            order=1
        ))
        
        citations = await agent.verify_citations(research_state)
        
        assert len(citations) > 0
    
    def test_calculate_similarity(self, mock_llm):
        """Test text similarity calculation"""
        agent = CitationAgent(mock_llm)
        
        text1 = "AI agents improve efficiency significantly"
        text2 = "AI agents can improve efficiency by 90%"
        
        similarity = agent._calculate_similarity(text1, text2)
        
        assert similarity > 0.3  # Should have some overlap
    
    def test_format_citation(self, mock_llm):
        """Test citation formatting"""
        agent = CitationAgent(mock_llm)
        
        source = Source(
            type=SourceType.WEB,
            title="AI Research Paper",
            url="https://example.com/paper",
            domain="example.com",
            author="John Smith",
            publish_date=datetime(2025, 1, 15)
        )
        
        citation = agent._format_citation(source)
        
        assert "John Smith" in citation
        assert "AI Research Paper" in citation
        assert "example.com" in citation
```

## Acceptance Criteria

- [ ] SynthesisService generates coherent report sections
- [ ] Findings are properly selected for each section type
- [ ] Report includes table of contents and source list
- [ ] CitationAgent extracts claims from report
- [ ] Claims are matched to sources with similarity scoring
- [ ] Citations are properly formatted
- [ ] Unverified claims are flagged
- [ ] SSE events emitted for each section
- [ ] Final report compiled with proper markdown
- [ ] All tests pass

## Notes

- The synthesis is the most visible output - quality matters
- Section-specific prompts produce better results
- Simple word overlap similarity works for MVP; upgrade to embeddings for production
- Citation verification is about trust - users need to know claims are sourced
- The final report format should be easily exportable (markdown is perfect)
