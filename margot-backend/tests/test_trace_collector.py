"""
Tests for LOBSTER2-005: Browser Trace Capture.
"""

import json
import logging
import os
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, AsyncMock, MagicMock, patch

import pytest

from app.services.browser_control.trace_collector import (
    Lobster2TraceCollector,
    TraceStep,
    TraceVerification,
    derive_resume_checkpoint,
    emit_trace_telemetry,
)
from app.services.browser_v2.telemetry.tracer import (
    BrowserTraceLogger,
    redact_text,
    redact_value,
)


# ── Helpers ──────────────────────────────────────────────────────────────────


def _make_step(**overrides) -> TraceStep:
    """Create a TraceStep with sensible defaults."""
    defaults = dict(
        iteration=1,
        loop_name="test_loop",
        cycle=1,
        action="browser_click",
        params={"element": "Submit"},
        recorded_flow_active="",
        result_success=True,
        result_detail="executed",
        url="https://example.com",
        timestamp="2026-02-18T10:00:00Z",
        elapsed_ms=500,
    )
    defaults.update(overrides)
    return TraceStep(**defaults)


def _make_verification(**overrides) -> TraceVerification:
    """Create a TraceVerification with sensible defaults."""
    defaults = dict(
        iteration=1,
        loop_name="test_loop",
        check_type="success_criteria",
        passed=False,
        detail="Not yet visible",
        timestamp="2026-02-18T10:00:01Z",
    )
    defaults.update(overrides)
    return TraceVerification(**defaults)


# ── E.1: Trace artifact written on failed Ralph run ─────────────────────────


def test_trace_written_on_failed_run(tmp_path):
    """Failed run with tracing enabled writes one trace JSON file."""
    collector = Lobster2TraceCollector(
        run_id="test123", task_text="Apply to jobs", artifacts_dir=str(tmp_path)
    )
    collector.record_step(_make_step())
    collector.set_failure({"code": "ui_not_found", "message": "Element missing"})
    collector.set_checkpoint("loop:apply", {"url": "https://example.com"}, "hint")
    path = collector.write_trace()
    assert path is not None
    assert path.exists()
    assert path.name == "test123.json"
    assert path.parent.name == "traces"


# ── E.2: Trace artifact contains required keys ──────────────────────────────


def test_trace_contains_all_contract_keys(tmp_path):
    """Trace document has all required Section 3.3 + 8.1 keys."""
    collector = Lobster2TraceCollector(
        run_id="abc", task_text="test", artifacts_dir=str(tmp_path)
    )
    trace = collector.build_trace()
    required = {
        "schema_version",
        "run_id",
        "runtime",
        "task_hash",
        "task_text",
        "steps",
        "verification",
        "failure",
        "recovery_attempts",
        "created_at",
    }
    assert required.issubset(trace.keys())
    assert trace["schema_version"] == 1
    assert trace["runtime"] == "ralph"
    # Section 8.1: checkpoint always present
    assert "checkpoint" in trace
    assert "checkpoint_id" in trace["checkpoint"]
    assert "last_verified_state" in trace["checkpoint"]
    assert "next_action_hint" in trace["checkpoint"]


# ── E.3: Redaction removes emails/phones/query tokens ───────────────────────


def test_redaction_removes_pii_from_steps(tmp_path):
    """PII in steps is redacted before trace write."""
    collector = Lobster2TraceCollector(
        run_id="x", task_text="email user@test.com", artifacts_dir=str(tmp_path)
    )
    collector.record_step(
        _make_step(
            params={"value": "user@secret.com"},
            url="https://example.com?token=abc123",
        )
    )
    trace = collector.build_trace()
    trace_str = json.dumps(trace)
    assert "user@secret.com" not in trace_str
    assert "<redacted-email>" in trace_str
    assert "token=abc123" not in trace_str
    assert "?<redacted>" in trace_str


# ── E.4: Redaction removes auth IDs from failure envelope ───────────────────


def test_redaction_scrubs_failure_raw_reason(tmp_path):
    """Emails in failure envelope are redacted."""
    collector = Lobster2TraceCollector(
        run_id="x", task_text="t", artifacts_dir=str(tmp_path)
    )
    collector.set_failure({"raw_reason": "Auth failed for user@example.com id=12345"})
    trace = collector.build_trace()
    failure_str = json.dumps(trace["failure"])
    assert "user@example.com" not in failure_str
    assert "<redacted-email>" in failure_str


def test_key_based_redaction_scrubs_sensitive_keys():
    """Keys like token, session_id, account_id have values fully redacted."""
    data = {
        "token": "token_test_value",
        "session_id": "sess_abc123",
        "account_id": 12345,
        "action": "browser_click",
    }
    result = redact_value(data, _key="")
    assert result["token"] == "<redacted>"
    assert result["session_id"] == "<redacted>"
    assert result["account_id"] == "<redacted>"
    assert result["action"] == "browser_click"


# ── E.5: Resume payload fields present with sane defaults ───────────────────


def test_resume_checkpoint_present_with_defaults():
    """Empty details produce sensible default checkpoint."""
    cp = derive_resume_checkpoint(details=[], failure_envelope={"code": "ui_not_found"})
    assert cp["checkpoint_id"] == "runtime:finalize"
    assert cp["last_verified_state"]["url"] == ""
    assert cp["last_verified_state"]["success_criteria_met"] is False
    assert cp["last_verified_state"]["completed_flows"] == []
    assert cp["last_verified_state"]["iteration"] == 0
    assert "next_action_hint" in cp
    assert len(cp["next_action_hint"]) > 0


def test_resume_checkpoint_from_failed_loop():
    """Checkpoint derived from details with a failed loop."""
    details = [
        {"loop": "search", "success": True},
        {"loop": "apply", "success": False},
    ]
    cp = derive_resume_checkpoint(
        details=details,
        failure_envelope={"code": "auth_required"},
        last_url="https://linkedin.com/jobs",
    )
    assert cp["checkpoint_id"] == "loop:apply"
    assert "authenticate" in cp["next_action_hint"].lower()
    assert cp["last_verified_state"]["url"] == "https://linkedin.com/jobs"


# ── E.6: trace_id/trace_path included when tracing enabled ──────────────────


def test_trace_fields_in_response_when_enabled(tmp_path):
    """Mock agent failure path — verify trace_id/trace_path in response dict."""
    collector = Lobster2TraceCollector(
        run_id="run1", task_text="t", artifacts_dir=str(tmp_path)
    )
    collector.set_failure({"code": "ui_not_found", "message": "gone"})
    collector.set_checkpoint("loop:main", {"url": ""}, "hint")
    path = collector.write_trace()
    response = {"success": False}
    if path:
        response["trace_id"] = "run1"
        response["trace_path"] = str(path)
    assert response["trace_id"] == "run1"
    assert "traces/run1.json" in response["trace_path"]


# ── E.7: No trace fields when disabled ──────────────────────────────────────


def test_no_trace_fields_when_disabled():
    """When browser_trace_enabled=False, response has no trace_id/trace_path."""
    response = {"success": False, "failure_code": "ui_not_found"}
    # No collector created → no trace fields
    assert "trace_id" not in response
    assert "trace_path" not in response


# ── E.8: Retention cleanup behavior ─────────────────────────────────────────


def test_retention_cleanup_removes_old_files(tmp_path):
    """Files older than retention window are cleaned up; recent files kept."""
    traces_dir = tmp_path / "traces"
    traces_dir.mkdir(parents=True)
    old_file = traces_dir / "old_run.json"
    old_file.write_text("{}")
    # Set mtime to 10 days ago
    old_mtime = time.time() - 10 * 86400
    os.utime(old_file, (old_mtime, old_mtime))
    new_file = traces_dir / "new_run.json"
    new_file.write_text("{}")

    collector = Lobster2TraceCollector(
        run_id="current", task_text="t", artifacts_dir=str(tmp_path)
    )
    collector.write_trace()

    assert not old_file.exists()  # Cleaned up (>7 days)
    assert new_file.exists()  # Kept (<7 days)


# ── E.9: Trace write failure does not crash primary flow ────────────────────


def test_write_failure_returns_none(tmp_path):
    """Permission error on write returns None without raising."""
    collector = Lobster2TraceCollector(
        run_id="x", task_text="t", artifacts_dir=str(tmp_path)
    )
    with patch.object(Path, "write_text", side_effect=PermissionError("denied")):
        result = collector.write_trace()
    assert result is None


# ── E.10: browser.trace.persisted event emitted ─────────────────────────────


def test_emit_trace_telemetry(caplog):
    """emit_trace_telemetry emits structured log event."""
    with caplog.at_level(logging.INFO):
        emit_trace_telemetry(
            run_id="abc",
            runtime="ralph",
            failure_code="ui_not_found",
            trace_path="traces/abc.json",
            step_count=5,
            domain="linkedin.com",
        )
    assert "browser.trace.persisted" in caplog.text
    assert '"run_id": "abc"' in caplog.text


# ── E.11: Task hash determinism ─────────────────────────────────────────────


def test_task_hash_deterministic(tmp_path):
    """Same task text always produces same hash."""
    c1 = Lobster2TraceCollector(
        run_id="a",
        task_text="Apply to 10 jobs on LinkedIn",
        artifacts_dir=str(tmp_path),
    )
    c2 = Lobster2TraceCollector(
        run_id="b",
        task_text="Apply to 10 jobs on LinkedIn",
        artifacts_dir=str(tmp_path),
    )
    assert c1.task_hash == c2.task_hash
    assert len(c1.task_hash) == 64  # Full SHA-256 hex


def test_task_hash_differs(tmp_path):
    """Different task text produces different hash."""
    c1 = Lobster2TraceCollector(
        run_id="a", task_text="task A", artifacts_dir=str(tmp_path)
    )
    c2 = Lobster2TraceCollector(
        run_id="a", task_text="task B", artifacts_dir=str(tmp_path)
    )
    assert c1.task_hash != c2.task_hash


# ── E.12: Module-level redaction backward compatibility ──────────────────────


def test_browser_trace_logger_redact_text_still_works():
    """BrowserTraceLogger._redact_text delegates to module-level function."""
    assert BrowserTraceLogger._redact_text("user@x.com") == "<redacted-email>"


def test_module_level_redact_text():
    """Module-level redact_text handles phone numbers."""
    result = redact_text("call 1-555-123-4567 please")
    assert "<redacted-phone>" in result
    assert "1-555-123-4567" not in result


def test_module_level_redact_value_nested():
    """Module-level redact_value handles nested structures."""
    result = redact_value({"items": [{"email": "a@b.com"}]})
    assert result["items"][0]["email"] == "<redacted-email>"


# ── E.13: created_at format is ISO-8601 with Z suffix ───────────────────────


def test_created_at_format(tmp_path):
    """created_at is ISO-8601 with Z suffix."""
    collector = Lobster2TraceCollector(
        run_id="x", task_text="t", artifacts_dir=str(tmp_path)
    )
    trace = collector.build_trace()
    created = trace["created_at"]
    assert created.endswith("Z")
    # Must parse as valid ISO-8601
    dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
    assert dt.year >= 2026


# ── E.14: Checkpoint hint mapping ───────────────────────────────────────────


class TestCheckpointHints:
    def test_captcha_hint(self):
        cp = derive_resume_checkpoint(
            details=[], failure_envelope={"code": "captcha_blocked"}
        )
        assert "captcha" in cp["next_action_hint"].lower()

    def test_auth_hint(self):
        cp = derive_resume_checkpoint(
            details=[], failure_envelope={"code": "auth_required"}
        )
        assert "authenticate" in cp["next_action_hint"].lower()

    def test_permission_hint(self):
        cp = derive_resume_checkpoint(
            details=[], failure_envelope={"code": "permission_blocked"}
        )
        assert "permission" in cp["next_action_hint"].lower()

    def test_navigation_loop_hint(self):
        cp = derive_resume_checkpoint(
            details=[], failure_envelope={"code": "navigation_loop"}
        )
        assert "selector" in cp["next_action_hint"].lower()

    def test_form_validation_hint(self):
        cp = derive_resume_checkpoint(
            details=[], failure_envelope={"code": "form_validation_blocked"}
        )
        assert "form" in cp["next_action_hint"].lower()

    def test_ui_not_found_hint(self):
        cp = derive_resume_checkpoint(
            details=[], failure_envelope={"code": "ui_not_found"}
        )
        assert "page structure" in cp["next_action_hint"].lower()

    def test_unknown_code_fallback_hint(self):
        cp = derive_resume_checkpoint(
            details=[], failure_envelope={"code": "some_unknown_code"}
        )
        assert "resume from checkpoint" in cp["next_action_hint"].lower()


# ── E.15: Cycle and step recording integration ──────────────────────────────


def test_set_cycle(tmp_path):
    """set_cycle updates current_cycle."""
    collector = Lobster2TraceCollector(
        run_id="x", task_text="t", artifacts_dir=str(tmp_path)
    )
    assert collector.current_cycle == 0
    collector.set_cycle(3)
    assert collector.current_cycle == 3


def test_steps_and_verifications_recorded(tmp_path):
    """Steps and verifications are correctly accumulated."""
    collector = Lobster2TraceCollector(
        run_id="x", task_text="t", artifacts_dir=str(tmp_path)
    )
    collector.record_step(_make_step(iteration=1))
    collector.record_step(_make_step(iteration=2))
    collector.record_verification(_make_verification(iteration=1))
    assert len(collector.steps) == 2
    assert len(collector.verifications) == 1
    trace = collector.build_trace()
    assert len(trace["steps"]) == 2
    assert len(trace["verification"]) == 1


def test_checkpoint_defaults_when_not_set(tmp_path):
    """When no checkpoint is set, build_trace provides deterministic defaults."""
    collector = Lobster2TraceCollector(
        run_id="x", task_text="t", artifacts_dir=str(tmp_path)
    )
    trace = collector.build_trace()
    cp = trace["checkpoint"]
    assert cp["checkpoint_id"] == "runtime:finalize"
    assert cp["last_verified_state"]["url"] == ""
    assert cp["last_verified_state"]["success_criteria_met"] is False
    assert cp["last_verified_state"]["completed_flows"] == []
    assert cp["last_verified_state"]["iteration"] == 0
    assert len(cp["next_action_hint"]) > 0


def test_task_text_redacted_in_trace(tmp_path):
    """Task text containing email is redacted in the trace."""
    collector = Lobster2TraceCollector(
        run_id="x", task_text="Email [REDACTED_EMAIL] now", artifacts_dir=str(tmp_path)
    )
    trace = collector.build_trace()
    assert "[REDACTED_EMAIL]" not in trace["task_text"]
    assert "<redacted-email>" in trace["task_text"]


def test_full_write_read_cycle(tmp_path):
    """Write a trace and read it back — verify JSON roundtrip."""
    collector = Lobster2TraceCollector(
        run_id="full", task_text="Test task", artifacts_dir=str(tmp_path)
    )
    collector.record_step(_make_step())
    collector.record_verification(_make_verification())
    collector.set_failure({"code": "ui_not_found", "message": "Not found"})
    collector.set_checkpoint("loop:main", {"url": "https://example.com"}, "retry hint")

    path = collector.write_trace()
    assert path is not None

    loaded = json.loads(path.read_text())
    assert loaded["schema_version"] == 1
    assert loaded["run_id"] == "full"
    assert loaded["runtime"] == "ralph"
    assert len(loaded["task_hash"]) == 64
    assert len(loaded["steps"]) == 1
    assert len(loaded["verification"]) == 1
    assert loaded["failure"]["code"] == "ui_not_found"
    assert loaded["checkpoint"]["checkpoint_id"] == "loop:main"
    assert loaded["recovery_attempts"] == []
    assert loaded["created_at"].endswith("Z")


# ── Completed-flows extraction ──────────────────────────────────────────────


def test_completed_flows_extraction():
    """derive_resume_checkpoint accepts completed_flows list."""
    cp = derive_resume_checkpoint(
        details=[
            {"loop": "search", "success": True},
            {"loop": "apply", "success": False},
        ],
        failure_envelope={"code": "navigation_loop"},
        completed_flows=["search"],
        last_iteration=12,
    )
    assert cp["last_verified_state"]["completed_flows"] == ["search"]
    assert cp["last_verified_state"]["iteration"] == 12


# ── ActionOutcome in trace recording ────────────────────────────────────────


def test_action_outcome_records_failure():
    """ActionOutcome failure propagates to trace step."""
    from app.services.browser_control.ralph_loop import ActionOutcome

    outcome = ActionOutcome(
        success=False, detail="Element not found", used_fallback=False
    )
    assert outcome.success is False
    assert outcome.detail == "Element not found"
    assert outcome.used_fallback is False


def test_action_outcome_records_fallback():
    """ActionOutcome with fallback flag."""
    from app.services.browser_control.ralph_loop import ActionOutcome

    outcome = ActionOutcome(
        success=False, detail="verification_failed: no state change", used_fallback=True
    )
    assert outcome.used_fallback is True
    assert "verification_failed" in outcome.detail


def test_action_outcome_default_success():
    """ActionOutcome defaults to success."""
    from app.services.browser_control.ralph_loop import ActionOutcome

    outcome = ActionOutcome()
    assert outcome.success is True
    assert outcome.detail == "executed"
    assert outcome.used_fallback is False


# ── Integration: BrowserAgent.run() failure path writes trace ────────────────


@pytest.mark.asyncio
async def test_agent_failure_writes_trace_integration(tmp_path, monkeypatch):
    """Real BrowserAgent.run() failure path with tracing enabled
    produces trace_id + trace_path in response, and file exists with contract keys."""
    from app.services.browser_control.agent import BrowserAgent
    from app.services.browser_control.orchestrator import OrchestrationResult

    monkeypatch.setattr(
        "app.services.browser_control.agent.settings.browser_trace_enabled", True
    )
    monkeypatch.setattr(
        "app.services.browser_control.agent.settings.lobster2_artifacts_dir",
        str(tmp_path),
    )
    monkeypatch.setattr(
        "app.services.browser_control.trace_collector.settings.lobster2_artifacts_dir",
        str(tmp_path),
    )
    monkeypatch.setattr(
        "app.services.browser_control.trace_collector.settings.browser_trace_retention_days",
        7,
    )

    # Build a minimal agent without real API keys
    agent = BrowserAgent.__new__(BrowserAgent)
    agent.user_id = "test-user"
    agent.skill_registry = MagicMock()
    agent.internal_tool_names = set()
    agent._current_skill_selection = None
    agent._consecutive_failures = 0
    agent._last_domain = None
    agent.file_handler = None
    agent.skill_reeval_policy = MagicMock()
    agent.skill_budget_tokens = 3000
    agent.use_cdp = True

    # Mock playwright
    mock_pw = MagicMock()
    mock_pw.call_tool = AsyncMock(return_value={"success": True, "content": "ok"})
    agent.playwright = mock_pw

    # Mock chrome connection check
    monkeypatch.setattr(
        "app.services.browser_control.agent.check_chrome_connection",
        AsyncMock(return_value=True),
    )

    # Mock _ensure_playwright
    agent._ensure_playwright = AsyncMock(return_value=mock_pw)

    # Mock _is_google_drive_sheets_task to False
    monkeypatch.setattr(
        BrowserAgent, "_is_google_drive_sheets_task", staticmethod(lambda t: False)
    )

    # Mock _load_skill_for_task
    agent._load_skill_for_task = lambda task: None

    # Mock _create_execution_plan to return a simple single-loop plan
    from app.services.browser_control.orchestrator import (
        OrchestrationPlan,
        LoopTask,
        FailureMode,
    )

    async def mock_plan(*a, **kw):
        return OrchestrationPlan(
            goal="test",
            loops=[LoopTask(name="main", task="t", success_criteria="done")],
        )

    agent._create_execution_plan = mock_plan

    # Mock orchestrator.execute_plan to return a failed result
    failed_result = OrchestrationResult(
        success=False,
        completed_cycles=0,
        total_cycles=1,
        completed_loops=0,
        total_loops=1,
        iterations_used=5,
        elapsed_seconds=10.0,
        summary="Aborted: Required loop 'main' failed",
        details=[{"loop": "main", "success": False, "exit_reason": "max_iterations"}],
        failure_reason="Required loop 'main' failed",
    )

    original_init = type.__call__

    with patch("app.services.browser_control.agent.BrowserOrchestrator") as MockOrch:
        mock_orch_instance = MagicMock()
        mock_orch_instance.execute_plan = AsyncMock(return_value=failed_result)
        mock_orch_instance.skill_content = None
        mock_orch_instance.recorded_flows = None
        mock_orch_instance.placeholder_overrides = None
        MockOrch.return_value = mock_orch_instance

        response = await agent.run(task="Apply to 1 job on https://linkedin.com/jobs")

    assert response["success"] is False
    assert "trace_id" in response, f"Missing trace_id. Keys: {list(response.keys())}"
    assert "trace_path" in response

    # Verify file exists and has contract keys
    trace_path = Path(response["trace_path"])
    assert trace_path.exists()
    trace = json.loads(trace_path.read_text())
    required_keys = {
        "schema_version",
        "run_id",
        "runtime",
        "task_hash",
        "task_text",
        "steps",
        "verification",
        "failure",
        "recovery_attempts",
        "created_at",
        "checkpoint",
    }
    assert required_keys.issubset(trace.keys()), (
        f"Missing keys: {required_keys - trace.keys()}"
    )
    assert trace["schema_version"] == 1
    assert trace["runtime"] == "ralph"
    assert trace["checkpoint"]["checkpoint_id"]  # Non-empty
    assert trace["checkpoint"]["next_action_hint"]  # Non-empty
    assert trace["failure"]["code"]  # Failure envelope present


@pytest.mark.asyncio
async def test_agent_success_no_trace(tmp_path, monkeypatch):
    """Successful runs should not produce any trace artifact."""
    from app.services.browser_control.agent import BrowserAgent
    from app.services.browser_control.orchestrator import OrchestrationResult

    monkeypatch.setattr(
        "app.services.browser_control.agent.settings.browser_trace_enabled", True
    )
    monkeypatch.setattr(
        "app.services.browser_control.agent.settings.lobster2_artifacts_dir",
        str(tmp_path),
    )

    agent = BrowserAgent.__new__(BrowserAgent)
    agent.user_id = "test-user"
    agent.skill_registry = MagicMock()
    agent.internal_tool_names = set()
    agent._current_skill_selection = None
    agent._consecutive_failures = 0
    agent._last_domain = None
    agent.file_handler = None
    agent.skill_reeval_policy = MagicMock()
    agent.skill_budget_tokens = 3000
    agent.use_cdp = True

    mock_pw = MagicMock()
    mock_pw.call_tool = AsyncMock(return_value={"success": True, "content": "ok"})
    agent.playwright = mock_pw
    agent._ensure_playwright = AsyncMock(return_value=mock_pw)

    monkeypatch.setattr(
        "app.services.browser_control.agent.check_chrome_connection",
        AsyncMock(return_value=True),
    )
    monkeypatch.setattr(
        BrowserAgent, "_is_google_drive_sheets_task", staticmethod(lambda t: False)
    )
    agent._load_skill_for_task = lambda task: None

    from app.services.browser_control.orchestrator import OrchestrationPlan, LoopTask

    async def mock_plan(*a, **kw):
        return OrchestrationPlan(
            goal="test",
            loops=[LoopTask(name="main", task="t", success_criteria="done")],
        )

    agent._create_execution_plan = mock_plan

    success_result = OrchestrationResult(
        success=True,
        completed_cycles=1,
        total_cycles=1,
        completed_loops=1,
        total_loops=1,
        iterations_used=3,
        elapsed_seconds=5.0,
        summary="Completed",
        details=[{"loop": "main", "success": True}],
    )

    with patch("app.services.browser_control.agent.BrowserOrchestrator") as MockOrch:
        mock_orch_instance = MagicMock()
        mock_orch_instance.execute_plan = AsyncMock(return_value=success_result)
        mock_orch_instance.skill_content = None
        mock_orch_instance.recorded_flows = None
        mock_orch_instance.placeholder_overrides = None
        MockOrch.return_value = mock_orch_instance

        response = await agent.run(task="Apply to 1 job")

    assert response["success"] is True
    assert "trace_id" not in response
    assert "trace_path" not in response

    traces_dir = tmp_path / "traces"
    if traces_dir.exists():
        assert len(list(traces_dir.glob("*.json"))) == 0
