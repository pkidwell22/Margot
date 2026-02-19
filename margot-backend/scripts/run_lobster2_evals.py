#!/usr/bin/env python3
"""
LOBSTER2-010: CLI entry point for running eval harness.

Usage:
  python scripts/run_lobster2_evals.py --stage-gate stage1|stage2|production
  python scripts/run_lobster2_evals.py --stage-gate production --report-path /tmp/report.json
  python scripts/run_lobster2_evals.py --stage-gate stage2 --seed 42

Exit codes:
  0 — All selected packs executed successfully (report written)
  1 — One or more scenarios raised an unexpected exception (harness error)
  2 — Invalid CLI arguments
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Ensure project root is on sys.path for imports
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="LOBSTER2 Eval Harness — run scenario packs and produce reports",
    )
    parser.add_argument(
        "--stage-gate",
        required=True,
        choices=["stage1", "stage2", "production"],
        help="Which packs to run: stage1 (A,B), stage2 (A,B,C,E), production (all)",
    )
    parser.add_argument(
        "--report-path",
        default=None,
        help="Override report output path (default: test-artifacts/lobster2/evals/<run_id>.json)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Deterministic seed for fixture generation (default: 42)",
    )

    args = parser.parse_args()

    from tests.evals.lobster2.runner import EvalRunner

    runner = EvalRunner(
        stage_gate=args.stage_gate,
        seed=args.seed,
        report_path=args.report_path,
    )

    try:
        report = asyncio.run(runner.run())
    except Exception as e:
        print(f"\nHARNESS ERROR: {e}", file=sys.stderr)
        return 1

    if runner.harness_errors > 0:
        print(
            f"\n{runner.harness_errors} scenario(s) raised unexpected exceptions. "
            "See report for details.",
            file=sys.stderr,
        )
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
