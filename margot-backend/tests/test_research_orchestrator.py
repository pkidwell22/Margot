"""Tests for research orchestrator"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.deep_research.orchestrator import DeepResearchOrchestrator, create_orchestrator
from app.models.research import (
    ResearchRequest, ResearchOptions, ResearchState,
    Perspective, PerspectiveType, SourceType
)


@pytest.fixture
def mock_llm_service():
    llm = MagicMock()
    llm.get_completion = AsyncMock(return_value={"content": "Test response"})
    return llm


@pytest.fixture
def mock_search_service():
    search = MagicMock()
    search.search_web = AsyncMock(return_value={
        "success": True,
        "results": [
            {"title": "Test", "url": "https://test.com", "snippet": "Test snippet"}
        ]
    })
    return search


@pytest.fixture
def mock_perspective():
    return Perspective(
        type=PerspectiveType.INDUSTRY,
        name="Industry Analysis",
        description="Analysis from industry practitioners",
        key_questions=["What companies are leading?"],
        suggested_sources=[SourceType.WEB]
    )


class TestDeepResearchOrchestrator:
    """Tests for orchestrator"""

    @pytest.mark.asyncio
    async def test_research_streams_events(self, mock_llm_service, mock_search_service, mock_perspective):
        """Test that research streams SSE events"""
        # Mock perspective discovery to return quickly
        with patch.object(
            DeepResearchOrchestrator,
            '_maybe_clarify_query',
            new_callable=AsyncMock,
            return_value=None
        ):
            with patch(
                'app.services.deep_research.orchestrator.PerspectiveDiscoveryService'
            ) as mock_pd_class:
                mock_pd_instance = MagicMock()
                mock_pd_instance.discover_perspectives = AsyncMock(return_value=[mock_perspective])
                mock_pd_class.return_value = mock_pd_instance

                orchestrator = DeepResearchOrchestrator(
                    llm_service=mock_llm_service,
                    search_service=mock_search_service
                )

                request = ResearchRequest(
                    query="What are AI agents and how do they work?",
                    user_id="test-user",
                    options=ResearchOptions(max_perspectives=1, max_iterations_per_subagent=1)
                )

                events = []
                async for event in orchestrator.research(request):
                    events.append(event)
                    # Stop after a few events to keep test fast
                    if len(events) > 10:
                        break

                assert len(events) > 0
                assert "event:" in events[0]
                assert "data:" in events[0]

    @pytest.mark.asyncio
    async def test_query_clarification_clear(self, mock_llm_service, mock_search_service):
        """Test query clarification returns None for clear queries"""
        mock_llm_service.get_completion = AsyncMock(return_value={
            "content": "CLEAR"
        })

        orchestrator = DeepResearchOrchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service
        )

        state = ResearchState(user_id="test", original_query="How does CRISPR work?")

        clarified = await orchestrator._maybe_clarify_query(state, "How does CRISPR work?")

        assert clarified is None

    @pytest.mark.asyncio
    async def test_query_clarification_expands(self, mock_llm_service, mock_search_service):
        """Test query clarification expands vague queries"""
        mock_llm_service.get_completion = AsyncMock(return_value={
            "content": "CLARIFY: What are the latest developments in AI agents for enterprise applications?"
        })

        orchestrator = DeepResearchOrchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service
        )

        state = ResearchState(user_id="test", original_query="AI agents")

        clarified = await orchestrator._maybe_clarify_query(state, "AI agents")

        assert clarified is not None
        assert "AI agents" in clarified.lower() or "enterprise" in clarified.lower()

    @pytest.mark.asyncio
    async def test_generate_outline(self, mock_llm_service, mock_search_service, mock_perspective):
        """Test report outline generation"""
        mock_llm_service.get_completion = AsyncMock(return_value={
            "content": "1. Executive Summary\n2. Introduction\n3. Key Findings\n4. Conclusions"
        })

        orchestrator = DeepResearchOrchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service
        )

        outline = await orchestrator._generate_outline(
            "What are AI agents?",
            [mock_perspective]
        )

        assert len(outline) > 0
        assert "Executive Summary" in outline

    @pytest.mark.asyncio
    async def test_generate_outline_fallback(self, mock_llm_service, mock_search_service, mock_perspective):
        """Test outline generation fallback on LLM failure"""
        mock_llm_service.get_completion = AsyncMock(side_effect=Exception("LLM Error"))

        orchestrator = DeepResearchOrchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service
        )

        outline = await orchestrator._generate_outline(
            "What are AI agents?",
            [mock_perspective]
        )

        # Should return default outline
        assert len(outline) > 0
        assert "Executive Summary" in outline

    @pytest.mark.asyncio
    async def test_identify_gaps_low_coverage(self, mock_llm_service, mock_search_service, mock_perspective):
        """Test gap identification for low coverage"""
        from app.models.research import SubagentTask

        orchestrator = DeepResearchOrchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service
        )

        state = ResearchState(user_id="test", original_query="Test query")
        task = SubagentTask(perspective=mock_perspective)
        task.coverage_score = 0.4  # Below 0.6 threshold
        state.subagent_tasks.append(task)

        from app.models.research import ResearchPlan
        state.plan = ResearchPlan(
            original_query="Test",
            perspectives=[mock_perspective],
            outline=["Intro", "Body", "Conclusion"]
        )

        gaps = await orchestrator._identify_gaps(state)

        assert len(gaps) > 0
        assert "Limited coverage" in gaps[0]

    @pytest.mark.asyncio
    async def test_identify_gaps_few_findings(self, mock_llm_service, mock_search_service, mock_perspective):
        """Test gap identification for few findings"""
        orchestrator = DeepResearchOrchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service
        )

        state = ResearchState(user_id="test", original_query="Test query")

        from app.models.research import ResearchPlan
        state.plan = ResearchPlan(
            original_query="Test",
            perspectives=[mock_perspective],
            outline=["Intro"]
        )

        # No findings added
        gaps = await orchestrator._identify_gaps(state)

        assert any("Limited overall findings" in g for g in gaps)

    @pytest.mark.asyncio
    async def test_generate_report(self, mock_llm_service, mock_search_service):
        """Test report generation from findings"""
        mock_llm_service.get_completion = AsyncMock(return_value={
            "content": "# Research Report\n\n## Executive Summary\n\nThis is a test report."
        })

        orchestrator = DeepResearchOrchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service
        )

        state = ResearchState(user_id="test", original_query="Test query")

        # Add some findings
        from app.models.research import Finding, Source
        finding = Finding(
            content="AI agents are improving rapidly",
            source_ids=["src-1"],
            perspective_id="p-1"
        )
        source = Source(
            type=SourceType.WEB,
            title="AI News",
            url="https://example.com/ai"
        )

        state.add_finding(finding)
        state.add_source(source)

        report = await orchestrator._generate_report(state)

        assert "# Research Report" in report
        assert len(report) > 50

    @pytest.mark.asyncio
    async def test_generate_report_no_findings(self, mock_llm_service, mock_search_service):
        """Test report generation with no findings"""
        orchestrator = DeepResearchOrchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service
        )

        state = ResearchState(user_id="test", original_query="Test query")

        report = await orchestrator._generate_report(state)

        assert "No findings were discovered" in report

    def test_memory_integration_initialized(self, mock_llm_service, mock_search_service):
        """Test memory integration is None by default"""
        orchestrator = DeepResearchOrchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            memory_manager=None
        )

        # Memory integration is set per-request, not at init
        assert orchestrator.memory_integration is None


class TestCreateOrchestrator:
    """Tests for factory function"""

    def test_create_orchestrator(self, mock_llm_service, mock_search_service):
        """Test factory function creates orchestrator"""
        orchestrator = create_orchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service
        )

        assert isinstance(orchestrator, DeepResearchOrchestrator)
        assert orchestrator.llm == mock_llm_service
        assert orchestrator.search == mock_search_service

    def test_create_orchestrator_with_memory(self, mock_llm_service, mock_search_service):
        """Test factory function with memory manager"""
        mock_memory = MagicMock()

        orchestrator = create_orchestrator(
            llm_service=mock_llm_service,
            search_service=mock_search_service,
            memory_manager=mock_memory
        )

        assert orchestrator.memory == mock_memory
