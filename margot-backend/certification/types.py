"""Core dataclasses for the certification harness (AGNOSTIC-401)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass(frozen=True)
class CertValidation:
    """Expected outcomes for a single certification test case."""

    expect_tool_calls: list[str] | None = None
    expect_no_tool_calls: bool = False
    expect_json_schema: dict | None = None
    expect_content_contains: list[str] | None = None
    expect_content_absent: list[str] | None = None
    expect_finish_reason: str | None = None
    min_tool_calls: int | None = None
    custom_scorer: str | None = None


@dataclass(frozen=True)
class CertTestCase:
    """A single certification test case (C001-C018)."""

    id: str
    name: str
    category: str
    system_prompt: str
    user_messages: list[dict]
    tools: list[dict] | None = None
    tool_choice: str | None = None
    mock_tool_results: dict[str, Any] = field(default_factory=dict)
    max_turns: int = 5
    response_format: dict | None = None
    validation: CertValidation = field(default_factory=CertValidation)


@dataclass
class TurnResult:
    """Result of a single ReAct iteration."""

    iteration: int
    tool_calls: list[dict] = field(default_factory=list)
    tool_results: list[dict] = field(default_factory=list)
    content: str = ""
    finish_reason: str | None = None
    chunk_count: int = 0
    adapter_overhead_ns: list[int] = field(default_factory=list)


@dataclass
class SimulationResult:
    """Complete result of a multi-turn ReAct simulation."""

    turns: list[TurnResult] = field(default_factory=list)
    final_content: str = ""
    total_tool_calls: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    finish_reason: str | None = None
    adapter_overhead_ns: list[int] = field(default_factory=list)
    raw_chunks: list[Any] = field(default_factory=list)


@dataclass
class CertResult:
    """Result of scoring a single test case run."""

    test_id: str
    test_name: str
    passed: bool
    score: float
    details: dict[str, Any] = field(default_factory=dict)
    error: str | None = None


@dataclass
class Scorecard:
    """Aggregate certification results for one model."""

    model_id: str
    run_id: str
    timestamp: str
    commit_sha: str
    runs_per_test: int
    results: dict[str, list[CertResult]] = field(default_factory=dict)

    # Aggregate metrics (populated after all tests)
    tool_success_rate: float = 0.0
    tool_choice_obedience_rate: float = 0.0
    malformed_recovery_rate: float = 0.0
    json_validity_rate: float = 0.0
    memory_parse_rate: float = 0.0
    hallucinated_results_count: int = 0
    trace_completeness_rate: float = 0.0
    streamed_assembly_rate: float = 0.0
    tool_failure_rate: float = 0.0
    overhead_p95_ms: float = 0.0
    latency_vs_baseline_pct: float = 0.0

    # Tier determination (populated by promoter)
    proposed_tier: str = ""
    tier_rationale: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize scorecard to JSON-compatible dict."""
        return {
            "model_id": self.model_id,
            "run_id": self.run_id,
            "timestamp": self.timestamp,
            "commit_sha": self.commit_sha,
            "runs_per_test": self.runs_per_test,
            "results": {
                test_id: [
                    {
                        "test_id": r.test_id,
                        "test_name": r.test_name,
                        "passed": r.passed,
                        "score": r.score,
                        "details": r.details,
                        "error": r.error,
                    }
                    for r in runs
                ]
                for test_id, runs in self.results.items()
            },
            "metrics": {
                "tool_success_rate": self.tool_success_rate,
                "tool_choice_obedience_rate": self.tool_choice_obedience_rate,
                "malformed_recovery_rate": self.malformed_recovery_rate,
                "json_validity_rate": self.json_validity_rate,
                "memory_parse_rate": self.memory_parse_rate,
                "hallucinated_results_count": self.hallucinated_results_count,
                "trace_completeness_rate": self.trace_completeness_rate,
                "streamed_assembly_rate": self.streamed_assembly_rate,
                "tool_failure_rate": self.tool_failure_rate,
                "overhead_p95_ms": self.overhead_p95_ms,
                "latency_vs_baseline_pct": self.latency_vs_baseline_pct,
            },
            "proposed_tier": self.proposed_tier,
            "tier_rationale": self.tier_rationale,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Scorecard:
        """Deserialize scorecard from JSON-compatible dict."""
        metrics = data.get("metrics", {})
        results = {}
        for test_id, runs in data.get("results", {}).items():
            results[test_id] = [
                CertResult(
                    test_id=r["test_id"],
                    test_name=r["test_name"],
                    passed=r["passed"],
                    score=r["score"],
                    details=r.get("details", {}),
                    error=r.get("error"),
                )
                for r in runs
            ]
        return cls(
            model_id=data["model_id"],
            run_id=data["run_id"],
            timestamp=data["timestamp"],
            commit_sha=data["commit_sha"],
            runs_per_test=data["runs_per_test"],
            results=results,
            tool_success_rate=metrics.get("tool_success_rate", 0.0),
            tool_choice_obedience_rate=metrics.get("tool_choice_obedience_rate", 0.0),
            malformed_recovery_rate=metrics.get("malformed_recovery_rate", 0.0),
            json_validity_rate=metrics.get("json_validity_rate", 0.0),
            memory_parse_rate=metrics.get("memory_parse_rate", 0.0),
            hallucinated_results_count=metrics.get("hallucinated_results_count", 0),
            trace_completeness_rate=metrics.get("trace_completeness_rate", 0.0),
            streamed_assembly_rate=metrics.get("streamed_assembly_rate", 0.0),
            tool_failure_rate=metrics.get("tool_failure_rate", 0.0),
            overhead_p95_ms=metrics.get("overhead_p95_ms", 0.0),
            latency_vs_baseline_pct=metrics.get("latency_vs_baseline_pct", 0.0),
            proposed_tier=data.get("proposed_tier", ""),
            tier_rationale=data.get("tier_rationale", ""),
        )
