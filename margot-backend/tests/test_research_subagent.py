"""Tests for research subagent"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime

from app.services.deep_research.subagent import ResearchSubagent, SubagentResult
from app.models.research import (
    Perspective, PerspectiveType, SourceType,
    SubagentTask, SubagentStatus, FindingConfidence
)


@pytest.fixture
def perspective():
    return Perspective(
        type=PerspectiveType.INDUSTRY,
        name="Industry Analysis",
        description="Analysis from industry practitioners",
        key_questions=[
            "What companies are leading in AI agents?",
            "What are the main challenges?"
        ],
        suggested_sources=[SourceType.WEB]
    )


@pytest.fixture
def subagent_task(perspective):
    return SubagentTask(perspective=perspective)


@pytest.fixture
def mock_llm():
    llm = MagicMock()
    llm.get_completion = AsyncMock(return_value={
        "content": "AI agents query\nEnterprise automation query"
    })
    return llm


@pytest.fixture
def mock_search():
    search = MagicMock()
    search.search_web = AsyncMock(return_value={
        "success": True,
        "results": [
            {"title": "AI Agents Guide", "url": "https://example.com/1", "snippet": "AI agents are..."},
            {"title": "Enterprise AI", "url": "https://example.com/2", "snippet": "Companies use..."}
        ]
    })
    return search


class TestResearchSubagent:
    """Tests for ResearchSubagent"""

    @pytest.mark.asyncio
    async def test_research_basic(self, subagent_task, mock_llm, mock_search):
        """Test basic research execution"""
        # Mock multiple LLM calls
        mock_llm.get_completion = AsyncMock(side_effect=[
            {"content": "AI agents enterprise\nAutomation tools"},  # Query generation
            {"content": "FINDING: AI agents improve efficiency\nSOURCES: [1, 2]\nCONFIDENCE: HIGH\n---"},  # Extraction
            {"content": "ENTITY: OpenAI | TYPE: company"},  # Entity extraction
            {"content": "Q1: ANSWERED\nQ2: PARTIAL\n0.75"}  # Coverage
        ])

        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search,
            max_iterations=1
        )

        result = await subagent.research()

        assert result.success
        assert len(result.sources) > 0
        assert result.task.status == SubagentStatus.COMPLETE

    @pytest.mark.asyncio
    async def test_research_with_event_callback(self, subagent_task, mock_llm, mock_search):
        """Test that events are emitted during research"""
        mock_llm.get_completion = AsyncMock(side_effect=[
            {"content": "Query 1\nQuery 2"},
            {"content": "FINDING: Test finding\nSOURCES: [1]\nCONFIDENCE: MEDIUM\n---"},
            {"content": "ENTITY: Test | TYPE: concept"},
            {"content": "Q1: ANSWERED\nQ2: ANSWERED\n0.9"}
        ])

        events_received = []

        async def capture_event(event):
            events_received.append(event)

        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search,
            max_iterations=1
        )

        await subagent.research(emit_event=capture_event, research_id="test-123")

        # Should have: SUBAGENT_STARTED, SOURCE_FOUND (x2), FACT_EXTRACTED, SUBAGENT_UPDATE, SUBAGENT_COMPLETE
        assert len(events_received) >= 4
        event_types = [e.event_type for e in events_received]
        assert "subagent_started" in event_types
        assert "subagent_complete" in event_types

    @pytest.mark.asyncio
    async def test_research_handles_search_failure(self, subagent_task, mock_llm, mock_search):
        """Test graceful handling of search failures"""
        mock_search.search_web = AsyncMock(return_value={
            "success": False,
            "results": []
        })
        mock_llm.get_completion = AsyncMock(side_effect=[
            {"content": "Query 1"},  # Query generation
            {"content": ""},  # Extraction (no findings)
            {"content": ""},  # Entity extraction
            {"content": "0.0"}  # Coverage
        ])

        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search,
            max_iterations=1
        )

        result = await subagent.research()

        # Should complete without crashing, but with no findings
        assert result.task.status == SubagentStatus.COMPLETE
        assert len(result.sources) == 0

    @pytest.mark.asyncio
    async def test_research_stops_at_coverage_threshold(self, subagent_task, mock_llm, mock_search):
        """Test that research stops when coverage threshold is reached"""
        mock_llm.get_completion = AsyncMock(side_effect=[
            {"content": "Query 1"},
            {"content": "FINDING: Test\nSOURCES: [1]\nCONFIDENCE: HIGH\n---"},
            {"content": "ENTITY: Test | TYPE: concept"},
            {"content": "Q1: ANSWERED\nQ2: ANSWERED\n0.85"}  # Above 0.8 threshold
        ])

        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search,
            max_iterations=5  # Would run 5 iterations if not for coverage
        )

        result = await subagent.research()

        # Should stop after 1 iteration due to high coverage
        assert result.task.iterations == 1
        assert result.coverage_score >= 0.8

    @pytest.mark.asyncio
    async def test_research_error_handling(self, subagent_task, mock_llm, mock_search):
        """Test graceful degradation when LLM fails - subagent completes but with no findings"""
        mock_llm.get_completion = AsyncMock(side_effect=Exception("LLM Error"))

        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search,
            max_iterations=1
        )

        result = await subagent.research()

        # Subagent completes gracefully but without findings
        assert result.task.status == SubagentStatus.COMPLETE
        assert len(result.findings) == 0  # No findings due to LLM failure

    @pytest.mark.asyncio
    async def test_research_catastrophic_error(self, subagent_task, mock_llm, mock_search):
        """Test that catastrophic errors are properly reported"""
        # Simulate a catastrophic error during search execution
        mock_search.search_web = AsyncMock(side_effect=Exception("Network Error"))
        mock_llm.get_completion = AsyncMock(return_value={"content": "Query 1"})

        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search,
            max_iterations=1
        )

        result = await subagent.research()

        # Should complete but with no sources
        assert result.task.status == SubagentStatus.COMPLETE
        assert len(result.sources) == 0

    def test_domain_extraction(self, subagent_task, mock_llm, mock_search):
        """Test URL domain extraction"""
        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search
        )

        assert subagent._extract_domain("https://www.example.com/page") == "example.com"
        assert subagent._extract_domain("https://blog.example.com/post") == "blog.example.com"
        assert subagent._extract_domain("https://example.com") == "example.com"
        assert subagent._extract_domain("invalid-url") == ""

    def test_relevance_scoring(self, subagent_task, mock_llm, mock_search):
        """Test search result relevance scoring"""
        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search
        )

        result = {
            "title": "AI Agents for Enterprise",
            "snippet": "How AI agents improve enterprise automation",
            "url": "https://arxiv.org/paper"
        }

        score = subagent._estimate_relevance(result, "AI agents enterprise")
        assert score > 0.6  # Should be high due to matches + arxiv

    def test_relevance_scoring_edu_domain(self, subagent_task, mock_llm, mock_search):
        """Test relevance boost for educational domains"""
        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search
        )

        result = {
            "title": "Research Paper",
            "snippet": "Academic research",
            "url": "https://stanford.edu/research"
        }

        score = subagent._estimate_relevance(result, "research paper")
        assert score >= 0.65  # Should get edu boost

    def test_parse_findings(self, subagent_task, mock_llm, mock_search):
        """Test finding parsing from LLM response"""
        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search
        )

        from app.models.research import Source
        sources = [
            Source(type=SourceType.WEB, title="Source 1", url="https://example.com/1"),
            Source(type=SourceType.WEB, title="Source 2", url="https://example.com/2")
        ]

        content = """FINDING: AI agents improve efficiency by 50%
SOURCES: [1, 2]
CONFIDENCE: HIGH

---

FINDING: Challenges include data quality
SOURCES: [1]
CONFIDENCE: MEDIUM"""

        findings = subagent._parse_findings(content, sources)

        assert len(findings) == 2
        assert findings[0].confidence == FindingConfidence.HIGH
        assert findings[1].confidence == FindingConfidence.MEDIUM
        assert len(findings[0].source_ids) == 2

    def test_parse_findings_handles_malformed(self, subagent_task, mock_llm, mock_search):
        """Test finding parsing handles malformed responses"""
        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search
        )

        from app.models.research import Source
        sources = [Source(type=SourceType.WEB, title="Source 1", url="https://example.com/1")]

        # Malformed content
        content = """Some random text
FINDING: Valid finding
SOURCES: [1]
CONFIDENCE: LOW
---
Invalid block without FINDING"""

        findings = subagent._parse_findings(content, sources)

        # Should only parse the valid finding
        assert len(findings) == 1
        assert findings[0].confidence == FindingConfidence.LOW

    @pytest.mark.asyncio
    async def test_gap_query_generation(self, subagent_task, mock_llm, mock_search):
        """Test gap query generation for subsequent iterations"""
        mock_llm.get_completion = AsyncMock(return_value={
            "content": "New gap query 1\nNew gap query 2"
        })

        subagent = ResearchSubagent(
            task=subagent_task,
            llm_service=mock_llm,
            search_service=mock_search
        )

        # Simulate some progress
        subagent.queries_executed = ["Previous query 1"]
        subagent.findings = []

        queries = await subagent._generate_gap_queries()

        assert len(queries) > 0
        # New queries should not include previously executed ones
        assert "Previous query 1" not in queries


class TestSubagentResult:
    """Tests for SubagentResult class"""

    def test_success_property_with_findings(self, subagent_task):
        """Test success is True when no error and has findings"""
        from app.models.research import Finding

        findings = [Finding(
            content="Test finding",
            source_ids=["src-1"],
            perspective_id="p-1"
        )]

        result = SubagentResult(
            task=subagent_task,
            sources=[],
            findings=findings,
            entities=[],
            coverage_score=0.5
        )

        assert result.success is True

    def test_success_property_with_error(self, subagent_task):
        """Test success is False when error present"""
        result = SubagentResult(
            task=subagent_task,
            sources=[],
            findings=[],
            entities=[],
            coverage_score=0.0,
            error="Something went wrong"
        )

        assert result.success is False

    def test_success_property_no_findings(self, subagent_task):
        """Test success is False when no findings"""
        result = SubagentResult(
            task=subagent_task,
            sources=[],
            findings=[],
            entities=[],
            coverage_score=0.0
        )

        assert result.success is False
