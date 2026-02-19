import pytest
import asyncio
from unittest.mock import patch, MagicMock

from app.services.browser_v2.planner import service as planner_service
from app.services.browser_v2.skills.loader import BrowserSkillLoader
from app.services.browser_v2.agent import BrowserAgentV2
from app.services.browser_v2.core.plan import TaskPlan, PlanStep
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
    stub = StubLLM([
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
    ])
    monkeypatch.setattr(planner_service, "get_llm_service", lambda: stub)
    planner = planner_service.BrowserPlanner()
    plan = await planner.create_plan("navigate to example")
    assert plan.steps[0].action == "navigate"


@pytest.mark.asyncio
async def test_planner_fallback_to_json(monkeypatch):
    stub = StubLLM([
        {"content": "", "tool_calls": None},
        VALID_PLAN_JSON,
    ])
    monkeypatch.setattr(planner_service, "get_llm_service", lambda: stub)
    planner = planner_service.BrowserPlanner()
    plan = await planner.create_plan("navigate to example")
    assert len(plan.steps) == 1


@pytest.mark.asyncio
async def test_planner_fail_fast_on_invalid_json(monkeypatch):
    stub = StubLLM([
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
    ])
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
            PlanStep(step_id="s2", action="type", params={"context_key": "resume_path"}),
        ],
    )
    agent = BrowserAgentV2()
    error = agent._resolve_plan_params(plan, {"user_name": "Pat", "resume_path": "/tmp/resume.pdf"})
    assert error is None
    assert plan.steps[0].params["text"] == "Hi Pat"
    assert plan.steps[1].params["text"] == "/tmp/resume.pdf"
    assert "context_key" not in plan.steps[1].params


def test_resolve_placeholders_missing_key():
    plan = TaskPlan(
        goal="test",
        steps=[PlanStep(step_id="s1", action="type", params={"text": "Hi {{user_name}}"})],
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
            inject=[], available=[], ignored=[],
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
                inject=[], available=[], ignored=[],
                agent_type=AgentType.BROWSER,
            ),
        ):
            with patch(
                "app.services.skills_selector.select_skills",
            ) as mock_ss:
                loader = BrowserSkillLoader()
                loader.match("apply for a job on LinkedIn", domain="linkedin.com")
                mock_ss.assert_not_called()
