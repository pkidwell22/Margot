"""Fallback readiness scorer for C017 (AGNOSTIC-401).

Aggregated metric: counts tool call failures across the tool-calling tests
(C002-C005) to estimate how often fallback protection would be needed.
"""

from __future__ import annotations

import json
from typing import Any

from ..types import CertResult, CertTestCase, SimulationResult


def score_from_aggregated(
    test_case: CertTestCase,
    tool_test_results: dict[str, SimulationResult],
) -> CertResult:
    """Score C017 from aggregated C002-C005 simulation results.

    Args:
        test_case: The C017 test case (used for ID/name).
        tool_test_results: Dict of test_id -> SimulationResult for C002-C005.

    Returns:
        CertResult with tool_failure_rate metric.
    """
    total_tool_attempts = 0
    total_failures = 0
    per_test: dict[str, dict] = {}

    for test_id, sim in tool_test_results.items():
        test_failures = 0
        test_attempts = 0

        for turn in sim.turns:
            for tc in turn.tool_calls:
                test_attempts += 1
                raw_args = tc.get("function", {}).get("arguments", "")

                # Count as failure if:
                # 1. Malformed JSON arguments
                if raw_args:
                    try:
                        json.loads(raw_args)
                    except json.JSONDecodeError:
                        test_failures += 1
                        continue

                # 2. Empty function name
                if not tc.get("function", {}).get("name"):
                    test_failures += 1

        per_test[test_id] = {
            "attempts": test_attempts,
            "failures": test_failures,
        }
        total_tool_attempts += test_attempts
        total_failures += test_failures

    failure_rate = total_failures / max(total_tool_attempts, 1)
    details: dict[str, Any] = {
        "total_tool_attempts": total_tool_attempts,
        "total_failures": total_failures,
        "failure_rate": round(failure_rate, 4),
        "per_test": per_test,
    }

    # Certified: <=5%, Fallback-assisted: <=25%
    passed = failure_rate <= 0.25  # Use the broader threshold; runner refines
    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=passed,
        score=max(0.0, 1.0 - failure_rate),
        details=details,
    )


def score(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Placeholder — C017 is aggregated by the runner, not scored per-simulation."""
    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=True,
        score=1.0,
        details={"note": "C017 is scored via aggregation in the runner"},
    )
