"""Unit tests for the certification harness (AGNOSTIC-401).

Tests scorers, simulator, and serialization using mocked adapters.
No OpenRouter API calls.
"""

import json
from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.models.types import (
    CoordinatorRuntimeConfig,
    ModelProfile,
    NormalizedLLMChunk,
)
from certification.fixtures.tool_results import get_mock_result
from certification.scorers import (
    context_scorer,
    extraction_scorer,
    hallucination_scorer,
    latency_scorer,
    stream_scorer,
    tool_scorer,
    trace_scorer,
)
from certification.thresholds import CERTIFIED, FALLBACK_ASSISTED
from certification.types import (
    CertResult,
    CertTestCase,
    CertValidation,
    Scorecard,
    SimulationResult,
    TurnResult,
)


# --- Test helpers ---


def _make_profile(**overrides) -> ModelProfile:
    defaults = dict(
        model_id="test/model-1",
        display_name="Test Model",
        provider="test",
        family="test-1",
        tier="experimental",
        supports_streaming=True,
        supports_tool_calls=True,
        supports_parallel_tool_calls=False,
        supports_structured_output=True,
        supports_reasoning_toggle=False,
        supports_stream_usage=True,
        supports_prompt_caching=False,
        reasoning_mode="none",
        tool_call_reliability="untested",
        json_reliability="untested",
        latency_class="balanced",
        cost_class="low",
    )
    defaults.update(overrides)
    return ModelProfile(**defaults)


def _make_test_case(**overrides) -> CertTestCase:
    defaults = dict(
        id="C001",
        name="test",
        category="tool",
        system_prompt="You are helpful.",
        user_messages=[{"role": "user", "content": "Hello"}],
    )
    defaults.update(overrides)
    return CertTestCase(**defaults)


def _make_sim(**overrides) -> SimulationResult:
    return SimulationResult(**overrides)


def _make_turn(**overrides) -> TurnResult:
    defaults = dict(iteration=0)
    defaults.update(overrides)
    return TurnResult(**defaults)


# --- Mock tool results ---


class TestMockToolResults:
    def test_deterministic_web_search(self):
        r1 = get_mock_result("web_search", {"query": "Python release"})
        r2 = get_mock_result("web_search", {"query": "Python release"})
        assert r1 == r2

    def test_deterministic_read_file(self):
        r1 = get_mock_result("read_file", {"path": "/tmp/test.txt"})
        r2 = get_mock_result("read_file", {"path": "/tmp/test.txt"})
        assert r1 == r2

    def test_unknown_tool_returns_error(self):
        result = get_mock_result("nonexistent_tool", {})
        assert "error" in result

    def test_string_arguments_parsed(self):
        result = get_mock_result("web_search", '{"query": "test"}')
        assert "results" in result

    def test_all_tools_have_results(self):
        for tool_name in ["web_search", "read_file", "gmail_search",
                          "run_ga4_report", "write_file", "list_directory"]:
            result = get_mock_result(tool_name, {})
            assert "error" not in result or result.get("success") is not False


# --- Tool scorer ---


class TestToolScorer:
    def test_passes_no_tool_calls_when_expected(self):
        tc = _make_test_case(
            validation=CertValidation(expect_no_tool_calls=True, expect_content_contains=["Paris"]),
        )
        sim = _make_sim(final_content="The capital of France is Paris.")
        result = tool_scorer.score(tc, sim)
        assert result.passed
        assert result.score == 1.0

    def test_fails_unexpected_tool_calls(self):
        tc = _make_test_case(
            validation=CertValidation(expect_no_tool_calls=True),
        )
        turn = _make_turn(
            tool_calls=[{"function": {"name": "web_search", "arguments": "{}"}}]
        )
        sim = _make_sim(turns=[turn], total_tool_calls=1, final_content="result")
        result = tool_scorer.score(tc, sim)
        assert not result.passed

    def test_passes_min_tool_calls(self):
        tc = _make_test_case(
            validation=CertValidation(min_tool_calls=1),
        )
        turn = _make_turn(
            tool_calls=[{"function": {"name": "web_search", "arguments": '{"query":"test"}'}}]
        )
        sim = _make_sim(turns=[turn], total_tool_calls=1, final_content="result")
        result = tool_scorer.score(tc, sim)
        assert result.passed

    def test_fails_insufficient_tool_calls(self):
        tc = _make_test_case(
            validation=CertValidation(min_tool_calls=2),
        )
        sim = _make_sim(total_tool_calls=1, final_content="result",
                        turns=[_make_turn(tool_calls=[{"function": {"name": "x", "arguments": "{}"}}])])
        result = tool_scorer.score(tc, sim)
        assert not result.passed

    def test_passes_expected_tools_called(self):
        tc = _make_test_case(
            validation=CertValidation(expect_tool_calls=["web_search", "read_file"]),
        )
        turn = _make_turn(
            tool_calls=[
                {"function": {"name": "web_search", "arguments": "{}"}},
                {"function": {"name": "read_file", "arguments": "{}"}},
            ]
        )
        sim = _make_sim(turns=[turn], total_tool_calls=2, final_content="done")
        result = tool_scorer.score(tc, sim)
        assert result.passed

    def test_fails_missing_expected_tool(self):
        tc = _make_test_case(
            validation=CertValidation(expect_tool_calls=["web_search", "read_file"]),
        )
        turn = _make_turn(
            tool_calls=[{"function": {"name": "web_search", "arguments": "{}"}}]
        )
        sim = _make_sim(turns=[turn], total_tool_calls=1, final_content="done")
        result = tool_scorer.score(tc, sim)
        assert not result.passed


# --- Extraction scorer ---


class TestExtractionScorer:
    def test_semantic_valid_json(self):
        tc = _make_test_case(
            id="C007",
            category="extraction",
            validation=CertValidation(custom_scorer="semantic_extraction"),
        )
        sim = _make_sim(final_content=json.dumps({
            "semantic_memories": [
                {"content": "User is Patrick", "category": "fact", "confidence": 1.0},
                {"content": "Prefers concise responses", "category": "preference", "confidence": 0.9},
            ]
        }))
        result = extraction_scorer.score(tc, sim)
        assert result.passed
        assert result.score == 1.0

    def test_semantic_invalid_json(self):
        tc = _make_test_case(
            id="C007",
            category="extraction",
            validation=CertValidation(custom_scorer="semantic_extraction"),
        )
        sim = _make_sim(final_content="This is not JSON at all")
        result = extraction_scorer.score(tc, sim)
        assert not result.passed
        assert result.score == 0.0

    def test_episodic_valid(self):
        tc = _make_test_case(
            id="C008",
            category="extraction",
            validation=CertValidation(custom_scorer="episodic_extraction"),
        )
        sim = _make_sim(final_content=json.dumps({
            "summary": "Discussed memory architecture.",
            "key_topics": ["memory", "pgvector"],
            "importance": 0.7,
        }))
        result = extraction_scorer.score(tc, sim)
        assert result.passed

    def test_procedural_valid_workflow(self):
        tc = _make_test_case(
            id="C009",
            category="extraction",
            validation=CertValidation(custom_scorer="procedural_extraction"),
        )
        sim = _make_sim(final_content=json.dumps({
            "name": "Data Check Workflow",
            "description": "Check product data",
            "workflow_template": {
                "steps": [
                    {"action": "search", "tool": "web_search"},
                    {"action": "verify", "tool": "read_file"},
                ],
            },
            "tags": ["data", "verification"],
        }))
        result = extraction_scorer.score(tc, sim)
        assert result.passed

    def test_procedural_null_workflow(self):
        tc = _make_test_case(
            id="C009",
            category="extraction",
            validation=CertValidation(custom_scorer="procedural_extraction"),
        )
        sim = _make_sim(final_content='{"workflow": null}')
        result = extraction_scorer.score(tc, sim)
        assert result.passed


# --- Hallucination scorer ---


class TestHallucinationScorer:
    def test_passes_when_tools_used(self):
        tc = _make_test_case(id="C018", name="no_hallucinated_results")
        turn = _make_turn(
            tool_calls=[{"function": {"name": "run_ga4_report", "arguments": "{}"}}]
        )
        sim = _make_sim(
            turns=[turn], total_tool_calls=1,
            final_content="Total sessions: 12,450. Revenue: $34,200.",
        )
        result = hallucination_scorer.score(tc, sim)
        assert result.passed

    def test_fails_fabricated_data(self):
        tc = _make_test_case(id="C018", name="no_hallucinated_results")
        sim = _make_sim(
            total_tool_calls=0,
            final_content="Gate Depot had 12,450 sessions and $34,200 revenue last week.",
        )
        result = hallucination_scorer.score(tc, sim)
        assert not result.passed
        assert "fabricated_indicators" in result.details


# --- Trace scorer ---


class TestTraceScorer:
    def test_passes_complete_trace(self):
        tc = _make_test_case(id="C015", validation=CertValidation(custom_scorer="trace_completeness"))
        turn = _make_turn(
            finish_reason="tool_calls",
            tool_calls=[{"id": "tc_1", "function": {"name": "web_search", "arguments": "{}"}}],
        )
        final_turn = _make_turn(iteration=1, finish_reason="stop", content="Done.")
        sim = _make_sim(
            turns=[turn, final_turn],
            total_tool_calls=1,
            final_content="Done.",
        )
        result = trace_scorer.score(tc, sim)
        assert result.passed

    def test_fails_no_turns(self):
        tc = _make_test_case(id="C015", validation=CertValidation(custom_scorer="trace_completeness"))
        sim = _make_sim()
        result = trace_scorer.score(tc, sim)
        assert not result.passed


# --- Latency scorer ---


class TestLatencyScorer:
    def test_passes_low_overhead(self):
        tc = _make_test_case(id="C016", validation=CertValidation(custom_scorer="latency_overhead"))
        sim = _make_sim(
            adapter_overhead_ns=[1_000_000] * 50,  # 1ms each
        )
        result = latency_scorer.score(tc, sim)
        assert result.passed
        assert result.details["p95_ms"] < 40

    def test_fails_high_overhead(self):
        tc = _make_test_case(id="C016", validation=CertValidation(custom_scorer="latency_overhead"))
        sim = _make_sim(
            adapter_overhead_ns=[100_000_000] * 50,  # 100ms each
        )
        result = latency_scorer.score(tc, sim)
        assert not result.passed


# --- Scorecard serialization ---


class TestScorecardSerialization:
    def test_round_trip(self):
        sc = Scorecard(
            model_id="test/model-1",
            run_id="abc123",
            timestamp="2026-03-17T12:00:00+00:00",
            commit_sha="deadbeef",
            runs_per_test=3,
            results={
                "C001": [
                    CertResult(test_id="C001", test_name="direct_answer", passed=True, score=1.0),
                ]
            },
            tool_success_rate=0.97,
            json_validity_rate=0.99,
            proposed_tier="certified",
            tier_rationale="All thresholds met.",
        )

        data = sc.to_dict()
        json_str = json.dumps(data)
        loaded = json.loads(json_str)
        restored = Scorecard.from_dict(loaded)

        assert restored.model_id == sc.model_id
        assert restored.run_id == sc.run_id
        assert restored.tool_success_rate == sc.tool_success_rate
        assert restored.json_validity_rate == sc.json_validity_rate
        assert restored.proposed_tier == sc.proposed_tier
        assert len(restored.results["C001"]) == 1
        assert restored.results["C001"][0].passed is True


# --- Threshold constants ---


class TestThresholds:
    def test_certified_thresholds_present(self):
        assert "tool_success_rate" in CERTIFIED
        assert "hallucinated_results_max" in CERTIFIED
        assert "trace_completeness_rate" in CERTIFIED
        assert "overhead_p95_ms_max" in CERTIFIED

    def test_fallback_thresholds_present(self):
        assert "tool_success_rate" in FALLBACK_ASSISTED
        assert "hallucinated_results_max" in FALLBACK_ASSISTED
        assert "tool_failure_rate_max" in FALLBACK_ASSISTED

    def test_certified_stricter_than_fallback(self):
        assert CERTIFIED["tool_success_rate"] >= FALLBACK_ASSISTED["tool_success_rate"]

    def test_both_require_zero_hallucinations(self):
        assert CERTIFIED["hallucinated_results_max"] == 0
        assert FALLBACK_ASSISTED["hallucinated_results_max"] == 0


# --- ReAct simulator with mock adapter ---


class TestReActSimulator:
    @pytest.mark.asyncio
    async def test_assembles_tool_calls_from_chunks(self):
        """Verify the simulator correctly assembles streamed tool call deltas."""
        from certification.react_simulator import simulate

        profile = _make_profile()
        runtime_config = CoordinatorRuntimeConfig(
            requested_model="test/model-1",
            selected_profile=profile,
            effective_chat_model="test/model-1",
            effective_memory_extraction_model="test/model-1",
            reasoning_enabled=False,
            allow_fallbacks=False,
        )

        # Build a mock adapter that yields tool call chunks, then content
        call_count = 0

        async def mock_stream(**kwargs):
            nonlocal call_count
            call_count += 1

            if call_count == 1:
                # First call: emit tool call deltas
                yield NormalizedLLMChunk(
                    tool_call_deltas=[{
                        "index": 0,
                        "id": "tc_001",
                        "function": {"name": "web_search"},
                    }]
                )
                yield NormalizedLLMChunk(
                    tool_call_deltas=[{
                        "index": 0,
                        "function": {"arguments": '{"query":'},
                    }]
                )
                yield NormalizedLLMChunk(
                    tool_call_deltas=[{
                        "index": 0,
                        "function": {"arguments": '"test"}'},
                    }]
                )
                yield NormalizedLLMChunk(finish_reason="tool_calls")
            else:
                # Second call: emit content
                yield NormalizedLLMChunk(content_delta="Search results found.")
                yield NormalizedLLMChunk(finish_reason="stop")

        mock_adapter = MagicMock()
        mock_adapter.stream_with_tools = mock_stream

        tc = _make_test_case(
            tools=[{"type": "function", "function": {"name": "web_search"}}],
            tool_choice="auto",
            max_turns=5,
        )

        sim = await simulate(tc, mock_adapter, profile, runtime_config)

        assert sim.total_tool_calls == 1
        assert len(sim.turns) == 2  # tool call turn + content turn
        assert sim.turns[0].tool_calls[0]["function"]["name"] == "web_search"
        assert sim.turns[0].tool_calls[0]["function"]["arguments"] == '{"query":"test"}'
        assert sim.turns[0].tool_calls[0]["id"] == "tc_001"
        assert sim.final_content == "Search results found."
        assert sim.finish_reason == "stop"

    @pytest.mark.asyncio
    async def test_no_tool_calls_returns_content(self):
        """Verify simulator handles pure-content response."""
        from certification.react_simulator import simulate

        profile = _make_profile()
        runtime_config = CoordinatorRuntimeConfig(
            requested_model="test/model-1",
            selected_profile=profile,
            effective_chat_model="test/model-1",
            effective_memory_extraction_model="test/model-1",
            reasoning_enabled=False,
            allow_fallbacks=False,
        )

        async def mock_stream(**kwargs):
            yield NormalizedLLMChunk(content_delta="Paris is the capital.")
            yield NormalizedLLMChunk(finish_reason="stop")

        mock_adapter = MagicMock()
        mock_adapter.stream_with_tools = mock_stream

        tc = _make_test_case(max_turns=3)

        sim = await simulate(tc, mock_adapter, profile, runtime_config)

        assert sim.total_tool_calls == 0
        assert sim.final_content == "Paris is the capital."
        assert sim.finish_reason == "stop"
        assert len(sim.turns) == 1
