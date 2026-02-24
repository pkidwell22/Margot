"""
LOBSTER2-007: Candidate Validation + Shadow Replay — tests.

39 test cases covering the four-stage validation chain: static analysis,
generated tests, shadow replay, regression fixtures, decision records,
promotion mechanics, and edge cases.
"""

import json
import logging
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest

import app.services.candidate_validation as cv_module
import app.services.skill_generator as sg_module
from app.services.candidate_validation import (
    REGRESSION_FIXTURES,
    CandidateValidationService,
)
from app.services.skill_generator import SkillGenerator


# ── Fixture helpers ──────────────────────────────────────────────────────────


def _make_trace(**overrides) -> dict:
    """Build a minimal valid trace with 2 LinkedIn steps, 1 verification, ui_not_found failure."""
    base = {
        "schema_version": 1,
        "run_id": "run-abc-123",
        "runtime": "ralph",
        "task_hash": "abc123hash",
        "task_text": "Apply to job on LinkedIn",
        "steps": [
            {
                "iteration": 1,
                "loop_name": "main",
                "cycle": 0,
                "action": "click",
                "params": {
                    "selector": {
                        "role": "button",
                        "text": "Next",
                        "ariaLabel": "Continue to next step",
                    }
                },
                "recorded_flow_active": "apply_flow",
                "result_success": True,
                "result_detail": "clicked",
                "url": "https://www.linkedin.com/jobs/apply/123",
                "timestamp": "2026-02-18T10:00:00Z",
                "elapsed_ms": 150,
            },
            {
                "iteration": 2,
                "loop_name": "main",
                "cycle": 0,
                "action": "fill",
                "params": {"element": "input[name=email]"},
                "recorded_flow_active": "apply_flow",
                "result_success": False,
                "result_detail": "element not found",
                "url": "https://linkedin.com/jobs/apply/123",
                "timestamp": "2026-02-18T10:00:01Z",
                "elapsed_ms": 200,
            },
        ],
        "verification": [
            {
                "iteration": 2,
                "loop_name": "main",
                "check_type": "success_criteria",
                "passed": False,
                "detail": "criteria not met",
                "timestamp": "2026-02-18T10:00:02Z",
            }
        ],
        "failure": {
            "code": "ui_not_found",
            "retriable": True,
            "retry_class": "bounded_retry",
            "failure_origin": "browser_tool",
            "message": "Could not locate required UI element.",
            "checkpoint": "loop:main",
            "raw_reason": None,
        },
        "recovery_attempts": [],
        "checkpoint": {
            "checkpoint_id": "",
            "last_verified_state": {},
            "next_action_hint": "Verify page structure",
        },
        "created_at": "2026-02-18T10:00:03Z",
    }
    for key, val in overrides.items():
        if key in base and isinstance(base[key], dict) and isinstance(val, dict):
            base[key].update(val)
        else:
            base[key] = val
    return base


def _make_valid_llm_response() -> dict:
    """Return an LLM response that passes validation."""
    return {
        "skill_name": "candidate_handle_linkedin_ui_not_found",
        "skill_py": (
            "import json\n\n"
            "async def execute(**kwargs) -> dict:\n"
            '    """Handle ui_not_found failure on linkedin.com.\n\n'
            "    Args:\n"
            "        **kwargs: Keyword arguments.\n\n"
            "    Returns:\n"
            "        dict with success status.\n"
            '    """\n'
            "    try:\n"
            '        return {"success": True, "action": "retry_with_fallback"}\n'
            "    except Exception as e:\n"
            '        return {"success": False, "error": str(e)}\n'
        ),
        "skill_meta": {
            "name": "candidate_handle_linkedin_ui_not_found",
            "description": "Handle ui_not_found failure on linkedin.com by retrying with fallback selectors.",
            "parameters": {"type": "object", "properties": {}, "required": []},
            "tags": ["candidate", "linkedin.com"],
        },
        "test_py": (
            "import pytest\n"
            "from skill import execute\n\n"
            "@pytest.mark.asyncio\n"
            "async def test_happy_path():\n"
            "    result = await execute()\n"
            '    assert result["success"] is True\n\n'
            "@pytest.mark.asyncio\n"
            "async def test_returns_dict():\n"
            "    result = await execute()\n"
            "    assert isinstance(result, dict)\n"
        ),
    }


# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture
def isolated_skills(tmp_path, monkeypatch):
    """Redirect all skill dirs to tmp_path for isolation."""
    gen_dir = tmp_path / "generated_skills"
    gen_dir.mkdir()
    registry = gen_dir / "registry.json"
    registry.write_text(json.dumps({"skills": {}, "version": 1}))

    candidates_dir = gen_dir / ".candidates"
    candidate_index = candidates_dir / "index.json"

    # Patch both modules — from-import creates separate bindings
    for mod_path in ("app.services.skill_generator", "app.services.candidate_validation"):
        monkeypatch.setattr(f"{mod_path}.GENERATED_SKILLS_DIR", gen_dir)
        monkeypatch.setattr(f"{mod_path}.REGISTRY_FILE", registry)
        monkeypatch.setattr(f"{mod_path}.CANDIDATES_DIR", candidates_dir)
        monkeypatch.setattr(f"{mod_path}.CANDIDATE_INDEX_FILE", candidate_index)

    return gen_dir


@pytest.fixture
def trace_dir(tmp_path, monkeypatch):
    """Create an isolated trace artifacts directory."""
    artifacts = tmp_path / "lobster2"
    traces = artifacts / "traces"
    traces.mkdir(parents=True)
    monkeypatch.setattr("app.config.settings.lobster2_artifacts_dir", str(artifacts))
    return traces


@pytest.fixture
def write_trace(trace_dir):
    """Helper to write a trace file and return the path."""

    def _write(trace_id: str, trace: dict):
        path = trace_dir / f"{trace_id}.json"
        path.write_text(json.dumps(trace))
        return path

    return _write


@pytest.fixture
def mock_llm():
    """Mock the LLM service to return a valid response."""
    response = _make_valid_llm_response()
    mock_completion = AsyncMock(return_value={"content": json.dumps(response)})
    with patch("app.services.llm_service.get_llm_service") as mock_get:
        mock_svc = AsyncMock()
        mock_svc.get_completion = mock_completion
        mock_get.return_value = mock_svc
        yield mock_completion


@pytest.fixture
async def created_candidate(isolated_skills, trace_dir, write_trace, mock_llm):
    """Create a candidate via 006 pipeline, returning (candidate_id, gen_dir)."""
    trace = _make_trace()
    write_trace("run-abc-123", trace)
    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("run-abc-123")
    assert result["success"] is True
    return result["candidate_id"], isolated_skills


# ── Test 1: Chain order — static fails → no tests/shadow run ────────────────


@pytest.mark.asyncio
async def test_static_fails_short_circuits(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """If static validation fails, tests and shadow replay never run."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())

    # Corrupt the skill code
    candidate_dir = gen_dir / ".candidates" / cid
    (candidate_dir / "skill.py").write_text("def not_execute(): pass\n")

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", wraps=svc._run_tests) as spy_tests, \
         patch.object(svc, "_shadow_replay", wraps=svc._shadow_replay) as spy_shadow:
        result = await svc.validate_candidate(cid)

    assert result["status"] == "rejected"
    spy_tests.assert_not_called()
    spy_shadow.assert_not_called()


# ── Test 2: Chain order — tests fail → no shadow run ────────────────────────


@pytest.mark.asyncio
async def test_tests_fail_short_circuits(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """If tests fail, shadow replay never runs."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": False, "output": "FAIL", "returncode": 1}) as mock_tests, \
         patch.object(svc, "_shadow_replay", wraps=svc._shadow_replay) as spy_shadow:
        result = await svc.validate_candidate(cid)

    assert result["status"] == "rejected"
    mock_tests.assert_called_once()
    spy_shadow.assert_not_called()


# ── Test 3: Explicit call-sequence assertion ────────────────────────────────


@pytest.mark.asyncio
async def test_call_sequence_order(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """Happy path calls stages in exact order: static → tests → shadow → regression → decision."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    svc = CandidateValidationService()
    call_order = []

    original_static = svc._run_static
    original_tests = svc._run_tests
    original_shadow = svc._shadow_replay
    original_regression = svc._check_regression_fixtures
    original_decision = svc._write_decision_record

    def spy_static(*a, **kw):
        call_order.append("static")
        return original_static(*a, **kw)

    async def spy_tests(*a, **kw):
        call_order.append("tests")
        return {"passed": True, "output": "", "returncode": 0}

    async def spy_shadow(*a, **kw):
        call_order.append("shadow")
        return {"success": True, "result": {"success": True}}

    async def spy_regression(*a, **kw):
        call_order.append("regression")
        return {"passed": True}

    def spy_decision(*a, **kw):
        call_order.append("decision")
        return original_decision(*a, **kw)

    with patch.object(svc, "_run_static", side_effect=spy_static), \
         patch.object(svc, "_run_tests", side_effect=spy_tests), \
         patch.object(svc, "_shadow_replay", side_effect=spy_shadow), \
         patch.object(svc, "_check_regression_fixtures", side_effect=spy_regression), \
         patch.object(svc, "_write_decision_record", side_effect=spy_decision):
        result = await svc.validate_candidate(cid)

    assert result["success"] is True
    assert call_order == ["static", "tests", "shadow", "regression", "decision"]


# ── Test 4: Static code validation failure → rejected ───────────────────────


@pytest.mark.asyncio
async def test_static_code_fail_rejected(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Candidate with invalid code → rejected."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())

    candidate_dir = gen_dir / ".candidates" / cid
    (candidate_dir / "skill.py").write_text("import os; os.system('rm -rf /')\n")

    svc = CandidateValidationService()
    result = await svc.validate_candidate(cid)
    assert result["status"] == "rejected"
    assert result["shadow_result"] == "fail"


# ── Test 5: Static meta validation failure → rejected ───────────────────────


@pytest.mark.asyncio
async def test_static_meta_fail_rejected(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Candidate with invalid meta → rejected."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())

    candidate_dir = gen_dir / ".candidates" / cid
    # Bad meta: missing required fields
    (candidate_dir / "skill_meta.json").write_text(json.dumps({"bad": True}))

    svc = CandidateValidationService()
    result = await svc.validate_candidate(cid)
    assert result["status"] == "rejected"


# ── Test 6: Generated tests failure → rejected ─────────────────────────────


@pytest.mark.asyncio
async def test_generated_tests_fail_rejected(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Failing tests → rejected."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())

    svc = CandidateValidationService()
    with patch.object(
        svc, "_run_tests",
        return_value={"passed": False, "output": "AssertionError", "returncode": 1},
    ):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "rejected"
    assert "tests failed" in result["rationale"].lower()


# ── Test 7: Shadow replay pass → validated (flag off) ───────────────────────


@pytest.mark.asyncio
async def test_shadow_pass_validated_flag_off(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """Shadow pass with promotion flag off → status=validated, promote=false."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "validated"
    assert result["promote"] is False
    assert result["shadow_result"] == "pass"


# ── Test 8: Shadow replay fail → rejected ───────────────────────────────────


@pytest.mark.asyncio
async def test_shadow_fail_rejected(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Shadow replay failure → rejected."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": False, "error": "execute returned False"}):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "rejected"
    assert result["shadow_result"] == "fail"


# ── Test 9: Full happy path → promoted ──────────────────────────────────────


@pytest.mark.asyncio
async def test_full_happy_path_promoted(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """Shadow pass + flag on + positive delta → promoted."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", True)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "promoted"
    assert result["promote"] is True
    assert result["shadow_result"] == "pass"


# ── Test 10: Shadow replay timeout → rejected ──────────────────────────────


@pytest.mark.asyncio
async def test_shadow_timeout_rejected(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Shadow replay timeout → rejected."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": False, "error": "Shadow replay timed out after 30s"}):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "rejected"
    assert "timed out" in result["rationale"]


# ── Test 11: Shadow replay exception → rejected ────────────────────────────


@pytest.mark.asyncio
async def test_shadow_exception_rejected(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Shadow replay exception → rejected."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": False, "error": "Shadow replay exception: ImportError"}):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "rejected"
    assert "exception" in result["rationale"].lower()


# ── Test 12: Decision record has exact contract fields ──────────────────────


@pytest.mark.asyncio
async def test_decision_record_contract_fields(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """decision_record.json has all required fields."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        await svc.validate_candidate(cid)

    decision_path = gen_dir / ".candidates" / cid / "decision_record.json"
    assert decision_path.exists()
    record = json.loads(decision_path.read_text())
    assert set(record.keys()) == {
        "candidate_id", "trace_id", "shadow_result",
        "improvement_delta", "promote", "rationale", "decided_at",
    }
    assert record["candidate_id"] == cid
    assert record["trace_id"] == "run-abc-123"


# ── Test 13: Decision record written on success ─────────────────────────────


@pytest.mark.asyncio
async def test_decision_record_written_on_success(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """Decision record exists after successful validation."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        await svc.validate_candidate(cid)

    assert (gen_dir / ".candidates" / cid / "decision_record.json").exists()


# ── Test 14: Decision record written on rejection ───────────────────────────


@pytest.mark.asyncio
async def test_decision_record_written_on_rejection(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Decision record exists after rejection."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())

    candidate_dir = gen_dir / ".candidates" / cid
    (candidate_dir / "skill.py").write_text("def not_execute(): pass\n")

    svc = CandidateValidationService()
    result = await svc.validate_candidate(cid)
    assert result["status"] == "rejected"
    assert (candidate_dir / "decision_record.json").exists()

    # Contract: decision record delta must have all three fields even on early rejection
    dr = json.loads((candidate_dir / "decision_record.json").read_text())
    delta = dr["improvement_delta"]
    assert "success_change" in delta
    assert "retry_change" in delta
    assert "blocker_change" in delta
    assert delta["success_change"] == 0
    assert delta["blocker_change"].startswith("unchanged_")

    # Same contract on the returned result
    assert result["improvement_delta"]["success_change"] == 0
    assert result["improvement_delta"]["retry_change"] == 0
    assert result["improvement_delta"]["blocker_change"].startswith("unchanged_")


# ── Test 15: Improvement delta — shadow pass ────────────────────────────────


def test_improvement_delta_shadow_pass():
    """Shadow pass → success_change=1."""
    svc = CandidateValidationService()
    trace = _make_trace()
    delta = svc._compute_improvement_delta(trace, {"success": True})
    assert delta["success_change"] == 1
    assert delta["blocker_change"] == "resolved_ui_not_found"


# ── Test 16: Improvement delta — shadow fail ────────────────────────────────


def test_improvement_delta_shadow_fail():
    """Shadow fail → success_change=0."""
    svc = CandidateValidationService()
    trace = _make_trace()
    delta = svc._compute_improvement_delta(trace, {"success": False})
    assert delta["success_change"] == 0
    assert delta["blocker_change"] == "unchanged_ui_not_found"


# ── Test 17: Improvement delta — recovery_attempts → retry_change ───────────


def test_improvement_delta_retry_change():
    """Trace with recovery_attempts → retry_change equals len(attempts)."""
    svc = CandidateValidationService()
    trace = _make_trace(recovery_attempts=[{"attempt": 1}, {"attempt": 2}])
    delta = svc._compute_improvement_delta(trace, {"success": True})
    assert delta["retry_change"] == 2


# ── Test 18: Improvement delta — blocker_change resolved/unchanged ──────────


def test_improvement_delta_blocker_change():
    """Blocker change reflects shadow outcome."""
    svc = CandidateValidationService()
    trace = _make_trace()
    delta_pass = svc._compute_improvement_delta(trace, {"success": True})
    delta_fail = svc._compute_improvement_delta(trace, {"success": False})
    assert delta_pass["blocker_change"].startswith("resolved_")
    assert delta_fail["blocker_change"].startswith("unchanged_")


# ── Test 19: Promotion eligible — success_change > 0 ───────────────────────


def test_promotion_eligible_success_change():
    """success_change > 0 → eligible."""
    svc = CandidateValidationService()
    decision = svc._make_promotion_decision({"success_change": 1, "retry_change": 0, "blocker_change": "resolved_x"})
    assert decision["eligible"] is True


# ── Test 20: Promotion eligible — retry_change > 0 ─────────────────────────


def test_promotion_eligible_retry_change():
    """retry_change > 0 → eligible."""
    svc = CandidateValidationService()
    decision = svc._make_promotion_decision({"success_change": 0, "retry_change": 3, "blocker_change": "unchanged_x"})
    assert decision["eligible"] is True


# ── Test 21: Promotion eligible — blocker resolved ─────────────────────────


def test_promotion_eligible_blocker_resolved():
    """blocker_change starts with resolved_ → eligible."""
    svc = CandidateValidationService()
    decision = svc._make_promotion_decision({"success_change": 0, "retry_change": 0, "blocker_change": "resolved_ui_not_found"})
    assert decision["eligible"] is True


# ── Test 22: Promotion not eligible — all zero ─────────────────────────────


def test_promotion_not_eligible_all_zero():
    """No positive metrics → not eligible."""
    svc = CandidateValidationService()
    decision = svc._make_promotion_decision({"success_change": 0, "retry_change": 0, "blocker_change": "unchanged_x"})
    assert decision["eligible"] is False


# ── Test 23: Flag off → validated, promote=false ───────────────────────────


@pytest.mark.asyncio
async def test_flag_off_validated_not_promoted(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """Promotion flag off → validated, not promoted."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "validated"
    assert result["promote"] is False


# ── Test 24: Flag on → files in live dir ───────────────────────────────────


@pytest.mark.asyncio
async def test_flag_on_files_in_live_dir(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """After promotion, skill files exist in live directory."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", True)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "promoted"
    live_dir = gen_dir / "candidate_handle_linkedin_ui_not_found"
    assert live_dir.exists()
    assert (live_dir / "skill.py").exists()
    assert (live_dir / "skill_meta.json").exists()


# ── Test 25: Flag on → registry.json updated ──────────────────────────────


@pytest.mark.asyncio
async def test_flag_on_registry_updated(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """After promotion, registry.json contains the promoted skill."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", True)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        result = await svc.validate_candidate(cid)

    registry = json.loads((gen_dir / "registry.json").read_text())
    assert "candidate_handle_linkedin_ui_not_found" in registry["skills"]
    meta = registry["skills"]["candidate_handle_linkedin_ui_not_found"]
    assert meta["promoted_from_candidate"] == cid


# ── Test 26: Candidate status updated in record.json ───────────────────────


@pytest.mark.asyncio
async def test_status_updated_in_record(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """After validation, candidate_record.json status is updated."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        await svc.validate_candidate(cid)

    record = json.loads(
        (gen_dir / ".candidates" / cid / "candidate_record.json").read_text()
    )
    assert record["status"] == "validated"


# ── Test 27: Candidate status updated in index.json ────────────────────────


@pytest.mark.asyncio
async def test_status_updated_in_index(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """After validation, index.json status is updated."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        await svc.validate_candidate(cid)

    index = json.loads((gen_dir / ".candidates" / "index.json").read_text())
    assert index["candidates"][cid]["status"] == "validated"


# ── Test 28: Event — skill.candidate.validated emitted ─────────────────────


@pytest.mark.asyncio
async def test_event_validated_emitted(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch, caplog,
):
    """Validated candidate emits skill.candidate.validated event."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    svc = CandidateValidationService()
    with caplog.at_level(logging.INFO, logger="app.services.candidate_validation"), \
         patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        await svc.validate_candidate(cid)

    event_logs = [r for r in caplog.records if "SKILL_CANDIDATE" in r.message]
    assert any(
        "skill.candidate.validated" in r.message for r in event_logs
    )


# ── Test 29: Event — skill.candidate.promoted emitted ─────────────────────


@pytest.mark.asyncio
async def test_event_promoted_emitted(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch, caplog,
):
    """Promoted candidate emits skill.candidate.promoted event."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", True)

    svc = CandidateValidationService()
    with caplog.at_level(logging.INFO, logger="app.services.candidate_validation"), \
         patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        await svc.validate_candidate(cid)

    event_logs = [r for r in caplog.records if "SKILL_CANDIDATE" in r.message]
    assert any(
        "skill.candidate.promoted" in r.message for r in event_logs
    )


# ── Test 30: Event — skill.candidate.rejected emitted ─────────────────────


@pytest.mark.asyncio
async def test_event_rejected_emitted(
    isolated_skills, trace_dir, write_trace, created_candidate, caplog,
):
    """Rejected candidate emits skill.candidate.rejected event."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())

    candidate_dir = gen_dir / ".candidates" / cid
    (candidate_dir / "skill.py").write_text("def not_execute(): pass\n")

    svc = CandidateValidationService()
    with caplog.at_level(logging.INFO, logger="app.services.candidate_validation"):
        await svc.validate_candidate(cid)

    event_logs = [r for r in caplog.records if "SKILL_CANDIDATE" in r.message]
    assert any(
        "skill.candidate.rejected" in r.message for r in event_logs
    )


# ── Test 31: Idempotent re-validation ──────────────────────────────────────


@pytest.mark.asyncio
async def test_idempotent_revalidation(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """Re-running validation overwrites decision record cleanly."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    svc = CandidateValidationService()
    mock_kwargs = {
        "_run_tests": {"passed": True, "output": "", "returncode": 0},
        "_shadow_replay": {"success": True, "result": {"success": True}},
        "_check_regression_fixtures": {"passed": True},
    }
    with patch.object(svc, "_run_tests", return_value=mock_kwargs["_run_tests"]), \
         patch.object(svc, "_shadow_replay", return_value=mock_kwargs["_shadow_replay"]), \
         patch.object(svc, "_check_regression_fixtures", return_value=mock_kwargs["_check_regression_fixtures"]):
        r1 = await svc.validate_candidate(cid)
        r2 = await svc.validate_candidate(cid)

    assert r1["status"] == r2["status"] == "validated"
    # Decision record exists and is valid
    dr = json.loads(
        (gen_dir / ".candidates" / cid / "decision_record.json").read_text()
    )
    assert dr["shadow_result"] == "pass"


# ── Test 32: trace_id=None uses source_trace_id ────────────────────────────


@pytest.mark.asyncio
async def test_trace_id_none_uses_source(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """When trace_id is None, falls back to candidate's source_trace_id."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())

    svc = CandidateValidationService()
    # Just verify it doesn't fail with "no trace_id"
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}), \
         patch("app.config.settings.enable_candidate_skill_promotion", False):
        result = await svc.validate_candidate(cid, trace_id=None)

    assert result["success"] is True
    assert result["trace_id"] == "run-abc-123"


# ── Test 33: Candidate not found → error ───────────────────────────────────


@pytest.mark.asyncio
async def test_candidate_not_found(isolated_skills, trace_dir):
    """Non-existent candidate → error_type=not_found."""
    svc = CandidateValidationService()
    result = await svc.validate_candidate("nonexistent-id")
    assert result["success"] is False
    assert result["error_type"] == "not_found"


# ── Test 34: Replay kwargs contain all trace fields ────────────────────────


def test_replay_kwargs_contain_trace_fields():
    """_build_replay_kwargs returns all expected keys from trace."""
    svc = CandidateValidationService()
    trace = _make_trace()
    kwargs = svc._build_replay_kwargs(trace)
    assert "task_text" in kwargs
    assert "failure_code" in kwargs
    assert "domain" in kwargs
    assert "checkpoint_sequence" in kwargs
    assert "fallback_selectors" in kwargs
    assert kwargs["domain"] == "linkedin.com"
    assert kwargs["failure_code"] == "ui_not_found"


# ── Test 35: Regression fixture pass → promotion allowed ───────────────────


@pytest.mark.asyncio
async def test_regression_fixture_pass(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """Regression fixtures passing allows promotion to proceed."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", True)

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "promoted"


# ── Test 36: Regression fixture fail → rejected with fixture name ──────────


@pytest.mark.asyncio
async def test_regression_fixture_fail_rejected(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Regression fixture failure → rejected, rationale mentions fixture name."""
    cid, _ = created_candidate
    write_trace("run-abc-123", _make_trace())

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={
             "passed": False,
             "rationale": "Regression fixture 'linkedin_happy_path' expected success but got failure",
         }):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "rejected"
    assert "linkedin_happy_path" in result["rationale"]


# ── Test 37: Promotion collision → rejected, not overwritten ───────────────


@pytest.mark.asyncio
async def test_promotion_collision_rejected(
    isolated_skills, trace_dir, write_trace, created_candidate, monkeypatch,
):
    """If live skill already exists, promotion is blocked."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", True)

    # Pre-create a live skill with the same name
    live_dir = gen_dir / "candidate_handle_linkedin_ui_not_found"
    live_dir.mkdir()
    (live_dir / "skill.py").write_text("# existing live skill\n")

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        result = await svc.validate_candidate(cid)

    assert result["status"] == "validated"
    assert result["promote"] is False
    assert "already exists" in result["rationale"]

    # Original live skill untouched
    assert (live_dir / "skill.py").read_text() == "# existing live skill\n"


# ── Test 38: Rejected candidate stays in .candidates/ ──────────────────────


@pytest.mark.asyncio
async def test_rejected_stays_in_candidates(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Rejected candidate files remain in .candidates/, not in live dir or registry."""
    cid, gen_dir = created_candidate
    write_trace("run-abc-123", _make_trace())

    candidate_dir = gen_dir / ".candidates" / cid
    (candidate_dir / "skill.py").write_text("def not_execute(): pass\n")

    svc = CandidateValidationService()
    result = await svc.validate_candidate(cid)
    assert result["status"] == "rejected"

    # Still in .candidates/
    assert candidate_dir.exists()
    assert (candidate_dir / "skill.py").exists()

    # Not in live dir
    live_dir = gen_dir / "candidate_handle_linkedin_ui_not_found"
    assert not live_dir.exists()

    # Not in registry
    registry = json.loads((gen_dir / "registry.json").read_text())
    assert "candidate_handle_linkedin_ui_not_found" not in registry["skills"]


# ── Test 39: Corrupt trace → error_type=invalid_input ──────────────────────


@pytest.mark.asyncio
async def test_corrupt_trace_invalid_input(
    isolated_skills, trace_dir, write_trace, created_candidate,
):
    """Corrupt trace file → error_type=invalid_input."""
    cid, gen_dir = created_candidate

    # Write a corrupt trace file
    trace_path = trace_dir / "run-abc-123.json"
    trace_path.write_text("{invalid json!!!")

    svc = CandidateValidationService()
    result = await svc.validate_candidate(cid)
    assert result["success"] is False
    assert result["error_type"] == "invalid_input"
