#!/usr/bin/env python3
"""
LOBSTER2-012: Release-readiness scorecard.

Summarises eval + gate artifacts into a single operator-facing report.

Usage:
  python scripts/lobster2_scorecard.py [--eval-report <path>] [--gate-artifact <path>] [--stage stage1|stage2|production] [--format text|json]

Exit codes:
  0 — Success (scorecard generated)
  2 — Invalid input (missing files, bad data)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

# Ensure project root is on sys.path for imports
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))


# ── Mode derivation ─────────────────────────────────────────────────────────


def derive_lobster2_mode(
    unified: bool = False,
    healing: bool = False,
    upwork: bool = False,
) -> str:
    """Derive rollout mode from the three feature flags."""
    if not unified and not healing and not upwork:
        return "baseline"
    if unified and not healing and not upwork:
        return "staging"
    if unified and healing and not upwork:
        return "canary"
    if unified and healing and upwork:
        return "full"
    return "custom"


# ── Artifact resolution ─────────────────────────────────────────────────────


def _resolve_gate_artifact(gates_dir: Path, stage: str) -> Optional[Path]:
    """Find the latest *-<stage>.json gate artifact by mtime."""
    if not gates_dir.is_dir():
        return None
    candidates = sorted(
        gates_dir.glob(f"*-{stage}.json"),
        key=lambda f: f.stat().st_mtime,
    )
    return candidates[-1] if candidates else None


# ── Scorecard builder ────────────────────────────────────────────────────────


_REQUIRED_METRICS = [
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

_AUTONOMY_METRIC_KEYS = [
    "resume_recovery_rate",
    "unsafe_action_block_rate",
    "retry_budget_compliance",
    "state_resume_fidelity",
]


def build_scorecard(
    report: Dict[str, Any],
    gate: Optional[Dict[str, Any]],
    stage: str,
) -> Dict[str, Any]:
    """Build the scorecard JSON contract from eval report + gate artifact."""
    metrics = report.get("metrics", {})

    # Per-pack pass rates
    per_pack: Dict[str, float] = {}
    for pack_key, pack_data in report.get("packs", {}).items():
        total = int(pack_data.get("scenarios_total", 0) or 0)
        passed = int(pack_data.get("scenarios_passed", 0) or 0)
        per_pack[pack_key] = (passed / total) if total > 0 else 0.0

    # Blocker taxonomy histogram
    blocker_histogram = report.get("blocker_taxonomy_histogram", {})

    # Autonomy metrics subset
    autonomy = {k: metrics.get(k, 0.0) for k in _AUTONOMY_METRIC_KEYS}

    # Release-readiness logic
    release_blockers: List[str] = []

    # Check 1: gate passed
    gate_passed: Optional[bool] = None
    if gate is not None:
        gate_passed = gate.get("passed", False)
        if not gate_passed:
            release_blockers.append(f"Gate artifact for stage '{stage}' did not pass")
    else:
        gate_passed = None
        release_blockers.append(f"No gate artifact found for stage '{stage}'")

    # Check 2: all 9 required metrics present
    missing_metrics = [m for m in _REQUIRED_METRICS if m not in metrics]
    if missing_metrics:
        release_blockers.append(
            f"Missing required metrics: {', '.join(missing_metrics)}"
        )

    release_ready = gate_passed is True and len(release_blockers) == 0

    return {
        "eval_run_id": report.get("run_id", ""),
        "eval_commit": report.get("commit", ""),
        "stage": stage,
        "gate_passed": gate_passed,
        "per_pack_pass_rates": per_pack,
        "blocker_taxonomy_histogram": blocker_histogram,
        "promotion_precision": metrics.get("candidate_promotion_precision", 0.0),
        "regression_delta_linkedin": metrics.get("regression_delta_linkedin", 0.0),
        "autonomy_metrics": autonomy,
        "release_ready": release_ready,
        "release_blockers": release_blockers,
    }


# ── Text formatter ───────────────────────────────────────────────────────────


def format_text(scorecard: Dict[str, Any]) -> str:
    """Render concise operator summary."""
    lines: List[str] = []

    lines.append("=" * 60)
    lines.append("LOBSTER2 Release Scorecard")
    lines.append("=" * 60)
    lines.append(f"Run ID  : {scorecard['eval_run_id']}")
    lines.append(f"Commit  : {scorecard['eval_commit']}")
    lines.append(f"Stage   : {scorecard['stage']}")
    lines.append("")

    # Gate status
    gate = scorecard["gate_passed"]
    gate_str = "PASSED" if gate is True else ("FAILED" if gate is False else "MISSING")
    lines.append(f"Gate Status: {gate_str}")
    lines.append("")

    # Key metrics
    lines.append("Metrics:")
    lines.append(f"  Promotion Precision     : {scorecard['promotion_precision']:.2f}")
    lines.append(
        f"  Regression Delta (LI)   : {scorecard['regression_delta_linkedin']:.3f}"
    )
    for k, v in scorecard["autonomy_metrics"].items():
        lines.append(f"  {k:28s}: {v:.2f}")
    lines.append("")

    # Pack results
    lines.append("Pack Pass Rates:")
    for pack, rate in sorted(scorecard["per_pack_pass_rates"].items()):
        lines.append(f"  Pack {pack}: {rate:.1%}")
    lines.append("")

    # Blocker histogram
    hist = scorecard["blocker_taxonomy_histogram"]
    if hist:
        lines.append("Blocker Taxonomy Histogram:")
        for code, count in sorted(hist.items(), key=lambda x: -x[1]):
            lines.append(f"  {code:30s}: {count}")
        lines.append("")

    # Release readiness
    ready_str = "YES" if scorecard["release_ready"] else "NO"
    lines.append(f"Release Ready: {ready_str}")
    if scorecard["release_blockers"]:
        lines.append("Blockers:")
        for b in scorecard["release_blockers"]:
            lines.append(f"  - {b}")
    lines.append("=" * 60)

    return "\n".join(lines)


# ── CLI ──────────────────────────────────────────────────────────────────────


def main() -> int:
    parser = argparse.ArgumentParser(
        description="LOBSTER2 Release Scorecard — summarise eval + gate results",
    )
    parser.add_argument(
        "--eval-report",
        default=None,
        help="Path to eval report JSON (file or directory; default: test-artifacts/lobster2/evals/)",
    )
    parser.add_argument(
        "--gate-artifact",
        default=None,
        help="Path to gate artifact JSON (auto-resolves latest if omitted)",
    )
    parser.add_argument(
        "--stage",
        default="stage2",
        choices=["stage1", "stage2", "production"],
        help="Stage to evaluate (default: stage2)",
    )
    parser.add_argument(
        "--format",
        default="text",
        choices=["text", "json"],
        dest="output_format",
        help="Output format (default: text)",
    )

    args = parser.parse_args()

    from tests.evals.lobster2.gate_runner import resolve_report_path
    from tests.evals.lobster2.report_schema import validate_report

    # Resolve eval report
    eval_path = args.eval_report or "test-artifacts/lobster2/evals/"
    try:
        report_path = resolve_report_path(eval_path)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2

    try:
        report = json.loads(report_path.read_text())
    except (json.JSONDecodeError, OSError) as e:
        print(f"ERROR: Failed to read eval report: {e}", file=sys.stderr)
        return 2

    validation_errors = validate_report(report)
    if validation_errors:
        print("ERROR: Eval report validation failed:", file=sys.stderr)
        for err in validation_errors:
            print(f"  {err}", file=sys.stderr)
        return 2

    # Resolve gate artifact
    gate: Optional[Dict[str, Any]] = None
    if args.gate_artifact:
        gate_path = Path(args.gate_artifact)
        if gate_path.is_file():
            try:
                gate = json.loads(gate_path.read_text())
            except (json.JSONDecodeError, OSError) as e:
                print(f"ERROR: Failed to read gate artifact: {e}", file=sys.stderr)
                return 2
        else:
            print(f"ERROR: Gate artifact not found: {gate_path}", file=sys.stderr)
            return 2
    else:
        gates_dir = Path("test-artifacts/lobster2/gates")
        resolved = _resolve_gate_artifact(gates_dir, args.stage)
        if resolved:
            try:
                gate = json.loads(resolved.read_text())
            except (json.JSONDecodeError, OSError):
                gate = None

    if gate is not None:
        gate_stage = gate.get("stage")
        if gate_stage != args.stage:
            print(
                (
                    "ERROR: Gate artifact stage mismatch: "
                    f"expected '{args.stage}', got '{gate_stage}'"
                ),
                file=sys.stderr,
            )
            return 2

    # Build scorecard
    scorecard = build_scorecard(report, gate, args.stage)

    # Output
    if args.output_format == "json":
        print(json.dumps(scorecard, indent=2))
    else:
        print(format_text(scorecard))

    return 0


if __name__ == "__main__":
    sys.exit(main())
