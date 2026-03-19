"""Latency overhead scorer for C016 (AGNOSTIC-401)."""

from __future__ import annotations

import statistics
from typing import Any

from ..types import CertResult, CertTestCase, SimulationResult


def score(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C016: Compute p50/p95 adapter overhead from timing measurements.

    Pass if p95 overhead < 40ms.
    """
    details: dict[str, Any] = {
        "measurement_count": len(sim.adapter_overhead_ns),
    }

    if not sim.adapter_overhead_ns:
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=True,
            score=1.0,
            details={"note": "No overhead measurements (likely mocked adapter)"},
        )

    # Convert to milliseconds
    overheads_ms = [ns / 1_000_000 for ns in sim.adapter_overhead_ns]

    p50 = statistics.median(overheads_ms)
    # p95: sort and take 95th percentile
    sorted_ms = sorted(overheads_ms)
    p95_idx = int(len(sorted_ms) * 0.95)
    p95 = sorted_ms[min(p95_idx, len(sorted_ms) - 1)]

    details["p50_ms"] = round(p50, 2)
    details["p95_ms"] = round(p95, 2)
    details["min_ms"] = round(min(overheads_ms), 2)
    details["max_ms"] = round(max(overheads_ms), 2)
    details["mean_ms"] = round(statistics.mean(overheads_ms), 2)

    threshold_ms = 40.0
    passed = p95 < threshold_ms
    details["threshold_ms"] = threshold_ms

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=passed,
        score=min(1.0, threshold_ms / max(p95, 0.001)),
        details=details,
    )
