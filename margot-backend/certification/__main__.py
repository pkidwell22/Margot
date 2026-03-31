"""CLI entry point for the certification harness (AGNOSTIC-401).

Usage:
    ./venv/bin/python -m certification run --model x-ai/grok-4.1-fast --runs 3
    ./venv/bin/python -m certification run --model openai/gpt-5.4 --test C002
    ./venv/bin/python -m certification run --all-candidates --runs 3
    ./venv/bin/python -m certification estimate --all-candidates --runs 3
    ./venv/bin/python -m certification promote --scorecard reports/model_*.json
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="certification",
        description="Model certification harness for Margot coordinator.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # run command
    run_p = sub.add_parser("run", help="Run certification tests")
    run_p.add_argument("--model", help="Model ID to certify")
    run_p.add_argument("--all-candidates", action="store_true", help="Run all candidate models")
    run_p.add_argument("--runs", type=int, default=3, help="Runs per test (default: 3)")
    run_p.add_argument("--test", help="Run a specific test ID (e.g., C002)")

    # estimate command
    est_p = sub.add_parser("estimate", help="Estimate cost without running")
    est_p.add_argument("--model", help="Model ID")
    est_p.add_argument("--all-candidates", action="store_true")
    est_p.add_argument("--runs", type=int, default=3)

    # promote command
    promo_p = sub.add_parser("promote", help="Generate promotion proposal from scorecard")
    promo_p.add_argument("--scorecard", required=True, help="Path to scorecard JSON")

    return parser


async def _cmd_run(args: argparse.Namespace) -> None:
    """Execute certification runs."""
    # Lazy imports to avoid loading the full app for estimate/promote
    from app.services.models.adapters import get_openrouter_adapter
    from app.services.models.catalog import get_model_catalog

    from .report import save_json, save_markdown
    from .runner import CertificationRunner
    from .thresholds import BASELINE_MODEL_ID, CANDIDATE_MODEL_IDS

    adapter = get_openrouter_adapter()
    catalog = get_model_catalog()
    runner = CertificationRunner(adapter, catalog)

    test_ids = [args.test] if args.test else None

    if args.all_candidates:
        models = [BASELINE_MODEL_ID] + CANDIDATE_MODEL_IDS
    elif args.model:
        models = [args.model]
    else:
        logger.error("Specify --model or --all-candidates")
        sys.exit(1)

    for model_id in models:
        logger.info(f"\n{'=' * 60}")
        logger.info(f"Certifying: {model_id}")
        logger.info(f"{'=' * 60}")

        try:
            scorecard = await runner.run_model(
                model_id, runs=args.runs, test_ids=test_ids
            )
            json_path = save_json(scorecard)
            md_path = save_markdown(scorecard)
            logger.info(f"Reports: {json_path}, {md_path}")
        except KeyError:
            logger.error(f"Model '{model_id}' not found in catalog")
        except Exception as e:
            logger.error(f"Certification failed for {model_id}: {e}")


def _cmd_estimate(args: argparse.Namespace) -> None:
    """Estimate cost without running."""
    from .fixtures.cases import ALL_CASES
    from .thresholds import CANDIDATE_MODEL_IDS, ESTIMATED_COST_PER_CALL_USD

    num_tests = len(ALL_CASES)
    num_models = len(CANDIDATE_MODEL_IDS) + 1 if args.all_candidates else 1
    runs = args.runs

    # Each test run = ~1-5 API calls (depending on ReAct turns)
    avg_calls_per_test = 2.5
    total_calls = num_tests * runs * num_models * avg_calls_per_test
    estimated_cost = total_calls * ESTIMATED_COST_PER_CALL_USD

    print(f"\nCost Estimate:")
    print(f"  Models: {num_models}")
    print(f"  Tests: {num_tests}")
    print(f"  Runs per test: {runs}")
    print(f"  Estimated API calls: {total_calls:.0f}")
    print(f"  Estimated cost: ${estimated_cost:.2f}")
    print(f"\n  (Based on avg {avg_calls_per_test} calls/test at "
          f"${ESTIMATED_COST_PER_CALL_USD}/call)")


def _cmd_promote(args: argparse.Namespace) -> None:
    """Generate promotion proposal from scorecard."""
    from .promoter import format_proposal, propose
    from .report import load_scorecard

    path = Path(args.scorecard)
    if not path.exists():
        logger.error(f"Scorecard not found: {path}")
        sys.exit(1)

    scorecard = load_scorecard(path)
    proposal = propose(scorecard)
    proposal["scorecard_file"] = str(path)

    print(f"\n{format_proposal(proposal)}")


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    if args.command == "run":
        asyncio.run(_cmd_run(args))
    elif args.command == "estimate":
        _cmd_estimate(args)
    elif args.command == "promote":
        _cmd_promote(args)


if __name__ == "__main__":
    main()
