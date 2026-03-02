"""
Integration Tests for Deep Research V2 - Orchestration Flow

Tests the full orchestration flow with mocked LLM responses,
verifying that components integrate correctly.
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.deep_research_v2.main_orchestrator import (
    MainOrchestrator,
    ResearchStartResult,
    get_main_orchestrator,
)
from app.services.deep_research_v2.models import (
    AngleAssignment,
    ResearchAngles,
    ResearchPhase,
    ResearchComplexity,
    ResearchReport,
    Finding,
    ConfidenceLevel,
)
from app.services.deep_research_v2.synthesis_service import SynthesisService


# =============================================================================
# MOCK RESPONSES
# =============================================================================

MOCK_ANGLES = ResearchAngles(
    needs_clarification=False,
    angles=[
        AngleAssignment(
            angle_id=1,
            title="Historical Development",
            description="Explore the historical origins and evolution of the topic",
            key_questions=["What are the origins?", "How has it evolved?"],
            assigned_agent="google/gemini-2.5-flash",
        ),
        AngleAssignment(
            angle_id=2,
            title="Technical Analysis",
            description="Analyze the technical aspects and mechanisms",
            key_questions=["How does it work?", "What technology is involved?"],
            assigned_agent="minimax/minimax-m2",
        ),
        AngleAssignment(
            angle_id=3,
            title="Economic Factors",
            description="Examine economic implications and market dynamics",
            key_questions=["What are the costs?", "Who are the key players?"],
            assigned_agent="zhipu-ai/glm-4.6",
        ),
        AngleAssignment(
            angle_id=4,
            title="Future Projections",
            description="Analyze trends and predict future developments",
            key_questions=["What trends exist?", "What challenges remain?"],
            assigned_agent="deepseek/deepseek-v3.2-exp",
        ),
    ],
    reasoning="Comprehensive multi-perspective analysis",
    estimated_complexity=ResearchComplexity.MODERATE,
)


MOCK_CLARIFICATION = ResearchAngles(
    needs_clarification=True,
    questions=[
        "What specific aspect of AI are you most interested in?",
        "Are you looking at consumer or enterprise applications?",
    ],
    reasoning="Query is too broad",
)


def create_mock_report(agent_id: int, title: str) -> ResearchReport:
    """Create a mock research report for testing."""
    return ResearchReport(
        agent_id=agent_id,
        agent_model=f"model_{agent_id}",
        angle_title=title,
        angle_description=f"Description for {title}",
        title=f"Report on {title}",
        executive_summary=f"This report examines {title}...",
        key_questions=[f"Key question about {title}?"],
        findings=[
            Finding(
                claim=f"Key finding about {title}",
                evidence="Evidence from reliable sources",
                confidence=ConfidenceLevel.HIGH,
                implications="Significant implications",
                supporting_sources=["https://example.com/source1"],
            ),
        ],
        contradictions=[],
        information_gaps=[],
        novel_insights=[f"Novel insight about {title}"],
        sources=[],
        word_count=700,
        searches_performed=6,
        criticism_search_completed=True,
        execution_time_seconds=30.0,
    )


# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def mock_emit_event():
    """Create a mock event emitter that collects events."""
    events = []

    async def emit(event):
        events.append(event)

    emit.events = events
    return emit


@pytest.fixture
def orchestrator_with_mocks(mock_emit_event):
    """Create orchestrator with mocked angle orchestrator."""
    orchestrator = MainOrchestrator(emit_event=mock_emit_event)
    return orchestrator


# =============================================================================
# INTEGRATION TESTS - START FLOW
# =============================================================================


class TestOrchestratorStartFlow:
    """Test the start research flow."""

    @pytest.mark.asyncio
    async def test_start_with_clear_query(self, orchestrator_with_mocks):
        """Clear query should start research immediately."""
        with patch.object(
            orchestrator_with_mocks.angle_orchestrator,
            "process_query",
            new_callable=AsyncMock,
            return_value=MOCK_ANGLES,
        ):
            result = await orchestrator_with_mocks.start_research(
                query="What caused the 2008 financial crisis?",
                user_id="test_user",
            )

            assert result.status == "started"
            assert len(result.angles) == 4
            assert result.research_id is not None

            # Verify state was created
            state = await orchestrator_with_mocks.get_state(result.research_id)
            assert state is not None
            assert state.original_query == "What caused the 2008 financial crisis?"

    @pytest.mark.asyncio
    async def test_start_with_ambiguous_query(self, orchestrator_with_mocks):
        """Ambiguous query should return clarification questions."""
        with patch.object(
            orchestrator_with_mocks.angle_orchestrator,
            "process_query",
            new_callable=AsyncMock,
            return_value=MOCK_CLARIFICATION,
        ):
            result = await orchestrator_with_mocks.start_research(
                query="tell me about AI",
                user_id="test_user",
            )

            assert result.status == "qualifying"
            assert result.needs_clarification is True
            assert len(result.questions) == 2

            # State should be in qualifying phase
            state = await orchestrator_with_mocks.get_state(result.research_id)
            assert state.current_phase == ResearchPhase.QUALIFYING


class TestOrchestratorContinueFlow:
    """Test the continue research flow after clarification."""

    @pytest.mark.asyncio
    async def test_continue_after_clarification(self, orchestrator_with_mocks):
        """Should continue with research after user answers questions."""
        # Start with ambiguous query
        with patch.object(
            orchestrator_with_mocks.angle_orchestrator,
            "process_query",
            new_callable=AsyncMock,
            return_value=MOCK_CLARIFICATION,
        ):
            start_result = await orchestrator_with_mocks.start_research(
                query="tell me about AI",
                user_id="test_user",
            )

        # Now continue with user response
        with patch.object(
            orchestrator_with_mocks.angle_orchestrator,
            "process_query",
            new_callable=AsyncMock,
            return_value=MOCK_ANGLES,
        ):
            continue_result = await orchestrator_with_mocks.continue_research(
                research_id=start_result.research_id,
                user_response="I'm interested in generative AI for content creation",
            )

            assert continue_result.status == "started"
            assert len(continue_result.angles) == 4


class TestEventEmission:
    """Test SSE event emission during research."""

    @pytest.mark.asyncio
    async def test_events_emitted_on_start(self, mock_emit_event):
        """Events should be emitted during research start."""
        orchestrator = MainOrchestrator(emit_event=mock_emit_event)

        with patch.object(
            orchestrator.angle_orchestrator,
            "process_query",
            new_callable=AsyncMock,
            return_value=MOCK_ANGLES,
        ):
            await orchestrator.start_research(
                query="Test query",
                user_id="test_user",
            )

        # Should have at least the qualifying event
        assert len(mock_emit_event.events) >= 1

        # First event should be qualifying start
        first_event = mock_emit_event.events[0]
        assert "type" in first_event
        assert "research_id" in first_event


class TestStateManagement:
    """Test research state management."""

    @pytest.mark.asyncio
    async def test_state_snapshot(self, orchestrator_with_mocks):
        """Should return proper state snapshot."""
        with patch.object(
            orchestrator_with_mocks.angle_orchestrator,
            "process_query",
            new_callable=AsyncMock,
            return_value=MOCK_ANGLES,
        ):
            result = await orchestrator_with_mocks.start_research(
                query="Test query",
                user_id="test_user",
            )

        snapshot = await orchestrator_with_mocks.get_state_snapshot(result.research_id)

        assert snapshot is not None
        assert snapshot.research_id == result.research_id
        assert snapshot.progress_percent >= 0

    @pytest.mark.asyncio
    async def test_multiple_concurrent_research(self, orchestrator_with_mocks):
        """Should handle multiple concurrent research sessions."""
        with patch.object(
            orchestrator_with_mocks.angle_orchestrator,
            "process_query",
            new_callable=AsyncMock,
            return_value=MOCK_ANGLES,
        ):
            result1 = await orchestrator_with_mocks.start_research(
                query="Query 1",
                user_id="user1",
            )
            result2 = await orchestrator_with_mocks.start_research(
                query="Query 2",
                user_id="user2",
            )

        assert result1.research_id != result2.research_id
        assert await orchestrator_with_mocks._session_store.size() == 2


# =============================================================================
# INTEGRATION TESTS - SYNTHESIS SERVICE
# =============================================================================


class TestSynthesisServiceIntegration:
    """Test synthesis service integration."""

    def test_cross_report_analysis(self):
        """Test cross-report analysis with multiple reports."""
        service = SynthesisService()

        reports = [
            create_mock_report(1, "Historical Context"),
            create_mock_report(2, "Technical Analysis"),
            create_mock_report(3, "Economic Impact"),
            create_mock_report(4, "Future Outlook"),
        ]

        analysis = service._analyze_cross_report(reports)

        # CrossReportAnalysis model has these attributes
        assert hasattr(analysis, "consensus_candidates")
        assert hasattr(analysis, "conflicts")
        assert hasattr(analysis, "total_claims")

    @pytest.mark.asyncio
    async def test_synthesis_generation_mocked(self):
        """Test synthesis generation with mocked LLM."""
        mock_llm_response = """## Comprehensive Synthesis

This synthesis combines findings from all four research perspectives.

## Consensus Findings

### Finding 1: Broad agreement on key point
**Confidence**: Strong
All researchers found supporting evidence.

## Cross-Cutting Insights
- Novel insight from combined analysis
- Pattern identified across perspectives

## Remaining Questions
- What are the long-term implications?
"""

        service = SynthesisService()

        async def _mock_stream_completion(*args, **kwargs):
            del args, kwargs
            yield mock_llm_response

        with patch.object(
            service.llm,
            "stream_completion",
            side_effect=_mock_stream_completion,
        ):
            angles = MOCK_ANGLES.angles
            reports = [
                create_mock_report(i + 1, angle.title) for i, angle in enumerate(angles)
            ]

            result = await service.generate_synthesis(
                original_query="Test query",
                angles=angles,
                reports=reports,
            )

            assert result is not None
            assert result.synthesis_text is not None
            assert len(result.cross_cutting_insights) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
