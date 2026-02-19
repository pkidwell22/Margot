"""
LOBSTER2-006: Candidate Skill Builder from Trace — tests.

24 test cases covering deterministic IDs, trace extraction, happy path,
validation gates, registry isolation, and defense-in-depth guards.
"""

import json
import logging
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

import app.services.skill_generator as skill_generator_module
from app.services.skill_generator import (
    CANDIDATES_DIR,
    CANDIDATE_INDEX_FILE,
    GENERATED_SKILLS_DIR,
    REGISTRY_FILE,
    SkillGenerator,
    extract_trace_context,
)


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


@pytest.fixture
def isolated_skills(tmp_path, monkeypatch):
    """Redirect all skill dirs to tmp_path for isolation."""
    gen_dir = tmp_path / "generated_skills"
    gen_dir.mkdir()
    registry = gen_dir / "registry.json"
    registry.write_text(json.dumps({"skills": {}, "version": 1}))

    candidates_dir = gen_dir / ".candidates"
    candidate_index = candidates_dir / "index.json"

    monkeypatch.setattr("app.services.skill_generator.GENERATED_SKILLS_DIR", gen_dir)
    monkeypatch.setattr("app.services.skill_generator.REGISTRY_FILE", registry)
    monkeypatch.setattr("app.services.skill_generator.CANDIDATES_DIR", candidates_dir)
    monkeypatch.setattr(
        "app.services.skill_generator.CANDIDATE_INDEX_FILE", candidate_index
    )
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
    """Helper to write a trace file and return the trace_id."""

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


# ── Test 1: Candidate ID determinism ────────────────────────────────────────


def test_candidate_id_deterministic():
    """Same inputs → same ID. Different inputs → different ID."""
    id1 = SkillGenerator._compute_candidate_id(
        "run-1", "ui_not_found", "linkedin.com", "sig123"
    )
    id2 = SkillGenerator._compute_candidate_id(
        "run-1", "ui_not_found", "linkedin.com", "sig123"
    )
    id3 = SkillGenerator._compute_candidate_id(
        "run-2", "ui_not_found", "linkedin.com", "sig123"
    )
    assert id1 == id2
    assert id1 != id3
    assert len(id1) == 16
    assert all(c in "0123456789abcdef" for c in id1)


# ── Test 2: Selector signature determinism ──────────────────────────────────


def test_selector_signature_deterministic():
    """Same selectors in different order → same signature. Empty → ""."""
    sig1 = SkillGenerator._compute_selector_signature(["b", "a", "c"])
    sig2 = SkillGenerator._compute_selector_signature(["c", "a", "b"])
    sig3 = SkillGenerator._compute_selector_signature(["a", "b"])
    sig_empty = SkillGenerator._compute_selector_signature([])

    assert sig1 == sig2
    assert sig1 != sig3
    assert len(sig1) == 16
    assert sig_empty == ""


# ── Test 3: Domain extraction ───────────────────────────────────────────────


def test_extract_domain_from_steps():
    """Most frequent domain wins. No URLs → 'unknown'. www. stripped."""
    trace = _make_trace()
    ctx = extract_trace_context(trace)
    assert ctx["domain"] == "linkedin.com"

    # No URLs
    trace_no_urls = _make_trace(steps=[{"action": "wait", "params": {}}])
    ctx2 = extract_trace_context(trace_no_urls)
    assert ctx2["domain"] == "unknown"

    # www. prefix stripped
    trace_www = _make_trace(
        steps=[
            {"action": "click", "params": {}, "url": "https://www.example.com/page"},
        ]
    )
    ctx3 = extract_trace_context(trace_www)
    assert ctx3["domain"] == "example.com"


# ── Test 4: Checkpoint sequence extraction ──────────────────────────────────


def test_extract_checkpoint_sequence():
    """Verification entries → loop_name:check_type in order. Empty → []."""
    trace = _make_trace()
    ctx = extract_trace_context(trace)
    assert ctx["checkpoint_sequence"] == ["main:success_criteria"]

    # Multiple verifications
    trace_multi = _make_trace(
        verification=[
            {
                "loop_name": "main",
                "check_type": "pre_check",
                "passed": True,
                "iteration": 1,
                "detail": "",
                "timestamp": "",
            },
            {
                "loop_name": "main",
                "check_type": "success_criteria",
                "passed": False,
                "iteration": 2,
                "detail": "",
                "timestamp": "",
            },
        ]
    )
    ctx2 = extract_trace_context(trace_multi)
    assert ctx2["checkpoint_sequence"] == ["main:pre_check", "main:success_criteria"]

    # Empty verifications
    trace_empty = _make_trace(verification=[])
    ctx3 = extract_trace_context(trace_empty)
    assert ctx3["checkpoint_sequence"] == []


# ── Test 5: Fallback selectors — recorded flow ─────────────────────────────


def test_extract_fallback_selectors_recorded_flow():
    """Selector dicts → canonical key=value|key=value strings."""
    trace = _make_trace()
    ctx = extract_trace_context(trace)
    # First step has selector dict: ariaLabel, role, text (sorted)
    assert (
        "ariaLabel=Continue to next step|role=button|text=Next"
        in ctx["fallback_selectors"]
    )


# ── Test 6: Fallback selectors — element params ────────────────────────────


def test_extract_fallback_selectors_element_params():
    """Element string params extracted."""
    trace = _make_trace()
    ctx = extract_trace_context(trace)
    assert "input[name=email]" in ctx["fallback_selectors"]


# ── Test 7: Fallback selectors — deduplication ─────────────────────────────


def test_extract_fallback_selectors_deduplication():
    """Duplicate selectors across steps deduplicated."""
    trace = _make_trace(
        steps=[
            {
                "action": "click",
                "params": {"element": "button.submit"},
                "url": "https://example.com",
                "iteration": 1,
            },
            {
                "action": "click",
                "params": {"element": "button.submit"},
                "url": "https://example.com",
                "iteration": 2,
            },
            {
                "action": "click",
                "params": {"element": "button.cancel"},
                "url": "https://example.com",
                "iteration": 3,
            },
        ]
    )
    ctx = extract_trace_context(trace)
    assert ctx["fallback_selectors"] == ["button.submit", "button.cancel"]


# ── Test 8: Load trace — missing ────────────────────────────────────────────


def test_load_trace_missing_returns_none(isolated_skills, trace_dir):
    """Non-existent trace_id → None."""
    gen = SkillGenerator()
    result = gen._load_trace("non-existent-run-id")
    assert result is None


# ── Test 9: Load trace — corrupt ────────────────────────────────────────────


def test_load_trace_corrupt_returns_none(isolated_skills, trace_dir):
    """Corrupt JSON file → None."""
    corrupt_path = trace_dir / "corrupt-run.json"
    corrupt_path.write_text("{invalid json!!!")
    gen = SkillGenerator()
    result = gen._load_trace("corrupt-run")
    assert result is None


# ── Test 10: Happy path ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_candidate_happy_path(
    isolated_skills, trace_dir, write_trace, mock_llm
):
    """Full pipeline: success=True, files exist, index updated, registry untouched."""
    trace = _make_trace()
    write_trace("run-abc-123", trace)

    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("run-abc-123")

    assert result["success"] is True
    assert len(result["candidate_id"]) == 16
    assert all(c in "0123456789abcdef" for c in result["candidate_id"])
    assert result["trace_id"] == "run-abc-123"
    assert result["failure_code"] == "ui_not_found"
    assert result["domain"] == "linkedin.com"

    # Verify candidate files exist
    cid = result["candidate_id"]
    candidates_dir = isolated_skills / ".candidates"
    candidate_dir = candidates_dir / cid
    assert candidate_dir.exists()
    assert (candidate_dir / "skill.py").exists()
    assert (candidate_dir / "skill_meta.json").exists()
    assert (candidate_dir / "test_skill.py").exists()
    assert (candidate_dir / "candidate_record.json").exists()

    # Verify candidate_record.json
    record = json.loads((candidate_dir / "candidate_record.json").read_text())
    assert record["status"] == "quarantined"
    assert record["failure_fingerprint"]["domain"] == "linkedin.com"
    assert record["failure_fingerprint"]["failure_code"] == "ui_not_found"
    assert "selector_signature" in record["failure_fingerprint"]

    # Verify index.json updated
    index_path = candidates_dir / "index.json"
    assert index_path.exists()
    index = json.loads(index_path.read_text())
    assert cid in index["candidates"]

    # Verify live registry unchanged
    registry = json.loads((isolated_skills / "registry.json").read_text())
    assert registry["skills"] == {}


# ── Test 11: Validation failure — no persist ────────────────────────────────


@pytest.mark.asyncio
async def test_create_candidate_validation_failure_no_persist(
    isolated_skills, trace_dir, write_trace
):
    """LLM returns code without execute function → success=False, no files."""
    trace = _make_trace()
    write_trace("run-val-fail", trace)

    bad_response = _make_valid_llm_response()
    bad_response["skill_py"] = "def not_execute(): pass\n"

    mock_completion = AsyncMock(return_value={"content": json.dumps(bad_response)})
    with patch("app.services.llm_service.get_llm_service") as mock_get:
        mock_svc = AsyncMock()
        mock_svc.get_completion = mock_completion
        mock_get.return_value = mock_svc

        gen = SkillGenerator()
        result = await gen.create_candidate_from_trace("run-val-fail")

    assert result["success"] is False
    assert "validation failed" in result["error"].lower()

    # No .candidates/ directory should exist
    candidates_dir = isolated_skills / ".candidates"
    if candidates_dir.exists():
        # No candidate subdirectories
        assert list(candidates_dir.iterdir()) == [] or not any(
            p.is_dir() for p in candidates_dir.iterdir()
        )


# ── Test 12: Missing trace ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_create_candidate_missing_trace(isolated_skills, trace_dir):
    """Non-existent trace_id → success=False, error contains 'not found'."""
    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("does-not-exist")
    assert result["success"] is False
    assert "not found" in result["error"]


# ── Test 13: Event emitted ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_candidate_event_emitted(
    isolated_skills, trace_dir, write_trace, mock_llm, caplog
):
    """On success, caplog contains structured JSON with all required event fields."""
    trace = _make_trace()
    write_trace("run-event-test", trace)

    gen = SkillGenerator()
    with caplog.at_level(logging.INFO, logger="app.services.skill_generator"):
        result = await gen.create_candidate_from_trace("run-event-test")

    assert result["success"] is True

    # Find the SKILL_CANDIDATE log entry
    event_logs = [r for r in caplog.records if "SKILL_CANDIDATE" in r.message]
    assert len(event_logs) >= 1
    event_json = json.loads(event_logs[0].message.split("] ", 1)[1])
    assert event_json["event"] == "skill.candidate.generated"
    assert event_json["candidate_id"] == result["candidate_id"]
    assert event_json["trace_id"] == "run-event-test"
    assert event_json["failure_code"] == "ui_not_found"
    assert event_json["domain"] == "linkedin.com"
    assert event_json["status"] == "quarantined"


# ── Test 14: Registry isolation ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_registry_isolation(isolated_skills, trace_dir, write_trace, mock_llm):
    """After creating candidate, skill_registry.list_all() returns empty."""
    trace = _make_trace()
    write_trace("run-iso-test", trace)

    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("run-iso-test")
    assert result["success"] is True

    # Patch skill_registry to use the same isolated dir
    with patch(
        "app.services.skill_registry.REGISTRY_FILE", isolated_skills / "registry.json"
    ):
        from app.services.skill_registry import list_all

        skills = list_all()
    assert skills == []

    # registry.json itself is empty
    registry = json.loads((isolated_skills / "registry.json").read_text())
    assert registry["skills"] == {}


# ── Test 15: Candidate index accumulates ────────────────────────────────────


@pytest.mark.asyncio
async def test_candidate_index_accumulates(
    isolated_skills, trace_dir, write_trace, mock_llm
):
    """Create 2 candidates from different traces, both appear in index.json."""
    trace1 = _make_trace()
    trace2 = _make_trace(
        failure={"code": "captcha_blocked", "message": "Captcha detected"},
    )
    # Override run_id for trace2
    trace2["run_id"] = "run-xyz-456"
    write_trace("run-abc-123", trace1)
    write_trace("run-xyz-456", trace2)

    gen = SkillGenerator()
    r1 = await gen.create_candidate_from_trace("run-abc-123")
    r2 = await gen.create_candidate_from_trace("run-xyz-456")

    assert r1["success"] is True
    assert r2["success"] is True
    assert r1["candidate_id"] != r2["candidate_id"]

    index = json.loads((isolated_skills / ".candidates" / "index.json").read_text())
    assert r1["candidate_id"] in index["candidates"]
    assert r2["candidate_id"] in index["candidates"]


# ── Test 16: Failure fingerprint fields ─────────────────────────────────────


@pytest.mark.asyncio
async def test_failure_fingerprint_fields(
    isolated_skills, trace_dir, write_trace, mock_llm
):
    """candidate_record.json fingerprint has exactly: domain, checkpoint, failure_code, selector_signature."""
    trace = _make_trace()
    write_trace("run-fp-test", trace)

    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("run-fp-test")
    assert result["success"] is True

    record = json.loads(
        (
            isolated_skills
            / ".candidates"
            / result["candidate_id"]
            / "candidate_record.json"
        ).read_text()
    )
    fp = record["failure_fingerprint"]
    assert set(fp.keys()) == {
        "domain",
        "checkpoint",
        "failure_code",
        "selector_signature",
    }
    assert fp["domain"] == "linkedin.com"
    assert fp["failure_code"] == "ui_not_found"
    assert isinstance(fp["selector_signature"], str)
    assert isinstance(fp["checkpoint"], str)


# ── Test 17: Idempotent overwrite ───────────────────────────────────────────


@pytest.mark.asyncio
async def test_candidate_idempotent_overwrite(
    isolated_skills, trace_dir, write_trace, mock_llm
):
    """Same trace twice → same candidate_id, files overwritten cleanly."""
    trace = _make_trace()
    write_trace("run-idem-test", trace)

    gen = SkillGenerator()
    r1 = await gen.create_candidate_from_trace("run-idem-test")
    r2 = await gen.create_candidate_from_trace("run-idem-test")

    assert r1["success"] is True
    assert r2["success"] is True
    assert r1["candidate_id"] == r2["candidate_id"]

    # Files still exist and are valid
    cdir = isolated_skills / ".candidates" / r1["candidate_id"]
    assert (cdir / "skill.py").exists()
    assert (cdir / "candidate_record.json").exists()


# ── Test 18: Existing create_skill unchanged ────────────────────────────────


@pytest.mark.asyncio
async def test_existing_create_skill_unchanged(isolated_skills):
    """create_skill() still works identically, no .candidates/ involvement."""
    valid_response = {
        "skill_name": "test_normal_skill",
        "skill_py": (
            "import json\n\n"
            "async def execute(**kwargs) -> dict:\n"
            '    """Test skill.\n\n'
            "    Args:\n"
            "        **kwargs: Args.\n\n"
            "    Returns:\n"
            "        dict result.\n"
            '    """\n'
            '    return {"success": True}\n'
        ),
        "skill_meta": {
            "name": "test_normal_skill",
            "description": "A test skill.",
            "parameters": {"type": "object", "properties": {}, "required": []},
            "tags": ["test"],
        },
        "test_py": (
            "import pytest\n"
            "from skill import execute\n\n"
            "@pytest.mark.asyncio\n"
            "async def test_it():\n"
            "    r = await execute()\n"
            '    assert r["success"]\n\n'
            "@pytest.mark.asyncio\n"
            "async def test_type():\n"
            "    assert isinstance(await execute(), dict)\n"
        ),
    }

    mock_completion = AsyncMock(return_value={"content": json.dumps(valid_response)})
    with patch("app.services.llm_service.get_llm_service") as mock_get:
        mock_svc = AsyncMock()
        mock_svc.get_completion = mock_completion
        mock_get.return_value = mock_svc

        gen = SkillGenerator()
        # Mock _run_tests to pass
        with patch.object(
            gen,
            "_run_tests",
            return_value={"passed": True, "output": "", "returncode": 0},
        ):
            result = await gen.create_skill("Create a test skill")

    assert result["success"] is True
    assert result["skill_name"] == "test_normal_skill"

    # .candidates/ should not be involved
    candidates_dir = isolated_skills / ".candidates"
    if candidates_dir.exists():
        assert not any(
            p.is_dir() and p.name != "__pycache__" for p in candidates_dir.iterdir()
        )


# ── Test 19: Reject non-canonical failure code ─────────────────────────────


@pytest.mark.asyncio
async def test_reject_non_canonical_failure_code(
    isolated_skills, trace_dir, write_trace
):
    """Trace with failure.code='custom_error' → success=False, no persist."""
    trace = _make_trace()
    trace["failure"]["code"] = "custom_error"
    write_trace("run-bad-code", trace)

    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("run-bad-code")
    assert result["success"] is False
    assert "not a canonical FailureCode" in result["error"]


# ── Test 20: Reject missing failure code ────────────────────────────────────


@pytest.mark.asyncio
async def test_reject_missing_failure_code(isolated_skills, trace_dir, write_trace):
    """Trace with missing failure dict → success=False."""
    trace = _make_trace()
    del trace["failure"]
    write_trace("run-no-failure", trace)

    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("run-no-failure")
    assert result["success"] is False


# ── Test 21: Executor rejects dot-prefix name ──────────────────────────────


@pytest.mark.asyncio
async def test_executor_rejects_dotprefix_name():
    """skill_executor.run('.candidates/xyz', {}) returns error."""
    from app.services.skill_executor import run

    result = await run(".candidates/xyz", {})
    assert result["success"] is False
    assert "Invalid skill name" in result["error"]


# ── Test 22: Executor rejects path traversal ───────────────────────────────


@pytest.mark.asyncio
async def test_executor_rejects_path_traversal():
    """skill_executor.run('../etc/passwd', {}) returns error."""
    from app.services.skill_executor import run

    result = await run("../etc/passwd", {})
    assert result["success"] is False
    assert "Invalid skill name" in result["error"]


# ── Test 23: Checkpoint prefers trace checkpoint_id ─────────────────────────


def test_checkpoint_prefers_trace_checkpoint_id():
    """Trace with checkpoint.checkpoint_id → fingerprint checkpoint uses it."""
    trace = _make_trace()
    trace["checkpoint"] = {
        "checkpoint_id": "loop:main",
        "last_verified_state": {},
        "next_action_hint": "retry",
    }
    ctx = extract_trace_context(trace)
    assert ctx["checkpoint"] == "loop:main"


# ── Test 24: Checkpoint falls back to verification ──────────────────────────


def test_checkpoint_falls_back_to_verification():
    """Trace without checkpoint.checkpoint_id → checkpoint derived from verification."""
    trace = _make_trace()
    trace["checkpoint"] = {
        "checkpoint_id": "",
        "last_verified_state": {},
        "next_action_hint": "",
    }
    ctx = extract_trace_context(trace)
    # Should be derived from last verification entry: main:success_criteria
    assert ctx["checkpoint"] == "main:success_criteria"

    # No verification → runtime:finalize
    trace_no_v = _make_trace(
        verification=[],
        checkpoint={
            "checkpoint_id": "",
            "last_verified_state": {},
            "next_action_hint": "",
        },
    )
    ctx2 = extract_trace_context(trace_no_v)
    assert ctx2["checkpoint"] == "runtime:finalize"


# ── Test 25: Reject non-candidate skill_name from LLM ───────────────────────


@pytest.mark.asyncio
async def test_reject_non_candidate_skill_name_from_llm(
    isolated_skills, trace_dir, write_trace
):
    """Generated skill_name must start with candidate_."""
    trace = _make_trace()
    write_trace("run-name-prefix", trace)

    bad_response = _make_valid_llm_response()
    bad_response["skill_name"] = "handle_linkedin_ui_not_found"
    bad_response["skill_meta"]["name"] = "handle_linkedin_ui_not_found"

    mock_completion = AsyncMock(return_value={"content": json.dumps(bad_response)})
    with patch("app.services.llm_service.get_llm_service") as mock_get:
        mock_svc = AsyncMock()
        mock_svc.get_completion = mock_completion
        mock_get.return_value = mock_svc

        gen = SkillGenerator()
        result = await gen.create_candidate_from_trace("run-name-prefix")

    assert result["success"] is False
    assert "must start with 'candidate_'" in result["error"]


# ── Test 26: Reject mismatched candidate skill_meta.name ─────────────────────


@pytest.mark.asyncio
async def test_reject_mismatched_candidate_meta_name(
    isolated_skills, trace_dir, write_trace
):
    """Generated skill_meta.name must match skill_name and candidate prefix."""
    trace = _make_trace()
    write_trace("run-meta-mismatch", trace)

    bad_response = _make_valid_llm_response()
    bad_response["skill_name"] = "candidate_valid_name"
    bad_response["skill_meta"]["name"] = "candidate_other_name"

    mock_completion = AsyncMock(return_value={"content": json.dumps(bad_response)})
    with patch("app.services.llm_service.get_llm_service") as mock_get:
        mock_svc = AsyncMock()
        mock_svc.get_completion = mock_completion
        mock_get.return_value = mock_svc

        gen = SkillGenerator()
        result = await gen.create_candidate_from_trace("run-meta-mismatch")

    assert result["success"] is False
    assert "skill_meta.name must match skill_name" in result["error"]


# ── Test 27: Candidate index updates are file-locked ─────────────────────────


@pytest.mark.skipif(
    skill_generator_module.fcntl is None, reason="fcntl not available on this platform"
)
def test_candidate_index_write_uses_file_lock(isolated_skills):
    """Index update acquires and releases file lock around write."""
    gen = SkillGenerator()
    fingerprint = {
        "domain": "linkedin.com",
        "checkpoint": "loop:main",
        "failure_code": "ui_not_found",
        "selector_signature": "abc123",
    }

    with patch.object(skill_generator_module.fcntl, "flock") as mock_flock:
        gen._update_candidate_index("abc123def4567890", "run-1", fingerprint)

    lock_ops = [call.args[1] for call in mock_flock.call_args_list]
    assert skill_generator_module.fcntl.LOCK_EX in lock_ops
    assert skill_generator_module.fcntl.LOCK_UN in lock_ops
    assert (isolated_skills / ".candidates" / "index.lock").exists()


# ── LOBSTER2-007: Status transition regression tests ─────────────────────────


@pytest.mark.asyncio
async def test_candidate_status_transitions_to_validated(
    isolated_skills, trace_dir, write_trace, mock_llm, monkeypatch,
):
    """Create candidate (quarantined) → validate → status becomes validated."""
    import app.services.candidate_validation as cv_module

    # Patch candidate_validation module constants too
    candidates_dir = isolated_skills / ".candidates"
    candidate_index = candidates_dir / "index.json"
    monkeypatch.setattr(cv_module, "GENERATED_SKILLS_DIR", isolated_skills)
    monkeypatch.setattr(cv_module, "REGISTRY_FILE", isolated_skills / "registry.json")
    monkeypatch.setattr(cv_module, "CANDIDATES_DIR", candidates_dir)
    monkeypatch.setattr(cv_module, "CANDIDATE_INDEX_FILE", candidate_index)
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", False)

    trace = _make_trace()
    write_trace("run-status-test", trace)

    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("run-status-test")
    assert result["success"] is True
    cid = result["candidate_id"]

    # Verify initial status
    record = json.loads(
        (candidates_dir / cid / "candidate_record.json").read_text()
    )
    assert record["status"] == "quarantined"

    # Validate
    from app.services.candidate_validation import CandidateValidationService

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        val_result = await svc.validate_candidate(cid)

    assert val_result["status"] == "validated"

    # Verify updated status
    record = json.loads(
        (candidates_dir / cid / "candidate_record.json").read_text()
    )
    assert record["status"] == "validated"


@pytest.mark.asyncio
async def test_promoted_candidate_appears_in_live_registry(
    isolated_skills, trace_dir, write_trace, mock_llm, monkeypatch,
):
    """After promotion, the skill appears in the live registry."""
    import app.services.candidate_validation as cv_module

    candidates_dir = isolated_skills / ".candidates"
    candidate_index = candidates_dir / "index.json"
    monkeypatch.setattr(cv_module, "GENERATED_SKILLS_DIR", isolated_skills)
    monkeypatch.setattr(cv_module, "REGISTRY_FILE", isolated_skills / "registry.json")
    monkeypatch.setattr(cv_module, "CANDIDATES_DIR", candidates_dir)
    monkeypatch.setattr(cv_module, "CANDIDATE_INDEX_FILE", candidate_index)
    monkeypatch.setattr("app.config.settings.enable_candidate_skill_promotion", True)

    trace = _make_trace()
    write_trace("run-promo-test", trace)

    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("run-promo-test")
    assert result["success"] is True
    cid = result["candidate_id"]

    from app.services.candidate_validation import CandidateValidationService

    svc = CandidateValidationService()
    with patch.object(svc, "_run_tests", return_value={"passed": True, "output": "", "returncode": 0}), \
         patch.object(svc, "_shadow_replay", return_value={"success": True, "result": {"success": True}}), \
         patch.object(svc, "_check_regression_fixtures", return_value={"passed": True}):
        val_result = await svc.validate_candidate(cid)

    assert val_result["status"] == "promoted"

    # Verify it appears in live registry
    registry = json.loads((isolated_skills / "registry.json").read_text())
    assert "candidate_handle_linkedin_ui_not_found" in registry["skills"]
    assert registry["skills"]["candidate_handle_linkedin_ui_not_found"]["promoted_from_candidate"] == cid


@pytest.mark.asyncio
async def test_rejected_candidate_not_in_live_registry(
    isolated_skills, trace_dir, write_trace, mock_llm, monkeypatch,
):
    """Rejected candidate remains absent from the live registry."""
    import app.services.candidate_validation as cv_module

    candidates_dir = isolated_skills / ".candidates"
    candidate_index = candidates_dir / "index.json"
    monkeypatch.setattr(cv_module, "GENERATED_SKILLS_DIR", isolated_skills)
    monkeypatch.setattr(cv_module, "REGISTRY_FILE", isolated_skills / "registry.json")
    monkeypatch.setattr(cv_module, "CANDIDATES_DIR", candidates_dir)
    monkeypatch.setattr(cv_module, "CANDIDATE_INDEX_FILE", candidate_index)

    trace = _make_trace()
    write_trace("run-reject-test", trace)

    gen = SkillGenerator()
    result = await gen.create_candidate_from_trace("run-reject-test")
    assert result["success"] is True
    cid = result["candidate_id"]

    # Corrupt skill.py to trigger static validation failure
    (candidates_dir / cid / "skill.py").write_text("def not_execute(): pass\n")

    from app.services.candidate_validation import CandidateValidationService

    svc = CandidateValidationService()
    val_result = await svc.validate_candidate(cid)
    assert val_result["status"] == "rejected"

    # Verify NOT in live registry
    registry = json.loads((isolated_skills / "registry.json").read_text())
    assert registry["skills"] == {}
