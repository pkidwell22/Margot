"""Tests for synthesis and citation services"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime

from app.services.deep_research.synthesis import SynthesisService
from app.services.deep_research.citation import CitationAgent
from app.models.research import (
    ResearchState, ResearchPlan, Perspective, PerspectiveType,
    SubagentTask, Finding, Source, SourceType,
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
    finding1 = Finding(
        content="AI agents can improve efficiency by 90%",
        source_ids=["s1"],
        perspective_id="p1",
        confidence="high",
        importance=0.9
    )
    finding1.id = "f1"

    finding2 = Finding(
        content="Major companies like OpenAI and Anthropic lead the field",
        source_ids=["s2"],
        perspective_id="p1",
        confidence="medium",
        importance=0.7
    )
    finding2.id = "f2"

    state.findings["f1"] = finding1
    state.findings["f2"] = finding2

    # Add sources
    source1 = Source(
        type=SourceType.WEB,
        title="AI Agent Research Paper",
        url="https://example.com/paper",
        domain="example.com",
        snippet="Research shows AI agents improve efficiency by 90%"
    )
    source1.id = "s1"

    source2 = Source(
        type=SourceType.WEB,
        title="Industry Analysis",
        url="https://tech.com/analysis",
        domain="tech.com",
        snippet="OpenAI and Anthropic are leading companies"
    )
    source2.id = "s2"

    state.sources["s1"] = source1
    state.sources["s2"] = source2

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

    @pytest.mark.asyncio
    async def test_generate_report_with_sections(self, mock_llm, research_state):
        """Test that sections are generated correctly"""
        mock_llm.get_completion = AsyncMock(side_effect=[
            {"content": "Executive summary content here."},
            {"content": "Key findings content here."},
            {"content": "Conclusions content here."}
        ])

        synthesis = SynthesisService(mock_llm)

        events = []
        async for event in synthesis.generate_report(research_state):
            events.append(event)

        # Should have 3 section events
        assert len(events) == 3
        assert len(research_state.report_sections) == 3

    def test_group_findings_by_perspective(self, mock_llm, research_state):
        """Test finding grouping"""
        synthesis = SynthesisService(mock_llm)

        grouped = synthesis._group_findings_by_perspective(research_state)

        assert "p1" in grouped
        assert len(grouped["p1"]) == 2

    def test_default_outline(self, mock_llm):
        """Test default outline generation"""
        synthesis = SynthesisService(mock_llm)

        outline = synthesis._default_outline()

        assert len(outline) >= 4
        assert "Executive Summary" in outline
        assert "Conclusions" in outline or any("Conclusion" in s for s in outline)

    def test_select_relevant_findings_executive_summary(self, mock_llm, research_state):
        """Test finding selection for executive summary"""
        synthesis = SynthesisService(mock_llm)
        findings_by_perspective = synthesis._group_findings_by_perspective(research_state)

        relevant = synthesis._select_relevant_findings(
            "Executive Summary",
            findings_by_perspective,
            research_state
        )

        # Should return highest importance findings
        assert len(relevant) > 0
        assert relevant[0].importance >= relevant[-1].importance if len(relevant) > 1 else True

    def test_select_relevant_findings_conclusions(self, mock_llm, research_state):
        """Test finding selection for conclusions"""
        synthesis = SynthesisService(mock_llm)
        findings_by_perspective = synthesis._group_findings_by_perspective(research_state)

        relevant = synthesis._select_relevant_findings(
            "Conclusions & Recommendations",
            findings_by_perspective,
            research_state
        )

        # Should return high-confidence findings
        assert len(relevant) > 0

    def test_compile_report(self, mock_llm, research_state):
        """Test report compilation"""
        synthesis = SynthesisService(mock_llm)

        sections = [
            ReportSection(title="Executive Summary", content="Summary content", order=0),
            ReportSection(title="Key Findings", content="Findings content", order=1)
        ]

        report = synthesis._compile_report(sections, research_state)

        assert "# What are AI agents?" in report
        assert "Table of Contents" in report
        assert "Executive Summary" in report
        assert "Sources" in report

    def test_compile_report_includes_sources(self, mock_llm, research_state):
        """Test that compiled report includes sources section"""
        synthesis = SynthesisService(mock_llm)

        sections = [ReportSection(title="Test", content="Test content", order=0)]
        report = synthesis._compile_report(sections, research_state)

        assert "## Sources" in report
        assert "example.com" in report

    @pytest.mark.asyncio
    async def test_generate_section_handles_failure(self, mock_llm, research_state):
        """Test section generation handles LLM failure gracefully"""
        mock_llm.get_completion = AsyncMock(side_effect=Exception("LLM Error"))

        synthesis = SynthesisService(mock_llm)
        findings_by_perspective = synthesis._group_findings_by_perspective(research_state)

        section = await synthesis._generate_section(
            section_title="Test Section",
            section_index=0,
            state=research_state,
            findings_by_perspective=findings_by_perspective,
            previous_sections=[]
        )

        assert section is None


class TestCitationAgent:
    """Tests for CitationAgent"""

    @pytest.mark.asyncio
    async def test_verify_citations(self, mock_llm, research_state):
        """Test citation verification"""
        # Mock claim extraction
        mock_llm.get_completion = AsyncMock(return_value={
            "content": "AI agents improve efficiency by 90%\nOpenAI leads the field"
        })

        agent = CitationAgent(mock_llm, similarity_threshold=0.3)

        # Add a report section
        research_state.report_sections.append(ReportSection(
            title="Findings",
            content="AI agents improve efficiency by 90%. OpenAI leads the field.",
            order=1
        ))

        citations = await agent.verify_citations(research_state)

        assert len(citations) > 0

    @pytest.mark.asyncio
    async def test_extract_claims(self, mock_llm):
        """Test claim extraction"""
        mock_llm.get_completion = AsyncMock(return_value={
            "content": "1. AI agents improve efficiency by 90%\n2. OpenAI leads development"
        })

        agent = CitationAgent(mock_llm)

        claims = await agent._extract_claims("AI agents improve efficiency by 90%. OpenAI leads.")

        assert len(claims) == 2
        assert "90%" in claims[0]

    @pytest.mark.asyncio
    async def test_extract_claims_none(self, mock_llm):
        """Test claim extraction returns empty for no claims"""
        mock_llm.get_completion = AsyncMock(return_value={
            "content": "NONE"
        })

        agent = CitationAgent(mock_llm)

        claims = await agent._extract_claims("This is just introductory text.")

        assert len(claims) == 0

    @pytest.mark.asyncio
    async def test_verify_claim_found(self, mock_llm, research_state):
        """Test claim verification finds matching source"""
        agent = CitationAgent(mock_llm, similarity_threshold=0.3)

        citation = await agent._verify_claim(
            "AI agents improve efficiency by 90%",
            research_state
        )

        assert citation is not None
        assert citation.verified is True
        assert "example.com" in citation.citation_text

    @pytest.mark.asyncio
    async def test_verify_claim_not_found(self, mock_llm, research_state):
        """Test claim verification handles no match"""
        agent = CitationAgent(mock_llm, similarity_threshold=0.9)

        citation = await agent._verify_claim(
            "Completely unrelated claim about quantum computing",
            research_state
        )

        assert citation is not None
        assert citation.verified is False
        assert "Citation needed" in citation.citation_text or "No source found" in citation.source_title

    def test_calculate_similarity(self, mock_llm):
        """Test text similarity calculation"""
        agent = CitationAgent(mock_llm)

        text1 = "AI agents improve efficiency significantly"
        text2 = "AI agents can improve efficiency by 90%"

        similarity = agent._calculate_similarity(text1, text2)

        assert similarity > 0.3  # Should have some overlap

    def test_calculate_similarity_identical(self, mock_llm):
        """Test similarity for identical texts"""
        agent = CitationAgent(mock_llm)

        text = "AI agents improve efficiency"
        similarity = agent._calculate_similarity(text, text)

        assert similarity == 1.0

    def test_calculate_similarity_no_overlap(self, mock_llm):
        """Test similarity for completely different texts"""
        agent = CitationAgent(mock_llm)

        similarity = agent._calculate_similarity(
            "cats dogs pets",
            "quantum physics mathematics"
        )

        assert similarity == 0.0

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
        assert "January" in citation

    def test_format_citation_no_author(self, mock_llm):
        """Test citation formatting without author"""
        agent = CitationAgent(mock_llm)

        source = Source(
            type=SourceType.WEB,
            title="AI Research Paper",
            url="https://example.com/paper",
            domain="example.com"
        )

        citation = agent._format_citation(source)

        assert "AI Research Paper" in citation
        assert "example.com" in citation

    @pytest.mark.asyncio
    async def test_extract_claims_handles_error(self, mock_llm):
        """Test claim extraction handles LLM error"""
        mock_llm.get_completion = AsyncMock(side_effect=Exception("LLM Error"))

        agent = CitationAgent(mock_llm)

        claims = await agent._extract_claims("Some content")

        assert claims == []
