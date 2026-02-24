import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.services.recovery_orchestrator import RecoveryOrchestrator


def _write_trace(
    artifacts_dir: Path, trace_id: str, failure_code: str = "ui_not_found"
):
    traces_dir = artifacts_dir / "traces"
    traces_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "run_id": trace_id,
        "runtime": "ralph",
        "task_hash": "abc",
        "task_text": "Apply to one job",
        "steps": [],
        "verification": [],
        "failure": {
            "code": failure_code,
            "retriable": failure_code
            not in {"auth_required", "captcha_blocked", "permission_blocked"},
            "retry_class": "bounded_retry",
            "failure_origin": "site_ui",
            "message": "failed",
            "checkpoint": "loop:main",
            "raw_reason": "x",
        },
        "recovery_attempts": [],
        "checkpoint": {
            "checkpoint_id": "loop:main",
            "last_verified_state": {"url": "https://linkedin.com/jobs"},
            "next_action_hint": "Try fallback selector",
        },
        "created_at": "2026-02-19T00:00:00Z",
    }
    (traces_dir / f"{trace_id}.json").write_text(json.dumps(payload))


@pytest.mark.asyncio
async def test_non_retriable_stops_immediately(tmp_path):
    _write_trace(tmp_path, "run-auth", failure_code="auth_required")

    orchestrator = RecoveryOrchestrator(
        artifacts_dir=str(tmp_path),
        max_attempts=2,
    )

    result = await orchestrator.run(
        run_id="run-auth",
        goal="Apply on LinkedIn",
        trace_id="run-auth",
    )

    assert result["status"] == "stopped"
    assert result["stopped_reason"] == "non_retriable"
    assert result["retries_used"] == 0

    state = json.loads((tmp_path / "recovery" / "run-auth.json").read_text())
    assert state["status"] == "stopped"
    assert state["attempt"] == 0


@pytest.mark.asyncio
async def test_recovery_happy_path_marks_recovered(tmp_path):
    _write_trace(tmp_path, "run-ok", failure_code="ui_not_found")

    skill_generator = AsyncMock()
    candidate_validation = AsyncMock()
    skill_generator.create_candidate_from_trace.return_value = {
        "success": True,
        "candidate_id": "cand-1",
    }
    candidate_validation.validate_candidate.return_value = {
        "success": True,
        "status": "validated",
    }
    candidate_validation.shadow_replay_candidate.return_value = {
        "success": True,
    }

    orchestrator = RecoveryOrchestrator(
        skill_generator=skill_generator,
        candidate_validation=candidate_validation,
        artifacts_dir=str(tmp_path),
        max_attempts=2,
    )

    result = await orchestrator.run(
        run_id="run-ok",
        goal="Apply on LinkedIn",
        trace_id="run-ok",
    )

    assert result["status"] == "recovered"
    assert result["retries_used"] == 1

    trace = json.loads((tmp_path / "traces" / "run-ok.json").read_text())
    assert len(trace["recovery_attempts"]) == 1
    assert trace["recovery_attempts"][0]["candidate_id"] == "cand-1"
    assert trace["recovery_attempts"][0]["replay_outcome"] == "pass"


@pytest.mark.asyncio
async def test_recovery_stops_on_budget_exhaustion(tmp_path):
    _write_trace(tmp_path, "run-fail", failure_code="ui_not_found")

    skill_generator = AsyncMock()
    candidate_validation = AsyncMock()
    skill_generator.create_candidate_from_trace.return_value = {
        "success": True,
        "candidate_id": "cand-fail",
    }
    candidate_validation.validate_candidate.return_value = {
        "success": True,
        "status": "rejected",
    }
    candidate_validation.shadow_replay_candidate.return_value = {
        "success": False,
        "error": "still failing",
    }

    orchestrator = RecoveryOrchestrator(
        skill_generator=skill_generator,
        candidate_validation=candidate_validation,
        artifacts_dir=str(tmp_path),
        max_attempts=2,
    )

    result = await orchestrator.run(
        run_id="run-fail",
        goal="Apply on LinkedIn",
        trace_id="run-fail",
    )

    assert result["status"] == "stopped"
    assert result["stopped_reason"] == "max_attempts"
    assert result["retries_used"] == 2

    trace = json.loads((tmp_path / "traces" / "run-fail.json").read_text())
    assert len(trace["recovery_attempts"]) == 2


@pytest.mark.asyncio
async def test_recovery_is_idempotent_for_terminal_run_state(tmp_path):
    _write_trace(tmp_path, "run-done", failure_code="ui_not_found")
    recovery_dir = tmp_path / "recovery"
    recovery_dir.mkdir(parents=True, exist_ok=True)
    expected = {
        "status": "stopped",
        "failure_code": "ui_not_found",
        "retries_used": 2,
        "stopped_reason": "max_attempts",
        "user_message": "Recovery stopped after reaching retry budget.",
    }
    (recovery_dir / "run-done.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "run_id": "run-done",
                "goal": "Apply",
                "status": "stopped",
                "attempt": 2,
                "max_attempts": 2,
                "last_checkpoint_id": "loop:main",
                "last_verified_state": {},
                "next_action_hint": "Try later",
                "failure_envelope": {"code": "ui_not_found"},
                "updated_at": "2026-02-19T00:00:00Z",
                "final_payload": expected,
            }
        )
    )

    skill_generator = AsyncMock()
    candidate_validation = AsyncMock()

    orchestrator = RecoveryOrchestrator(
        skill_generator=skill_generator,
        candidate_validation=candidate_validation,
        artifacts_dir=str(tmp_path),
        max_attempts=2,
    )

    result = await orchestrator.run(
        run_id="run-done",
        goal="Apply on LinkedIn",
        trace_id="run-done",
    )

    assert result == expected
    skill_generator.create_candidate_from_trace.assert_not_called()
    candidate_validation.validate_candidate.assert_not_called()
