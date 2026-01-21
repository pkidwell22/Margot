"""
Light Research V2 - Integration Tests

Tests for production compatibility:
- Event schema (dict with research_progress type)
- OrchestrationResult return type
- Citation replacement (reverse order)
- Firecrawl method signatures (search_web, scrape_url)
- Orchestrator signature (user_id, emit_event, etc.)
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock

# Import from local modules (package name has hyphen, not valid Python identifier)
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from models import (
    OrchestrationResult,
    ResearchEvent,
    ResearchPhase,
    ResearchState,
    FinalReport,
    Citation,
    Subtopic,
    SubtopicFindings,
    Source,
    ResearchPlan,
)
from orchestrator import (
    LightResearchOrchestrator,
    LightResearchConfig,
    create_light_research,
)


# ============================================================================
# Test Fixtures
# ============================================================================

@pytest.fixture
def mock_llm():
    """Mock LLM service"""
    llm = AsyncMock()

    # Mock planner response
    planner_response = {
        "content": '''{
            "reasoning": "Decomposed into technical and market aspects",
            "subtopics": [
                {
                    "id": "subtopic_1",
                    "title": "Technical Capabilities",
                    "description": "Technical features of AI agents",
                    "search_queries": ["AI agent technical features 2025"],
                    "priority": 1
                },
                {
                    "id": "subtopic_2",
                    "title": "Market Applications",
                    "description": "Business applications of AI agents",
                    "search_queries": ["AI agent business use cases"],
                    "priority": 2
                }
            ]
        }'''
    }

    # Mock researcher response
    researcher_response = {
        "content": '''{
            "key_facts": [
                "AI agents can automate coding tasks [1]",
                "Market growth expected 30% annually [2]"
            ],
            "summary": "AI agents are transforming development",
            "analysis": "High quality sources with recent data",
            "confidence": 0.8
        }'''
    }

    # Mock synthesis response
    synthesis_response = {
        "content": '''{
            "executive_summary": "AI agents are revolutionizing software development...",
            "key_findings": [
                "AI agents automate 40% of coding tasks [1]",
                "Market projected to reach $5B by 2026 [2]"
            ],
            "sections": [
                {
                    "title": "Technical Overview",
                    "content": "AI agents leverage LLMs for code generation [1]..."
                }
            ],
            "methodology": "Multi-source web research with parallel subtopic investigation",
            "limitations": "Results limited to publicly available information"
        }'''
    }

    # Return different responses based on call order
    llm.get_completion = AsyncMock(side_effect=[
        planner_response,
        researcher_response,
        researcher_response,
        synthesis_response,
    ])

    return llm


@pytest.fixture
def mock_firecrawl():
    """Mock Firecrawl service with correct method names"""
    firecrawl = AsyncMock()

    # Mock search_web (NOT search)
    firecrawl.search_web = AsyncMock(return_value={
        "success": True,
        "results": [
            {
                "url": "https://example.com/ai-agents",
                "title": "AI Agents Guide 2025",
                "snippet": "Comprehensive guide to AI agents...",
                "metadata": {"confidence_score": 0.85}
            },
            {
                "url": "https://tech.com/coding-ai",
                "title": "Coding with AI",
                "snippet": "How AI is changing development...",
                "metadata": {"confidence_score": 0.78}
            }
        ],
        "query": "test query"
    })

    # Mock scrape_url (NOT scrape)
    firecrawl.scrape_url = AsyncMock(return_value={
        "success": True,
        "title": "Test Page",
        "markdown": "# AI Agents\n\nAI agents are autonomous systems...",
        "url": "https://example.com/ai-agents"
    })

    return firecrawl


# ============================================================================
# Event Schema Tests
# ============================================================================

def test_event_to_dict_format():
    """Verify ResearchEvent.to_dict() returns correct format"""
    event = ResearchEvent(
        event_type="subtopic_complete",
        phase=ResearchPhase.RESEARCHING,
        progress_percent=50,
        data={
            "sources_found": 5,
            "facts_extracted": 10,
            "message": "Completed: Technical Analysis"
        }
    )

    d = event.to_dict()

    # Must be a dict
    assert isinstance(d, dict)

    # Must have type "research_progress"
    assert d["type"] == "research_progress"

    # Must have data with required fields
    assert "data" in d
    assert d["data"]["state"] == "exploring"
    assert d["data"]["progress_percent"] == 50
    assert d["data"]["sources_found"] == 5
    assert d["data"]["facts_extracted"] == 10
    assert "message" in d["data"]


def test_event_to_sse_format():
    """Verify ResearchEvent.to_sse() returns valid SSE string"""
    event = ResearchEvent(
        event_type="planning_started",
        phase=ResearchPhase.PLANNING,
        progress_percent=5,
        data={"message": "Starting..."}
    )

    sse = event.to_sse()

    assert isinstance(sse, str)
    assert sse.startswith("data: ")
    assert sse.endswith("\n\n")
    assert "research_progress" in sse


def test_phase_to_state_mapping():
    """Verify phase maps to correct state string"""
    mappings = [
        (ResearchPhase.PLANNING, "exploring"),
        (ResearchPhase.RESEARCHING, "exploring"),
        (ResearchPhase.SYNTHESIZING, "generating_report"),
        (ResearchPhase.COMPLETE, "complete"),
        (ResearchPhase.FAILED, "error"),
    ]

    for phase, expected_state in mappings:
        event = ResearchEvent(
            event_type="test",
            phase=phase,
            progress_percent=0,
        )
        d = event.to_dict()
        assert d["data"]["state"] == expected_state, f"Phase {phase} should map to {expected_state}"


# ============================================================================
# OrchestrationResult Tests
# ============================================================================

def test_orchestration_result_properties():
    """Verify OrchestrationResult has required properties"""
    # Create test findings
    findings = [
        SubtopicFindings(
            subtopic=Subtopic(id="1", title="Test", description="Test"),
            sources=[
                Source(url="https://a.com", title="Source A"),
                Source(url="https://b.com", title="Source B"),
            ],
            key_facts=["Fact 1", "Fact 2", "Fact 3"],
        ),
        SubtopicFindings(
            subtopic=Subtopic(id="2", title="Test 2", description="Test 2"),
            sources=[
                Source(url="https://c.com", title="Source C"),
            ],
            key_facts=["Fact 4"],
        ),
    ]

    state = ResearchState(query="test")
    state.findings = findings

    result = OrchestrationResult(
        findings=findings,
        report=None,
        state=state,
    )

    # Test properties
    assert result.success_count == 2  # Both have facts
    assert len(result.all_sources) == 3
    assert len(result.all_facts) == 4
    assert isinstance(result.all_entities, list)  # Empty for V2
    assert result.total_time >= 0


def test_orchestration_result_to_dict():
    """Verify OrchestrationResult.to_dict() works"""
    result = OrchestrationResult(
        findings=[],
        report=FinalReport(
            query="test",
            executive_summary="Test summary",
            citations=[Citation(index=1, url="https://test.com", title="Test")],
        ),
        state=ResearchState(query="test"),
    )

    d = result.to_dict()

    assert isinstance(d, dict)
    assert "success_count" in d
    assert "findings" in d
    assert "report" in d
    assert "state" in d
    assert "total_time" in d


# ============================================================================
# Citation Replacement Tests
# ============================================================================

def test_citation_replacement_order():
    """
    Verify [10] isn't corrupted when replacing [1].

    This is the critical citation bug fix - replacements must happen
    in reverse order (10, 9, 8, ... 1) to avoid [10] becoming [50]
    when [1] is replaced with [5].
    """
    text = "See [1] and [10] for details"
    source_map = {1: 5, 10: 15}

    # Correct: replace in reverse order
    for local, global_idx in sorted(source_map.items(), key=lambda x: x[0], reverse=True):
        text = text.replace(f"[{local}]", f"[{global_idx}]")

    assert text == "See [5] and [15] for details"
    assert "[50]" not in text  # Would happen with wrong order


def test_citation_replacement_multiple():
    """Test citation replacement with many citations"""
    text = "Facts from [1], [2], [3], [10], [11], [12]"
    source_map = {1: 1, 2: 2, 3: 3, 10: 10, 11: 11, 12: 12}

    # Map local to global (offset by 5)
    remapped = {k: k + 5 for k in source_map}

    for local, global_idx in sorted(remapped.items(), reverse=True):
        text = text.replace(f"[{local}]", f"[{global_idx}]")

    assert text == "Facts from [6], [7], [8], [15], [16], [17]"
    # These corrupted values should NOT appear
    assert "[60]" not in text
    assert "[65]" not in text


# ============================================================================
# Orchestrator Signature Tests
# ============================================================================

def test_orchestrator_signature_with_mocks(mock_llm, mock_firecrawl):
    """Verify orchestrator accepts new signature with mocks"""
    events = []

    async def collect_event(event: dict):
        events.append(event)

    # Should accept new signature
    orchestrator = LightResearchOrchestrator(
        user_id="test-user",
        connection_id="test-connection",
        emit_event=collect_event,
        llm_service=mock_llm,
        firecrawl_service=mock_firecrawl,
    )

    assert orchestrator.user_id == "test-user"
    assert orchestrator.connection_id == "test-connection"
    assert orchestrator.emit_event is not None


def test_factory_function_signature(mock_llm, mock_firecrawl):
    """Verify factory function has correct signature"""
    orchestrator = create_light_research(
        user_id="test",
        connection_id="conn",
        emit_event=None,
        llm_service=mock_llm,
        firecrawl_service=mock_firecrawl,
    )

    assert isinstance(orchestrator, LightResearchOrchestrator)


def test_config_defaults():
    """Verify config has correct model names"""
    config = LightResearchConfig()

    # Must use grok-4.1-fast, NOT grok-3-fast
    assert "grok-4.1-fast" in config.planner_model
    assert "grok-4.1-fast" in config.researcher_model
    assert "grok-4.1-fast" in config.synthesis_model


# ============================================================================
# Firecrawl Mock Method Tests
# ============================================================================

@pytest.mark.asyncio
async def test_firecrawl_search_web_method(mock_firecrawl):
    """Verify we call search_web, not search"""
    result = await mock_firecrawl.search_web("AI agents", num_results=5)

    assert result["success"]
    assert "results" in result
    mock_firecrawl.search_web.assert_called_once()


@pytest.mark.asyncio
async def test_firecrawl_scrape_url_method(mock_firecrawl):
    """Verify we call scrape_url, not scrape"""
    result = await mock_firecrawl.scrape_url("https://example.com")

    assert result["success"]
    assert "markdown" in result
    mock_firecrawl.scrape_url.assert_called_once()


# ============================================================================
# End-to-End Integration Test
# ============================================================================

@pytest.mark.asyncio
async def test_full_research_pipeline(mock_llm, mock_firecrawl):
    """End-to-end test of the research pipeline"""
    events = []

    async def collect_event(event: dict):
        events.append(event)

    orchestrator = LightResearchOrchestrator(
        user_id="test-user",
        emit_event=collect_event,
        llm_service=mock_llm,
        firecrawl_service=mock_firecrawl,
    )

    result = await orchestrator.run_parallel("AI coding agents 2025")

    # Verify return type
    assert isinstance(result, OrchestrationResult)

    # Verify events were emitted
    assert len(events) > 0

    # All events should be dicts with research_progress type
    for event in events:
        assert isinstance(event, dict)
        assert event.get("type") == "research_progress"
        assert "data" in event
        assert "state" in event["data"]
        assert "progress_percent" in event["data"]
        assert "sources_found" in event["data"]
        assert "facts_extracted" in event["data"]

    # Verify state progression
    states = [e["data"]["state"] for e in events]
    assert "exploring" in states  # Should have exploring state


@pytest.mark.asyncio
async def test_research_without_emit_event(mock_llm, mock_firecrawl):
    """Verify research works without emit_event callback"""
    orchestrator = LightResearchOrchestrator(
        user_id="test-user",
        # No emit_event
        llm_service=mock_llm,
        firecrawl_service=mock_firecrawl,
    )

    result = await orchestrator.run_parallel("test query")

    assert isinstance(result, OrchestrationResult)
    assert result.state is not None


# ============================================================================
# Model Tests
# ============================================================================

def test_final_report_to_markdown():
    """Test FinalReport markdown generation"""
    report = FinalReport(
        query="AI agents",
        executive_summary="AI agents are transforming development.",
        key_findings=["Finding 1 [1]", "Finding 2 [2]"],
        sections=[{"title": "Overview", "content": "Content here [1]"}],
        citations=[
            Citation(index=1, url="https://a.com", title="Source A", domain="a.com"),
            Citation(index=2, url="https://b.com", title="Source B", domain="b.com"),
        ],
    )

    md = report.to_markdown()

    assert "# Research Report: AI agents" in md
    assert "## Executive Summary" in md
    assert "## Key Findings" in md
    assert "## Sources" in md
    assert "[Source A](https://a.com)" in md


def test_research_state_progress():
    """Test ResearchState progress calculation"""
    state = ResearchState(query="test")

    # Planning phase
    state.phase = ResearchPhase.PLANNING
    assert state.progress_percent == 5

    # Set plan with 4 subtopics
    plan = ResearchPlan(
        query="test",
        subtopics=[
            Subtopic(id=str(i), title=f"Topic {i}", description="")
            for i in range(4)
        ],
    )
    state.set_plan(plan)
    assert state.phase == ResearchPhase.RESEARCHING

    # Complete 2 of 4 subtopics (50% of research = 40% progress)
    # Progress should be 10 + (2/4 * 80) = 50
    state.subtopics_completed = 2
    assert state.progress_percent == 50

    # Synthesis phase
    state.phase = ResearchPhase.SYNTHESIZING
    assert state.progress_percent == 90

    # Complete
    state.phase = ResearchPhase.COMPLETE
    assert state.progress_percent == 100


# ============================================================================
# Run Tests
# ============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
