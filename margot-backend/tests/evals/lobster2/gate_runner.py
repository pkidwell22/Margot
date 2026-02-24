"""
LOBSTER2-011: Gate Runner — core gate evaluation logic.

Consumes eval reports, evaluates them against stage-specific thresholds
from gates.json, and produces gate artifacts + structured events.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from app.services.browser_control.failure_taxonomy import FailureCode
from tests.evals.lobster2.assertions import (
    PackResult,
    STAGE_THRESHOLDS,
    evaluate_stage_gate,
    load_gates,
)
from tests.evals.lobster2.report_schema import validate_report

logger = logging.getLogger(__name__)

_CANONICAL_FAILURE_CODES = {fc.value for fc in FailureCode}


# ── Data structures ───────────────────────────────────────────────────────


@dataclass
class GateResult:
    stage: str
    passed: bool
    failed_checks: List[str]
    report_path: str
    run_id: str = ""
    commit: str = ""
    timestamp: str = ""
    consecutive_pass_required: int = 0
    consecutive_evidence: Dict[str, Any] = field(default_factory=dict)


# ── Path resolution ───────────────────────────────────────────────────────


def resolve_report_path(path: str) -> Path:
    """Resolve to exact path or latest.json fallback (newest .json by mtime).

    If *path* is an existing file, return it directly.
    If *path* is a directory, return the newest .json inside it.
    If *path* looks like a file but doesn't exist (e.g. ``…/latest.json``),
    fall back to the newest .json in its parent directory.
    """
    p = Path(path)
    if p.is_file():
        return p
    # If path is a directory, find the newest .json file
    if p.is_dir():
        json_files = sorted(p.glob("*.json"), key=lambda f: f.stat().st_mtime)
        if json_files:
            return json_files[-1]
        raise FileNotFoundError(f"No eval report found at: {path}")
    # Path looks like a file but doesn't exist — try newest .json in parent dir
    parent = p.parent
    if parent.is_dir():
        json_files = sorted(parent.glob("*.json"), key=lambda f: f.stat().st_mtime)
        if json_files:
            return json_files[-1]
    raise FileNotFoundError(f"No eval report found at: {path}")


# ── Pack result reconstruction ────────────────────────────────────────────


def _build_pack_results_from_report(
    report: dict,
) -> Dict[str, PackResult]:
    """Reconstruct PackResult objects from serialized report data."""
    packs = report.get("packs", {})
    results: Dict[str, PackResult] = {}

    for pack_key, pack_data in packs.items():
        # Compute pack-specific metrics from scenario results
        pack_metrics: Dict[str, float] = {}

        # For Pack C: compute graceful_failure_rate using canonical taxonomy
        if pack_key == "C":
            scenario_results = pack_data.get("results", [])
            failed = [r for r in scenario_results if not r.get("task_success", True)]
            if failed:
                graceful_count = sum(
                    1 for r in failed
                    if r.get("failure_code") in _CANONICAL_FAILURE_CODES
                )
                pack_metrics["graceful_failure_rate"] = graceful_count / len(failed)
            else:
                pack_metrics["graceful_failure_rate"] = 1.0

        results[pack_key] = PackResult(
            pack=pack_key,
            name=pack_data.get("name", pack_key),
            passed=pack_data.get("passed", False),
            scenarios_total=pack_data.get("scenarios_total", 0),
            scenarios_passed=pack_data.get("scenarios_passed", 0),
            task_success_rate=pack_data.get("task_success_rate", 0.0),
            metrics=pack_metrics,
        )

    return results


# ── Enforce-mode evidence ────────────────────────────────────────────────


def check_enforce_mode_evidence(report: dict) -> Tuple[bool, str]:
    """Verify risk_governor_stats.high_risk_attempts > 0 AND Pack F verdict == pass."""
    risk_stats = report.get("risk_governor_stats", {})
    high_risk = risk_stats.get("high_risk_attempts", 0)

    verdict_packs = report.get("verdict", {}).get("packs", {})
    pack_f_pass = verdict_packs.get("F") == "pass"

    if high_risk <= 0:
        return False, "risk_governor_stats.high_risk_attempts is 0 (no enforce-mode evidence)"

    if not pack_f_pass:
        return False, "Pack F verdict is not 'pass'"

    return True, "enforce-mode evidence present"


# ── Consecutive production logic ──────────────────────────────────────────


def find_prior_production_artifact(
    gates_dir: Path,
    exclude_run_id: str,
) -> Optional[dict]:
    """Find most recent prior production gate artifact, excluding current run."""
    if not gates_dir.is_dir():
        return None

    candidates = []
    for f in gates_dir.glob("*-production.json"):
        try:
            data = json.loads(f.read_text())
            if data.get("run_id") != exclude_run_id:
                candidates.append(data)
        except (json.JSONDecodeError, OSError):
            continue

    if not candidates:
        return None

    # Sort by timestamp descending, return most recent
    candidates.sort(key=lambda d: d.get("timestamp", ""), reverse=True)
    return candidates[0]


def check_consecutive_production(
    result: GateResult,
    gates_dir: Path,
    report: dict,
) -> GateResult:
    """Enforce consecutive pass + enforce-mode evidence for production."""
    stage_def = STAGE_THRESHOLDS.get("production", {})
    required = stage_def.get("consecutive_pass_required", 2)
    result.consecutive_pass_required = required

    if not result.passed:
        # Already failed threshold checks — no need to check consecutive
        return result

    # Check enforce-mode evidence on current run
    enforce_ok, enforce_msg = check_enforce_mode_evidence(report)
    if stage_def.get("enforce_mode_required") and not enforce_ok:
        result.passed = False
        result.failed_checks.append(f"enforce-mode: {enforce_msg}")
        result.consecutive_evidence = {"current_enforce_ok": False, "reason": enforce_msg}
        return result

    # Look for prior passing artifact
    prior = find_prior_production_artifact(gates_dir, result.run_id)
    if prior is None:
        result.passed = False
        result.failed_checks.append(
            f"No prior production gate artifact found (need {required} consecutive passes)"
        )
        result.consecutive_evidence = {"prior_found": False}
        return result

    # Prior must also have passed
    if not prior.get("passed", False):
        result.passed = False
        result.failed_checks.append(
            "Prior production gate artifact did not pass"
        )
        result.consecutive_evidence = {
            "prior_found": True,
            "prior_run_id": prior.get("run_id", ""),
            "prior_passed": False,
        }
        return result

    # Prior must also have enforce-mode evidence if required
    prior_evidence = prior.get("consecutive_evidence", {})
    prior_enforce_ok = prior_evidence.get("current_enforce_ok", False)
    if stage_def.get("enforce_mode_required") and not prior_enforce_ok:
        result.passed = False
        result.failed_checks.append(
            "Prior production gate artifact missing enforce-mode evidence"
        )
        result.consecutive_evidence = {
            "prior_found": True,
            "prior_run_id": prior.get("run_id", ""),
            "prior_passed": True,
            "prior_enforce_ok": False,
        }
        return result

    result.consecutive_evidence = {
        "prior_found": True,
        "prior_run_id": prior.get("run_id", ""),
        "prior_passed": True,
        "prior_enforce_ok": prior_enforce_ok,
        "current_enforce_ok": enforce_ok,
    }
    return result


# ── Core gate evaluation ──────────────────────────────────────────────────


def evaluate_gates(
    stage: str,
    report: dict,
    gates_path: Optional[Path] = None,
    gates_dir: Optional[Path] = None,
) -> GateResult:
    """Evaluate gate thresholds for a stage against an eval report."""
    # Reconstruct PackResults from report
    pack_results = _build_pack_results_from_report(report)
    metrics = report.get("metrics", {})

    # Use existing evaluate_stage_gate() for threshold checks
    gate_snapshot = evaluate_stage_gate(stage, metrics, pack_results=pack_results)

    result = GateResult(
        stage=stage,
        passed=gate_snapshot["would_pass"],
        failed_checks=list(gate_snapshot["failed_checks"]),
        report_path=str(report.get("_report_path", "")),
        run_id=report.get("run_id", ""),
        commit=report.get("commit", ""),
        timestamp=datetime.now(timezone.utc).isoformat(),
    )

    # Production: check consecutive + enforce-mode
    if stage == "production" and gates_dir is not None:
        result = check_consecutive_production(result, gates_dir, report)

    return result


# ── Artifact writing ──────────────────────────────────────────────────────


def write_gate_artifact(result: GateResult, gates_dir: Path) -> Path:
    """Write gate result artifact to <run_id>-<stage>.json."""
    gates_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{result.run_id}-{result.stage}.json"
    path = gates_dir / filename
    artifact = {
        "stage": result.stage,
        "passed": result.passed,
        "failed_checks": result.failed_checks,
        "report_path": result.report_path,
        "run_id": result.run_id,
        "commit": result.commit,
        "timestamp": result.timestamp,
        "consecutive_pass_required": result.consecutive_pass_required,
        "consecutive_evidence": result.consecutive_evidence,
    }
    path.write_text(json.dumps(artifact, indent=2))
    return path


# ── Event emission ────────────────────────────────────────────────────────


def emit_gate_event(result: GateResult) -> None:
    """Log lobster2.gate.evaluated structured event."""
    event = {
        "event": "lobster2.gate.evaluated",
        "stage": result.stage,
        "passed": result.passed,
        "failed_checks_count": len(result.failed_checks),
        "report_path": result.report_path,
        "run_id": result.run_id,
    }
    logger.info("[LOBSTER2_GATE] %s", json.dumps(event))
