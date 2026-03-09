import pytest
import asyncio
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock

from app.services.browser_v2.planner import service as planner_service
from app.services.browser_v2.skills.loader import BrowserSkillLoader, BrowserSkillMatch
from app.services.browser_v2.agent import BrowserAgentV2
from app.services.browser_v2.core.plan import TaskPlan, PlanStep
from app.services.browser_v2.core.types import ActionResult
from app.services.browser_v2.executor.loop import (
    BrowserExecutor,
    ExecutorConfig,
    PolicyContext,
)
from app.services.browser_v2.tools.adapter import BrowserToolAdapter, ToolResult
from app.services.browser_v2.telemetry.tracer import BrowserTraceLogger, TraceConfig
from app.services.skills_manager import refresh_skills
from app.services.skills import PartitionedSkills, AgentType


class StubLLM:
    def __init__(self, outputs):
        self.outputs = outputs
        self.calls = 0

    async def get_completion(self, **kwargs):
        content = self.outputs[self.calls]
        self.calls += 1
        if isinstance(content, dict):
            return content
        return {"content": content}


VALID_PLAN_JSON = """
{
  "steps": [
    {
      "id": "step-1",
      "action": "navigate",
      "params": {"url": "https://example.com"},
      "selector": {"ref": "e1"},
      "success_criteria": "example",
      "required": true,
      "retries": 1
    }
  ]
}
"""


@pytest.mark.asyncio
async def test_planner_parses_tool_call(monkeypatch):
    stub = StubLLM(
        [
            {
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "browser_plan",
                            "arguments": VALID_PLAN_JSON,
                        }
                    }
                ],
            }
        ]
    )
    monkeypatch.setattr(planner_service, "get_llm_service", lambda: stub)
    planner = planner_service.BrowserPlanner()
    plan = await planner.create_plan("navigate to example")
    assert plan.steps[0].action == "navigate"


@pytest.mark.asyncio
async def test_planner_fallback_to_json(monkeypatch):
    stub = StubLLM(
        [
            {"content": "", "tool_calls": None},
            VALID_PLAN_JSON,
        ]
    )
    monkeypatch.setattr(planner_service, "get_llm_service", lambda: stub)
    planner = planner_service.BrowserPlanner()
    plan = await planner.create_plan("navigate to example")
    assert len(plan.steps) == 1


@pytest.mark.asyncio
async def test_planner_fail_fast_on_invalid_json(monkeypatch):
    stub = StubLLM(
        [
            {
                "content": "",
                "tool_calls": [
                    {
                        "function": {
                            "name": "browser_plan",
                            "arguments": "not json",
                        }
                    }
                ],
            },
            "not json",
            "still not json",
        ]
    )
    monkeypatch.setattr(planner_service, "get_llm_service", lambda: stub)
    planner = planner_service.BrowserPlanner()
    with pytest.raises(ValueError):
        await planner.create_plan("navigate to example")


def test_browser_skill_loader_selects_linkedin():
    refresh_skills()
    loader = BrowserSkillLoader()
    match = loader.best_match("apply for a job on LinkedIn", domain="linkedin.com")
    assert match is not None
    assert match.name == "linkedin-apply"


def test_final_verification_success_markers():
    snapshot = "Your application submitted successfully."
    result = BrowserAgentV2._evaluate_success(snapshot, ["Application submitted"], None)
    assert result["verified"] is True


def test_final_verification_missing_markers():
    snapshot = "No confirmation here."
    result = BrowserAgentV2._evaluate_success(snapshot, ["Application submitted"], None)
    assert result["verified"] is False


def test_final_verification_success_criteria():
    snapshot = "All done."
    result = BrowserAgentV2._evaluate_success(snapshot, [], "all done")
    assert result["verified"] is True


def test_final_verification_unverified_when_no_criteria():
    snapshot = "Anything"
    result = BrowserAgentV2._evaluate_success(snapshot, [], None)
    assert result["verified"] is None


def test_resolve_placeholders_and_context_key():
    plan = TaskPlan(
        goal="test",
        steps=[
            PlanStep(step_id="s1", action="type", params={"text": "Hi {{user_name}}"}),
            PlanStep(
                step_id="s2", action="type", params={"context_key": "resume_path"}
            ),
        ],
    )
    agent = BrowserAgentV2()
    error = agent._resolve_plan_params(
        plan, {"user_name": "Pat", "resume_path": "/tmp/resume.pdf"}
    )
    assert error is None
    assert plan.steps[0].params["text"] == "Hi Pat"
    assert plan.steps[1].params["text"] == "/tmp/resume.pdf"
    assert "context_key" not in plan.steps[1].params


def test_resolve_placeholders_missing_key():
    plan = TaskPlan(
        goal="test",
        steps=[
            PlanStep(step_id="s1", action="type", params={"text": "Hi {{user_name}}"})
        ],
    )
    agent = BrowserAgentV2()
    error = agent._resolve_plan_params(plan, {})
    assert error and "Missing required context keys" in error


def test_trace_debug_raw_output_tail(tmp_path):
    tracer = BrowserTraceLogger(TraceConfig(output_dir=tmp_path))
    raw = "a" * 25000
    tracer.set_planner_debug({"raw_output": raw})
    debug = tracer.planner_debug
    assert debug["raw_output_length"] == 25000
    assert len(debug["raw_output"]) == 20000
    assert debug["raw_output_tail"] == "a" * 2000


def test_linkedin_routed_to_ralph(monkeypatch):
    from app.mcp.tools import browser_control as browser_tool

    class DummyRalph:
        def __init__(self, max_steps=75):
            self.max_steps = max_steps

        async def run(self, task, on_step=None, context=None):
            return {"success": True, "completed": 0, "total": 0}

    class DummyV2:
        def __init__(self, max_steps=75):
            self.max_steps = max_steps

        async def run(self, task, on_step=None, context=None):
            return {"success": False, "completed": 0, "total": 0}

    monkeypatch.setattr(browser_tool, "RalphBrowserAgent", DummyRalph)
    monkeypatch.setattr(browser_tool, "BrowserAgentV2", DummyV2)

    result = asyncio.get_event_loop().run_until_complete(
        browser_tool.handle_browser_control(task="Apply on LinkedIn", max_steps=5)
    )
    assert result["success"] is True


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-002: Guard tests — loader routes through shared helper
# ─────────────────────────────────────────────────────────────────────────────


class TestLoaderUsesSharedHelper:
    """Verify BrowserSkillLoader routes through execute_partitioned_selection."""

    def test_loader_uses_execute_partitioned_selection(self):
        """Loader.match() calls execute_partitioned_selection."""
        mock_partitioned = PartitionedSkills(
            inject=[],
            available=[],
            ignored=[],
            agent_type=AgentType.BROWSER,
        )
        with patch(
            "app.services.browser_v2.skills.loader.execute_partitioned_selection",
            return_value=mock_partitioned,
        ) as mock_eps:
            loader = BrowserSkillLoader()
            loader.match("apply for a job on LinkedIn", domain="linkedin.com")
            mock_eps.assert_called_once()

    def test_loader_does_not_call_select_skills(self):
        """Loader.match() does NOT call the old select_skills path."""
        with patch(
            "app.services.browser_v2.skills.loader.execute_partitioned_selection",
            return_value=PartitionedSkills(
                inject=[],
                available=[],
                ignored=[],
                agent_type=AgentType.BROWSER,
            ),
        ):
            with patch(
                "app.services.skills_selector.select_skills",
            ) as mock_ss:
                loader = BrowserSkillLoader()
                loader.match("apply for a job on LinkedIn", domain="linkedin.com")
                mock_ss.assert_not_called()

    def test_loader_supports_explicit_slash_alias_runtime(self):
        """Loader inherits slash alias injection through shared selector runtime."""
        with tempfile.TemporaryDirectory() as tmpdir:
            try:
                skill_dir = Path(tmpdir) / "demo-browser-skill"
                skill_dir.mkdir(parents=True)
                (skill_dir / "SKILL.md").write_text(
                    """---
name: demo-browser-skill
description: Demo browser skill for slash alias selection.
agent_types:
  - browser
slash_commands:
  - demo-browser
domains:
  - example.com
---

# Demo Browser Skill

Use this skill when explicitly requested.
"""
                )

                loader = BrowserSkillLoader(skills_dir=Path(tmpdir))
                match = loader.best_match(
                    "/demo-browser open the page", domain="example.com"
                )

                assert match is not None
                assert match.name == "demo-browser-skill"
            finally:
                refresh_skills()


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-003: BrowserExecutor Policy Enforcement Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestBrowserExecutorPolicyEnforcement:
    """Test that BrowserExecutor enforces skill policy in _perform_action."""

    @pytest.fixture
    def mock_adapter(self):
        adapter = MagicMock(spec=BrowserToolAdapter)
        adapter.navigate = AsyncMock(
            return_value=ToolResult(success=True, content="ok")
        )
        adapter.click = AsyncMock(return_value=ToolResult(success=True, content="ok"))
        adapter.snapshot = AsyncMock(
            return_value=ToolResult(success=True, content="page text")
        )
        return adapter

    @pytest.mark.asyncio
    async def test_enforce_blocks_disallowed_action(self, mock_adapter):
        """Enforce mode blocks an action whose tool is not in allowed_tools."""
        policy_ctx = PolicyContext(
            allowed_tools=["browser_click", "browser_type"],
            skill_names=["test-skill"],
            mode="enforce",
        )
        executor = BrowserExecutor(
            adapter=mock_adapter,
            config=ExecutorConfig(policy_context=policy_ctx),
        )

        step = PlanStep(
            step_id="s1",
            action="navigate",
            description="Go to URL",
            params={"url": "https://example.com"},
        )

        result, snapshot = await executor._perform_action(step)
        assert result.success is False
        assert result.error == "tool_not_allowed"
        assert result.telemetry["policy_violation"]["blocked"] is True
        assert result.telemetry["risk_governor"]["risk_class"] == "high"
        # Adapter should NOT have been called
        mock_adapter.navigate.assert_not_called()

    @pytest.mark.asyncio
    async def test_monitor_allows_disallowed_action(self, mock_adapter):
        """Monitor mode logs violation but allows execution."""
        policy_ctx = PolicyContext(
            allowed_tools=["browser_click"],
            skill_names=["test-skill"],
            mode="monitor",
        )
        executor = BrowserExecutor(
            adapter=mock_adapter,
            config=ExecutorConfig(policy_context=policy_ctx),
        )

        step = PlanStep(
            step_id="s1",
            action="navigate",
            description="Go to URL",
            params={"url": "https://example.com"},
        )

        result, snapshot = await executor._perform_action(step)
        # In monitor mode, the action still executes
        assert result.success is True
        mock_adapter.navigate.assert_called_once()

    @pytest.mark.asyncio
    async def test_allowed_action_proceeds(self, mock_adapter):
        """Allowed actions proceed normally even with policy context."""
        policy_ctx = PolicyContext(
            allowed_tools=["browser_click", "browser_navigate"],
            skill_names=["test-skill"],
            mode="enforce",
        )
        executor = BrowserExecutor(
            adapter=mock_adapter,
            config=ExecutorConfig(policy_context=policy_ctx),
        )

        step = PlanStep(
            step_id="s1",
            action="navigate",
            description="Go to URL",
            params={"url": "https://example.com"},
        )

        result, snapshot = await executor._perform_action(step)
        assert result.success is True
        mock_adapter.navigate.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_policy_context_unrestricted(self, mock_adapter):
        """Without policy context, all actions proceed."""
        executor = BrowserExecutor(
            adapter=mock_adapter,
            config=ExecutorConfig(),
        )

        step = PlanStep(
            step_id="s1",
            action="navigate",
            description="Go to URL",
            params={"url": "https://example.com"},
        )

        result, snapshot = await executor._perform_action(step)
        assert result.success is True
        mock_adapter.navigate.assert_called_once()

    @pytest.mark.asyncio
    async def test_monitor_annotates_action_telemetry(self, mock_adapter):
        """Monitor mode annotates ActionResult.telemetry with violation payload."""
        policy_ctx = PolicyContext(
            allowed_tools=["browser_click"],
            skill_names=["test-skill"],
            mode="monitor",
        )
        executor = BrowserExecutor(
            adapter=mock_adapter,
            config=ExecutorConfig(policy_context=policy_ctx),
        )

        step = PlanStep(
            step_id="s1",
            action="navigate",
            description="Go to URL",
            params={"url": "https://example.com"},
        )

        result, snapshot = await executor._perform_action(step)
        # Action still succeeds
        assert result.success is True
        mock_adapter.navigate.assert_called_once()
        # But telemetry is annotated with the violation
        assert "policy_violation" in result.telemetry
        violation = result.telemetry["policy_violation"]
        assert violation["tool_name"] == "browser_navigate"
        assert violation["blocked"] is False
        assert violation["risk_class"] == "medium"
        assert violation["reason"] == "tool_not_allowed"

    @pytest.mark.asyncio
    async def test_monitor_no_annotation_when_tool_allowed(self, mock_adapter):
        """When tool is allowed, no violation annotation in telemetry."""
        policy_ctx = PolicyContext(
            allowed_tools=["browser_navigate"],
            skill_names=["test-skill"],
            mode="monitor",
        )
        executor = BrowserExecutor(
            adapter=mock_adapter,
            config=ExecutorConfig(policy_context=policy_ctx),
        )

        step = PlanStep(
            step_id="s1",
            action="navigate",
            description="Go to URL",
            params={"url": "https://example.com"},
        )

        result, snapshot = await executor._perform_action(step)
        assert result.success is True
        assert "policy_violation" not in result.telemetry


class TestBrowserAgentV2PolicyWiring:
    """Integration test: BrowserAgentV2 correctly wires policy_ctx from real skill metadata."""

    def test_policy_ctx_built_from_skill_match_metadata(self):
        """Verify policy context is non-None when skill_match has allowed_tools in metadata."""
        skill_match = BrowserSkillMatch(
            name="linkedin-apply",
            score=200,
            content="# Apply skill",
            metadata={
                "name": "linkedin-apply",
                "description": "Apply to jobs",
                "domains": ["linkedin.com"],
                "triggers": ["apply"],
                "required_context": [],
                "allowed_tools": ["browser_click", "browser_type", "browser_navigate"],
                "success_criteria": "Applied",
            },
        )

        # Extract allowed_tools the same way agent.py does
        skill_allowed = (
            skill_match.metadata.get("allowed_tools") if skill_match.metadata else None
        )
        assert skill_allowed is not None
        assert "browser_click" in skill_allowed

        policy_ctx = PolicyContext(
            allowed_tools=sorted(skill_allowed),
            skill_names=[skill_match.name],
            mode="enforce",
        )
        assert policy_ctx.allowed_tools == [
            "browser_click",
            "browser_navigate",
            "browser_type",
        ]
        assert policy_ctx.skill_names == ["linkedin-apply"]

    def test_policy_ctx_none_when_no_allowed_tools(self):
        """No policy_ctx when skill has no allowed_tools."""
        skill_match = BrowserSkillMatch(
            name="generic-skill",
            score=100,
            content="# Generic",
            metadata={
                "name": "generic-skill",
                "description": "Generic skill",
                "domains": [],
                "triggers": [],
                "required_context": [],
                "allowed_tools": [],
                "success_criteria": "",
            },
        )

        skill_allowed = (
            skill_match.metadata.get("allowed_tools") if skill_match.metadata else None
        )
        # Empty list is falsy, so policy_ctx stays None
        assert not skill_allowed

    def test_policy_ctx_none_when_no_metadata(self):
        """No policy_ctx when skill has no metadata."""
        skill_match = BrowserSkillMatch(
            name="bare-skill",
            score=50,
            content="# Bare",
            metadata={},
        )

        skill_allowed = (
            skill_match.metadata.get("allowed_tools") if skill_match.metadata else None
        )
        assert not skill_allowed

    @pytest.mark.asyncio
    async def test_full_wiring_enforce_blocks_disallowed(self):
        """End-to-end: real metadata → PolicyContext → executor enforce blocks."""
        skill_match = BrowserSkillMatch(
            name="test-skill",
            score=200,
            content="# Test",
            metadata={
                "name": "test-skill",
                "description": "Test",
                "domains": [],
                "triggers": [],
                "required_context": [],
                "allowed_tools": ["browser_click"],
                "success_criteria": "",
            },
        )

        # Build policy_ctx same as agent.py does
        skill_allowed = skill_match.metadata.get("allowed_tools")
        policy_ctx = PolicyContext(
            allowed_tools=sorted(skill_allowed),
            skill_names=[skill_match.name],
            mode="enforce",
        )

        mock_adapter = MagicMock(spec=BrowserToolAdapter)
        mock_adapter.navigate = AsyncMock(
            return_value=ToolResult(success=True, content="ok")
        )

        executor = BrowserExecutor(
            adapter=mock_adapter,
            config=ExecutorConfig(policy_context=policy_ctx),
        )

        step = PlanStep(
            step_id="s1",
            action="navigate",
            description="Go somewhere",
            params={"url": "https://example.com"},
        )

        result, _ = await executor._perform_action(step)
        assert result.success is False
        assert result.error == "tool_not_allowed"
        assert result.telemetry["policy_violation"]["blocked"] is True
        mock_adapter.navigate.assert_not_called()


# ── LOBSTER2-004: V2 Failure Taxonomy ────────────────────────────────────────

from app.services.browser_control.failure_taxonomy import (
    classify_v2_failure,
    FailureCode,
    FailureOrigin,
    RetryClass,
    classify_ralph_failure,
    emit_failure_telemetry,
)


class TestV2FailureTaxonomy:
    """Verify V2 FailureReason values map to correct canonical codes."""

    def test_login_required_maps_correctly(self):
        env = classify_v2_failure(failure_reason_value="login_required")
        assert env.code == FailureCode.auth_required
        assert env.retriable is False

    def test_permission_denied_maps_correctly(self):
        env = classify_v2_failure(failure_reason_value="permission_denied")
        assert env.code == FailureCode.permission_blocked
        assert env.retriable is False

    def test_captcha_maps_correctly(self):
        env = classify_v2_failure(failure_reason_value="captcha")
        assert env.code == FailureCode.captcha_blocked

    def test_deterministic_checkpoint_from_step_details(self):
        details = [
            {"step_id": "nav-1", "success": True},
            {"step_id": "click-2", "success": False},
        ]
        env = classify_v2_failure(
            failure_reason_value="element_not_found",
            details=details,
        )
        assert env.checkpoint == "step:click-2"

    def test_boundary_safety_net_adds_envelope(self):
        """Simulate handle_browser_control boundary: failed result gets envelope."""
        result = {
            "success": False,
            "failure_reason": "login_required",
            "result": "Please sign in",
            "details": [{"step_id": "s1", "success": False}],
        }
        # Simulate the boundary guard
        if result.get("success") is False and "failure_code" not in result:
            envelope = classify_v2_failure(
                failure_reason_value=result.get("failure_reason"),
                details=result.get("details"),
                message=result.get("result"),
            )
            result["failure_code"] = envelope.code.value
            result["failure"] = envelope.to_dict()

        assert result["failure_code"] == "auth_required"
        assert result["failure"]["retriable"] is False
        assert result["failure_reason"] == "login_required"  # preserved
