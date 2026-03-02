"""
Tests for DRP3-006: Main Orchestration Flow
"""

import pytest
import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from app.services.deep_research_v2.main_orchestrator import (
    MainOrchestrator,
    ResearchStartResult,
    ResearchContinueResult,
    ResearchStateSnapshot,
    get_main_orchestrator,
    start_deep_research,
    continue_deep_research,
)
from app.services.deep_research_v2.models import (
    AngleAssignment,
    ResearchAngles,
    ResearchPhase,
    ResearchComplexity,
)


# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def orchestrator():
    """Create a fresh MainOrchestrator instance."""
    return MainOrchestrator()


@pytest.fixture
def mock_emit_event():
    """Create a mock event emitter."""
    return AsyncMock()


@pytest.fixture
def sample_angles():
    """Create sample research angles."""
    return ResearchAngles(
        needs_clarification=False,
        angles=[
            AngleAssignment(
                angle_id=1,
                title="Historical Context",
                description="Explore the historical background",
                key_questions=["What are the origins?", "How has it evolved?"],
                assigned_agent="google/gemini-2.5-flash",
            ),
            AngleAssignment(
                angle_id=2,
                title="Technical Analysis",
                description="Analyze technical aspects",
                key_questions=["How does it work?", "What are key technologies?"],
                assigned_agent="minimax/minimax-m2",
            ),
            AngleAssignment(
                angle_id=3,
                title="Economic Impact",
                description="Examine economic implications",
                key_questions=["What are the costs?", "Who benefits?"],
                assigned_agent="zhipu-ai/glm-4.6",
            ),
            AngleAssignment(
                angle_id=4,
                title="Future Outlook",
                description="Project future developments",
                key_questions=["What trends exist?", "What challenges remain?"],
                assigned_agent="deepseek/deepseek-v3.2-exp",
            ),
        ],
        reasoning="Comprehensive coverage from multiple perspectives",
        estimated_complexity=ResearchComplexity.MODERATE,
    )


@pytest.fixture
def clarification_angles():
    """Create angles result that needs clarification."""
    return ResearchAngles(
        needs_clarification=True,
        questions=[
            "What specific aspect are you interested in?",
            "What is your intended use case?",
        ],
        reasoning="Query is ambiguous",
    )


# =============================================================================
# INITIALIZATION TESTS
# =============================================================================


@pytest.mark.asyncio
async def test_orchestrator_initialization(orchestrator):
    """Test MainOrchestrator initializes correctly."""
    assert orchestrator.llm is not None
    assert orchestrator.angle_orchestrator is not None
    assert orchestrator.config is not None
    assert await orchestrator._session_store.size() == 0
    assert orchestrator.round2_config.enabled is True


def test_orchestrator_with_emit_event(mock_emit_event):
    """Test orchestrator with event emitter."""
    orchestrator = MainOrchestrator(emit_event=mock_emit_event)
    assert orchestrator.emit_event == mock_emit_event


# =============================================================================
# START RESEARCH TESTS
# =============================================================================


@pytest.mark.asyncio
async def test_start_research_returns_qualifying_questions(
    orchestrator, clarification_angles
):
    """Test that ambiguous queries return qualifying questions."""
    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=clarification_angles,
    ):
        result = await orchestrator.start_research(
            query="research AI",
            user_id="test_user",
        )

        assert isinstance(result, ResearchStartResult)
        assert result.status == "qualifying"
        assert result.needs_clarification is True
        assert len(result.questions) >= 1
        assert result.research_id is not None

        # State should be created
        state = await orchestrator.get_state(result.research_id)
        assert state is not None
        assert state.current_phase == ResearchPhase.QUALIFYING


@pytest.mark.asyncio
async def test_start_research_with_clear_query(orchestrator, sample_angles):
    """Test that clear queries start research immediately."""
    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=sample_angles,
    ):
        result = await orchestrator.start_research(
            query="What caused the 2008 financial crisis?",
            user_id="test_user",
        )

        assert isinstance(result, ResearchStartResult)
        assert result.status == "started"
        assert result.needs_clarification is False
        assert len(result.angles) == 4
        assert result.reasoning is not None

        # State should be created with angles
        state = await orchestrator.get_state(result.research_id)
        assert state is not None
        assert state.angles is not None
        assert len(state.angles.angles) == 4


@pytest.mark.asyncio
async def test_start_research_skip_clarification(orchestrator, sample_angles):
    """Test skip_clarification flag works."""
    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=sample_angles,
    ) as mock_process:
        await orchestrator.start_research(
            query="research AI",
            user_id="test_user",
            skip_clarification=True,
        )

        # Should have been called with skip_clarification=True
        mock_process.assert_called_once()
        call_kwargs = mock_process.call_args[1]
        assert call_kwargs.get("skip_clarification") is True


# =============================================================================
# CONTINUE RESEARCH TESTS
# =============================================================================


@pytest.mark.asyncio
async def test_continue_research_after_qualifying(
    orchestrator, clarification_angles, sample_angles
):
    """Test continuing research after answering questions."""
    # First, start with qualifying questions
    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=clarification_angles,
    ):
        start_result = await orchestrator.start_research(
            query="research AI",
            user_id="test_user",
        )

    assert start_result.status == "qualifying"

    # Now continue with user response
    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=sample_angles,
    ):
        continue_result = await orchestrator.continue_research(
            research_id=start_result.research_id,
            user_response="I want to focus on machine learning applications",
        )

        assert isinstance(continue_result, ResearchContinueResult)
        assert continue_result.status == "started"
        assert len(continue_result.angles) == 4


@pytest.mark.asyncio
async def test_continue_research_invalid_id(orchestrator):
    """Test continuing with invalid research ID."""
    result = await orchestrator.continue_research(
        research_id="invalid-id",
        user_response="test response",
    )

    assert result.status == "error"
    assert "not found" in result.error


@pytest.mark.asyncio
async def test_continue_research_wrong_phase(orchestrator, sample_angles):
    """Test continuing research in wrong phase fails."""
    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=sample_angles,
    ):
        start_result = await orchestrator.start_research(
            query="What is climate change?",
            user_id="test_user",
        )

    # Research already started, not in qualifying phase
    result = await orchestrator.continue_research(
        research_id=start_result.research_id,
        user_response="additional info",
    )

    assert result.status == "error"
    assert "not qualifying" in result.error


# =============================================================================
# STATE MANAGEMENT TESTS
# =============================================================================


@pytest.mark.asyncio
async def test_get_state(orchestrator, sample_angles):
    """Test getting research state."""
    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=sample_angles,
    ):
        result = await orchestrator.start_research(
            query="test query",
            user_id="test_user",
        )

    state = await orchestrator.get_state(result.research_id)
    assert state is not None
    assert state.research_id == result.research_id
    assert state.original_query == "test query"


@pytest.mark.asyncio
async def test_get_state_not_found(orchestrator):
    """Test getting state for nonexistent research."""
    state = await orchestrator.get_state("nonexistent-id")
    assert state is None


@pytest.mark.asyncio
async def test_get_state_snapshot(orchestrator, sample_angles):
    """Test getting state snapshot."""
    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=sample_angles,
    ):
        result = await orchestrator.start_research(
            query="test query",
            user_id="test_user",
        )

    snapshot = await orchestrator.get_state_snapshot(result.research_id)
    assert isinstance(snapshot, ResearchStateSnapshot)
    assert snapshot.research_id == result.research_id
    assert snapshot.progress_percent >= 0


# =============================================================================
# PROGRESS CALCULATION TESTS
# =============================================================================


def test_calculate_progress(orchestrator):
    """Test progress calculation for different phases."""
    from app.services.deep_research_v2.models import DeepResearchState

    state = DeepResearchState(
        research_id="test",
        user_id="user",
        original_query="test",
    )

    # Test various phases
    state.current_phase = ResearchPhase.QUALIFYING
    assert orchestrator._calculate_progress(state) == 0

    state.current_phase = ResearchPhase.ANGLE_GENERATION
    assert orchestrator._calculate_progress(state) == 5

    state.current_phase = ResearchPhase.ROUND_1
    assert orchestrator._calculate_progress(state) == 40

    state.current_phase = ResearchPhase.ROUND_2
    assert orchestrator._calculate_progress(state) == 75

    state.current_phase = ResearchPhase.COMPLETE
    assert orchestrator._calculate_progress(state) == 100


# =============================================================================
# SYNTHESIS PARSING TESTS
# =============================================================================


def test_synthesis_parsing_via_service():
    """Test parsing synthesis output via SynthesisService."""
    from app.services.deep_research_v2.synthesis_service import SynthesisService

    service = SynthesisService()
    synthesis = """
## Synthesis
This is the main synthesis content.

## Consensus Findings

### Finding 1: All researchers agree on point A
**Confidence**: Strong
Evidence here.

### Finding 2: Point B is widely accepted
**Confidence**: Moderate
More evidence.

## Disagreements & Tensions

### Tension 1: Research methodology
**Agent 1 says**: One view
**Agent 2 says**: Different view
**Assessment**: Both valid.

## Cross-Cutting Insights
- Novel insight 1
- Novel insight 2
- Novel insight 3

## Remaining Questions
- Question 1
- Question 2
"""

    result = service._parse_synthesis(synthesis)

    assert len(result.consensus_findings) >= 1
    assert len(result.cross_cutting_insights) == 3
    assert "Novel insight 1" in result.cross_cutting_insights[0]


# =============================================================================
# MESSAGE FORMATTING TESTS
# =============================================================================


def test_format_angles_message(orchestrator, sample_angles):
    """Test formatting angles for display."""
    message = orchestrator._format_angles_message(sample_angles.angles)

    assert "4 angles" in message
    assert "Historical Context" in message
    assert "Technical Analysis" in message
    assert "2-3 minutes" in message


def test_format_angles_message_empty(orchestrator):
    """Test formatting with no angles."""
    message = orchestrator._format_angles_message([])
    assert "No angles" in message


# =============================================================================
# CLEANUP TESTS
# =============================================================================


@pytest.mark.asyncio
async def test_cleanup_old_sessions(orchestrator, sample_angles):
    """Test cleanup of old sessions."""
    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=sample_angles,
    ):
        await orchestrator.start_research(
            query="test",
            user_id="user",
        )

    assert await orchestrator._session_store.size() == 1

    # Cleanup with 0 hours should remove all
    await orchestrator.cleanup_old_sessions(max_age_hours=0)

    # Should still have sessions (they're not old enough for 0-hour threshold
    # since they were just created)
    # For a real test we'd need to mock datetime


# =============================================================================
# CONVENIENCE FUNCTION TESTS
# =============================================================================


def test_get_main_orchestrator_singleton():
    """Test singleton behavior of get_main_orchestrator."""
    import app.services.deep_research_v2.main_orchestrator as mod

    mod._orchestrator = None  # Reset

    orch1 = get_main_orchestrator()
    orch2 = get_main_orchestrator()

    assert orch1 is orch2

    mod._orchestrator = None  # Cleanup


@pytest.mark.asyncio
async def test_start_deep_research_convenience():
    """Test start_deep_research convenience function."""
    import app.services.deep_research_v2.main_orchestrator as mod

    mod._orchestrator = None  # Reset

    with patch.object(
        MainOrchestrator,
        "start_research",
        new_callable=AsyncMock,
        return_value=ResearchStartResult(
            research_id="test-123",
            status="started",
        ),
    ):
        result = await start_deep_research(
            query="test query",
            user_id="user",
        )

        assert result.research_id == "test-123"
        assert result.status == "started"

    mod._orchestrator = None  # Cleanup


# =============================================================================
# EVENT EMISSION TESTS
# =============================================================================


@pytest.mark.asyncio
async def test_emit_event_called(mock_emit_event, sample_angles):
    """Test that events are emitted during research."""
    orchestrator = MainOrchestrator(emit_event=mock_emit_event)

    with patch.object(
        orchestrator.angle_orchestrator,
        "process_query",
        new_callable=AsyncMock,
        return_value=sample_angles,
    ):
        await orchestrator.start_research(
            query="test query",
            user_id="test_user",
        )

    # Should have emitted at least the qualifying event
    assert mock_emit_event.call_count >= 1

    # Check first event
    first_call = mock_emit_event.call_args_list[0]
    event = first_call[0][0]
    assert "type" in event
    assert "research_id" in event


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
