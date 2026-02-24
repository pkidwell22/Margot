"""Regression tests for Upwork browser routing."""

import asyncio

from app.mcp.tools import browser_control as browser_tool


def test_upwork_routed_to_ralph(monkeypatch):
    """Upwork job tasks should route to Ralph agent, not BrowserAgentV2."""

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
        browser_tool.handle_browser_control(
            task="Pick an interesting Upwork job for my profile",
            max_steps=5,
        )
    )

    assert result["success"] is True
