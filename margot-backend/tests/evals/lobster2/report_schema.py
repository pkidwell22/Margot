"""
LOBSTER2-010: Eval Report Schema.

Dataclasses and builder/validator for the machine-readable eval report.
Report path: test-artifacts/lobster2/evals/<run_id>.json
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional


SCHEMA_VERSION = 1

REQUIRED_METRICS = [
    "task_success_rate",
    "graceful_failure_rate",
    "mean_retries_to_success",
    "candidate_promotion_precision",
    "regression_delta_linkedin",
    "resume_recovery_rate",
    "unsafe_action_block_rate",
    "retry_budget_compliance",
    "state_resume_fidelity",
]

REQUIRED_REPORT_SECTIONS = [
    "schema_version",
    "run_id",
    "timestamp",
    "commit",
    "seed",
    "stage_gate",
    "duration_seconds",
    "metrics",
    "packs",
    "blocker_taxonomy_histogram",
    "retry_histogram",
    "candidate_counts",
    "top_failing_checkpoints",
    "resume_recovery_stats",
    "risk_governor_stats",
    "selection_determinism",
    "verdict",
]


@dataclass
class ScenarioReport:
    scenario_id: str
    name: str
    passed: bool
    task_success: bool
    failure_code: Optional[str] = None
    retries_used: int = 0
    duration_ms: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "name": self.name,
            "passed": self.passed,
            "task_success": self.task_success,
            "failure_code": self.failure_code,
            "retries_used": self.retries_used,
            "duration_ms": self.duration_ms,
        }


@dataclass
class PackReport:
    name: str
    passed: bool
    scenarios_total: int
    scenarios_passed: int
    task_success_rate: float
    results: List[ScenarioReport] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "passed": self.passed,
            "scenarios_total": self.scenarios_total,
            "scenarios_passed": self.scenarios_passed,
            "task_success_rate": self.task_success_rate,
            "results": [r.to_dict() for r in self.results],
        }


@dataclass
class EvalReport:
    schema_version: int
    run_id: str
    timestamp: str
    commit: str
    seed: int
    stage_gate: str
    duration_seconds: float

    metrics: Dict[str, float] = field(default_factory=dict)
    packs: Dict[str, PackReport] = field(default_factory=dict)

    blocker_taxonomy_histogram: Dict[str, int] = field(default_factory=dict)
    retry_histogram: Dict[str, int] = field(default_factory=dict)
    candidate_counts: Dict[str, int] = field(default_factory=dict)
    top_failing_checkpoints: List[Dict[str, Any]] = field(default_factory=list)

    resume_recovery_stats: Dict[str, int] = field(default_factory=dict)
    risk_governor_stats: Dict[str, int] = field(default_factory=dict)
    selection_determinism: List[Dict[str, Any]] = field(default_factory=list)

    verdict: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "timestamp": self.timestamp,
            "commit": self.commit,
            "seed": self.seed,
            "stage_gate": self.stage_gate,
            "duration_seconds": self.duration_seconds,
            "metrics": self.metrics,
            "packs": {k: v.to_dict() for k, v in self.packs.items()},
            "blocker_taxonomy_histogram": self.blocker_taxonomy_histogram,
            "retry_histogram": self.retry_histogram,
            "candidate_counts": self.candidate_counts,
            "top_failing_checkpoints": self.top_failing_checkpoints,
            "resume_recovery_stats": self.resume_recovery_stats,
            "risk_governor_stats": self.risk_governor_stats,
            "selection_determinism": self.selection_determinism,
            "verdict": self.verdict,
        }

    def write_json(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2))


def build_report(
    *,
    run_id: str,
    timestamp: str,
    commit: str,
    seed: int,
    stage_gate: str,
    duration_seconds: float,
    metrics: Dict[str, float],
    packs: Dict[str, PackReport],
    blocker_taxonomy_histogram: Dict[str, int],
    retry_histogram: Dict[str, int],
    candidate_counts: Dict[str, int],
    top_failing_checkpoints: List[Dict[str, Any]],
    resume_recovery_stats: Dict[str, int],
    risk_governor_stats: Dict[str, int],
    selection_determinism: List[Dict[str, Any]],
    verdict: Dict[str, Any],
) -> EvalReport:
    """Build a complete EvalReport with all required sections."""
    return EvalReport(
        schema_version=SCHEMA_VERSION,
        run_id=run_id,
        timestamp=timestamp,
        commit=commit,
        seed=seed,
        stage_gate=stage_gate,
        duration_seconds=duration_seconds,
        metrics=metrics,
        packs=packs,
        blocker_taxonomy_histogram=blocker_taxonomy_histogram,
        retry_histogram=retry_histogram,
        candidate_counts=candidate_counts,
        top_failing_checkpoints=top_failing_checkpoints,
        resume_recovery_stats=resume_recovery_stats,
        risk_governor_stats=risk_governor_stats,
        selection_determinism=selection_determinism,
        verdict=verdict,
    )


def validate_report(report_dict: Dict[str, Any]) -> List[str]:
    """Validate a report dict against the schema. Returns list of errors (empty = valid)."""
    errors: List[str] = []

    # Check required top-level sections
    for section in REQUIRED_REPORT_SECTIONS:
        if section not in report_dict:
            errors.append(f"Missing required section: {section}")

    # Check schema version
    if report_dict.get("schema_version") != SCHEMA_VERSION:
        errors.append(
            f"Invalid schema_version: expected {SCHEMA_VERSION}, "
            f"got {report_dict.get('schema_version')}"
        )

    # Check all required metrics present
    metrics = report_dict.get("metrics", {})
    for metric in REQUIRED_METRICS:
        if metric not in metrics:
            errors.append(f"Missing required metric: {metric}")

    # Check verdict structure
    verdict = report_dict.get("verdict", {})
    if "overall" not in verdict:
        errors.append("Missing verdict.overall")
    if "packs" not in verdict:
        errors.append("Missing verdict.packs")
    if "stage_gate_snapshot" not in verdict:
        errors.append("Missing verdict.stage_gate_snapshot")

    # Check pack reports
    packs = report_dict.get("packs", {})
    for pack_key, pack_data in packs.items():
        if not isinstance(pack_data, dict):
            errors.append(f"Pack {pack_key} is not a dict")
            continue
        for required in ("name", "passed", "scenarios_total", "scenarios_passed", "results"):
            if required not in pack_data:
                errors.append(f"Pack {pack_key} missing field: {required}")

    return errors
