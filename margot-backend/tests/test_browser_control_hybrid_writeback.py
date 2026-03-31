import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.mcp.tools.pagespeed_sheets import (
    _extract_urls,
    _expand_range_to_width,
    _infer_requested_sheet_tab,
    _is_pagespeed_sheet_writeback_task,
    _resolve_sheet_tab_name,
    _sheet_range_with_tab,
    _maybe_run_pagespeed_api_writeback,
    should_run_pagespeed_sheets_backend_workflow,
    run_pagespeed_sheets_backend_workflow,
)
from app.mcp.tools.browser_control import handle_browser_control


def test_extract_urls_dedupes_and_strips_punctuation():
    task = "Visit https://a.com, https://a.com and https://b.com/path)."
    assert _extract_urls(task) == ["https://a.com", "https://b.com/path"]


def test_sheet_range_with_tab_escapes_quotes():
    assert _sheet_range_with_tab("Feb '26", "A2:G6") == "'Feb ''26'!A2:G6"


def test_expand_range_to_width_for_template_columns():
    assert _expand_range_to_width("A2:G6", 22) == "A2:V6"


def test_pagespeed_sheet_task_detection_does_not_require_browser_mode_marker():
    task = """
Run PageSpeed via Google API for https://example.com
Open sheet: Gate Depot Reports
Select tab: February 2026
Write A2:G6
"""
    assert _is_pagespeed_sheet_writeback_task(task) is True


def test_backend_workflow_detection_requires_no_browser_marker():
    plain_task = "Run PageSpeed via Google API and write A2:G6 to spreadsheet"
    browser_task = "[BROWSER CONTROL MODE] Run PageSpeed via Google API and write A2:G6"
    assert should_run_pagespeed_sheets_backend_workflow(plain_task) is True
    assert should_run_pagespeed_sheets_backend_workflow(browser_task) is False


def test_resolve_sheet_tab_name_rejects_non_exact_typo_match():
    resolved = _resolve_sheet_tab_name(
        "February 2026", ["January 2026", "Feburary 2026", "March 2026"]
    )
    assert resolved is None


def test_infer_requested_sheet_tab_uses_current_month_and_timezone(monkeypatch):
    monkeypatch.setattr(
        "app.mcp.tools.pagespeed_sheets._current_month_year_for_timezone",
        lambda _tz: (2026, 3),
    )

    task = """
Run PageSpeed via Google API
Select tab: current month in America/New_York timezone
"""
    assert _infer_requested_sheet_tab(task) == "March 2026"


@pytest.mark.asyncio
async def test_run_pagespeed_workflow_failure_formats_fail_at_step(monkeypatch):
    async def fake_backend_flow(task, user_id, connection_id):
        return {
            "applied": False,
            "fail_step": 4,
            "last_successful_step": "Step 3 (spreadsheet resolved in Drive)",
            "details": [
                "sheets_update_values failed for 'February 2026'!A2:G6: forbidden"
            ],
        }

    monkeypatch.setattr(
        "app.mcp.tools.pagespeed_sheets._maybe_run_pagespeed_api_writeback",
        fake_backend_flow,
    )

    result = await run_pagespeed_sheets_backend_workflow(
        task="Run PageSpeed via Google API and write A2:G6",
        user_id="u1",
        connection_id="c1",
    )

    assert result["success"] is False
    assert "FAIL_AT_STEP 4" in result["content"]
    assert "Last successful step: Step 3" in result["content"]


@pytest.mark.asyncio
async def test_hybrid_writeback_completes_backend_only(monkeypatch):
    output_path = Path("/tmp/margot_hybrid_writeback_test.json")
    if output_path.exists():
        output_path.unlink()

    payload = {
        "mobile": {
            "categories": {"PERFORMANCE": 52},
            "metrics": {
                "largest_contentful_paint": {"value": 7.8},
                "cumulative_layout_shift": {"value": 0.12},
            },
            "opportunities": [{"title": "Reduce render blocking resources"}],
            "diagnostics": [{"title": "Minimize main-thread work"}],
        },
        "desktop": {
            "categories": {"PERFORMANCE": 84},
            "metrics": {"largest_contentful_paint": {"value": 2.1}},
            "opportunities": [],
            "diagnostics": [],
        },
    }

    expected_urls = [
        "https://www.gatedepot.com/",
        "https://www.gatedepot.com/roll-up-doors",
        "https://www.gatedepot.com/slide-gates",
        "https://www.gatedepot.com/swing-gates",
        "https://www.gatedepot.com/gate-openers",
    ]
    captured_update_values = []

    async def fake_call_tool(tool_name, arguments):
        target_range = arguments.get("range")
        if tool_name == "gcloud_pagespeed_compare_mobile_desktop":
            return {"success": True, "content": json.dumps(payload)}
        if tool_name == "gcloud_drive_search_files":
            return {
                "success": True,
                "content": json.dumps(
                    {"files": [{"id": "sheet123", "name": "Gate Depot Reports"}]}
                ),
            }
        if tool_name == "gcloud_sheets_get_metadata":
            return {
                "success": True,
                "content": json.dumps(
                    {
                        "sheets": [
                            {"title": "January 2026"},
                            {"title": "February 2026"},
                        ]
                    }
                ),
            }
        if tool_name == "gcloud_sheets_update_values":
            captured_update_values[:] = arguments.get("values", [])
            return {"success": True, "content": json.dumps({"updatedRows": 5})}
        if tool_name == "gcloud_sheets_get_values":
            if target_range == "'February 2026'!A1:V1":
                return {
                    "success": True,
                    "content": json.dumps(
                        {
                            "values": [
                                [
                                    "Task ID",
                                    "Date Found",
                                    "Page / URL",
                                    "Category",
                                    "Priority",
                                    "Status",
                                    "Approval",
                                    "Summary (Plain English)",
                                    "Business Impact",
                                    "Mobile Score",
                                    "Desktop Score",
                                    "LCP (s)",
                                    "TTI (s)",
                                    "TBT (s)",
                                    "Primary Bottleneck",
                                    "Developer Actions",
                                    "Acceptance Criteria",
                                    "Owner",
                                    "Est. Hours",
                                    "Actual Hours",
                                    "Notes",
                                    "Completion Date",
                                ]
                            ]
                        }
                    ),
                }
            if target_range == "'Template v2'!A2:V2":
                return {
                    "success": True,
                    "content": json.dumps(
                        {
                            "values": [
                                [
                                    "GD-2026-02-001",
                                    "2026-02-01",
                                    "/ (Homepage)",
                                    "Performance",
                                    "High",
                                    "Not Started",
                                    "Not Approved",
                                    "template summary",
                                    "template impact",
                                    "57",
                                    "88",
                                    "7.92",
                                    "16.84",
                                    "0.36",
                                    "Document request latency",
                                    "1) action one\n2) action two\n3) action three",
                                    "Mobile LCP <= 4.0s, TTI <= 10.0s, TBT <= 0.4s, mobile performance score improves by at least 15 points.",
                                    "Web Team",
                                    "8",
                                    "",
                                    "",
                                    "",
                                ]
                            ]
                        }
                    ),
                }
            return {
                "success": True,
                "content": json.dumps({"values": captured_update_values}),
            }
        raise AssertionError(f"Unexpected tool: {tool_name}")

    captured_connection_ids = []

    async def fake_execute_with_fallback(
        runtime, tool_name, arguments, user_id, connection_id=None
    ):
        captured_connection_ids.append(connection_id)
        return await fake_call_tool(tool_name, arguments)

    monkeypatch.setattr(
        "app.services.google_cloud.runtime_selector.execute_with_fallback",
        fake_execute_with_fallback,
    )
    monkeypatch.setattr(
        "app.services.google_cloud.runtime_selector.get_google_runtime",
        lambda: "mock-runtime",
    )

    task = """[BROWSER CONTROL MODE]
Run PageSpeed via Google API for:
https://www.gatedepot.com/
https://www.gatedepot.com/roll-up-doors
https://www.gatedepot.com/slide-gates
https://www.gatedepot.com/swing-gates
https://www.gatedepot.com/gate-openers
Normalize results into one JSON payload and write it to: /tmp/margot_hybrid_writeback_test.json
choose account: [REDACTED_EMAIL]
open sheet: Gate Depot Reports
select tab: February 2026
write A2:G6
"""

    result = await _maybe_run_pagespeed_api_writeback(
        task=task,
        user_id="c1d707fd-3cee-4ad4-a20d-3ba4eda2258e",
        connection_id="1d4d4c3d-d301-401d-b50a-81f6d132f575",
    )

    assert result["applied"] is True
    assert result["backend_only_completed"] is True
    assert "no browser" in result["result_summary"].lower()
    # Verify connection_id is forwarded unchanged through every tool call
    assert all(
        cid == "1d4d4c3d-d301-401d-b50a-81f6d132f575"
        for cid in captured_connection_ids
    ), f"connection_id not forwarded: {captured_connection_ids}"
    assert output_path.exists()
    saved = json.loads(output_path.read_text())
    assert len(saved) == 5
    assert saved[0]["url"] == expected_urls[0]

    assert len(captured_update_values) == 5
    first_row = captured_update_values[0]
    assert len(first_row) == 22
    assert first_row[0] == "GD-2026-02-001"
    assert first_row[1] == "2026-02-01"
    assert first_row[2] == "/ (Homepage)"
    assert first_row[3] == "Performance"
    assert first_row[5] == "Not Started"
    assert first_row[6] == "Not Approved"
    assert first_row[17] == "Web Team"
    assert first_row[18] in {"8", "4", "2"}
    assert "Google" in first_row[8]
    assert "1)" in first_row[15] and "2)" in first_row[15] and "3)" in first_row[15]


@pytest.mark.asyncio
async def test_hybrid_writeback_uses_current_month_tab_when_prompt_requests_it(
    monkeypatch,
):
    payload = {
        "mobile": {
            "categories": {"PERFORMANCE": 52},
            "metrics": {
                "largest_contentful_paint": {"value": 7.8},
                "cumulative_layout_shift": {"value": 0.12},
            },
            "opportunities": [{"title": "Reduce render blocking resources"}],
            "diagnostics": [{"title": "Minimize main-thread work"}],
        },
        "desktop": {
            "categories": {"PERFORMANCE": 84},
            "metrics": {"largest_contentful_paint": {"value": 2.1}},
            "opportunities": [],
            "diagnostics": [],
        },
    }

    monkeypatch.setattr(
        "app.mcp.tools.pagespeed_sheets._current_month_year_for_timezone",
        lambda _tz: (2026, 3),
    )

    captured_write_range = None
    captured_values = []

    async def fake_call_tool(tool_name, arguments):
        nonlocal captured_write_range
        target_range = arguments.get("range")

        if tool_name == "gcloud_pagespeed_compare_mobile_desktop":
            return {"success": True, "content": json.dumps(payload)}
        if tool_name == "gcloud_drive_search_files":
            return {
                "success": True,
                "content": json.dumps(
                    {"files": [{"id": "sheet123", "name": "Gate Depot Reports"}]}
                ),
            }
        if tool_name == "gcloud_sheets_get_metadata":
            return {
                "success": True,
                "content": json.dumps(
                    {
                        "sheets": [
                            {"title": "February 2026"},
                            {"title": "March 2026"},
                        ]
                    }
                ),
            }
        if tool_name == "gcloud_sheets_update_values":
            captured_write_range = target_range
            captured_values[:] = arguments.get("values", [])
            return {"success": True, "content": json.dumps({"updatedRows": 5})}
        if tool_name == "gcloud_sheets_get_values":
            if target_range == "'March 2026'!A1:V1":
                return {
                    "success": True,
                    "content": json.dumps(
                        {
                            "values": [
                                [
                                    "Task ID",
                                    "Date Found",
                                    "Page / URL",
                                    "Category",
                                    "Priority",
                                    "Status",
                                    "Approval",
                                    "Summary (Plain English)",
                                    "Business Impact",
                                    "Mobile Score",
                                    "Desktop Score",
                                    "LCP (s)",
                                    "TTI (s)",
                                    "TBT (s)",
                                    "Primary Bottleneck",
                                    "Developer Actions",
                                    "Acceptance Criteria",
                                    "Owner",
                                    "Est. Hours",
                                    "Actual Hours",
                                    "Notes",
                                    "Completion Date",
                                ]
                            ]
                        }
                    ),
                }
            if target_range == "'Template v2'!A2:V2":
                return {
                    "success": True,
                    "content": json.dumps(
                        {
                            "values": [
                                [
                                    "GD-2026-03-001",
                                    "2026-03-01",
                                    "/ (Homepage)",
                                    "Performance",
                                    "High",
                                    "Not Started",
                                    "Not Approved",
                                    "template summary",
                                    "template impact",
                                    "57",
                                    "88",
                                    "7.92",
                                    "16.84",
                                    "0.36",
                                    "Document request latency",
                                    "1) action one\n2) action two\n3) action three",
                                    "Mobile LCP <= 4.0s, TTI <= 10.0s, TBT <= 0.4s, mobile performance score improves by at least 15 points.",
                                    "Web Team",
                                    "8",
                                    "",
                                    "",
                                    "",
                                ]
                            ]
                        }
                    ),
                }
            return {"success": True, "content": json.dumps({"values": captured_values})}

        raise AssertionError(f"Unexpected tool: {tool_name}")

    async def fake_execute_with_fallback(
        runtime, tool_name, arguments, user_id, connection_id=None
    ):
        return await fake_call_tool(tool_name, arguments)

    monkeypatch.setattr(
        "app.services.google_cloud.runtime_selector.execute_with_fallback",
        fake_execute_with_fallback,
    )
    monkeypatch.setattr(
        "app.services.google_cloud.runtime_selector.get_google_runtime",
        lambda: "mock-runtime",
    )

    task = """[BROWSER CONTROL MODE]
Run PageSpeed via Google API for:
https://www.gatedepot.com/
https://www.gatedepot.com/roll-up-doors
https://www.gatedepot.com/slide-gates
https://www.gatedepot.com/swing-gates
https://www.gatedepot.com/gate-openers
open sheet: Gate Depot Reports
select tab: current month in America/New_York timezone
write A2:G6
"""

    result = await _maybe_run_pagespeed_api_writeback(
        task=task,
        user_id="u1",
        connection_id="c1",
    )

    assert result["applied"] is True
    assert result["backend_only_completed"] is True
    assert result["sheet_tab"] == "March 2026"
    assert captured_write_range == "'March 2026'!A2:V6"


@pytest.mark.asyncio
async def test_handle_browser_control_pagespeed_routes_to_browser_agent(monkeypatch):
    fake_agent = AsyncMock()
    fake_agent.run = AsyncMock(
        return_value={
            "success": True,
            "completed": 1,
            "total": 1,
            "steps": 3,
            "result": "Browser run complete",
        }
    )

    monkeypatch.setattr(
        "app.mcp.tools.browser_control.BrowserUseAgent",
        lambda *args, **kwargs: fake_agent,
    )

    result = await handle_browser_control(
        task="Run PageSpeed via Google API and write A2:G6 to spreadsheet Gate Depot Reports",
        user_id="c1d707fd-3cee-4ad4-a20d-3ba4eda2258e",
        connection_id="1d4d4c3d-d301-401d-b50a-81f6d132f575",
    )

    assert result["success"] is True
    assert result["steps"] == 3
    assert "Browser run complete" in result["result"]
    fake_agent.run.assert_awaited_once()


@pytest.mark.asyncio
async def test_handle_browser_control_pagespeed_without_marker_uses_browser_agent(
    monkeypatch,
):
    fake_agent = AsyncMock()
    fake_agent.run = AsyncMock(
        return_value={
            "success": True,
            "completed": 1,
            "total": 1,
            "steps": 2,
            "result": "Browser run complete",
        }
    )

    monkeypatch.setattr(
        "app.mcp.tools.browser_control.BrowserUseAgent",
        lambda *args, **kwargs: fake_agent,
    )

    result = await handle_browser_control(
        task=(
            "Run PageSpeed via Google API for https://www.gatedepot.com/ and "
            "write A2:G6 to spreadsheet Gate Depot Reports"
        ),
        user_id="c1d707fd-3cee-4ad4-a20d-3ba4eda2258e",
        connection_id="1d4d4c3d-d301-401d-b50a-81f6d132f575",
    )

    assert result["success"] is True
    assert result["steps"] == 2
    fake_agent.run.assert_awaited_once()
