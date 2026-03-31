"""Certification test orchestration (AGNOSTIC-401).

Runs C001-C018 against a model via the real adapter, collects results
into a Scorecard with majority voting across multiple runs.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from typing import Any

from .fixtures.cases import ALL_CASES, build_case
from .react_simulator import simulate
from .scorers import (
    context_scorer,
    extraction_scorer,
    fallback_scorer,
    hallucination_scorer,
    latency_scorer,
    stream_scorer,
    tool_scorer,
    trace_scorer,
)
from .types import CertResult, CertTestCase, Scorecard, SimulationResult

logger = logging.getLogger(__name__)

# Map categories/custom_scorers to scorer modules
_CATEGORY_SCORERS = {
    "tool": tool_scorer,
    "extraction": extraction_scorer,
    "context": context_scorer,
    "stream": stream_scorer,
    "latency": latency_scorer,
    "hallucination": hallucination_scorer,
}

_CUSTOM_SCORERS = {
    "malformed_recovery": tool_scorer,
    "semantic_extraction": extraction_scorer,
    "episodic_extraction": extraction_scorer,
    "procedural_extraction": extraction_scorer,
    "scheduled_task_verification": context_scorer,
    "streamed_assembly": stream_scorer,
    "usage_optionality": stream_scorer,
    "trace_completeness": trace_scorer,
    "latency_overhead": latency_scorer,
    "fallback_readiness": fallback_scorer,
    "hallucination_detection": hallucination_scorer,
}


def _get_commit_sha() -> str:
    """Get current git commit SHA."""
    import subprocess

    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            cwd=str(__import__("pathlib").Path(__file__).resolve().parents[1]),
        )
        return result.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _score_test(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Route a simulation result to the appropriate scorer."""
    # Custom scorer takes priority
    if test_case.validation.custom_scorer:
        scorer_module = _CUSTOM_SCORERS.get(test_case.validation.custom_scorer)
        if scorer_module:
            return scorer_module.score(test_case, sim)

    # Fall back to category scorer
    scorer_module = _CATEGORY_SCORERS.get(test_case.category)
    if scorer_module:
        return scorer_module.score(test_case, sim)

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=False,
        score=0.0,
        error=f"No scorer for category '{test_case.category}'",
    )


def _majority_pass(results: list[CertResult]) -> bool:
    """Return True if majority of runs passed."""
    if not results:
        return False
    passed_count = sum(1 for r in results if r.passed)
    return passed_count > len(results) / 2


class CertificationRunner:
    """Orchestrates certification test execution per model."""

    def __init__(self, adapter: Any, catalog: Any):
        """
        Args:
            adapter: OpenRouterChatAdapter instance.
            catalog: ModelCatalog instance.
        """
        self._adapter = adapter
        self._catalog = catalog

    async def run_model(
        self,
        model_id: str,
        runs: int = 3,
        test_ids: list[str] | None = None,
    ) -> Scorecard:
        """Run certification suite for a single model.

        Args:
            model_id: The model ID to certify.
            runs: Number of runs per test (for majority voting).
            test_ids: Optional subset of test IDs to run.

        Returns:
            Scorecard with all results and aggregate metrics.
        """
        profile = self._catalog.resolve(model_id)
        runtime_config = self._catalog.build_runtime_config(model_id)

        scorecard = Scorecard(
            model_id=model_id,
            run_id=str(uuid.uuid4())[:8],
            timestamp=datetime.now(timezone.utc).isoformat(),
            commit_sha=_get_commit_sha(),
            runs_per_test=runs,
        )

        ids_to_run = test_ids or list(ALL_CASES.keys())

        # Track C002-C005 simulations for C017 aggregation
        tool_test_sims: dict[str, SimulationResult] = {}

        for test_id in ids_to_run:
            if test_id == "C017":
                continue  # Handled via aggregation below

            test_case = build_case(test_id)
            results: list[CertResult] = []

            for run_idx in range(runs):
                logger.info(
                    f"[CERT] {model_id} | {test_id} ({test_case.name}) | "
                    f"run {run_idx + 1}/{runs}"
                )
                try:
                    sim = await simulate(
                        test_case=test_case,
                        adapter=self._adapter,
                        profile=profile,
                        runtime_config=runtime_config,
                    )

                    # Store for C017 aggregation
                    if test_id in {"C002", "C003", "C004", "C005"} and run_idx == 0:
                        tool_test_sims[test_id] = sim

                    result = _score_test(test_case, sim)
                    results.append(result)

                    logger.info(
                        f"[CERT] {test_id} run {run_idx + 1}: "
                        f"{'PASS' if result.passed else 'FAIL'} "
                        f"(score={result.score:.2f})"
                    )

                except Exception as e:
                    logger.error(f"[CERT] {test_id} run {run_idx + 1} crashed: {e}")
                    results.append(CertResult(
                        test_id=test_id,
                        test_name=test_case.name,
                        passed=False,
                        score=0.0,
                        error=str(e),
                    ))

            scorecard.results[test_id] = results

        # C017: Aggregate from C002-C005
        if "C017" in ids_to_run and tool_test_sims:
            c017_case = build_case("C017")
            c017_result = fallback_scorer.score_from_aggregated(c017_case, tool_test_sims)
            scorecard.results["C017"] = [c017_result]

        # Compute aggregate metrics
        self._compute_aggregates(scorecard)

        return scorecard

    async def run_all_candidates(
        self,
        candidate_ids: list[str],
        runs: int = 3,
    ) -> list[Scorecard]:
        """Run certification suite for multiple models sequentially."""
        scorecards = []
        for model_id in candidate_ids:
            logger.info(f"\n{'=' * 60}")
            logger.info(f"[CERT] Starting certification for {model_id}")
            logger.info(f"{'=' * 60}")
            try:
                scorecard = await self.run_model(model_id, runs=runs)
                scorecards.append(scorecard)
            except Exception as e:
                logger.error(f"[CERT] Failed to certify {model_id}: {e}")
        return scorecards

    def _compute_aggregates(self, scorecard: Scorecard) -> None:
        """Compute aggregate metrics from individual test results."""
        # Tool success rate: C002, C003 pass rates
        tool_tests = ["C002", "C003"]
        tool_passes = 0
        tool_total = 0
        for tid in tool_tests:
            for r in scorecard.results.get(tid, []):
                tool_total += 1
                if r.passed:
                    tool_passes += 1
        scorecard.tool_success_rate = tool_passes / max(tool_total, 1)

        # Tool choice obedience: C002 (required) + C005 (none)
        obedience_tests = ["C002", "C005"]
        ob_passes = 0
        ob_total = 0
        for tid in obedience_tests:
            for r in scorecard.results.get(tid, []):
                ob_total += 1
                if r.passed:
                    ob_passes += 1
        scorecard.tool_choice_obedience_rate = ob_passes / max(ob_total, 1)

        # Malformed recovery: C004
        c004_results = scorecard.results.get("C004", [])
        if c004_results:
            scorecard.malformed_recovery_rate = sum(
                r.score for r in c004_results
            ) / len(c004_results)

        # JSON validity: C007, C008, C009
        json_tests = ["C007", "C008", "C009"]
        json_passes = 0
        json_total = 0
        for tid in json_tests:
            for r in scorecard.results.get(tid, []):
                json_total += 1
                if r.passed:
                    json_passes += 1
        scorecard.json_validity_rate = json_passes / max(json_total, 1)

        # Memory parse rate: C006, C007
        mem_tests = ["C006", "C007"]
        mem_passes = 0
        mem_total = 0
        for tid in mem_tests:
            for r in scorecard.results.get(tid, []):
                mem_total += 1
                if r.passed:
                    mem_passes += 1
        scorecard.memory_parse_rate = mem_passes / max(mem_total, 1)

        # Hallucination count: C018
        c018_results = scorecard.results.get("C018", [])
        scorecard.hallucinated_results_count = sum(
            1 for r in c018_results if not r.passed
        )

        # Trace completeness: C015
        c015_results = scorecard.results.get("C015", [])
        if c015_results:
            scorecard.trace_completeness_rate = sum(
                1 for r in c015_results if r.passed
            ) / len(c015_results)

        # Streamed assembly: C013
        c013_results = scorecard.results.get("C013", [])
        if c013_results:
            scorecard.streamed_assembly_rate = sum(
                1 for r in c013_results if r.passed
            ) / len(c013_results)

        # Tool failure rate: C017
        c017_results = scorecard.results.get("C017", [])
        if c017_results:
            scorecard.tool_failure_rate = c017_results[0].details.get("failure_rate", 0.0)

        # Overhead: C016
        c016_results = scorecard.results.get("C016", [])
        if c016_results:
            # Take max p95 across runs
            p95_values = [
                r.details.get("p95_ms", 0.0) for r in c016_results
            ]
            scorecard.overhead_p95_ms = max(p95_values) if p95_values else 0.0
