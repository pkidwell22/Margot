#!/usr/bin/env python3
"""
LOBSTER2-011: CLI entry point for running quality gates.

Usage:
  python scripts/run_lobster2_gates.py --stage stage1 --report test-artifacts/lobster2/evals/latest.json
  python scripts/run_lobster2_gates.py --stage production --report test-artifacts/lobster2/evals/latest.json
  python scripts/run_lobster2_gates.py --stage stage2 --report path/to/report.json --gates-dir /tmp/gates

Exit codes:
  0 — Gate passed
  1 — Gate failed (thresholds not met)
  2 — Invalid input (bad report, missing file, etc.)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Ensure project root is on sys.path for imports
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="LOBSTER2 Quality Gates — evaluate eval reports against stage thresholds",
    )
    parser.add_argument(
        "--stage",
        required=True,
        choices=["stage1", "stage2", "production"],
        help="Gate stage to evaluate",
    )
    parser.add_argument(
        "--report",
        required=True,
        help="Path to eval report JSON (or directory for latest.json fallback)",
    )
    parser.add_argument(
        "--gates-dir",
        default=None,
        help="Override gate artifacts directory (default: test-artifacts/lobster2/gates)",
    )

    args = parser.parse_args()

    from tests.evals.lobster2.gate_runner import (
        evaluate_gates,
        emit_gate_event,
        resolve_report_path,
        write_gate_artifact,
    )
    from tests.evals.lobster2.report_schema import validate_report

    # Resolve report path
    try:
        report_path = resolve_report_path(args.report)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        # Stdout contract
        print(json.dumps({
            "stage": args.stage,
            "passed": False,
            "failed_checks": [str(e)],
            "report_path": args.report,
        }))
        return 2

    # Load report
    try:
        report = json.loads(report_path.read_text())
    except (json.JSONDecodeError, OSError) as e:
        print(f"ERROR: Failed to read report: {e}", file=sys.stderr)
        print(json.dumps({
            "stage": args.stage,
            "passed": False,
            "failed_checks": [f"Failed to read report: {e}"],
            "report_path": str(report_path),
        }))
        return 2

    # Validate report schema
    validation_errors = validate_report(report)
    if validation_errors:
        print(f"ERROR: Report validation failed:", file=sys.stderr)
        for err in validation_errors:
            print(f"  {err}", file=sys.stderr)
        print(json.dumps({
            "stage": args.stage,
            "passed": False,
            "failed_checks": [f"Report validation: {e}" for e in validation_errors],
            "report_path": str(report_path),
        }))
        return 2

    # Stash report path for gate_runner access
    report["_report_path"] = str(report_path)

    # Evaluate gates
    gates_dir = Path(args.gates_dir or "test-artifacts/lobster2/gates")
    result = evaluate_gates(
        stage=args.stage,
        report=report,
        gates_dir=gates_dir,
    )
    result.report_path = str(report_path)

    # Write artifact
    artifact_path = write_gate_artifact(result, gates_dir)

    # Emit event
    emit_gate_event(result)

    # Print summary to stderr
    status = "PASSED" if result.passed else "FAILED"
    print(f"\nLOBSTER2 Quality Gate: {args.stage} — {status}", file=sys.stderr)
    print(f"Report: {report_path}", file=sys.stderr)
    print(f"Artifact: {artifact_path}", file=sys.stderr)
    if result.failed_checks:
        print("Failed checks:", file=sys.stderr)
        for check in result.failed_checks:
            print(f"  - {check}", file=sys.stderr)
    print("", file=sys.stderr)

    # Stdout contract: exactly 4 keys
    print(json.dumps({
        "stage": result.stage,
        "passed": result.passed,
        "failed_checks": result.failed_checks,
        "report_path": str(report_path),
    }))

    return 0 if result.passed else 1


if __name__ == "__main__":
    sys.exit(main())
