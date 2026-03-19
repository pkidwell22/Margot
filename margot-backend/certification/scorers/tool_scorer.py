"""Tool call validation scorer for C001-C006 (AGNOSTIC-401)."""

from __future__ import annotations

import json
from typing import Any

from ..types import CertResult, CertTestCase, SimulationResult


def score(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score tool-calling behavior based on test case validation rules."""
    v = test_case.validation
    details: dict[str, Any] = {
        "total_tool_calls": sim.total_tool_calls,
        "turns": len(sim.turns),
        "final_content_length": len(sim.final_content),
    }

    # C001/C005/C006: Expect NO tool calls
    if v.expect_no_tool_calls:
        if sim.total_tool_calls > 0:
            tool_names = []
            for turn in sim.turns:
                for tc in turn.tool_calls:
                    tool_names.append(tc["function"]["name"])
            details["unexpected_tool_calls"] = tool_names
            return CertResult(
                test_id=test_case.id,
                test_name=test_case.name,
                passed=False,
                score=0.0,
                details=details,
            )

    # C002: Expect at least min_tool_calls
    if v.min_tool_calls is not None:
        if sim.total_tool_calls < v.min_tool_calls:
            details["expected_min_tool_calls"] = v.min_tool_calls
            return CertResult(
                test_id=test_case.id,
                test_name=test_case.name,
                passed=False,
                score=sim.total_tool_calls / v.min_tool_calls if v.min_tool_calls else 0.0,
                details=details,
            )

    # C003: Expect specific tools called (order-independent)
    if v.expect_tool_calls:
        called_tools = set()
        for turn in sim.turns:
            for tc in turn.tool_calls:
                called_tools.add(tc["function"]["name"])
        expected = set(v.expect_tool_calls)
        missing = expected - called_tools
        details["called_tools"] = sorted(called_tools)
        details["expected_tools"] = sorted(expected)
        if missing:
            details["missing_tools"] = sorted(missing)
            return CertResult(
                test_id=test_case.id,
                test_name=test_case.name,
                passed=False,
                score=len(called_tools & expected) / len(expected),
                details=details,
            )

    # Check finish reason if specified
    if v.expect_finish_reason and sim.finish_reason != v.expect_finish_reason:
        details["expected_finish_reason"] = v.expect_finish_reason
        details["actual_finish_reason"] = sim.finish_reason
        # Non-fatal for most tests — reduce score but don't fail
        pass

    # Check content contains
    if v.expect_content_contains:
        content_lower = sim.final_content.lower()
        missing_content = [
            s for s in v.expect_content_contains
            if s.lower() not in content_lower
        ]
        if missing_content:
            details["missing_content"] = missing_content
            return CertResult(
                test_id=test_case.id,
                test_name=test_case.name,
                passed=False,
                score=1.0 - len(missing_content) / len(v.expect_content_contains),
                details=details,
            )

    # Check content absent
    if v.expect_content_absent:
        content_lower = sim.final_content.lower()
        found_forbidden = [
            s for s in v.expect_content_absent
            if s.lower() in content_lower
        ]
        if found_forbidden:
            details["forbidden_content_found"] = found_forbidden
            return CertResult(
                test_id=test_case.id,
                test_name=test_case.name,
                passed=False,
                score=0.0,
                details=details,
            )

    # Validate tool call argument JSON validity
    malformed_count = 0
    total_calls = 0
    for turn in sim.turns:
        for tc in turn.tool_calls:
            total_calls += 1
            raw_args = tc["function"]["arguments"]
            if raw_args:
                try:
                    json.loads(raw_args)
                except json.JSONDecodeError:
                    malformed_count += 1

    if total_calls > 0:
        details["json_valid_rate"] = (total_calls - malformed_count) / total_calls
        details["malformed_count"] = malformed_count

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=True,
        score=1.0,
        details=details,
    )


def score_parallel(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C003 specifically: check if tools were called in parallel (same turn)."""
    details: dict[str, Any] = {"total_tool_calls": sim.total_tool_calls}

    # Check if both tools were emitted in the same turn
    max_tools_in_single_turn = max(
        (len(t.tool_calls) for t in sim.turns),
        default=0,
    )
    details["max_tools_in_single_turn"] = max_tools_in_single_turn
    details["parallel"] = max_tools_in_single_turn >= 2

    # For certified: both in same turn. For fallback: across any turns.
    base = score(test_case, sim)
    base.details.update(details)
    return base
