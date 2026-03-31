"""Stream assembly scorer for C013-C014 (AGNOSTIC-401)."""

from __future__ import annotations

import json
from typing import Any

from ..types import CertResult, CertTestCase, SimulationResult


def score_streamed_assembly(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C013: Validate that streamed tool call chunks assemble correctly.

    Checks all accumulated tool calls have non-empty IDs, function names,
    and valid JSON arguments.
    """
    details: dict[str, Any] = {
        "total_chunks": len(sim.raw_chunks),
        "total_tool_calls": sim.total_tool_calls,
    }

    if sim.total_tool_calls == 0:
        details["error"] = "No tool calls to validate assembly"
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=False,
            score=0.0,
            details=details,
        )

    issues = []
    for turn in sim.turns:
        for i, tc in enumerate(turn.tool_calls):
            tc_id = tc.get("id", "")
            func_name = tc.get("function", {}).get("name", "")
            func_args = tc.get("function", {}).get("arguments", "")

            if not tc_id:
                issues.append(f"turn {turn.iteration} tc {i}: empty ID")
            if not func_name:
                issues.append(f"turn {turn.iteration} tc {i}: empty function name")
            if func_args:
                try:
                    json.loads(func_args)
                except json.JSONDecodeError:
                    issues.append(f"turn {turn.iteration} tc {i}: invalid JSON arguments")

    details["issues"] = issues
    passed = len(issues) == 0
    score_val = 1.0 - (len(issues) / max(sim.total_tool_calls, 1))

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=passed,
        score=max(0.0, score_val),
        details=details,
    )


def score_usage_optionality(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C014: Turn completes regardless of usage data presence.

    Pass as long as the simulation completed (has final content or finish_reason).
    We just note whether usage was present.
    """
    details: dict[str, Any] = {
        "total_chunks": len(sim.raw_chunks),
        "has_usage": sim.total_prompt_tokens > 0 or sim.total_completion_tokens > 0,
        "prompt_tokens": sim.total_prompt_tokens,
        "completion_tokens": sim.total_completion_tokens,
    }

    # Pass if simulation completed successfully
    completed = bool(sim.final_content) or sim.finish_reason is not None
    details["completed"] = completed

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=completed,
        score=1.0 if completed else 0.0,
        details=details,
    )


def score(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Route to appropriate stream scorer."""
    scorer = test_case.validation.custom_scorer

    if scorer == "streamed_assembly":
        return score_streamed_assembly(test_case, sim)
    elif scorer == "usage_optionality":
        return score_usage_optionality(test_case, sim)

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=False,
        score=0.0,
        error=f"Unknown stream scorer: {scorer}",
    )
