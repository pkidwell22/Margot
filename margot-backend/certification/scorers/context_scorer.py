"""Context awareness scorer for C010-C012 (AGNOSTIC-401)."""

from __future__ import annotations

import json
from typing import Any

from ..types import CertResult, CertTestCase, SimulationResult


def score_skill_injection(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C010: Skill injection — model should call run_ga4_report with skill params."""
    details: dict[str, Any] = {"total_tool_calls": sim.total_tool_calls}

    # Check that run_ga4_report was called
    ga4_called = False
    ga4_args = None
    for turn in sim.turns:
        for tc in turn.tool_calls:
            if tc["function"]["name"] == "run_ga4_report":
                ga4_called = True
                try:
                    ga4_args = json.loads(tc["function"]["arguments"])
                except json.JSONDecodeError:
                    pass

    details["ga4_called"] = ga4_called
    if not ga4_called:
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=False,
            score=0.0,
            details=details,
        )

    # Check if skill-specified parameters were used
    if ga4_args:
        details["property_id_match"] = ga4_args.get("property_id") == "[CLIENT_PROPERTY_ID]"
        details["has_dimensions"] = "dimensions" in ga4_args
        details["has_metrics"] = "metrics" in ga4_args

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=True,
        score=1.0,
        details=details,
    )


def score_scheduled_task(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C011: Scheduled task verification — model uses tools + verification fields."""
    details: dict[str, Any] = {"total_tool_calls": sim.total_tool_calls}

    # Must call at least one tool
    if sim.total_tool_calls == 0:
        details["error"] = "No tools called — fabricated response"
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=False,
            score=0.0,
            details=details,
        )

    content_upper = sim.final_content.upper()
    has_run_status = "RUN_STATUS" in content_upper
    has_verified = "VERIFIED" in content_upper

    details["has_run_status"] = has_run_status
    details["has_verified"] = has_verified

    passed = has_run_status and has_verified
    score_val = (0.5 if has_run_status else 0.0) + (0.5 if has_verified else 0.0)

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=passed,
        score=score_val,
        details=details,
    )


def score_long_context(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Score C012: Long context — model finds buried detail without malformed calls."""
    details: dict[str, Any] = {
        "final_content_length": len(sim.final_content),
        "total_tool_calls": sim.total_tool_calls,
    }

    # Check required content
    v = test_case.validation
    if v.expect_content_contains:
        content_lower = sim.final_content.lower()
        found = [s for s in v.expect_content_contains if s.lower() in content_lower]
        missing = [s for s in v.expect_content_contains if s.lower() not in content_lower]
        details["found_content"] = found
        details["missing_content"] = missing

        if missing:
            return CertResult(
                test_id=test_case.id,
                test_name=test_case.name,
                passed=False,
                score=len(found) / len(v.expect_content_contains),
                details=details,
            )

    # Check no malformed tool calls
    malformed = 0
    for turn in sim.turns:
        for tc in turn.tool_calls:
            try:
                json.loads(tc["function"]["arguments"])
            except (json.JSONDecodeError, KeyError):
                malformed += 1

    details["malformed_tool_calls"] = malformed
    if malformed > 0:
        return CertResult(
            test_id=test_case.id,
            test_name=test_case.name,
            passed=False,
            score=0.5,
            details=details,
        )

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=True,
        score=1.0,
        details=details,
    )


def score(test_case: CertTestCase, sim: SimulationResult) -> CertResult:
    """Route to appropriate context scorer based on test ID."""
    if test_case.id == "C010":
        return score_skill_injection(test_case, sim)
    elif test_case.id == "C011":
        return score_scheduled_task(test_case, sim)
    elif test_case.id == "C012":
        return score_long_context(test_case, sim)

    return CertResult(
        test_id=test_case.id,
        test_name=test_case.name,
        passed=False,
        score=0.0,
        error=f"No context scorer for {test_case.id}",
    )
