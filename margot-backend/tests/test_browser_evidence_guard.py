import json
from unittest.mock import AsyncMock, patch

import pytest


def test_parse_browser_control_evidence_extracts_result():
    from app.routers.chat import _parse_browser_control_evidence

    payload = {
        "tool": "browser_control",
        "summary": "ok",
        "result": {"success": True, "completed": 1, "total": 2},
    }

    parsed = _parse_browser_control_evidence(json.dumps(payload))
    assert parsed == payload["result"]


def test_build_browser_evidence_report_is_deterministic():
    from app.routers.chat import _build_browser_evidence_report

    report = _build_browser_evidence_report(
        {
            "success": True,
            "completed": 1,
            "total": 3,
            "steps": 12,
            "result": "Completed 1/3 cycles.",
        }
    )

    assert "success" in report.lower()
    assert "1/3" in report
    assert "12 steps" in report
    assert "Completed 1/3 cycles." in report


@pytest.mark.asyncio
async def test_execute_tool_call_browser_control_returns_structured_envelope():
    from app.routers.chat import execute_tool_call

    browser_result = {
        "success": False,
        "failure_code": "navigation_failed",
        "result": "Timed out waiting for login",
        "completed": 0,
        "total": 1,
        "steps": 60,
    }

    with patch(
        "app.mcp.tools.browser_control.handle_browser_control",
        new=AsyncMock(return_value=browser_result),
    ):
        result = await execute_tool_call(
            "browser_control",
            {"task": "Apply to one job"},
            user_id="user-123",
            connection_id=None,
        )

    assert result["success"] is False

    payload = json.loads(result["content"])
    assert payload["tool"] == "browser_control"
    assert payload["result"] == browser_result
    assert payload["summary"] == "Timed out waiting for login"
