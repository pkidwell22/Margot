# DRP3-009: Testing & Validation

## Overview

Comprehensive testing suite for Deep Research Part 3, covering unit tests, integration tests, end-to-end tests, and manual validation checklists.

## Motivation

The new architecture has many moving parts:
- Orchestrator with qualifying questions
- Dynamic angle generation
- 4 independent researcher agents
- Round 2 cross-pollination
- Final synthesis

Each component needs thorough testing to ensure reliability.

## Requirements

### 1. Unit Tests

#### 1.1 Orchestrator Tests

```python
# tests/unit/test_deep_research_orchestrator.py

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.deep_research.orchestrator import DeepResearchOrchestrator
from app.services.deep_research.state import ResearchState, ResearchPhase


class TestOrchestrator:
    """Unit tests for DeepResearchOrchestrator."""
    
    @pytest.fixture
    def orchestrator(self):
        """Create orchestrator with mocked dependencies."""
        config = MagicMock()
        config.round_2.enabled = True
        llm_service = AsyncMock()
        agent_factory = MagicMock()
        tool_filter = MagicMock()
        
        return DeepResearchOrchestrator(
            config=config,
            llm_service=llm_service,
            agent_factory=agent_factory,
            tool_filter=tool_filter
        )
    
    # --- Qualifying Questions ---
    
    @pytest.mark.asyncio
    async def test_ambiguous_query_triggers_qualifying(self, orchestrator):
        """Ambiguous queries should trigger qualifying questions."""
        orchestrator.llm.get_completion = AsyncMock(return_value='{"needs_clarification": true, "reason": "Scope unclear"}')
        
        result = await orchestrator.start_research(
            query="research AI",
            user_id="test-user",
            conversation_id="test-conv"
        )
        
        assert result.status == "qualifying"
        assert len(result.questions) >= 2
    
    @pytest.mark.asyncio
    async def test_clear_query_starts_immediately(self, orchestrator):
        """Clear queries should start research immediately."""
        orchestrator.llm.get_completion = AsyncMock(side_effect=[
            '{"needs_clarification": false, "reason": "Clear query"}',
            '{"angles": [{"angle_id": 1, "title": "Test", "description": "Test desc", "key_questions": ["q1"], "suggested_search_types": ["web"]}], "reasoning": "test"}'
        ])
        
        result = await orchestrator.start_research(
            query="What caused the 2008 financial crisis?",
            user_id="test-user",
            conversation_id="test-conv"
        )
        
        assert result.status == "started"
        assert len(result.angles) == 4
    
    @pytest.mark.asyncio
    async def test_continue_research_after_clarification(self, orchestrator):
        """Should handle user response to qualifying questions."""
        # Start with qualifying
        orchestrator.llm.get_completion = AsyncMock(return_value='{"needs_clarification": true, "reason": "test"}')
        result1 = await orchestrator.start_research("research AI", "user", "conv")
        
        # Continue with clarification
        orchestrator.llm.get_completion = AsyncMock(side_effect=[
            '{"needs_more": false}',
            '{"angles": [...], "reasoning": "test"}'
        ])
        result2 = await orchestrator.continue_research(
            result1.research_id,
            "I want to focus on machine learning applications"
        )
        
        assert result2.status in ["qualifying", "started"]
    
    # --- Angle Generation ---
    
    @pytest.mark.asyncio
    async def test_generates_four_angles(self, orchestrator):
        """Should generate exactly 4 research angles."""
        angles_response = {
            "angles": [
                {"angle_id": i, "title": f"Angle {i}", "description": f"Desc {i}", 
                 "key_questions": [f"q{i}"], "suggested_search_types": ["web"]}
                for i in range(1, 5)
            ],
            "reasoning": "Test reasoning"
        }
        orchestrator.llm.get_completion = AsyncMock(side_effect=[
            '{"needs_clarification": false}',
            json.dumps(angles_response)
        ])
        
        result = await orchestrator.start_research("test query", "user", "conv")
        
        assert len(result.angles) == 4
        assert all(a.angle_id in [1, 2, 3, 4] for a in result.angles)
    
    @pytest.mark.asyncio
    async def test_angles_have_different_assigned_agents(self, orchestrator):
        """Each angle should be assigned to a different agent/model."""
        # ... similar setup
        result = await orchestrator.start_research("test query", "user", "conv")
        
        agents = [a.assigned_agent for a in result.angles]
        assert len(set(agents)) == 4  # All different
    
    # --- State Management ---
    
    def test_state_transition_tracking(self, orchestrator):
        """State transitions should be recorded."""
        state = ResearchState(
            research_id="test",
            user_id="user",
            conversation_id="conv",
            original_query="test"
        )
        
        state.transition_to(ResearchPhase.QUALIFYING)
        state.transition_to(ResearchPhase.ANGLES_GENERATED)
        
        assert len(state.phase_history) == 2
        assert state.phase_history[0]["phase"] == "qualifying"
        assert state.phase_history[1]["phase"] == "angles_generated"
    
    def test_error_recording(self, orchestrator):
        """Errors should be recorded with context."""
        state = ResearchState(
            research_id="test",
            user_id="user",
            conversation_id="conv",
            original_query="test"
        )
        
        state.add_error("round_1", "Agent 1 failed", {"agent": 1})
        
        assert len(state.errors) == 1
        assert state.errors[0]["phase"] == "round_1"
        assert state.errors[0]["error"] == "Agent 1 failed"
```

#### 1.2 Researcher Agent Tests

```python
# tests/unit/test_researcher_agent.py

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.deep_research.researcher_agent import ResearcherAgent
from app.services.deep_research.research_methodology import ResearchMethodology


class TestResearcherAgent:
    """Unit tests for ResearcherAgent."""
    
    @pytest.fixture
    def agent(self):
        """Create agent with mocked dependencies."""
        return ResearcherAgent(
            agent_id=1,
            model="google/gemini-2.5-flash",
            angle=MagicMock(title="Test Angle", description="Test"),
            tool_filter=MagicMock(),
            llm_service=AsyncMock()
        )
    
    # --- Research Phases ---
    
    @pytest.mark.asyncio
    async def test_executes_all_five_phases(self, agent):
        """Research should execute all 5 phases."""
        agent.llm_service.get_completion = AsyncMock(return_value='{"scope": {...}}')
        
        with patch.object(agent, '_execute_phase') as mock_phase:
            mock_phase.return_value = MagicMock()
            await agent.research()
        
        # Should have called each phase
        phase_names = [call[0][0] for call in mock_phase.call_args_list]
        assert "scope_definition" in phase_names
        assert "broad_discovery" in phase_names
        assert "deep_dive" in phase_names
        assert "verification" in phase_names
        assert "synthesis" in phase_names
    
    @pytest.mark.asyncio
    async def test_minimum_searches_enforced(self, agent):
        """Should enforce minimum 5 searches."""
        # Setup mock that only returns 3 searches
        agent.llm_service.stream_completion_with_tools = AsyncMock()
        # ... configure to only do 3 searches
        
        report = await agent.research()
        
        assert report.searches_performed >= 5
    
    @pytest.mark.asyncio
    async def test_maximum_searches_respected(self, agent):
        """Should not exceed 12 searches."""
        # Setup mock that would do 20 searches
        # ...
        
        report = await agent.research()
        
        assert report.searches_performed <= 12
    
    @pytest.mark.asyncio
    async def test_criticism_search_required(self, agent):
        """At least one criticism/counterargument search required."""
        # ...
        
        report = await agent.research()
        
        # Check search records
        criticism_searches = [
            s for s in agent.search_records
            if s.search_type == "critical"
        ]
        assert len(criticism_searches) >= 1
    
    # --- Source Credibility ---
    
    @pytest.mark.asyncio
    async def test_sources_have_credibility_tiers(self, agent):
        """All sources should have credibility ratings."""
        # ...
        
        report = await agent.research()
        
        for source in report.sources:
            assert source.credibility_tier in [1, 2, 3, 4]
            assert source.credibility_rationale is not None
    
    # --- Report Structure ---
    
    @pytest.mark.asyncio
    async def test_report_has_required_sections(self, agent):
        """Report should have all required sections."""
        # ...
        
        report = await agent.research()
        
        assert report.executive_summary is not None
        assert len(report.key_questions) > 0
        assert len(report.findings) > 0
        assert len(report.sources) > 0
        assert report.word_count >= 500
        assert report.word_count <= 1500
    
    @pytest.mark.asyncio
    async def test_findings_have_confidence_levels(self, agent):
        """Each finding should have confidence level."""
        # ...
        
        report = await agent.research()
        
        for finding in report.findings:
            assert finding.confidence in ["high", "medium", "low"]
```

#### 1.3 Tool Access Tests

```python
# tests/unit/test_tool_access.py

import pytest
from app.services.deep_research.tool_access import ReadOnlyToolFilter, ToolExecutionGuard


class TestReadOnlyToolFilter:
    """Test read-only tool filtering."""
    
    def test_allows_read_tools(self):
        """Should allow read-only tools."""
        filter = ReadOnlyToolFilter()
        
        allowed = filter.filter_tools([
            {"name": "web_search"},
            {"name": "read_file"},
            {"name": "gcloud_run_ga4_report"},
            {"name": "gmail_search_messages"},
        ])
        
        assert len(allowed) == 4
    
    def test_blocks_write_tools(self):
        """Should block write tools."""
        filter = ReadOnlyToolFilter()
        
        allowed = filter.filter_tools([
            {"name": "write_file"},
            {"name": "gmail_send_message"},
            {"name": "gcal_create_event"},
            {"name": "sheets_update_values"},
        ])
        
        assert len(allowed) == 0
    
    def test_mixed_tools(self):
        """Should filter mixed tool lists correctly."""
        filter = ReadOnlyToolFilter()
        
        allowed = filter.filter_tools([
            {"name": "web_search"},  # allowed
            {"name": "write_file"},  # blocked
            {"name": "read_file"},   # allowed
            {"name": "gmail_send_message"},  # blocked
        ])
        
        assert len(allowed) == 2
        assert all(t["name"] in ["web_search", "read_file"] for t in allowed)


class TestToolExecutionGuard:
    """Test runtime tool execution guard."""
    
    def test_allows_safe_execution(self):
        """Should allow safe tool execution."""
        guard = ToolExecutionGuard()
        
        assert guard.can_execute("web_search", {})
        assert guard.can_execute("read_file", {"path": "/test"})
    
    def test_blocks_dangerous_execution(self):
        """Should block dangerous tool execution."""
        guard = ToolExecutionGuard()
        
        assert not guard.can_execute("write_file", {"path": "/test"})
        assert not guard.can_execute("execute_command", {"command": "rm -rf"})
    
    def test_logs_blocked_attempts(self):
        """Should log blocked execution attempts."""
        guard = ToolExecutionGuard()
        
        with patch('logging.warning') as mock_log:
            guard.can_execute("write_file", {"path": "/test"})
            mock_log.assert_called()
```

#### 1.4 Cross-Pollination Tests

```python
# tests/unit/test_cross_pollination.py

import pytest
from app.services.deep_research.cross_pollination import (
    SummaryExtractor, 
    CrossReferencePromptGenerator,
    Round2Executor
)


class TestSummaryExtractor:
    """Test summary extraction from reports."""
    
    def test_extracts_summary_under_limit(self):
        """Summary should be ≤150 words."""
        extractor = SummaryExtractor(max_words=150)
        
        report = MagicMock()
        report.executive_summary = "A " * 200  # 200 words
        report.findings = [MagicMock(claim="test " * 50)]
        
        summary = extractor.extract(report)
        
        assert len(summary.summary.split()) <= 150
    
    def test_includes_key_findings(self):
        """Summary should include key findings."""
        extractor = SummaryExtractor()
        
        report = MagicMock()
        report.findings = [
            MagicMock(claim="Important finding 1", confidence="high"),
            MagicMock(claim="Important finding 2", confidence="high"),
        ]
        
        summary = extractor.extract(report)
        
        assert len(summary.key_findings) >= 2


class TestCrossReferencePromptGenerator:
    """Test prompt generation for Round 2."""
    
    def test_includes_other_agent_summaries(self):
        """Prompt should include summaries from other agents."""
        generator = CrossReferencePromptGenerator()
        
        summaries = {
            2: MagicMock(summary="Agent 2 found X"),
            3: MagicMock(summary="Agent 3 found Y"),
            4: MagicMock(summary="Agent 4 found Z"),
        }
        
        prompt = generator.generate(
            agent_id=1,
            own_report=MagicMock(),
            other_summaries=summaries
        )
        
        assert "Agent 2 found X" in prompt
        assert "Agent 3 found Y" in prompt
        assert "Agent 4 found Z" in prompt
    
    def test_suggests_relevant_searches(self):
        """Prompt should suggest relevant cross-reference searches."""
        generator = CrossReferencePromptGenerator()
        
        # ... setup
        
        prompt = generator.generate(agent_id=1, own_report=report, other_summaries=summaries)
        
        assert "search" in prompt.lower() or "verify" in prompt.lower()


class TestRound2Executor:
    """Test Round 2 execution."""
    
    @pytest.mark.asyncio
    async def test_respects_max_searches(self):
        """Should not exceed max searches per agent."""
        config = MagicMock()
        config.max_searches = 3
        
        executor = Round2Executor(
            extractor=MagicMock(),
            prompt_gen=MagicMock(),
            config=config
        )
        
        results = await executor.execute(agents, reports)
        
        for result in results:
            assert result.searches_performed <= 3
    
    @pytest.mark.asyncio
    async def test_continues_on_agent_failure(self):
        """Should continue if one agent fails."""
        # Agent 2 fails
        agents = [MagicMock() for _ in range(4)]
        agents[1].round_2_research = AsyncMock(side_effect=Exception("Failed"))
        
        results = await executor.execute(agents, reports)
        
        # Should have 3 successful results
        successful = [r for r in results if r.success]
        assert len(successful) == 3
```

#### 1.5 Synthesis Tests

```python
# tests/unit/test_synthesis.py

import pytest
from app.services.deep_research.synthesis_service import SynthesisService


class TestSynthesisService:
    """Test final synthesis generation."""
    
    @pytest.fixture
    def service(self):
        return SynthesisService(
            llm_service=AsyncMock(),
            config=MagicMock()
        )
    
    @pytest.mark.asyncio
    async def test_synthesis_has_all_sections(self, service):
        """Synthesis should have all required sections."""
        # ...
        
        result = await service.generate_synthesis(
            query, clarifications, angles, reports
        )
        
        assert "Executive Summary" in result.synthesis_text
        assert "Consensus" in result.synthesis_text
        assert "Disagreements" in result.synthesis_text
        assert "Cross-Cutting" in result.synthesis_text
        assert "Remaining Questions" in result.synthesis_text
    
    @pytest.mark.asyncio
    async def test_identifies_consensus(self, service):
        """Should identify consensus across reports."""
        # Create reports with overlapping claims
        reports = [
            MagicMock(findings=[MagicMock(claim="Inflation was a key factor")]),
            MagicMock(findings=[MagicMock(claim="Inflation contributed significantly")]),
        ]
        
        analysis = service._analyze_cross_report(reports)
        
        assert len(analysis.consensus_candidates) >= 1
    
    @pytest.mark.asyncio  
    async def test_identifies_conflicts(self, service):
        """Should identify conflicts across reports."""
        # Create reports with conflicting claims
        reports = [
            MagicMock(findings=[MagicMock(claim="Military factors were primary")]),
            MagicMock(findings=[MagicMock(claim="Military factors were not the main cause")]),
        ]
        
        analysis = service._analyze_cross_report(reports)
        
        assert len(analysis.conflicts) >= 1
    
    @pytest.mark.asyncio
    async def test_word_count_in_range(self, service):
        """Synthesis should be 800-1200 words."""
        # ...
        
        result = await service.generate_synthesis(...)
        
        assert 800 <= result.word_count <= 1200
```

### 2. Integration Tests

```python
# tests/integration/test_deep_research_integration.py

import pytest
from app.services.deep_research.orchestrator import DeepResearchOrchestrator


class TestDeepResearchIntegration:
    """Integration tests for full deep research flow."""
    
    @pytest.fixture
    def orchestrator(self, real_llm_service, real_tool_filter):
        """Create orchestrator with real (but sandboxed) services."""
        return DeepResearchOrchestrator(
            config=get_test_config(),
            llm_service=real_llm_service,
            agent_factory=RealAgentFactory(),
            tool_filter=real_tool_filter
        )
    
    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_full_research_flow(self, orchestrator):
        """Test complete research flow from query to synthesis."""
        result = await orchestrator.start_research(
            query="What are the main arguments for and against nuclear energy?",
            user_id="test-user",
            conversation_id="test-conv"
        )
        
        assert result.status == "started"
        
        # Wait for completion (with timeout)
        state = await wait_for_completion(orchestrator, result.research_id, timeout=300)
        
        assert state.current_phase == ResearchPhase.COMPLETE
        assert len(state.final_reports) == 4
        assert state.synthesis is not None
        assert all(r.word_count >= 500 for r in state.final_reports)
    
    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_qualifying_then_research(self, orchestrator):
        """Test qualifying questions followed by research."""
        # Start with ambiguous query
        result1 = await orchestrator.start_research(
            query="research energy",
            user_id="test-user",
            conversation_id="test-conv"
        )
        
        assert result1.status == "qualifying"
        
        # Provide clarification
        result2 = await orchestrator.continue_research(
            result1.research_id,
            "I'm interested in renewable energy adoption in Europe"
        )
        
        assert result2.status == "started"
        
        # Wait for completion
        state = await wait_for_completion(orchestrator, result1.research_id, timeout=300)
        assert state.current_phase == ResearchPhase.COMPLETE
    
    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_round_2_cross_pollination(self, orchestrator):
        """Test that Round 2 adds cross-references."""
        result = await orchestrator.start_research(
            query="Compare different approaches to climate change mitigation",
            user_id="test-user",
            conversation_id="test-conv"
        )
        
        state = await wait_for_completion(orchestrator, result.research_id, timeout=300)
        
        # Check Round 2 executed
        assert state.round_2_start_time is not None
        assert state.round_2_end_time is not None
        
        # Check cross-references exist
        cross_refs = sum(
            len(r.cross_references or []) 
            for r in state.final_reports
        )
        assert cross_refs > 0
    
    @pytest.mark.asyncio
    async def test_handles_agent_failure_gracefully(self, orchestrator):
        """Test graceful handling when one agent fails."""
        # Mock one agent to fail
        with patch_agent_to_fail(agent_id=2):
            result = await orchestrator.start_research(
                query="Test query",
                user_id="test-user",
                conversation_id="test-conv"
            )
            
            state = await wait_for_completion(orchestrator, result.research_id, timeout=300)
        
        # Should still complete with 3 reports
        assert state.current_phase == ResearchPhase.COMPLETE
        assert len([r for r in state.final_reports if r.agent_id != 2]) >= 3
        assert len(state.errors) >= 1
```

### 3. End-to-End Tests

```python
# tests/e2e/test_deep_research_e2e.py

import pytest
import httpx
from typing import AsyncGenerator


class TestDeepResearchE2E:
    """End-to-end tests via API."""
    
    @pytest.fixture
    async def client(self) -> AsyncGenerator[httpx.AsyncClient, None]:
        """Create test client."""
        async with httpx.AsyncClient(
            base_url="http://localhost:8000",
            timeout=300.0
        ) as client:
            yield client
    
    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_api_deep_research_flow(self, client):
        """Test deep research via API."""
        # Start research
        response = await client.post("/api/chat/completions", json={
            "messages": [{"role": "user", "content": "What caused the 2008 financial crisis?"}],
            "user_id": "test-user",
            "conversation_id": "test-conv",
            "use_deep_research": True
        })
        
        assert response.status_code == 200
        
        # Stream events
        events = []
        async for line in response.aiter_lines():
            if line.startswith("data: "):
                event = json.loads(line[6:])
                events.append(event)
                
                if event["type"] == "complete":
                    break
        
        # Verify events
        event_types = [e["type"] for e in events]
        assert "round1_started" in event_types
        assert "round1_complete" in event_types
        assert "round2_started" in event_types
        assert "round2_complete" in event_types
        assert "complete" in event_types
        
        # Verify final report
        complete_event = next(e for e in events if e["type"] == "complete")
        report = complete_event["report"]
        
        assert len(report["reports"]) == 4
        assert report["synthesis"] is not None
    
    @pytest.mark.asyncio
    @pytest.mark.e2e
    async def test_qualifying_questions_via_api(self, client):
        """Test qualifying questions flow via API."""
        # Ambiguous query
        response = await client.post("/api/chat/completions", json={
            "messages": [{"role": "user", "content": "research AI"}],
            "user_id": "test-user",
            "use_deep_research": True
        })
        
        # Should get qualifying response
        data = response.json()
        assert data["type"] == "qualifying"
        assert len(data["questions"]) >= 2
        
        # Respond to questions
        response2 = await client.post("/api/chat/completions", json={
            "messages": [{"role": "user", "content": "I want to focus on AI safety research"}],
            "user_id": "test-user",
            "research_id": data["research_id"],
            "use_deep_research": True
        })
        
        # Should start research
        # ... verify SSE stream
```

### 4. Manual Testing Checklist

```markdown
# Deep Research Part 3 - Manual Testing Checklist

## Pre-Testing Setup
- [ ] Backend running on port 8000
- [ ] Frontend running on port 5173
- [ ] All 4 model APIs accessible (Gemini, MiniMax, GLM, DeepSeek)
- [ ] Web search tool functional

## Test Scenarios

### Scenario 1: Clear Query - Immediate Research
**Query**: "What are the main causes of climate change?"

- [ ] Research starts immediately (no qualifying questions)
- [ ] 4 distinct angles generated
- [ ] All 4 agents start in parallel
- [ ] Progress dashboard shows all 4 columns
- [ ] Each agent shows: angle, status, searches, sources
- [ ] Round 1 completes within 90 seconds
- [ ] Round 2 starts automatically
- [ ] Cross-references appear in reports
- [ ] Synthesis appears below reports
- [ ] Total time < 3 minutes

**Verify Reports**:
- [ ] Each report has 500-1500 words
- [ ] Each report has executive summary
- [ ] Each report has findings with confidence
- [ ] Each report has sources with credibility tiers
- [ ] At least one criticism search per agent

### Scenario 2: Ambiguous Query - Qualifying Questions
**Query**: "research technology"

- [ ] Qualifying questions appear (2-3 questions)
- [ ] Questions are relevant and specific
- [ ] User can respond with clarification
- [ ] Research starts after clarification
- [ ] Angles reflect user's clarification

### Scenario 3: Multi-Turn Qualification
**Query**: "tell me about trends"

- [ ] First round of qualifying questions
- [ ] User response: "business trends"
- [ ] May ask follow-up questions
- [ ] Eventually starts research
- [ ] Angles appropriate for final clarified topic

### Scenario 4: Technical Topic
**Query**: "Compare PostgreSQL vs MongoDB for time-series data"

- [ ] Technical angles generated
- [ ] Reports include technical details
- [ ] Sources include documentation, benchmarks
- [ ] Findings reference specific features
- [ ] Synthesis provides actionable comparison

### Scenario 5: Historical Topic
**Query**: "Analyze the causes of World War I"

- [ ] Historical angles generated (political, economic, military, social)
- [ ] Primary and secondary sources differentiated
- [ ] Multiple perspectives represented
- [ ] Contradictions/debates highlighted
- [ ] Synthesis acknowledges historiographical debates

### Scenario 6: Current Events
**Query**: "What is the current state of AI regulation worldwide?"

- [ ] Recent sources prioritized
- [ ] Multiple geographic perspectives
- [ ] Rapidly-changing nature acknowledged
- [ ] Information gaps noted
- [ ] Sources dated (recency visible)

## Dashboard Verification

### Layout
- [ ] 4-column grid on desktop
- [ ] 2-column on tablet
- [ ] 1-column on mobile
- [ ] Angles overview shows all 4 angles
- [ ] Each column has correct agent name and model

### Reports
- [ ] Expand/collapse works
- [ ] All sections visible when expanded
- [ ] Sources show credibility tier colors
- [ ] Metrics accurate (searches, time, words)
- [ ] Cross-references show connection types

### Synthesis
- [ ] Rendered as markdown
- [ ] All sections present
- [ ] Consensus points cite multiple agents
- [ ] Disagreements fairly presented
- [ ] Cross-cutting insights are novel

## Error Handling

### Scenario: Agent Failure
- [ ] Kill one agent mid-research
- [ ] Other 3 agents complete
- [ ] Error shown but research continues
- [ ] Synthesis notes missing perspective

### Scenario: Timeout
- [ ] Slow network simulation
- [ ] Timeout handled gracefully
- [ ] Partial results shown
- [ ] User informed of issue

### Scenario: No Results
- [ ] Obscure/impossible query
- [ ] Appropriate error message
- [ ] Suggestions for refinement

## Performance

- [ ] Round 1: < 90 seconds
- [ ] Round 2: < 30 seconds
- [ ] Synthesis: < 20 seconds
- [ ] Total: < 3 minutes
- [ ] Memory usage stable
- [ ] No UI freezing

## Date: ___________
## Tester: ___________
## Version: ___________
## Pass/Fail: ___________
## Notes:
```

## Files to Create

### New Files
- `tests/unit/test_deep_research_orchestrator.py`
- `tests/unit/test_researcher_agent.py`
- `tests/unit/test_tool_access.py`
- `tests/unit/test_cross_pollination.py`
- `tests/unit/test_synthesis.py`
- `tests/integration/test_deep_research_integration.py`
- `tests/e2e/test_deep_research_e2e.py`
- `tests/e2e/MANUAL_TEST_CHECKLIST_DRP3.md`
- `tests/conftest.py` (shared fixtures)

## Acceptance Criteria

- [ ] Unit tests: 50+ test cases
- [ ] Unit test coverage: >80%
- [ ] Integration tests: 5+ scenarios
- [ ] E2E tests: 3+ scenarios
- [ ] All tests pass
- [ ] Manual checklist completed
- [ ] No critical bugs found

## Effort Estimate

**2 hours**
- Unit tests: 45 minutes
- Integration tests: 30 minutes
- E2E tests: 20 minutes
- Manual checklist: 15 minutes
- Fixture setup: 10 minutes

## Dependencies

- All DRP3 tickets (001-008) complete

## Rollback Plan

Tests don't require rollback - they validate the system. If tests fail, fix the implementation.
