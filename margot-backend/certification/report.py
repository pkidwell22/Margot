"""Scorecard report generation (AGNOSTIC-401).

Generates JSON and markdown reports from certification scorecards.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from .types import Scorecard

logger = logging.getLogger(__name__)

REPORTS_DIR = Path(__file__).resolve().parent / "reports"


def _model_slug(model_id: str) -> str:
    """Convert model_id to filesystem-safe slug."""
    return model_id.replace("/", "_").replace(".", "-")


def save_json(scorecard: Scorecard) -> Path:
    """Save scorecard as JSON file."""
    REPORTS_DIR.mkdir(exist_ok=True)
    slug = _model_slug(scorecard.model_id)
    filename = f"{slug}_{scorecard.timestamp.replace(':', '-').split('+')[0]}.json"
    path = REPORTS_DIR / filename

    with open(path, "w") as f:
        json.dump(scorecard.to_dict(), f, indent=2)

    logger.info(f"[REPORT] JSON saved: {path}")
    return path


def save_markdown(scorecard: Scorecard) -> Path:
    """Save scorecard as human-readable markdown summary."""
    REPORTS_DIR.mkdir(exist_ok=True)
    slug = _model_slug(scorecard.model_id)
    filename = f"{slug}_{scorecard.timestamp.replace(':', '-').split('+')[0]}.md"
    path = REPORTS_DIR / filename

    lines = [
        f"# Certification Report: {scorecard.model_id}",
        "",
        f"- **Run ID**: {scorecard.run_id}",
        f"- **Timestamp**: {scorecard.timestamp}",
        f"- **Commit**: {scorecard.commit_sha}",
        f"- **Runs per test**: {scorecard.runs_per_test}",
        "",
        "## Test Results",
        "",
        "| Test | Name | Pass Rate | Avg Score |",
        "|------|------|-----------|-----------|",
    ]

    for test_id in sorted(scorecard.results.keys()):
        results = scorecard.results[test_id]
        passes = sum(1 for r in results if r.passed)
        avg_score = sum(r.score for r in results) / max(len(results), 1)
        name = results[0].test_name if results else "?"
        status = "PASS" if passes > len(results) / 2 else "FAIL"
        lines.append(
            f"| {test_id} | {name} | {status} ({passes}/{len(results)}) | {avg_score:.2f} |"
        )

    lines.extend([
        "",
        "## Aggregate Metrics",
        "",
        f"| Metric | Value |",
        f"|--------|-------|",
        f"| Tool success rate | {scorecard.tool_success_rate:.2%} |",
        f"| Tool choice obedience | {scorecard.tool_choice_obedience_rate:.2%} |",
        f"| Malformed recovery | {scorecard.malformed_recovery_rate:.2%} |",
        f"| JSON validity | {scorecard.json_validity_rate:.2%} |",
        f"| Memory parse rate | {scorecard.memory_parse_rate:.2%} |",
        f"| Hallucinated results | {scorecard.hallucinated_results_count} |",
        f"| Trace completeness | {scorecard.trace_completeness_rate:.2%} |",
        f"| Streamed assembly | {scorecard.streamed_assembly_rate:.2%} |",
        f"| Tool failure rate | {scorecard.tool_failure_rate:.2%} |",
        f"| Overhead p95 | {scorecard.overhead_p95_ms:.1f}ms |",
        "",
    ])

    if scorecard.proposed_tier:
        lines.extend([
            "## Tier Recommendation",
            "",
            f"**Proposed tier**: {scorecard.proposed_tier}",
            f"**Rationale**: {scorecard.tier_rationale}",
            "",
        ])

    lines.append(f"---\n*Generated {datetime.now().isoformat()}*")

    with open(path, "w") as f:
        f.write("\n".join(lines))

    logger.info(f"[REPORT] Markdown saved: {path}")
    return path


def load_scorecard(path: Path | str) -> Scorecard:
    """Load a scorecard from a JSON file."""
    path = Path(path)
    with open(path) as f:
        data = json.load(f)
    return Scorecard.from_dict(data)
