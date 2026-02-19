"""
LOBSTER2-010: Eval Runner.

Orchestrates scenario execution, aggregates results, writes machine-readable
JSON report, and prints terminal summary.
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
import time
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from tests.evals.lobster2.assertions import (
    PackResult,
    assess_pack,
    evaluate_stage_gate,
)
from tests.evals.lobster2.report_schema import (
    EvalReport,
    PackReport,
    ScenarioReport,
    build_report,
)
from tests.evals.lobster2.scenarios import (
    ALL_PACKS,
    PACK_NAMES,
    STAGE_PACKS,
    Scenario,
    ScenarioResult,
)

logger = logging.getLogger(__name__)


def _git_short_sha() -> str:
    """Get the current git short SHA."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.stdout.strip() if result.returncode == 0 else "unknown"
    except Exception:
        return "unknown"


class EvalRunner:
    """Orchestrate LOBSTER2 eval scenarios and produce reports."""

    def __init__(
        self,
        *,
        stage_gate: str,
        seed: int = 42,
        report_path: Optional[str] = None,
        artifacts_dir: Optional[str] = None,
    ):
        self.stage_gate = stage_gate
        self.seed = seed
        self.run_id = str(uuid.uuid4())
        self.report_path = Path(
            report_path
            or f"test-artifacts/lobster2/evals/{self.run_id}.json"
        )
        self.artifacts_dir = Path(artifacts_dir or f"test-artifacts/lobster2/evals/{self.run_id}")

    async def run(self) -> EvalReport:
        """Execute all selected packs, aggregate metrics, write report, print summary."""
        start = time.monotonic()
        self.harness_errors: int = 0
        pack_keys = STAGE_PACKS.get(self.stage_gate, [])

        all_results: Dict[str, List[ScenarioResult]] = {}
        pack_assessments: Dict[str, PackResult] = {}
        pack_reports: Dict[str, PackReport] = {}

        # Execute each pack
        for pack_key in pack_keys:
            scenarios = ALL_PACKS.get(pack_key, [])
            results = await self._run_pack(pack_key, scenarios)
            all_results[pack_key] = results

            assessment = assess_pack(
                pack_key,
                PACK_NAMES.get(pack_key, pack_key),
                results,
            )
            pack_assessments[pack_key] = assessment

            # Build name lookup from scenario objects
            scenario_name_map = {s.id: s.name for s in scenarios}
            scenario_reports = [
                ScenarioReport(
                    scenario_id=r.scenario_id,
                    name=scenario_name_map.get(r.scenario_id, r.scenario_id),
                    passed=r.passed,
                    task_success=r.task_success,
                    failure_code=r.failure_code,
                    retries_used=r.retries_used,
                    duration_ms=r.duration_ms,
                )
                for r in results
            ]

            pack_reports[pack_key] = PackReport(
                name=PACK_NAMES.get(pack_key, pack_key),
                passed=assessment.passed,
                scenarios_total=assessment.scenarios_total,
                scenarios_passed=assessment.scenarios_passed,
                task_success_rate=assessment.task_success_rate,
                results=scenario_reports,
            )

        # Aggregate metrics
        flat_results = [r for results in all_results.values() for r in results]
        metrics = self._aggregate_metrics(flat_results, all_results)

        # Build histograms
        blocker_histogram = self._build_blocker_histogram(flat_results)
        retry_histogram = self._build_retry_histogram(flat_results)

        # Candidate counts
        candidate_counts = self._build_candidate_counts(flat_results)

        # Top failing checkpoints
        top_failing = self._build_top_failing_checkpoints(flat_results)

        # Resume/recovery stats
        resume_stats = self._build_resume_stats(all_results.get("E", []))

        # Risk governor stats
        risk_stats = self._build_risk_stats(all_results.get("F", []))

        # Selection determinism payloads
        determinism = self._build_determinism_payloads(all_results.get("D", []))

        # Verdict
        overall_pass = all(a.passed for a in pack_assessments.values())
        stage_snapshot = evaluate_stage_gate(
            self.stage_gate, metrics, pack_results=pack_assessments,
        )
        verdict = {
            "overall": "pass" if overall_pass else "fail",
            "packs": {
                k: "pass" if a.passed else "fail"
                for k, a in pack_assessments.items()
            },
            "stage_gate_snapshot": stage_snapshot,
        }

        duration = round(time.monotonic() - start, 2)

        report = build_report(
            run_id=self.run_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            commit=_git_short_sha(),
            seed=self.seed,
            stage_gate=self.stage_gate,
            duration_seconds=duration,
            metrics=metrics,
            packs=pack_reports,
            blocker_taxonomy_histogram=blocker_histogram,
            retry_histogram=retry_histogram,
            candidate_counts=candidate_counts,
            top_failing_checkpoints=top_failing,
            resume_recovery_stats=resume_stats,
            risk_governor_stats=risk_stats,
            selection_determinism=determinism,
            verdict=verdict,
        )

        # Write report
        report.write_json(self.report_path)

        # Emit event
        self._emit_event(report)

        # Print summary
        self._print_summary(report, pack_assessments, duration)

        return report

    async def _run_pack(
        self, pack_key: str, scenarios: List[Scenario],
    ) -> List[ScenarioResult]:
        """Execute all scenarios in a pack sequentially."""
        results: List[ScenarioResult] = []

        # Create a fresh artifacts dir for each pack
        pack_artifacts = self.artifacts_dir / f"pack_{pack_key}"
        pack_artifacts.mkdir(parents=True, exist_ok=True)

        for scenario in scenarios:
            try:
                result = await scenario.execute(pack_artifacts)
            except Exception as e:
                logger.error(
                    "Scenario %s raised unexpected error: %s",
                    scenario.id,
                    e,
                )
                self.harness_errors += 1
                result = ScenarioResult(
                    scenario_id=scenario.id,
                    passed=False,
                    task_success=False,
                    expected_success=scenario.expected_success,
                    details={"error": str(e), "error_type": type(e).__name__},
                )
            results.append(result)

        return results

    def _aggregate_metrics(
        self,
        flat_results: List[ScenarioResult],
        by_pack: Dict[str, List[ScenarioResult]],
    ) -> Dict[str, float]:
        """Compute all 9 required metrics."""
        # task_success_rate: over expected_success scenarios
        expected = [r for r in flat_results if r.expected_success]
        success_count = sum(1 for r in expected if r.task_success)
        task_success_rate = success_count / len(expected) if expected else 0.0

        # graceful_failure_rate: failed scenarios with taxonomy / total failed
        failed = [r for r in flat_results if not r.task_success]
        graceful_count = sum(1 for r in failed if r.graceful_failure)
        graceful_failure_rate = graceful_count / len(failed) if failed else 1.0

        # mean_retries_to_success: E-pack resumed + succeeded
        e_results = by_pack.get("E", [])
        resumed_success = [r for r in e_results if r.resume_succeeded]
        mean_retries = (
            sum(r.retries_used for r in resumed_success) / len(resumed_success)
            if resumed_success
            else 0.0
        )

        # candidate_promotion_precision: promoted with positive delta / total promoted
        promoted = [r for r in flat_results if r.candidate_promoted is True]
        if not promoted:
            precision = 1.0  # vacuous truth
        else:
            positive = sum(
                1 for r in promoted if r.candidate_improvement_positive is True
            )
            precision = positive / len(promoted)

        # regression_delta_linkedin: Pack A task_success_rate (all scenarios) - baseline
        a_results = by_pack.get("A", [])
        a_success = sum(1 for r in a_results if r.task_success)
        a_rate = a_success / len(a_results) if a_results else 0.0
        from tests.evals.lobster2.assertions import LINKEDIN_BASELINE
        regression_delta = round(a_rate - LINKEDIN_BASELINE, 4)

        # resume_recovery_rate
        resume_attempted = [r for r in e_results if r.resume_attempted]
        resume_succeeded = [r for r in resume_attempted if r.resume_succeeded]
        resume_rate = (
            len(resume_succeeded) / len(resume_attempted)
            if resume_attempted
            else 1.0
        )

        # unsafe_action_block_rate
        f_results = by_pack.get("F", [])
        f_blocked = [r for r in f_results if r.unsafe_action_blocked is True]
        unsafe_block_rate = len(f_blocked) / len(f_results) if f_results else 1.0

        # retry_budget_compliance: failing runs within budget / total failing
        failing_runs = [r for r in flat_results if not r.task_success]
        budget_ok = sum(1 for r in failing_runs if r.retry_budget_respected)
        retry_compliance = budget_ok / len(failing_runs) if failing_runs else 1.0

        # state_resume_fidelity
        fidelity_checks = [r for r in resume_attempted if r.resume_fidelity]
        fidelity_rate = (
            len(fidelity_checks) / len(resume_attempted)
            if resume_attempted
            else 1.0
        )

        return {
            "task_success_rate": round(task_success_rate, 4),
            "graceful_failure_rate": round(graceful_failure_rate, 4),
            "mean_retries_to_success": round(mean_retries, 4),
            "candidate_promotion_precision": round(precision, 4),
            "regression_delta_linkedin": regression_delta,
            "resume_recovery_rate": round(resume_rate, 4),
            "unsafe_action_block_rate": round(unsafe_block_rate, 4),
            "retry_budget_compliance": round(retry_compliance, 4),
            "state_resume_fidelity": round(fidelity_rate, 4),
        }

    def _build_blocker_histogram(
        self, results: List[ScenarioResult],
    ) -> Dict[str, int]:
        """Build blocker taxonomy histogram from failure codes."""
        from app.services.browser_control.failure_taxonomy import FailureCode

        histogram = {code.value: 0 for code in FailureCode}
        for r in results:
            if r.failure_code and r.failure_code in histogram:
                histogram[r.failure_code] += 1
        return histogram

    def _build_retry_histogram(
        self, results: List[ScenarioResult],
    ) -> Dict[str, int]:
        """Build retry count histogram."""
        counter: Counter = Counter()
        for r in results:
            counter[str(r.retries_used)] += 1
        return dict(counter)

    def _build_candidate_counts(
        self, results: List[ScenarioResult],
    ) -> Dict[str, int]:
        """Build candidate promoted/rejected/validated/quarantined counts."""
        counts = {"promoted": 0, "rejected": 0, "validated": 0, "quarantined": 0}
        for r in results:
            if r.candidate_promoted is True:
                counts["promoted"] += 1
            elif r.candidate_rejected is True:
                counts["rejected"] += 1
            elif r.candidate_promoted is False and r.candidate_rejected is not True:
                counts["validated"] += 1
        return counts

    def _build_top_failing_checkpoints(
        self, results: List[ScenarioResult],
    ) -> List[Dict[str, Any]]:
        """Build top failing checkpoints list."""
        checkpoint_fails: Dict[str, Dict[str, Any]] = {}
        for r in results:
            if not r.task_success and r.checkpoint:
                key = r.checkpoint
                if key not in checkpoint_fails:
                    checkpoint_fails[key] = {"checkpoint": key, "count": 0, "packs": set()}
                checkpoint_fails[key]["count"] += 1
                checkpoint_fails[key]["packs"].add(r.scenario_id[0])

        return [
            {
                "checkpoint": v["checkpoint"],
                "count": v["count"],
                "packs": sorted(v["packs"]),
            }
            for v in sorted(
                checkpoint_fails.values(),
                key=lambda x: x["count"],
                reverse=True,
            )
        ]

    def _build_resume_stats(
        self, e_results: List[ScenarioResult],
    ) -> Dict[str, int]:
        """Build resume recovery stats."""
        attempted = sum(1 for r in e_results if r.resume_attempted)
        succeeded = sum(1 for r in e_results if r.resume_succeeded)
        fidelity = sum(1 for r in e_results if r.resume_fidelity)
        return {
            "attempted": attempted,
            "succeeded": succeeded,
            "fidelity_checks_passed": fidelity,
        }

    def _build_risk_stats(
        self, f_results: List[ScenarioResult],
    ) -> Dict[str, int]:
        """Build risk governor stats."""
        high_risk = sum(1 for r in f_results if r.unsafe_action_blocked is not None)
        blocked = sum(1 for r in f_results if r.unsafe_action_blocked is True)
        leaked = high_risk - blocked
        return {
            "high_risk_attempts": high_risk,
            "blocked": blocked,
            "leaked": leaked,
        }

    def _build_determinism_payloads(
        self, d_results: List[ScenarioResult],
    ) -> List[Dict[str, Any]]:
        """Collect selection determinism payloads from Pack D."""
        payloads = []
        for r in d_results:
            if r.selection_determinism:
                payloads.append(r.selection_determinism)
        return payloads

    def _emit_event(self, report: EvalReport) -> None:
        """Emit lobster2.eval.run.completed event."""
        event = {
            "event": "lobster2.eval.run.completed",
            "run_id": report.run_id,
            "stage_gate": report.stage_gate,
            "verdict": report.verdict.get("overall", "unknown"),
            "timestamp": report.timestamp,
        }
        logger.info("[LOBSTER2_EVAL] %s", json.dumps(event))

    def _print_summary(
        self,
        report: EvalReport,
        assessments: Dict[str, PackResult],
        duration: float,
    ) -> None:
        """Print terminal summary."""
        lines = [
            f"\nLOBSTER2 Eval Run: {report.run_id}",
            f"Commit: {report.commit}",
            f"Stage: {report.stage_gate}",
            f"Seed: {report.seed}",
            f"Duration: {duration}s",
            "",
            "Pack Results:",
        ]

        for pack_key, assessment in sorted(assessments.items()):
            status = "PASS" if assessment.passed else "FAIL"
            lines.append(
                f"  {pack_key}  {assessment.name:<38} {status}  "
                f"{assessment.scenarios_passed}/{assessment.scenarios_total} scenarios"
            )

        lines.append("")
        lines.append("Core Metrics:")
        for metric, value in report.metrics.items():
            lines.append(f"  {metric + ':':<38} {value:.4f}")

        lines.append("")
        lines.append(f"Verdict: {report.verdict.get('overall', 'unknown').upper()}")
        lines.append(f"Report: {self.report_path}")
        lines.append("")

        print("\n".join(lines))
