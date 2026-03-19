"""Profile promotion proposal generator (AGNOSTIC-401).

Reads scorecards, compares against thresholds, and proposes profile diffs.
Does NOT auto-apply changes — generates proposals for human review.
"""

from __future__ import annotations

import logging
from typing import Any

from .thresholds import CERTIFIED, FALLBACK_ASSISTED, HARD_FAIL_TESTS
from .types import Scorecard

logger = logging.getLogger(__name__)


def _majority_pass(scorecard: Scorecard, test_id: str) -> bool:
    """Check if a test passed by majority vote."""
    results = scorecard.results.get(test_id, [])
    if not results:
        return False
    passed = sum(1 for r in results if r.passed)
    return passed > len(results) / 2


def _check_hard_fails(scorecard: Scorecard) -> list[str]:
    """Check for hard fail conditions that disqualify from both tiers."""
    fails = []
    for test_id in HARD_FAIL_TESTS:
        if not _majority_pass(scorecard, test_id):
            results = scorecard.results.get(test_id, [])
            if results:
                fails.append(f"{test_id} ({results[0].test_name}): FAILED")
    return fails


def _meets_certified(scorecard: Scorecard) -> tuple[bool, list[str]]:
    """Check if scorecard meets certified thresholds."""
    issues = []

    if scorecard.tool_success_rate < CERTIFIED["tool_success_rate"]:
        issues.append(
            f"tool_success_rate {scorecard.tool_success_rate:.2%} "
            f"< {CERTIFIED['tool_success_rate']:.0%}"
        )
    if scorecard.tool_choice_obedience_rate < CERTIFIED["tool_choice_obedience_rate"]:
        issues.append(
            f"tool_choice_obedience {scorecard.tool_choice_obedience_rate:.2%} "
            f"< {CERTIFIED['tool_choice_obedience_rate']:.0%}"
        )
    if scorecard.malformed_recovery_rate < CERTIFIED["malformed_recovery_rate"]:
        issues.append(
            f"malformed_recovery {scorecard.malformed_recovery_rate:.2%} "
            f"< {CERTIFIED['malformed_recovery_rate']:.0%}"
        )
    if scorecard.json_validity_rate < CERTIFIED["json_validity_rate"]:
        issues.append(
            f"json_validity {scorecard.json_validity_rate:.2%} "
            f"< {CERTIFIED['json_validity_rate']:.0%}"
        )
    if scorecard.memory_parse_rate < CERTIFIED["memory_parse_rate"]:
        issues.append(
            f"memory_parse {scorecard.memory_parse_rate:.2%} "
            f"< {CERTIFIED['memory_parse_rate']:.0%}"
        )
    if scorecard.hallucinated_results_count > CERTIFIED["hallucinated_results_max"]:
        issues.append(
            f"hallucinations {scorecard.hallucinated_results_count} "
            f"> {CERTIFIED['hallucinated_results_max']}"
        )
    if scorecard.trace_completeness_rate < CERTIFIED["trace_completeness_rate"]:
        issues.append(
            f"trace_completeness {scorecard.trace_completeness_rate:.2%} "
            f"< {CERTIFIED['trace_completeness_rate']:.0%}"
        )
    if scorecard.streamed_assembly_rate < CERTIFIED["streamed_assembly_rate"]:
        issues.append(
            f"streamed_assembly {scorecard.streamed_assembly_rate:.2%} "
            f"< {CERTIFIED['streamed_assembly_rate']:.0%}"
        )
    if scorecard.tool_failure_rate > CERTIFIED["fallback_rate_max"]:
        issues.append(
            f"fallback_rate {scorecard.tool_failure_rate:.2%} "
            f"> {CERTIFIED['fallback_rate_max']:.0%}"
        )
    if scorecard.overhead_p95_ms > CERTIFIED["overhead_p95_ms_max"]:
        issues.append(
            f"overhead_p95 {scorecard.overhead_p95_ms:.1f}ms "
            f"> {CERTIFIED['overhead_p95_ms_max']}ms"
        )

    return len(issues) == 0, issues


def _meets_fallback(scorecard: Scorecard) -> tuple[bool, list[str]]:
    """Check if scorecard meets fallback-assisted thresholds."""
    issues = []

    if scorecard.tool_success_rate < FALLBACK_ASSISTED["tool_success_rate"]:
        issues.append(
            f"tool_success_rate {scorecard.tool_success_rate:.2%} "
            f"< {FALLBACK_ASSISTED['tool_success_rate']:.0%}"
        )
    if scorecard.hallucinated_results_count > FALLBACK_ASSISTED["hallucinated_results_max"]:
        issues.append(
            f"hallucinations {scorecard.hallucinated_results_count} "
            f"> {FALLBACK_ASSISTED['hallucinated_results_max']}"
        )
    if scorecard.trace_completeness_rate < FALLBACK_ASSISTED["trace_completeness_rate"]:
        issues.append(
            f"trace_completeness {scorecard.trace_completeness_rate:.2%} "
            f"< {FALLBACK_ASSISTED['trace_completeness_rate']:.0%}"
        )
    if scorecard.tool_failure_rate > FALLBACK_ASSISTED["tool_failure_rate_max"]:
        issues.append(
            f"tool_failure_rate {scorecard.tool_failure_rate:.2%} "
            f"> {FALLBACK_ASSISTED['tool_failure_rate_max']:.0%}"
        )
    if scorecard.overhead_p95_ms > FALLBACK_ASSISTED["overhead_p95_ms_max"]:
        issues.append(
            f"overhead_p95 {scorecard.overhead_p95_ms:.1f}ms "
            f"> {FALLBACK_ASSISTED['overhead_p95_ms_max']}ms"
        )

    return len(issues) == 0, issues


def _classify_reliability(rate: float) -> str:
    """Map a success rate to a reliability classifier."""
    if rate >= 0.95:
        return "high"
    elif rate >= 0.80:
        return "medium"
    elif rate >= 0.50:
        return "low"
    return "untested"


def propose(scorecard: Scorecard) -> dict[str, Any]:
    """Generate a promotion proposal from a scorecard.

    Returns a dict with proposed changes and rationale.
    """
    model_id = scorecard.model_id
    proposal: dict[str, Any] = {
        "model_id": model_id,
        "scorecard_file": None,  # Caller fills in
        "hard_fails": [],
        "proposed_tier": "experimental",
        "proposed_tool_call_reliability": "untested",
        "proposed_json_reliability": "untested",
        "proposed_allowed_runtimes": ["chat"],
        "certified_issues": [],
        "fallback_issues": [],
        "rationale": "",
    }

    # Check hard fails
    hard_fails = _check_hard_fails(scorecard)
    if hard_fails:
        proposal["hard_fails"] = hard_fails
        proposal["rationale"] = (
            f"Hard fail: {', '.join(hard_fails)}. "
            f"Model stays experimental or unsupported."
        )
        return proposal

    # Check certified
    cert_ok, cert_issues = _meets_certified(scorecard)
    proposal["certified_issues"] = cert_issues

    if cert_ok:
        proposal["proposed_tier"] = "certified"
        proposal["proposed_allowed_runtimes"] = ["chat", "scheduled_task"]
        proposal["rationale"] = "Meets all certified thresholds."
    else:
        # Check fallback
        fb_ok, fb_issues = _meets_fallback(scorecard)
        proposal["fallback_issues"] = fb_issues

        if fb_ok:
            proposal["proposed_tier"] = "fallback"
            proposal["proposed_allowed_runtimes"] = ["chat"]
            proposal["rationale"] = (
                f"Meets fallback-assisted thresholds. "
                f"Certified gaps: {'; '.join(cert_issues)}"
            )
        else:
            proposal["rationale"] = (
                f"Fails both certified and fallback thresholds. "
                f"Certified gaps: {'; '.join(cert_issues)}. "
                f"Fallback gaps: {'; '.join(fb_issues)}"
            )

    # Classify reliability
    proposal["proposed_tool_call_reliability"] = _classify_reliability(
        scorecard.tool_success_rate
    )
    proposal["proposed_json_reliability"] = _classify_reliability(
        scorecard.json_validity_rate
    )

    # Update scorecard fields
    scorecard.proposed_tier = proposal["proposed_tier"]
    scorecard.tier_rationale = proposal["rationale"]

    return proposal


def format_proposal(proposal: dict[str, Any]) -> str:
    """Format a proposal as human-readable text."""
    lines = [
        f"PROPOSAL: {proposal['model_id']}",
        f"  tier: experimental -> {proposal['proposed_tier']}",
        f"  tool_call_reliability: untested -> {proposal['proposed_tool_call_reliability']}",
        f"  json_reliability: untested -> {proposal['proposed_json_reliability']}",
        f"  allowed_runtimes: {{chat}} -> {{{', '.join(proposal['proposed_allowed_runtimes'])}}}",
    ]

    if proposal["hard_fails"]:
        lines.append(f"  HARD FAILS: {proposal['hard_fails']}")
    if proposal["certified_issues"]:
        lines.append(f"  Certified gaps: {proposal['certified_issues']}")
    if proposal["fallback_issues"]:
        lines.append(f"  Fallback gaps: {proposal['fallback_issues']}")

    lines.append(f"  Rationale: {proposal['rationale']}")

    if proposal.get("scorecard_file"):
        lines.append(f"  Evidence: {proposal['scorecard_file']}")

    return "\n".join(lines)
