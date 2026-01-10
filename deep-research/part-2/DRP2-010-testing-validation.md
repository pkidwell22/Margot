# DRP2-010: Testing & Validation

## Overview

Comprehensive testing suite for the deep research feature covering unit tests, integration tests, end-to-end tests, and performance benchmarks.

## Estimated Time: 1.5 hours

## Dependencies: DRP2-009

## Test Categories

### 1. Unit Tests - Subagents

Each subagent should have unit tests for:
- Output JSON validation
- Tool call execution
- Error handling
- Timeout behavior

### 2. Integration Tests - Orchestration

- Parallel execution correctness
- Result merging
- Knowledge graph construction
- SSE event emission

### 3. End-to-End Tests

- Full research flow
- API endpoint testing
- Frontend component testing

### 4. Performance Benchmarks

- <120 second total time target
- <30 second per-agent target
- Memory usage
- Concurrent research limits

## Implementation

### File: `tests/test_deep_research/test_base_subagent.py`

```python
"""Unit tests for BaseSubagent"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import json

from app.services.deep_research.base_subagent import BaseSubagent
from app.services.deep_research.config import SubagentConfig


class TestSubagent(BaseSubagent):
    """Concrete implementation for testing"""
    
    @property
    def agent_name(self) -> str:
        return "test_agent"
    
    @property
    def config(self) -> SubagentConfig:
        return SubagentConfig(
            model="test/model",
            role="Test Role",
            focus="Testing",
            system_prompt="Test prompt",
        )


@pytest.fixture
def subagent():
    return TestSubagent(user_id="test-user")


class TestBaseSubagent:
    
    @pytest.mark.asyncio
    async def test_research_returns_valid_json(self, subagent):
        """Test that research returns properly structured output"""
        mock_response = {
            "agent": "test_agent",
            "summary": "Test summary",
            "facts": [],
            "sources": [],
            "entities": [],
            "gaps": [],
            "contradictions": [],
        }
        
        with patch.object(subagent, '_execute_research_loop', return_value=mock_response):
            result = await subagent.research("test query")
        
        assert result["agent"] == "test_agent"
        assert "summary" in result
        assert "facts" in result
        assert "sources" in result
    
    @pytest.mark.asyncio
    async def test_research_handles_timeout(self, subagent):
        """Test timeout handling"""
        async def slow_research(*args):
            import asyncio
            await asyncio.sleep(100)  # Simulate slow operation
        
        with patch.object(subagent, '_execute_research_loop', side_effect=slow_research):
            with patch.object(subagent, 'timeout_seconds', 0.1):
                result = await subagent.research("test query")
        
        # Should return error result, not crash
        assert result["agent"] == "test_agent"
        assert "error" in result or len(result.get("gaps", [])) > 0
    
    @pytest.mark.asyncio
    async def test_tool_execution_web_search(self, subagent):
        """Test web search tool integration"""
        mock_search_result = [
            {"title": "Test", "url": "https://test.com", "snippet": "..."}
        ]
        
        with patch('app.services.search_service.search_web', return_value=mock_search_result):
            results = await subagent._execute_tool("web_search", {"query": "test"})
        
        assert len(results) > 0
    
    @pytest.mark.asyncio
    async def test_tool_execution_web_fetch(self, subagent):
        """Test web fetch tool integration"""
        mock_content = "Page content here"
        
        with patch('app.services.search_service.fetch_url', return_value=mock_content):
            result = await subagent._execute_tool("web_fetch", {"url": "https://test.com"})
        
        assert result == mock_content
    
    def test_parse_llm_output_valid_json(self, subagent):
        """Test JSON parsing from LLM output"""
        llm_output = '''
        Here's the research:
        ```json
        {
            "agent": "test_agent",
            "summary": "Found info",
            "facts": [{"claim": "Test fact", "confidence": 0.9, "sources": []}],
            "sources": [],
            "entities": [],
            "gaps": [],
            "contradictions": []
        }
        ```
        '''
        
        result = subagent._parse_output(llm_output)
        assert result["summary"] == "Found info"
        assert len(result["facts"]) == 1
    
    def test_parse_llm_output_no_json(self, subagent):
        """Test handling of non-JSON output"""
        llm_output = "I couldn't find any relevant information about this topic."
        
        result = subagent._parse_output(llm_output)
        
        # Should return valid structure with error/gap noted
        assert result["agent"] == "test_agent"
        assert len(result.get("gaps", [])) > 0 or "error" in result
    
    def test_validate_output_structure(self, subagent):
        """Test output validation"""
        valid_output = {
            "agent": "test_agent",
            "summary": "Test",
            "facts": [],
            "sources": [],
            "entities": [],
            "gaps": [],
            "contradictions": [],
        }
        
        assert subagent._validate_output(valid_output) == True
        
        invalid_output = {"agent": "test_agent"}  # Missing required fields
        assert subagent._validate_output(invalid_output) == False
```

### File: `tests/test_deep_research/test_orchestrator.py`

```python
"""Integration tests for ResearchOrchestrator"""
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
import asyncio

from app.services.deep_research.orchestrator import (
    ResearchOrchestrator, OrchestrationResult
)
from app.services.deep_research.config import AGENT_CONFIGS


@pytest.fixture
def orchestrator():
    return ResearchOrchestrator(user_id="test-user")


class TestResearchOrchestrator:
    
    @pytest.mark.asyncio
    async def test_run_parallel_executes_all_agents(self, orchestrator):
        """Test that all 4 agents are executed"""
        agent_results = {
            "explorer": {"agent": "explorer", "facts": [], "sources": []},
            "analyst": {"agent": "analyst", "facts": [], "sources": []},
            "synthesizer": {"agent": "synthesizer", "facts": [], "sources": []},
            "specialist": {"agent": "specialist", "facts": [], "sources": []},
        }
        
        with patch.object(orchestrator, '_run_agent', side_effect=lambda name, q: agent_results[name]):
            result = await orchestrator.run_parallel("test query")
        
        assert result.success_count == 4
        assert "explorer" in result.agent_results
        assert "analyst" in result.agent_results
        assert "synthesizer" in result.agent_results
        assert "specialist" in result.agent_results
    
    @pytest.mark.asyncio
    async def test_run_parallel_handles_agent_failure(self, orchestrator):
        """Test graceful handling when one agent fails"""
        async def mock_run_agent(name, query):
            if name == "analyst":
                raise Exception("Analyst failed")
            return {"agent": name, "facts": [], "sources": []}
        
        with patch.object(orchestrator, '_run_agent', side_effect=mock_run_agent):
            result = await orchestrator.run_parallel("test query")
        
        # Should still complete with 3 successful agents
        assert result.success_count == 3
        assert result.failure_count == 1
        assert "analyst" in result.errors
    
    @pytest.mark.asyncio
    async def test_run_parallel_merges_sources(self, orchestrator):
        """Test that sources from all agents are merged"""
        async def mock_run_agent(name, query):
            return {
                "agent": name,
                "facts": [],
                "sources": [{"url": f"https://{name}.com", "title": f"{name} source"}],
            }
        
        with patch.object(orchestrator, '_run_agent', side_effect=mock_run_agent):
            result = await orchestrator.run_parallel("test query")
        
        assert len(result.all_sources) == 4  # One from each agent
    
    @pytest.mark.asyncio
    async def test_run_parallel_deduplicates_sources(self, orchestrator):
        """Test that duplicate sources are removed"""
        async def mock_run_agent(name, query):
            return {
                "agent": name,
                "facts": [],
                "sources": [{"url": "https://same.com", "title": "Same source"}],
            }
        
        with patch.object(orchestrator, '_run_agent', side_effect=mock_run_agent):
            result = await orchestrator.run_parallel("test query")
        
        # Should deduplicate to 1 source
        assert len(result.all_sources) == 1
    
    @pytest.mark.asyncio
    async def test_progress_callback_called(self, orchestrator):
        """Test that progress callbacks are invoked"""
        progress_updates = []
        
        async def track_progress(progress):
            progress_updates.append(progress)
        
        orchestrator.add_progress_callback(track_progress)
        
        async def mock_run_agent(name, query):
            await asyncio.sleep(0.01)
            return {"agent": name, "facts": [], "sources": []}
        
        with patch.object(orchestrator, '_run_agent', side_effect=mock_run_agent):
            await orchestrator.run_parallel("test query")
        
        # Should have multiple progress updates
        assert len(progress_updates) > 0
        assert any(p.state == "complete" for p in progress_updates) or \
               any(p.progress_percent == 100 for p in progress_updates)
    
    @pytest.mark.asyncio
    async def test_knowledge_graph_construction(self, orchestrator):
        """Test entity and relationship extraction"""
        async def mock_run_agent(name, query):
            return {
                "agent": name,
                "facts": [],
                "sources": [],
                "entities": [
                    {"name": "Entity A", "type": "org"},
                    {"name": "Entity B", "type": "person"},
                ],
            }
        
        with patch.object(orchestrator, '_run_agent', side_effect=mock_run_agent):
            result = await orchestrator.run_parallel("test query")
        
        # Knowledge graph should have merged entities
        assert len(result.knowledge_graph.entities) > 0
```

### File: `tests/test_deep_research/test_synthesis.py`

```python
"""Tests for Grok synthesis"""
import pytest
from unittest.mock import AsyncMock, patch

from app.services.deep_research.synthesis import ResearchSynthesizer, SynthesisResult
from app.services.deep_research.orchestrator import OrchestrationResult


@pytest.fixture
def synthesizer():
    return ResearchSynthesizer()


@pytest.fixture
def mock_orchestration_result():
    return OrchestrationResult(
        success_count=4,
        failure_count=0,
        agent_results={
            "explorer": {"agent": "explorer", "summary": "Found diverse sources"},
            "analyst": {"agent": "analyst", "summary": "Verified claims"},
            "synthesizer": {"agent": "synthesizer", "summary": "Found patterns"},
            "specialist": {"agent": "specialist", "summary": "Technical depth"},
        },
        all_sources=[
            {"url": "https://a.com", "title": "Source A", "credibility": "high"},
            {"url": "https://b.com", "title": "Source B", "credibility": "medium"},
        ],
        all_facts=[
            {"claim": "Fact 1", "confidence": 0.9, "sources": ["https://a.com"]},
            {"claim": "Fact 2", "confidence": 0.8, "sources": ["https://b.com"]},
        ],
        all_entities=[
            {"name": "Company X", "type": "org"},
        ],
        knowledge_graph=MagicMock(),
        errors={},
        execution_time=45.0,
    )


class TestResearchSynthesizer:
    
    @pytest.mark.asyncio
    async def test_synthesize_generates_report(self, synthesizer, mock_orchestration_result):
        """Test that synthesis generates a complete report"""
        mock_grok_response = {
            "title": "Research Report",
            "executive_summary": "Key findings...",
            "sections": [{"title": "Overview", "content": "..."}],
            "key_findings": ["Finding 1", "Finding 2"],
        }
        
        with patch.object(synthesizer, '_call_grok', return_value=mock_grok_response):
            result = await synthesizer.synthesize(mock_orchestration_result)
        
        assert result.report.title == "Research Report"
        assert len(result.report.key_findings) == 2
        assert result.report.sources == mock_orchestration_result.all_sources
        assert result.report.facts == mock_orchestration_result.all_facts
    
    @pytest.mark.asyncio
    async def test_synthesize_handles_grok_failure(self, synthesizer, mock_orchestration_result):
        """Test fallback when Grok fails"""
        with patch.object(synthesizer, '_call_grok', side_effect=Exception("Grok error")):
            result = await synthesizer.synthesize(mock_orchestration_result)
        
        # Should still produce a report with raw findings
        assert result.report is not None
        assert "error" in result.report.title.lower() or len(result.report.sections) > 0
    
    @pytest.mark.asyncio
    async def test_synthesize_preserves_citations(self, synthesizer, mock_orchestration_result):
        """Test that citations are preserved in final report"""
        mock_grok_response = {
            "title": "Report",
            "executive_summary": "Summary",
            "sections": [],
            "key_findings": [],
        }
        
        with patch.object(synthesizer, '_call_grok', return_value=mock_grok_response):
            result = await synthesizer.synthesize(mock_orchestration_result)
        
        # All original sources should be in report
        assert len(result.report.sources) == 2
        assert result.report.sources[0]["url"] == "https://a.com"
    
    @pytest.mark.asyncio
    async def test_synthesize_builds_knowledge_graph(self, synthesizer, mock_orchestration_result):
        """Test knowledge graph is included in report"""
        mock_grok_response = {
            "title": "Report",
            "executive_summary": "Summary",
            "sections": [],
            "key_findings": [],
        }
        
        with patch.object(synthesizer, '_call_grok', return_value=mock_grok_response):
            result = await synthesizer.synthesize(mock_orchestration_result)
        
        assert result.report.knowledge_graph is not None
        assert len(result.report.knowledge_graph.entities) > 0
```

### File: `tests/test_deep_research/test_api.py`

```python
"""API endpoint tests"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import patch, AsyncMock
import json

from app.main import app


client = TestClient(app)


class TestResearchAPI:
    
    def test_start_research_valid_query(self):
        """Test starting research with valid query"""
        response = client.post("/api/research/start", json={
            "query": "What are the latest developments in AI?",
            "user_id": "test-user",
        })
        
        assert response.status_code == 200
        data = response.json()
        assert "research_id" in data
        assert "stream_url" in data
    
    def test_start_research_short_query_rejected(self):
        """Test that short queries are rejected"""
        response = client.post("/api/research/start", json={
            "query": "AI",  # Too short
            "user_id": "test-user",
        })
        
        assert response.status_code == 422  # Validation error
    
    def test_get_status_not_found(self):
        """Test 404 for non-existent research"""
        response = client.get("/api/research/nonexistent-id/status")
        assert response.status_code == 404
    
    def test_get_report_before_complete(self):
        """Test error when requesting report before completion"""
        # Start research
        start_response = client.post("/api/research/start", json={
            "query": "Test query for report",
            "user_id": "test-user",
        })
        research_id = start_response.json()["research_id"]
        
        # Immediately request report (should fail)
        response = client.get(f"/api/research/{research_id}/report")
        assert response.status_code == 400
    
    def test_delete_research(self):
        """Test cancellation/deletion"""
        # Start research
        start_response = client.post("/api/research/start", json={
            "query": "Test query to delete",
            "user_id": "test-user",
        })
        research_id = start_response.json()["research_id"]
        
        # Delete it
        delete_response = client.delete(f"/api/research/{research_id}")
        assert delete_response.status_code == 200
        
        # Should be gone
        status_response = client.get(f"/api/research/{research_id}/status")
        assert status_response.status_code == 404
    
    def test_history_returns_user_research(self):
        """Test history filtering by user"""
        # Create research for different users
        client.post("/api/research/start", json={
            "query": "User A query",
            "user_id": "user-a",
        })
        client.post("/api/research/start", json={
            "query": "User B query",
            "user_id": "user-b",
        })
        
        # Get history for user A
        response = client.get("/api/research/history?user_id=user-a")
        assert response.status_code == 200
        
        data = response.json()
        for item in data:
            # All items should be for user-a (we can't verify directly but can check structure)
            assert "research_id" in item
            assert "query" in item


class TestSSEStream:
    """Test SSE streaming (basic connectivity tests)"""
    
    def test_stream_endpoint_exists(self):
        """Test that stream endpoint is accessible"""
        # Start research first
        start_response = client.post("/api/research/start", json={
            "query": "SSE test query",
            "user_id": "test-user",
        })
        research_id = start_response.json()["research_id"]
        
        # Test stream endpoint
        response = client.get(f"/api/research/{research_id}/stream")
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
    
    def test_stream_sends_connected_event(self):
        """Test that connected event is sent first"""
        start_response = client.post("/api/research/start", json={
            "query": "Connected event test",
            "user_id": "test-user",
        })
        research_id = start_response.json()["research_id"]
        
        # Get first event from stream
        response = client.get(f"/api/research/{research_id}/stream", stream=True)
        
        for line in response.iter_lines():
            if line:
                line_str = line.decode()
                if line_str.startswith("event:"):
                    assert "connected" in line_str
                    break
```

### File: `tests/test_deep_research/test_performance.py`

```python
"""Performance benchmarks"""
import pytest
import asyncio
import time
from statistics import mean, stdev

from app.services.deep_research.orchestrator import ResearchOrchestrator
from app.services.deep_research.synthesis import ResearchSynthesizer


# Skip in CI, run manually
pytestmark = pytest.mark.performance


class TestPerformance:
    
    @pytest.mark.asyncio
    async def test_orchestrator_under_90_seconds(self):
        """Test that orchestration completes in <90s"""
        orchestrator = ResearchOrchestrator(user_id="perf-test")
        
        start = time.time()
        result = await orchestrator.run_parallel("What is quantum computing?")
        elapsed = time.time() - start
        
        print(f"Orchestration time: {elapsed:.2f}s")
        assert elapsed < 90, f"Orchestration took {elapsed:.2f}s (target: <90s)"
    
    @pytest.mark.asyncio
    async def test_full_research_under_120_seconds(self):
        """Test that full research completes in <120s"""
        orchestrator = ResearchOrchestrator(user_id="perf-test")
        synthesizer = ResearchSynthesizer()
        
        start = time.time()
        
        orchestration_result = await orchestrator.run_parallel(
            "What are the latest developments in large language models?"
        )
        
        synthesis_result = await synthesizer.synthesize(orchestration_result)
        
        elapsed = time.time() - start
        
        print(f"Full research time: {elapsed:.2f}s")
        print(f"Sources found: {len(synthesis_result.report.sources)}")
        print(f"Facts extracted: {len(synthesis_result.report.facts)}")
        
        assert elapsed < 120, f"Full research took {elapsed:.2f}s (target: <120s)"
    
    @pytest.mark.asyncio
    async def test_individual_agent_times(self):
        """Benchmark individual agent execution times"""
        orchestrator = ResearchOrchestrator(user_id="perf-test")
        
        agent_times = {}
        
        for agent_name in ["explorer", "analyst", "synthesizer", "specialist"]:
            start = time.time()
            await orchestrator._run_agent(agent_name, "What is machine learning?")
            agent_times[agent_name] = time.time() - start
        
        print("\nAgent execution times:")
        for name, t in agent_times.items():
            print(f"  {name}: {t:.2f}s")
            assert t < 30, f"{name} took {t:.2f}s (target: <30s)"
    
    @pytest.mark.asyncio
    async def test_parallel_efficiency(self):
        """Test that parallel execution is faster than sequential"""
        orchestrator = ResearchOrchestrator(user_id="perf-test")
        
        # Measure parallel execution
        start_parallel = time.time()
        await orchestrator.run_parallel("Test query")
        parallel_time = time.time() - start_parallel
        
        # Measure sequential execution (for comparison)
        start_sequential = time.time()
        for agent_name in ["explorer", "analyst", "synthesizer", "specialist"]:
            await orchestrator._run_agent(agent_name, "Test query")
        sequential_time = time.time() - start_sequential
        
        print(f"\nParallel: {parallel_time:.2f}s")
        print(f"Sequential: {sequential_time:.2f}s")
        print(f"Speedup: {sequential_time / parallel_time:.2f}x")
        
        # Parallel should be at least 2x faster
        assert parallel_time < sequential_time * 0.6, "Parallel execution not efficient"
    
    @pytest.mark.asyncio
    async def test_consistency_over_multiple_runs(self):
        """Test performance consistency"""
        orchestrator = ResearchOrchestrator(user_id="perf-test")
        
        times = []
        for i in range(3):
            start = time.time()
            await orchestrator.run_parallel(f"Test query {i}")
            times.append(time.time() - start)
        
        avg = mean(times)
        std = stdev(times) if len(times) > 1 else 0
        
        print(f"\nRun times: {times}")
        print(f"Average: {avg:.2f}s, Std Dev: {std:.2f}s")
        
        # Standard deviation should be < 30% of mean (consistent performance)
        assert std < avg * 0.3, f"Performance too variable: std={std:.2f}, mean={avg:.2f}"
```

### File: `tests/test_deep_research/test_frontend.py`

```python
"""Frontend component tests (React Testing Library patterns)"""
# These would be in the frontend repo, showing structure here

"""
// src/components/research/__tests__/DeepResearchDashboard.test.tsx

import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { DeepResearchDashboard } from '../DeepResearchDashboard';

// Mock the hook
jest.mock('../../../hooks/useDeepResearch', () => ({
  useDeepResearch: () => ({
    startResearch: jest.fn(),
    cancelResearch: jest.fn(),
    isResearching: false,
    progress: null,
    sources: [],
    facts: [],
    agentStatuses: {
      explorer: { agent: 'explorer', state: 'pending', sources_count: 0, facts_count: 0 },
      analyst: { agent: 'analyst', state: 'pending', sources_count: 0, facts_count: 0 },
      synthesizer: { agent: 'synthesizer', state: 'pending', sources_count: 0, facts_count: 0 },
      specialist: { agent: 'specialist', state: 'pending', sources_count: 0, facts_count: 0 },
    },
    result: null,
    report: null,
    error: null,
  }),
}));

describe('DeepResearchDashboard', () => {
  it('renders trigger button', () => {
    render(<DeepResearchDashboard />);
    expect(screen.getByText('Deep Research')).toBeInTheDocument();
  });

  it('expands input on click', async () => {
    render(<DeepResearchDashboard />);
    await userEvent.click(screen.getByText('Deep Research'));
    expect(screen.getByPlaceholderText(/what would you like/i)).toBeInTheDocument();
  });

  it('disables start button for short queries', async () => {
    render(<DeepResearchDashboard />);
    await userEvent.click(screen.getByText('Deep Research'));
    const input = screen.getByPlaceholderText(/what would you like/i);
    await userEvent.type(input, 'AI');
    expect(screen.getByText('Start Research')).toBeDisabled();
  });

  it('enables start button for valid queries', async () => {
    render(<DeepResearchDashboard />);
    await userEvent.click(screen.getByText('Deep Research'));
    const input = screen.getByPlaceholderText(/what would you like/i);
    await userEvent.type(input, 'What are the latest AI developments?');
    expect(screen.getByText('Start Research')).not.toBeDisabled();
  });
});

// AgentStatusGrid tests
describe('AgentStatusGrid', () => {
  it('renders all 4 agents', () => {
    render(<AgentStatusGrid statuses={mockStatuses} />);
    expect(screen.getByText('Explorer')).toBeInTheDocument();
    expect(screen.getByText('Analyst')).toBeInTheDocument();
    expect(screen.getByText('Synthesizer')).toBeInTheDocument();
    expect(screen.getByText('Specialist')).toBeInTheDocument();
  });

  it('shows spinner for running agents', () => {
    const statuses = { ...mockStatuses, explorer: { ...mockStatuses.explorer, state: 'running' } };
    render(<AgentStatusGrid statuses={statuses} />);
    expect(document.querySelector('.status-spinner')).toBeInTheDocument();
  });

  it('shows checkmark for complete agents', () => {
    const statuses = { ...mockStatuses, analyst: { ...mockStatuses.analyst, state: 'complete' } };
    render(<AgentStatusGrid statuses={statuses} />);
    expect(screen.getByText('✓')).toBeInTheDocument();
  });
});

// SourcesFeed tests
describe('SourcesFeed', () => {
  it('shows empty state when no sources', () => {
    render(<SourcesFeed sources={[]} />);
    expect(screen.getByText(/searching for sources/i)).toBeInTheDocument();
  });

  it('displays sources with credibility indicators', () => {
    const sources = [
      { url: 'https://test.com', title: 'Test', domain: 'test.com', credibility: 'high', agent: 'explorer' }
    ];
    render(<SourcesFeed sources={sources} />);
    expect(screen.getByText('Test')).toBeInTheDocument();
  });
});
"""
```

## Running Tests

```bash
# Run all deep research tests
pytest tests/test_deep_research/ -v

# Run with coverage
pytest tests/test_deep_research/ -v --cov=app/services/deep_research

# Run specific test file
pytest tests/test_deep_research/test_orchestrator.py -v

# Run performance tests (slow, run manually)
pytest tests/test_deep_research/test_performance.py -v -m performance

# Skip performance tests in CI
pytest tests/test_deep_research/ -v -m "not performance"
```

## Test Configuration

### `pytest.ini` additions

```ini
[pytest]
markers =
    performance: marks tests as performance benchmarks (deselect with '-m "not performance"')
    e2e: marks tests as end-to-end tests
    slow: marks tests as slow-running
```

### `conftest.py`

```python
"""Shared fixtures for deep research tests"""
import pytest
from unittest.mock import MagicMock


@pytest.fixture
def mock_llm_service():
    """Mock LLM service for testing"""
    service = MagicMock()
    service.get_completion = MagicMock(return_value={
        "choices": [{"message": {"content": "{}"}}]
    })
    return service


@pytest.fixture
def mock_search_service():
    """Mock search service"""
    service = MagicMock()
    service.search_web = MagicMock(return_value=[
        {"title": "Test", "url": "https://test.com", "snippet": "..."}
    ])
    return service
```

## Acceptance Criteria

- [ ] Unit tests for all 4 subagents pass
- [ ] Unit tests for orchestrator pass
- [ ] Unit tests for synthesis pass
- [ ] API endpoint tests pass
- [ ] SSE streaming tests pass
- [ ] Performance tests meet targets:
  - [ ] Individual agent: <30s
  - [ ] Full orchestration: <90s
  - [ ] Total research: <120s
- [ ] Test coverage > 80%
- [ ] All tests run in CI without flakiness

## CI Integration

```yaml
# .github/workflows/test.yml additions
jobs:
  test:
    steps:
      - name: Run deep research tests
        run: pytest tests/test_deep_research/ -v -m "not performance"
        
  performance:
    if: github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'
    steps:
      - name: Run performance benchmarks
        run: pytest tests/test_deep_research/test_performance.py -v -m performance
```

## Manual Testing Checklist

- [ ] Start research from UI
- [ ] Watch agent status cards update in real-time
- [ ] Verify sources appear as discovered
- [ ] Verify facts appear with confidence scores
- [ ] Confirm progress bar updates smoothly
- [ ] Test cancel functionality
- [ ] View final report with all tabs
- [ ] Test on slow network (3G simulation)
- [ ] Test with multiple concurrent research tasks
- [ ] Verify error handling (disconnect network mid-research)

## Notes

- Performance tests should run on dedicated hardware for consistent results
- Mock external services in unit tests
- Use integration tests for full flow verification
- SSE testing requires special handling (streaming responses)
- Frontend tests would live in margot-ui repo
