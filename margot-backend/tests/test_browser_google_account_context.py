import pytest
from unittest.mock import AsyncMock

from app.services.browser_control.agent import BrowserAgent
from app.services.browser_control.orchestrator import OrchestrationPlan, LoopTask


def test_canonicalize_upwork_job_url_strips_query_and_fragment():
    url = (
        "https://www.upwork.com/jobs/~022025140304045275465?link=new_job"
        "&utm_source=mailgun#fragment"
    )
    canonical = BrowserAgent._canonicalize_upwork_job_url(url)
    assert canonical == "https://www.upwork.com/jobs/~022025140304045275465"


def test_extract_upwork_job_url_prefers_context_value():
    task = "Apply to this link https://www.upwork.com/jobs/~022025140304045275465?utm=x"
    context = {"job_url": "https://www.upwork.com/jobs/~022025140304045275465?utm=y"}

    extracted = BrowserAgent._extract_upwork_job_url(task, context)

    assert extracted == "https://www.upwork.com/jobs/~022025140304045275465"


@pytest.mark.asyncio
async def test_prime_upwork_job_context_navigates_canonical_url(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    agent = BrowserAgent(max_steps=10)
    mock_playwright = AsyncMock()

    async def call_tool_dispatcher(tool_name, args=None):
        if tool_name == "browser_navigate":
            return {"success": True}
        if tool_name == "browser_wait_for":
            return {"success": True, "content": "Submit a Proposal"}
        return {"success": True}

    mock_playwright.call_tool = AsyncMock(side_effect=call_tool_dispatcher)
    agent._ensure_playwright = AsyncMock(return_value=mock_playwright)
    agent._ensure_open_browser_page = AsyncMock(return_value=True)

    context = {}
    task = (
        "Open https://www.upwork.com/jobs/~022025140304045275465?link=new_job"
        "&utm_source=mailgun and apply"
    )

    ready = await agent._prime_upwork_job_context(task, context)

    assert ready is True
    assert (
        context["upwork_job_url"]
        == "https://www.upwork.com/jobs/~022025140304045275465"
    )

    navigate_calls = [
        call
        for call in mock_playwright.call_tool.call_args_list
        if call.args and call.args[0] == "browser_navigate"
    ]
    assert navigate_calls
    assert (
        navigate_calls[0].args[1]["url"]
        == "https://www.upwork.com/jobs/~022025140304045275465"
    )


@pytest.mark.asyncio
async def test_prime_google_account_uses_account_chooser(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    agent = BrowserAgent(max_steps=10)
    mock_playwright = AsyncMock()

    # Dispatcher mock: return appropriate values based on tool name and args
    async def call_tool_dispatcher(tool_name, args=None):
        if tool_name == "browser_evaluate":
            # _get_current_url calls with window.location.href
            if args and "window.location.href" in str(args.get("function", "")):
                return {"success": True, "content": '"about:blank"'}
            # _is_target_google_account_active and click JS
            return {"success": True, "content": '{"matched": false}'}
        if tool_name == "browser_navigate":
            return {"success": True}
        return {"success": True}

    mock_playwright.call_tool = AsyncMock(side_effect=call_tool_dispatcher)
    agent._ensure_playwright = AsyncMock(return_value=mock_playwright)

    await agent._prime_google_account_context(
        {"google_account_email": "[REDACTED_EMAIL]"}
    )

    calls = mock_playwright.call_tool.call_args_list
    navigate_calls = [
        call for call in calls if call.args and call.args[0] == "browser_navigate"
    ]
    assert navigate_calls

    chooser_calls = [
        call
        for call in navigate_calls
        if "AccountChooser" in call.args[1].get("url", "")
    ]
    assert chooser_calls

    chooser_call = chooser_calls[0]
    assert "patrick%40mountainmeadowsystems.com" in chooser_call.args[1]["url"]
    assert (
        "continue=https%3A%2F%2Fdrive.google.com%2Fdrive%2Fmy-drive%3Fauthuser%3Dpatrick%2540mountainmeadowsystems.com"
        in chooser_call.args[1]["url"]
    )

    final_drive_calls = [
        call
        for call in navigate_calls
        if "drive.google.com/drive/my-drive" in call.args[1].get("url", "")
    ]
    assert final_drive_calls
    assert (
        "authuser=patrick%40mountainmeadowsystems.com"
        in final_drive_calls[-1].args[1]["url"]
    )


@pytest.mark.asyncio
async def test_prime_google_account_skips_when_target_already_active(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    agent = BrowserAgent(max_steps=10)
    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(
        side_effect=[
            {
                "success": True,
                "content": '"https://drive.google.com/drive/u/2/search?q=Gate%20Depot%20Reports"',
            },
            {
                "success": True,
                "content": '{"matched": true, "label": "google account: [REDACTED_EMAIL]"}',
            },
        ]
    )
    agent._ensure_playwright = AsyncMock(return_value=mock_playwright)

    await agent._prime_google_account_context(
        {
            "google_account_email": "[REDACTED_EMAIL]",
            "sheet_name": "Gate Depot Reports",
        }
    )

    navigate_calls = [
        call
        for call in mock_playwright.call_tool.call_args_list
        if call.args and call.args[0] == "browser_navigate"
    ]
    assert not navigate_calls


def test_apply_google_defaults_sets_expected_placeholders():
    context = {}
    BrowserAgent._apply_google_defaults(context)

    assert context["google_account_email"] == "[REDACTED_EMAIL]"
    assert context["sheet_name"] == "Gate Depot Reports"
    assert context["sheet_tab"] == "February 2026"
    assert "sheet_url" in context


def test_overlay_google_targets_from_task_parses_contract_lines():
    context = {
        "google_account_email": "old@example.com",
        "sheet_name": "Old Sheet",
        "sheet_tab": "Old Tab",
    }

    task = """
    choose account: [REDACTED_EMAIL]
    open sheet: Gate Depot Reports
    select tab: February 2026
    """

    BrowserAgent._overlay_google_targets_from_task(task, context)

    assert context["google_account_email"] == "[REDACTED_EMAIL]"
    assert context["sheet_name"] == "Gate Depot Reports"
    assert context["sheet_tab"] == "February 2026"


def test_with_authuser_appends_query_param():
    url = BrowserAgent._with_authuser(
        "https://drive.google.com/drive/search?q=Gate%20Depot%20Reports",
        "[REDACTED_EMAIL]",
    )
    assert "authuser=patrick%40mountainmeadowsystems.com" in url
    assert "q=Gate+Depot+Reports" in url


@pytest.mark.asyncio
async def test_bootstrap_google_spreadsheet_uses_search_and_click(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")

    agent = BrowserAgent(max_steps=10)
    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(
        side_effect=[
            {"success": True, "content": '"about:blank"'},
            {"success": True},
            {
                "success": True,
                "content": '{"success": true, "reason": "exact_match_click"}',
            },
        ]
    )
    agent._ensure_playwright = AsyncMock(return_value=mock_playwright)

    await agent._bootstrap_google_spreadsheet_context(
        {
            "sheet_name": "Gate Depot Reports",
            "sheet_url": "",
            "google_account_email": "[REDACTED_EMAIL]",
        }
    )

    calls = mock_playwright.call_tool.call_args_list
    navigate_calls = [
        call for call in calls if call.args and call.args[0] == "browser_navigate"
    ]
    evaluate_calls = [
        call for call in calls if call.args and call.args[0] == "browser_evaluate"
    ]

    assert navigate_calls
    assert evaluate_calls

    first_navigate = navigate_calls[0]
    assert "drive/search?q=" in first_navigate.args[1]["url"]
    assert (
        "Gate%20Depot%20Reports" in first_navigate.args[1]["url"]
        or "Gate+Depot+Reports" in first_navigate.args[1]["url"]
    )
    assert (
        "authuser=patrick%40mountainmeadowsystems.com" in first_navigate.args[1]["url"]
    )


@pytest.mark.asyncio
async def test_google_plan_clamps_loop_iterations(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    agent = BrowserAgent(max_steps=10)

    async def fake_llm_plan(task, skill_content):
        return OrchestrationPlan(
            goal=task,
            loops=[
                LoopTask(
                    name="access_drive",
                    task="open",
                    success_criteria="ok",
                    max_iterations=10,
                    timeout_seconds=60,
                )
            ],
        )

    monkeypatch.setattr(agent, "_llm_create_plan", fake_llm_plan)

    plan = await agent._create_execution_plan(
        task="Open Google Drive and update a Google sheet",
        context={},
        skill_content=None,
    )

    assert plan.loops[0].max_iterations == 20
    assert plan.loops[0].timeout_seconds == 180


@pytest.mark.asyncio
async def test_google_drive_sheets_plan_is_deterministic(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    agent = BrowserAgent(max_steps=10)

    plan = await agent._create_execution_plan(
        task=(
            "Open Google Drive and write A2:G6 from /tmp/margot_pagespeed_20260207.json "
            "to Gate Depot Reports tab February 2026"
        ),
        context={
            "google_account_email": "[REDACTED_EMAIL]",
            "sheet_name": "Gate Depot Reports",
            "sheet_tab": "February 2026",
        },
        skill_content=None,
    )

    assert plan.skill_name == "google-drive-sheets"
    assert [loop.name for loop in plan.loops] == [
        "select_account",
        "open_sheet",
        "select_tab",
        "write_range",
        "verify_writeback",
    ]
    assert plan.loops[0].max_iterations == 20
    assert plan.loops[1].max_iterations == 20
    assert plan.loops[2].max_iterations == 20
    assert "A2:G6" in plan.loops[3].task


@pytest.mark.asyncio
async def test_google_drive_sheets_plan_verification_only_skips_write_loop(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    agent = BrowserAgent(max_steps=10)

    plan = await agent._create_execution_plan(
        task=(
            "[BROWSER CONTROL MODE] Open Google Drive. Verification-only stage. API writeback already completed. "
            "Do not edit any sheet cells. Choose account: [REDACTED_EMAIL] "
            "Open sheet: Gate Depot Reports Select tab: February 2026"
        ),
        context={
            "google_account_email": "[REDACTED_EMAIL]",
            "sheet_name": "Gate Depot Reports",
            "sheet_tab": "February 2026",
        },
        skill_content=None,
    )

    assert [loop.name for loop in plan.loops] == [
        "select_account",
        "open_sheet",
        "select_tab",
        "verify_writeback",
    ]


@pytest.mark.asyncio
async def test_is_playwright_responsive_false_on_timeout(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    agent = BrowserAgent(max_steps=10)

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(
        side_effect=RuntimeError("Timeout waiting for Playwright MCP response (60.0s)")
    )
    agent._ensure_playwright = AsyncMock(return_value=mock_playwright)

    healthy = await agent._is_playwright_responsive(timeout=1.0)
    assert healthy is False


@pytest.mark.asyncio
async def test_execute_tool_retries_after_timeout(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    agent = BrowserAgent(max_steps=10)

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(
        side_effect=[
            RuntimeError("Timeout waiting for Playwright MCP response (60.0s)"),
            {"success": True, "content": "navigated"},
        ]
    )
    agent._ensure_playwright = AsyncMock(return_value=mock_playwright)
    agent._reconnect_playwright = AsyncMock(return_value=True)

    result = await agent._execute_tool(
        "browser_navigate", {"url": "https://drive.google.com"}
    )

    assert result["success"] is True
    agent._reconnect_playwright.assert_awaited_once()


def test_extract_playwright_error_parses_embedded_error():
    payload = {
        "success": True,
        "content": "### Error\nError: page.goto: Frame has been detached.\nCall log:\n...",
    }
    err = BrowserAgent._extract_playwright_error(payload)
    assert "Frame has been detached" in err


@pytest.mark.asyncio
async def test_ensure_open_browser_page_creates_tab_when_none(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    agent = BrowserAgent(max_steps=10)
    agent.use_cdp = False  # Use standalone path that goes through Playwright mock

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(
        return_value={"success": True, "content": "navigated to about:blank"}
    )
    agent._ensure_playwright = AsyncMock(return_value=mock_playwright)

    ok = await agent._ensure_open_browser_page()
    assert ok is True


@pytest.mark.asyncio
async def test_execute_tool_recovers_from_detached_frame(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    agent = BrowserAgent(max_steps=10)

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(
        side_effect=[
            {
                "success": True,
                "content": "### Error\nError: page.goto: Frame has been detached.",
            },
            {"success": True, "content": "navigated"},
        ]
    )
    agent._ensure_playwright = AsyncMock(return_value=mock_playwright)
    agent._ensure_open_browser_page = AsyncMock(return_value=True)

    result = await agent._execute_tool(
        "browser_navigate", {"url": "https://drive.google.com"}
    )

    assert result["success"] is True
    agent._ensure_open_browser_page.assert_awaited_once()


@pytest.mark.asyncio
async def test_reconnect_falls_back_from_cdp_to_standalone(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    agent = BrowserAgent(max_steps=10)

    mock_playwright = AsyncMock()
    agent._ensure_playwright = AsyncMock(return_value=mock_playwright)
    agent._is_playwright_responsive = AsyncMock(side_effect=[False, True])
    agent._ensure_open_browser_page = AsyncMock(return_value=True)

    close_mock = AsyncMock()
    monkeypatch.setattr(
        "app.services.browser_control.agent.close_playwright_client", close_mock
    )

    ok = await agent._reconnect_playwright("test reconnect")

    assert ok is True
    assert agent.use_cdp is False
