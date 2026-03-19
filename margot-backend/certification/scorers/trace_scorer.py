"""Trace completeness scorer for C015 (AGNOSTIC-401)."""

from __future__ import annotations

from typing import Any

from ..types import CertResult, CertTestCase, SimulationResult


def score(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C015: Verify simulation produced all data needed for trace events.

    Checks: at least one turn with finish_reason, tool calls with IDs and
    function names, and a final content response.
    """
    details: dict[str, Any] = {
        "turns": len(sim.turns),
        "total_tool_calls": sim.total_tool_calls,
        "has_final_content": bool(sim.final_content),
    }

    issues = []

    # Must have at least one turn
    if not sim.turns:
        issues.append("no turns produced")
    else:
        # At least one turn must have a finish_reason
        has_finish = any(t.finish_reason is not None for t in sim.turns)
        details["has_finish_reason"] = has_finish
        if not has_finish:
            issues.append("no turn has finish_reason")

        # All tool calls must have IDs and function names
        for turn in sim.turns:
            for i, tc in enumerate(turn.tool_calls):
                if not tc.get("id"):
                    issues.append(f"turn {turn.iteration} tc {i}: missing ID")
                if not tc.get("function", {}).get("name"):
                    issues.append(f"turn {turn.iteration} tc {i}: missing function name")

    # Must have final content or tool-call-only response
    if not sim.final_content and sim.total_tool_calls == 0:
        issues.append("no final content and no tool calls")

    details["issues"] = issues
    passed = len(issues) == 0

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=passed,
        score=1.0 if passed else 0.0,
        details=details,
    )
