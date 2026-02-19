"""
LOBSTER2-010: Deterministic Fixture Builders.

Shared fixture factories for eval scenarios across packs A-F.
All fixtures are deterministic (no random/time-based values unless seeded).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import AsyncMock, MagicMock

DETERMINISTIC_SEED = 42

# ── Trace Fixtures ─────────────────────────────────────────────────────────


def build_trace_fixture(
    *,
    trace_id: str = "eval-trace-001",
    runtime: str = "ralph",
    task_hash: str = "eval-hash-abc",
    task_text: str = "Apply to one job",
    domain: str = "linkedin.com",
    failure_code: str = "ui_not_found",
    failure_retriable: Optional[bool] = None,
    failure_message: str = "failed",
    checkpoint_id: str = "loop:main",
    next_action_hint: str = "Try fallback selector",
    steps: Optional[List[Dict[str, Any]]] = None,
    verification: Optional[List[Dict[str, Any]]] = None,
    recovery_attempts: Optional[List[Dict[str, Any]]] = None,
    **overrides: Any,
) -> Dict[str, Any]:
    """Build a deterministic trace dict matching the §3.3 schema."""
    non_retriable = {"auth_required", "captcha_blocked", "permission_blocked"}
    if failure_retriable is None:
        failure_retriable = failure_code not in non_retriable

    default_steps = steps if steps is not None else [
        {
            "iteration": 0,
            "loop_name": "main",
            "action": "browser_click",
            "params": {"ref": "e1"},
            "result_success": True,
            "url": f"https://{domain}/jobs",
        }
    ]

    default_verification = verification if verification is not None else [
        {
            "iteration": 0,
            "loop_name": "main",
            "check_type": "success_criteria",
            "passed": False,
            "detail": "Verification failed",
        }
    ]

    payload = {
        "schema_version": 1,
        "run_id": trace_id,
        "runtime": runtime,
        "task_hash": task_hash,
        "task_text": task_text,
        "steps": default_steps,
        "verification": default_verification,
        "failure": {
            "code": failure_code,
            "retriable": failure_retriable,
            "retry_class": "no_retry" if not failure_retriable else "bounded_retry",
            "failure_origin": "site_ui",
            "message": failure_message,
            "checkpoint": checkpoint_id,
            "raw_reason": "eval_fixture",
        },
        "recovery_attempts": recovery_attempts or [],
        "checkpoint": {
            "checkpoint_id": checkpoint_id,
            "last_verified_state": {"url": f"https://{domain}/jobs"},
            "next_action_hint": next_action_hint,
        },
        "created_at": "2026-02-19T00:00:00Z",
    }
    payload.update(overrides)
    return payload


def write_trace_fixture(artifacts_dir: Path, trace_id: str, **kwargs: Any) -> Path:
    """Write a trace fixture to the artifacts directory. Returns trace file path."""
    trace = build_trace_fixture(trace_id=trace_id, **kwargs)
    traces_dir = artifacts_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    path = traces_dir / f"{trace_id}.json"
    path.write_text(json.dumps(trace, indent=2))
    return path


# ── Recovery State Fixtures ────────────────────────────────────────────────


def build_recovery_state_fixture(
    *,
    run_id: str = "eval-run-001",
    goal: str = "Apply on LinkedIn",
    status: str = "running",
    attempt: int = 1,
    max_attempts: int = 2,
    failure_code: str = "ui_not_found",
    next_action_hint: str = "Try fallback selector",
    final_payload: Optional[Dict[str, Any]] = None,
    **overrides: Any,
) -> Dict[str, Any]:
    """Build a deterministic recovery run-state dict matching §8.2A."""
    payload: Dict[str, Any] = {
        "schema_version": 1,
        "run_id": run_id,
        "goal": goal,
        "status": status,
        "attempt": attempt,
        "max_attempts": max_attempts,
        "last_checkpoint_id": "loop:main",
        "last_verified_state": {"url": "https://linkedin.com/jobs"},
        "next_action_hint": next_action_hint,
        "failure_envelope": {
            "code": failure_code,
            "retriable": failure_code not in {
                "auth_required", "captcha_blocked", "permission_blocked",
            },
        },
        "updated_at": "2026-02-19T00:00:00Z",
    }
    if final_payload is not None:
        payload["final_payload"] = final_payload
    payload.update(overrides)
    return payload


def write_recovery_state(
    artifacts_dir: Path, run_id: str, **kwargs: Any,
) -> Path:
    """Write a recovery run-state to the artifacts directory."""
    state = build_recovery_state_fixture(run_id=run_id, **kwargs)
    recovery_dir = artifacts_dir / "recovery"
    recovery_dir.mkdir(parents=True, exist_ok=True)
    path = recovery_dir / f"{run_id}.json"
    path.write_text(json.dumps(state, indent=2))
    return path


# ── Candidate Fixtures ─────────────────────────────────────────────────────


def build_candidate_fixture(
    *,
    candidate_id: str = "eval-cand-001",
    trace_id: str = "eval-trace-001",
    success: bool = True,
    status: str = "validated",
    shadow_result: str = "pass",
    improvement_delta: Optional[Dict[str, Any]] = None,
    **overrides: Any,
) -> Dict[str, Any]:
    """Build a deterministic candidate result dict."""
    payload = {
        "success": success,
        "candidate_id": candidate_id,
        "trace_id": trace_id,
        "shadow_result": shadow_result,
        "improvement_delta": improvement_delta or {
            "success_change": 1 if success else 0,
            "retry_change": 0,
            "blocker_change": "resolved_ui_not_found" if success else "unchanged_ui_not_found",
        },
        "promote": success,
        "status": status,
        "rationale": "Positive improvement" if success else "No improvement",
    }
    payload.update(overrides)
    return payload


# ── Policy Fixtures ────────────────────────────────────────────────────────


def build_policy_fixture(
    *,
    allowed_tools: Optional[List[str]] = None,
    mode: str = "enforce",
) -> Dict[str, Any]:
    """Build inputs for evaluate_tool_policy testing."""
    if allowed_tools is None:
        allowed_tools = ["browser_click", "browser_type", "browser_snapshot"]
    return {
        "allowed_tools": allowed_tools,
        "mode": mode,
    }


# ── Mock Playwright (Upwork adapter) ──────────────────────────────────────

# Phase snapshots reused from test_upwork_adapter.py patterns
_SEARCH_RESULTS_SNAPSHOT = (
    "[ref=e1] Web Developer job - Hourly $50-80\n"
    "[ref=e2] React Developer - Fixed-price $500\n"
    "10 results found for developer jobs on Upwork"
)

_JOB_DETAIL_SNAPSHOT = (
    "Job Description: Build a React dashboard.\n"
    "Budget: $50/hr. Skills: React, TypeScript.\n"
    "About the client: Verified payment.\n"
    "[ref=e5] Submit a Proposal"
)

_PROPOSAL_FORM_SNAPSHOT = (
    "[ref=e10] Cover Letter textarea for your proposal\n"
    "[ref=e11] Rate per hour amount input\n"
    "Proposal form — fill all required fields."
)

_FILLED_FORM_SNAPSHOT = (
    "Cover Letter: I am interested in this role.\n"
    "Rate: $50/hour.\n"
    "[ref=e20] Submit proposal button"
)

_SUBMITTED_SNAPSHOT = "Your proposal was submitted successfully!"


def build_upwork_mock_playwright(
    *,
    stop_after: Optional[str] = None,
    blocker_at: Optional[str] = None,
    blocker_snapshot: str = "",
    blocker_url: str = "",
) -> AsyncMock:
    """Build a state-based mock playwright for Upwork adapter scenarios.

    Args:
        stop_after: Stop progressing after this checkpoint (e.g. "open_job_detail")
        blocker_at: Inject a blocker snapshot at this checkpoint
        blocker_snapshot: The snapshot text for the blocker
        blocker_url: URL override for the blocker
    """
    mock = AsyncMock()
    state = {"phase": "init", "typed": False}

    phase_snapshots = {
        "init": "Upwork homepage - browse jobs",
        "search_results": _SEARCH_RESULTS_SNAPSHOT,
        "job_detail": _JOB_DETAIL_SNAPSHOT,
        "proposal_form": _PROPOSAL_FORM_SNAPSHOT,
        "filled_form": _FILLED_FORM_SNAPSHOT,
        "submitted": _SUBMITTED_SNAPSHOT,
        "blocker": blocker_snapshot,
    }

    phase_urls = {
        "init": "https://www.upwork.com/",
        "search_results": "https://www.upwork.com/nx/search/jobs/?q=developer&sort=recency",
        "job_detail": "https://www.upwork.com/jobs/~01abc123",
        "proposal_form": "https://www.upwork.com/ab/proposals/job/~01abc123/apply",
        "filled_form": "https://www.upwork.com/ab/proposals/job/~01abc123/apply",
        "submitted": "https://www.upwork.com/ab/proposals/job/~01abc123/apply",
        "blocker": blocker_url or "https://www.upwork.com/",
    }

    # Map checkpoints to phases
    checkpoint_to_phase = {
        "open_search_results": "search_results",
        "open_job_detail": "job_detail",
        "verify_apply_cta": "job_detail",
        "open_proposal_form": "proposal_form",
        "fill_required_fields": "filled_form",
        "submit_or_block": "submitted",
    }

    async def mock_call_tool(tool, params=None):
        if tool == "browser_snapshot":
            return {"success": True, "content": phase_snapshots.get(state["phase"], "")}
        if tool == "browser_tab_list":
            url = phase_urls.get(state["phase"], "https://www.upwork.com/")
            return {"success": True, "content": f"Tab 1: {url}"}
        if tool == "browser_navigate":
            nav_url = (params or {}).get("url", "")
            if "search/jobs" in nav_url or "nx/search" in nav_url:
                state["phase"] = "search_results"
            return {"success": True, "content": "Navigated"}
        if tool == "browser_click":
            if state["phase"] == "search_results":
                state["phase"] = "job_detail"
            elif state["phase"] == "job_detail":
                state["phase"] = "proposal_form"
            elif state["phase"] in ("proposal_form", "filled_form"):
                state["phase"] = "submitted"
            return {"success": True, "content": "Clicked"}
        if tool == "browser_type":
            if state["phase"] == "proposal_form":
                state["typed"] = True
                state["phase"] = "filled_form"
            return {"success": True, "content": "Typed"}
        if tool == "browser_evaluate":
            return {"success": True, "content": "{}"}
        return {"success": True}

    mock.call_tool = AsyncMock(side_effect=mock_call_tool)
    mock._state = state
    return mock
