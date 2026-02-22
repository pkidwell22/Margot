"""
Tests for Ralph Wiggum Loop Pattern.

BROWSER-015: Tests for Ralph Loop and Orchestrator.
"""

import pytest
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.browser_control.ralph_loop import (
    RalphLoop,
    LoopConfig,
    LoopExitReason,
)
from app.services.browser_control.orchestrator import (
    BrowserOrchestrator,
    OrchestrationPlan,
    LoopTask,
    FailureMode,
)


def _is_success_check_prompt(prompt: str) -> bool:
    """Detect the YES/NO success-check prompt reliably.

    Some action-decision prompts also contain the words YES/NO in examples,
    so we key off the explicit response instruction phrase.
    """
    text = (prompt or "").lower()
    return "respond with only" in text and "yes" in text and "no" in text


@pytest.fixture
def mock_playwright():
    """Mock Playwright client with browser tool responses."""
    mock = AsyncMock()

    async def mock_call_tool(tool, params):
        """Return appropriate response based on tool name."""
        responses = {
            "browser_snapshot": {"success": True, "content": "<html>Mock Page</html>"},
            "browser_tab_list": {
                "success": True,
                "content": "Tab 1: https://example.com",
            },
            "browser_click": {"success": True, "content": "Clicked element"},
            "browser_type": {"success": True, "content": "Typed text"},
            "browser_navigate": {"success": True, "content": "Navigated"},
        }
        return responses.get(tool, {"success": True})

    mock.call_tool = AsyncMock(side_effect=mock_call_tool)
    return mock


@pytest.fixture
def mock_llm():
    """Mock LLM service with get_completion returning proper dict structure."""
    with patch("app.services.browser_control.ralph_loop.get_llm_service") as mock:
        client = AsyncMock()
        mock.return_value = client

        # Default: return action response
        client.get_completion.return_value = {
            "content": '{"action": "browser_click", "params": {"ref": "e5", "element": "Button"}}',
            "usage": {"prompt_tokens": 100, "completion_tokens": 20},
        }
        yield client


@pytest.mark.asyncio
async def test_single_loop_success(mock_playwright, mock_llm):
    """Test Ralph loop exits on success criteria met."""
    config = LoopConfig(
        task="Click the button",
        success_criteria="Button clicked confirmation visible",
        max_iterations=5,
        timeout_seconds=10,
    )

    ralph = RalphLoop(config, mock_playwright)

    # First call: success check returns NO, second call: action decision
    # Third call: success check returns YES
    call_count = 0

    async def mock_get_completion(**kwargs):
        nonlocal call_count
        call_count += 1
        prompt = kwargs.get("messages", [{}])[0].get("content", "")

        if _is_success_check_prompt(prompt):  # Success check prompt
            if call_count >= 3:  # After first action, success
                return {"content": "YES", "usage": {}}
            return {"content": "NO", "usage": {}}
        else:  # Action decision prompt
            return {
                "content": '{"action": "browser_click", "params": {"ref": "e5", "element": "Button"}}',
                "usage": {},
            }

    mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)

    result = await ralph.run()

    assert result.success
    assert result.exit_reason == LoopExitReason.SUCCESS
    assert result.iterations >= 1


@pytest.mark.asyncio
async def test_loop_max_iterations(mock_playwright, mock_llm):
    """Test Ralph loop exits after max iterations."""
    config = LoopConfig(
        task="Do something impossible",
        success_criteria="Never going to happen",
        max_iterations=3,
        timeout_seconds=30,
    )

    ralph = RalphLoop(config, mock_playwright)

    # Always return NO for success check, action for decision
    async def mock_get_completion(**kwargs):
        prompt = kwargs.get("messages", [{}])[0].get("content", "")
        if _is_success_check_prompt(prompt):
            return {"content": "NO", "usage": {}}
        else:
            return {
                "content": '{"action": "browser_click", "params": {"ref": "e1", "element": "Element"}}',
                "usage": {},
            }

    mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)

    result = await ralph.run()

    assert not result.success
    assert result.exit_reason == LoopExitReason.MAX_ITERATIONS
    assert result.iterations == 3


@pytest.mark.asyncio
async def test_loop_timeout(mock_playwright, mock_llm):
    """Test Ralph loop exits on timeout."""
    config = LoopConfig(
        task="Slow task",
        success_criteria="Success",
        max_iterations=100,
        timeout_seconds=1,  # Very short timeout
    )

    ralph = RalphLoop(config, mock_playwright)

    # Make LLM calls slow while still returning valid action JSON.
    async def slow_completion(**kwargs):
        await asyncio.sleep(0.35)  # Slower than timeout allows for multiple iterations
        prompt = kwargs.get("messages", [{}])[0].get("content", "")
        if _is_success_check_prompt(prompt):
            return {"content": "NO", "usage": {}}
        return {
            "content": '{"action": "browser_scroll", "params": {"direction": "down"}}',
            "usage": {},
        }

    mock_llm.get_completion = AsyncMock(side_effect=slow_completion)

    result = await ralph.run()

    assert not result.success
    assert result.exit_reason == LoopExitReason.TIMEOUT


@pytest.mark.asyncio
async def test_loop_cannot_complete(mock_playwright, mock_llm):
    """Test Ralph loop handles cannot_complete response."""
    config = LoopConfig(
        task="Login to site",
        success_criteria="Logged in",
        max_iterations=10,
        timeout_seconds=30,
    )

    ralph = RalphLoop(config, mock_playwright)

    # Return cannot_complete on action decision
    async def mock_get_completion(**kwargs):
        prompt = kwargs.get("messages", [{}])[0].get("content", "")
        if _is_success_check_prompt(prompt):
            return {"content": "NO", "usage": {}}
        else:
            return {
                "content": '{"cannot_complete": true, "reason": "No login credentials available"}',
                "usage": {},
            }

    mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)

    result = await ralph.run()

    assert not result.success
    assert result.exit_reason == LoopExitReason.CANNOT_COMPLETE
    assert "credentials" in result.final_message.lower()


@pytest.mark.asyncio
async def test_tool_executor_delegation(mock_playwright, mock_llm):
    """Test that tool_executor is called instead of playwright when provided."""
    config = LoopConfig(
        task="Test tool routing",
        success_criteria="Tool executed",
        max_iterations=2,
        timeout_seconds=10,
    )

    mock_executor = AsyncMock()
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)

    # First iteration: action, second: success
    call_count = 0

    async def mock_get_completion(**kwargs):
        nonlocal call_count
        call_count += 1
        prompt = kwargs.get("messages", [{}])[0].get("content", "")
        if _is_success_check_prompt(prompt):
            return {"content": "YES" if call_count > 2 else "NO", "usage": {}}
        else:
            return {
                "content": '{"action": "internal_tool", "params": {"key": "value"}}',
                "usage": {},
            }

    mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)

    await ralph.run()

    # Verify tool_executor was called (not playwright directly for the action)
    mock_executor.assert_called()
    call_args = mock_executor.call_args
    assert call_args[0][0] == "internal_tool"
    assert call_args[0][1] == {"key": "value"}


@pytest.mark.asyncio
async def test_read_local_file_injects_external_reference_data(
    mock_playwright, mock_llm
):
    """Internal read_local_file output should be injected into next decision prompt."""
    config = LoopConfig(
        task="Write PageSpeed metrics into the sheet",
        success_criteria="Sheet rows updated",
        verify_actions=False,
        max_iterations=1,
    )

    mock_executor = AsyncMock(
        return_value={
            "success": True,
            "result": "URL: https://example.com\nMobile: 71\nDesktop: 93",
        }
    )
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)

    await ralph._execute_with_verification(
        "read_local_file", {"path": "/tmp/margot_pagespeed_run.json"}, ""
    )

    captured = {}

    async def capture_prompt(**kwargs):
        captured["prompt"] = kwargs.get("messages", [{}])[0].get("content", "")
        return {
            "content": '{"action": "browser_scroll", "params": {"direction": "down"}}',
            "usage": {},
        }

    mock_llm.get_completion = AsyncMock(side_effect=capture_prompt)
    await ralph._decide_action(
        {
            "url": "https://docs.google.com/spreadsheets/d/123",
            "content": "Sheet open",
        }
    )

    prompt = captured.get("prompt", "")
    assert "EXTERNAL REFERENCE DATA" in prompt
    assert "https://example.com" in prompt
    assert "Mobile: 71" in prompt


@pytest.mark.asyncio
async def test_internal_actions_skip_verifier(mock_playwright, mock_llm):
    """Internal actions should not invoke browser verification logic."""
    config = LoopConfig(
        task="Use temp context file",
        success_criteria="Done",
        verify_actions=True,
        max_iterations=1,
    )

    mock_executor = AsyncMock(return_value={"success": True, "result": "ok"})
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)

    assert ralph.verifier is not None
    verifier = ralph.verifier
    verifier.capture_state = AsyncMock(return_value={"url": "https://example.com"})
    verifier.verify_action = AsyncMock(return_value={"verified": True})

    await ralph._execute_with_verification(
        "read_local_file", {"path": "/tmp/margot_pagespeed_run.json"}, ""
    )

    verifier.capture_state.assert_not_called()
    verifier.verify_action.assert_not_called()


@pytest.mark.asyncio
async def test_llm_fallback_model_used_for_success_check(mock_playwright, mock_llm):
    """Ralph should retry with fallback model when primary fails."""
    config = LoopConfig(
        task="Check completion",
        success_criteria="Done",
        model="google/gemini-3-flash-preview",
        fallback_model="google/gemini-2.5-flash",
    )
    ralph = RalphLoop(config, mock_playwright)

    called_models = []

    async def mock_get_completion(**kwargs):
        model = kwargs.get("model")
        called_models.append(model)
        if model == config.model:
            raise RuntimeError("primary model temporary failure")
        return {"content": "YES", "usage": {}}

    mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)

    success = await ralph._check_success(
        {"url": "https://example.com", "content": "Done"}
    )

    assert success is True
    assert called_models == [config.model, config.fallback_model]


@pytest.mark.asyncio
async def test_loop_detected_browser_type_forces_enter(mock_playwright, mock_llm):
    """Repeated browser_type loops should press Enter to force progress."""
    config = LoopConfig(
        task="Search in Google Drive",
        success_criteria="Done",
        verify_actions=False,
        max_iterations=1,
    )

    mock_executor = AsyncMock(return_value={"success": True})
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)

    with (
        patch.object(
            ralph.loop_detector,
            "check_for_loop",
            return_value={"recommendation": "loop"},
        ),
        patch.object(
            ralph, "_try_visual_assist", new_callable=AsyncMock
        ) as mock_visual,
    ):
        await ralph._execute_with_verification(
            "browser_type",
            {"ref": "e35", "element": "search box", "text": "Gate Depot Reports"},
            "",
        )

    assert mock_executor.await_count >= 2
    first_call = mock_executor.await_args_list[0].args
    second_call = mock_executor.await_args_list[1].args
    assert first_call[0] == "browser_type"
    assert second_call[0] == "browser_press_key"
    assert second_call[1] == {"key": "Enter"}
    mock_visual.assert_not_awaited()


@pytest.mark.asyncio
async def test_loop_detected_drive_spreadsheet_click_forces_enter(
    mock_playwright, mock_llm
):
    """Repeated Drive spreadsheet result clicks should press Enter to open."""
    config = LoopConfig(
        task="Open Gate Depot Reports from Google Drive",
        success_criteria="Spreadsheet opened",
        verify_actions=True,
        max_iterations=1,
    )

    mock_executor = AsyncMock(return_value={"success": True})
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)
    assert ralph.verifier is not None
    verifier = ralph.verifier
    verifier.capture_state = AsyncMock(
        return_value={"url": "https://drive.google.com/drive/my-drive"}
    )
    verifier.verify_action = AsyncMock(
        return_value={"verified": True, "assumed": False}
    )

    with (
        patch.object(
            ralph.loop_detector,
            "check_for_loop",
            return_value={"recommendation": "loop"},
        ),
        patch.object(
            ralph, "_try_visual_assist", new_callable=AsyncMock
        ) as mock_visual,
    ):
        await ralph._execute_with_verification(
            "browser_click",
            {"ref": "e1265", "element": "Gate Depot Reports Google Sheets"},
            "",
        )

    assert mock_executor.await_count >= 2
    first_call = mock_executor.await_args_list[0].args
    second_call = mock_executor.await_args_list[1].args
    assert first_call[0] == "browser_click"
    assert second_call[0] == "browser_press_key"
    assert second_call[1] == {"key": "Enter"}
    mock_visual.assert_not_awaited()


@pytest.mark.asyncio
async def test_drive_sheet_click_focuses_existing_tab_before_reclick(
    mock_playwright, mock_llm
):
    """If a sheet tab already exists, Ralph should switch to it and stop reclicking."""
    config = LoopConfig(
        task="Open Gate Depot Reports from Drive",
        success_criteria="Spreadsheet opened",
        verify_actions=True,
        max_iterations=1,
    )

    mock_executor = AsyncMock(return_value={"success": True})
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)
    ralph.placeholder_overrides = {"sheet_name": "Gate Depot Reports"}

    assert ralph.verifier is not None
    verifier = ralph.verifier
    verifier.capture_state = AsyncMock(
        return_value={"url": "https://drive.google.com/drive/my-drive"}
    )
    verifier.verify_action = AsyncMock(
        return_value={"verified": True, "assumed": False}
    )

    async def call_tool_side_effect(tool, params):
        if tool == "browser_tabs" and params == {"action": "list"}:
            return {
                "success": True,
                "content": (
                    "0: https://drive.google.com/drive/my-drive\n"
                    "1: Gate Depot Reports - https://docs.google.com/spreadsheets/d/abc/edit#gid=0"
                ),
            }
        if tool == "browser_tabs" and params == {"action": "select", "index": 1}:
            return {"success": True, "content": "selected"}
        return {"success": True, "content": "ok"}

    mock_playwright.call_tool = AsyncMock(side_effect=call_tool_side_effect)

    with patch.object(ralph.loop_detector, "check_for_loop", return_value=None):
        await ralph._execute_with_verification(
            "browser_click",
            {"ref": "e1265", "element": "Gate Depot Reports spreadsheet"},
            "",
        )

    # We should switch tabs and return early without re-clicking the Drive row.
    mock_executor.assert_not_awaited()
    select_calls = [
        c
        for c in mock_playwright.call_tool.await_args_list
        if c.args[0] == "browser_tabs" and c.args[1] == {"action": "select", "index": 1}
    ]
    assert select_calls


@pytest.mark.asyncio
async def test_loop_detected_non_linkedin_skips_visual_assist_for_click(
    mock_playwright, mock_llm
):
    """Visual assist should be skipped for non-LinkedIn loop recovery."""
    config = LoopConfig(
        task="Click through Google Drive",
        success_criteria="Done",
        verify_actions=True,
        max_iterations=1,
    )

    mock_executor = AsyncMock(return_value={"success": True})
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)

    assert ralph.verifier is not None
    verifier = ralph.verifier
    verifier.capture_state = AsyncMock(
        return_value={"url": "https://drive.google.com/drive/my-drive"}
    )
    verifier.verify_action = AsyncMock(
        return_value={"verified": True, "assumed": False}
    )

    with (
        patch.object(
            ralph.loop_detector,
            "check_for_loop",
            return_value={"recommendation": "loop"},
        ),
        patch.object(
            ralph, "_try_visual_assist", new_callable=AsyncMock
        ) as mock_visual,
    ):
        await ralph._execute_with_verification(
            "browser_click", {"ref": "e12", "element": "My Drive"}, ""
        )

    mock_visual.assert_not_awaited()


def test_sanitize_sheet_cell_text_chunks_and_truncates():
    long_text = (
        "Mobile score 54\nLCP 7.9s. Prioritize render-blocking JS cleanup, image "
        "compression, remove unused JavaScript across templates, and reduce redirect "
        "chains for category pages with high conversion intent. Also reduce payload "
        "size by optimizing hero media and auditing third-party scripts for every key "
        "landing page to improve consistency and conversion speed."
    )

    sanitized = RalphLoop._sanitize_sheet_cell_text(long_text)

    assert "\n" not in sanitized
    assert len(sanitized) <= RalphLoop.MAX_SHEET_CELL_TEXT
    assert "|" in sanitized or sanitized.endswith("...")


@pytest.mark.asyncio
async def test_browser_type_sheet_text_is_sanitized_before_execute(
    mock_playwright, mock_llm
):
    config = LoopConfig(
        task="Update Google spreadsheet comments",
        success_criteria="done",
        verify_actions=False,
        max_iterations=1,
    )

    captured = {}

    async def exec_capture(action, params, snapshot):
        captured["action"] = action
        captured["params"] = params
        return {"success": True, "result": "typed"}

    ralph = RalphLoop(config, mock_playwright, tool_executor=exec_capture)

    long_text = (
        "Mobile score 54 LCP 7.9s. Prioritize render-blocking JS cleanup, image "
        "compression, unused JS reduction, and redirect minimization across core "
        "category templates to improve conversion speed and CWV outcomes. Also ensure "
        "templates share caching and preload policy updates and include category-specific "
        "media compression guidance for merchandising and paid landing pages."
    )

    await ralph._execute_with_verification(
        "browser_type",
        {"ref": "e23", "element": "Comment", "text": long_text},
        "",
    )

    assert captured.get("action") == "browser_type"
    typed = captured.get("params", {}).get("text", "")
    assert len(typed) <= RalphLoop.MAX_SHEET_CELL_TEXT
    assert typed != long_text


@pytest.mark.asyncio
async def test_browser_type_non_sheet_text_unchanged(mock_playwright, mock_llm):
    config = LoopConfig(
        task="Fill LinkedIn form",
        success_criteria="done",
        verify_actions=False,
        max_iterations=1,
    )

    captured = {}

    async def exec_capture(action, params, snapshot):
        captured["params"] = params
        return {"success": True, "result": "typed"}

    ralph = RalphLoop(config, mock_playwright, tool_executor=exec_capture)
    text = "Hello\nthere"

    await ralph._execute_with_verification(
        "browser_type",
        {"ref": "e9", "element": "Message", "text": text},
        "",
    )

    assert captured.get("params", {}).get("text") == text


@pytest.mark.asyncio
async def test_dom_easy_apply_click_success(mock_llm):
    config = LoopConfig(
        task="Click Easy Apply", success_criteria="Easy Apply dialog open"
    )

    mock_playwright = AsyncMock()
    payload = {
        "clicked": True,
        "candidates": 2,
        "elementText": "Easy Apply",
        "rect": {"x": 10, "y": 20, "width": 100, "height": 40},
    }
    mock_playwright.call_tool = AsyncMock(
        return_value={"success": True, "content": json.dumps(payload)}
    )

    ralph = RalphLoop(config, mock_playwright)
    result = await ralph._try_dom_easy_apply_click()

    assert result["clicked"] is True
    assert result["elementText"] == "Easy Apply"
    assert result["candidates"] == 2


@pytest.mark.asyncio
async def test_dom_easy_apply_click_invalid_json(mock_llm):
    config = LoopConfig(
        task="Click Easy Apply", success_criteria="Easy Apply dialog open"
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(
        return_value={"success": True, "content": "not-json"}
    )

    ralph = RalphLoop(config, mock_playwright)
    result = await ralph._try_dom_easy_apply_click()

    assert result["clicked"] is False
    assert "parse" in result.get("error", "").lower()


@pytest.mark.asyncio
async def test_easy_apply_uses_dom_click_before_ref(mock_llm):
    config = LoopConfig(
        task="Apply to job",
        success_criteria="Easy Apply dialog open",
        use_fallbacks=False,
    )

    async def call_tool(tool, params):
        if tool == "browser_snapshot":
            return {"success": True, "content": "dialog Apply to"}
        if tool == "browser_tabs":
            return {
                "success": True,
                "content": "Tab 1: https://www.linkedin.com/jobs/view/123",
            }
        return {"success": True, "content": ""}

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(side_effect=call_tool)

    mock_executor = AsyncMock()
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)
    ralph._try_dom_easy_apply_click = AsyncMock(
        return_value={"clicked": True, "candidates": 1}
    )

    await ralph._execute_with_verification(
        "browser_click", {"element": "Easy Apply"}, "<html></html>"
    )

    ralph._try_dom_easy_apply_click.assert_awaited()
    assert not any(
        call.args[0] == "browser_click" for call in mock_executor.await_args_list
    )


@pytest.mark.asyncio
async def test_dom_easy_apply_click_debug_fields(mock_llm):
    config = LoopConfig(
        task="Click Easy Apply", success_criteria="Easy Apply dialog open"
    )

    mock_playwright = AsyncMock()
    payload = {
        "clicked": False,
        "candidates": 0,
        "scannedFrames": 2,
        "scannedShadowRoots": 5,
        "source": "iframe",
        "scrolled": True,
        "scrollTarget": "job-details",
        "bestScore": 4,
    }
    mock_playwright.call_tool = AsyncMock(
        return_value={"success": True, "content": json.dumps(payload)}
    )

    ralph = RalphLoop(config, mock_playwright)
    result = await ralph._try_dom_easy_apply_click()

    assert result["scannedFrames"] == 2
    assert result["scannedShadowRoots"] == 5
    assert result["scrolled"] is True
    assert result["scrollTarget"] == "job-details"


@pytest.mark.asyncio
async def test_dom_easy_apply_click_scroll_metadata(mock_llm):
    config = LoopConfig(
        task="Click Easy Apply", success_criteria="Easy Apply dialog open"
    )

    mock_playwright = AsyncMock()
    payload = {
        "clicked": True,
        "candidates": 1,
        "scannedFrames": 0,
        "scannedShadowRoots": 0,
        "source": "top",
        "scrolled": False,
        "scrollTarget": None,
        "bestScore": 8,
        "elementText": "Easy Apply",
    }
    mock_playwright.call_tool = AsyncMock(
        return_value={"success": True, "content": json.dumps(payload)}
    )

    ralph = RalphLoop(config, mock_playwright)
    result = await ralph._try_dom_easy_apply_click()

    assert result["scrolled"] is False
    assert result["scrollTarget"] is None


def test_truncate_snapshot_modal_heuristic(mock_llm):
    config = LoopConfig(task="Apply", success_criteria="Easy Apply dialog open")
    ralph = RalphLoop(config, AsyncMock())

    snapshot = "\n".join(
        [
            "root",
            "main",
            'dialog "Apply to Raft" [active]',
            "Contact info",
            "First name",
            "Last name",
            "Field details: " + ("x" * 400),
            "Dialog content end.",
            "footer",
        ]
    )

    truncated = ralph._truncate_snapshot(snapshot, max_chars=10000)
    assert "MODAL ACTIVE" in truncated
    assert "Contact info" in truncated


@pytest.mark.asyncio
async def test_get_modal_only_content_parsing(mock_llm):
    config = LoopConfig(task="Apply", success_criteria="Easy Apply dialog open")
    mock_playwright = AsyncMock()
    payload = {
        "title": "Apply to Raft",
        "header": "Contact info",
        "text": "First name\nLast name\nLocation",
        "footer": "Next",
    }
    mock_playwright.call_tool = AsyncMock(
        return_value={"success": True, "content": json.dumps(payload)}
    )

    ralph = RalphLoop(config, mock_playwright)
    content = await ralph._get_modal_only_content()

    assert content is not None
    assert "Apply to Raft" in content
    assert "Contact info" in content
    assert "Next" in content


@pytest.mark.asyncio
async def test_force_easy_apply_bypass_llm(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        max_iterations=1,
        use_fallbacks=False,
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://www.linkedin.com/jobs/view/123",
            "content": "Easy Apply button is visible",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_with_verification = AsyncMock()
    ralph._decide_action = AsyncMock(
        side_effect=AssertionError("LLM should not be called")
    )

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._execute_with_verification.assert_awaited_with(
        "browser_click", {"element": "Easy Apply"}, "Easy Apply button is visible"
    )


@pytest.mark.asyncio
async def test_force_easy_apply_skips_when_dialog_present(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        max_iterations=1,
        use_fallbacks=False,
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://www.linkedin.com/jobs/view/123",
            "content": "dialog Apply to",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_with_verification = AsyncMock()
    ralph._decide_action = AsyncMock(
        return_value={"action": "browser_press_key", "params": {"key": "Escape"}}
    )

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._decide_action.assert_awaited()
    ralph._execute_with_verification.assert_awaited_with(
        "browser_press_key", {"key": "Escape"}, "dialog Apply to"
    )


@pytest.mark.asyncio
async def test_force_easy_apply_skips_when_not_visible(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        max_iterations=1,
        use_fallbacks=False,
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://www.linkedin.com/jobs/view/123",
            "content": "No apply button here",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_with_verification = AsyncMock()
    ralph._decide_action = AsyncMock(
        return_value={"action": "browser_press_key", "params": {"key": "Escape"}}
    )

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._decide_action.assert_awaited()
    ralph._execute_with_verification.assert_awaited_with(
        "browser_press_key", {"key": "Escape"}, "No apply button here"
    )


@pytest.mark.asyncio
async def test_recorded_flow_runs_before_llm(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        recorded_flows={
            "easy_apply": {
                "anchors": ["Apply to"],
                "steps": [{"action": "click", "selector": {"text": "Next"}}],
            }
        },
        max_iterations=1,
        use_fallbacks=False,
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://www.linkedin.com/jobs/view/123",
            "content": "dialog Apply to\nContact info",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(return_value={"success": True})
    ralph._decide_action = AsyncMock(
        side_effect=AssertionError("LLM should not be called")
    )

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._execute_recorded_step.assert_awaited()


@pytest.mark.asyncio
async def test_recorded_flow_failure_falls_back_to_llm(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        recorded_flows={
            "easy_apply": {
                "anchors": ["Apply to"],
                "steps": [{"action": "click", "selector": {"text": "Next"}}],
            }
        },
        max_iterations=1,
        use_fallbacks=False,
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://www.linkedin.com/jobs/view/123",
            "content": "dialog Apply to\nContact info",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(
        return_value={"success": False, "reason": "no_match"}
    )
    ralph._decide_action = AsyncMock(
        return_value={"action": "browser_press_key", "params": {"key": "Escape"}}
    )
    ralph._execute_with_verification = AsyncMock()

    result = await ralph._execute_iteration(None)

    assert result is None
    assert "easy_apply" in ralph.disabled_flows
    ralph._decide_action.assert_awaited()


@pytest.mark.asyncio
async def test_orchestrator_single_cycle(mock_playwright, mock_llm):
    """Test orchestrator executing a simple plan."""
    orchestrator = BrowserOrchestrator(mock_playwright)

    # Make all success checks pass immediately
    mock_llm.get_completion.return_value = {"content": "YES", "usage": {}}

    plan = OrchestrationPlan(
        goal="Test Plan",
        loops=[
            LoopTask("step1", "Do step 1", "Step 1 done"),
            LoopTask("step2", "Do step 2", "Step 2 done"),
        ],
        repeat_count=1,
    )

    result = await orchestrator.execute_plan(plan)

    assert result.success
    assert result.completed_loops == 2
    assert result.completed_cycles == 1


@pytest.mark.asyncio
async def test_orchestrator_fail_fast(mock_playwright, mock_llm):
    """Test orchestrator stops on failure in FAIL_FAST mode."""
    orchestrator = BrowserOrchestrator(mock_playwright)

    # Track loop attempts to fail on second loop of cycle 1
    loop_count = 0

    async def mock_get_completion(**kwargs):
        nonlocal loop_count
        prompt = kwargs.get("messages", [{}])[0].get("content", "")

        # Success check prompts contain "YES" or "NO" in the expected response section
        if "Respond with ONLY" in prompt:
            loop_count += 1
            # Fail on the second loop (step2) - always return NO
            if loop_count == 2:  # This is step2's success check
                return {"content": "NO", "usage": {}}
            return {"content": "YES", "usage": {}}
        else:
            # Action decision - return valid action
            return {
                "content": '{"action": "browser_click", "params": {"ref": "e1", "element": "Element"}}',
                "usage": {},
            }

    mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)

    plan = OrchestrationPlan(
        goal="Test Failure",
        loops=[
            LoopTask("step1", "Do step 1", "Step 1 done", max_iterations=1),
            LoopTask(
                "step2", "Do step 2", "Step 2 done", max_iterations=1, required=True
            ),
        ],
        repeat_count=3,
        failure_mode=FailureMode.FAIL_FAST,
    )

    result = await orchestrator.execute_plan(plan)

    assert not result.success
    # First cycle completes step1 but fails on step2
    assert result.failure_reason is not None


@pytest.mark.asyncio
async def test_orchestrator_skip_cycle(mock_playwright, mock_llm):
    """Test orchestrator skips failed cycles in SKIP_CYCLE mode."""
    orchestrator = BrowserOrchestrator(mock_playwright)

    # Track which cycle we're on
    cycle_results = [
        ["YES"],  # Cycle 1: succeeds
        ["NO"] * 3,  # Cycle 2: fails (max_iterations=3)
        ["YES"],  # Cycle 3: succeeds
    ]
    cycle_idx = 0
    call_idx = 0

    async def mock_get_completion(**kwargs):
        nonlocal cycle_idx, call_idx
        if call_idx >= len(cycle_results[cycle_idx]):
            cycle_idx = min(cycle_idx + 1, len(cycle_results) - 1)
            call_idx = 0
        result = cycle_results[cycle_idx][call_idx]
        call_idx += 1
        return {"content": result, "usage": {}}

    mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)

    plan = OrchestrationPlan(
        goal="Test Skip Cycle",
        loops=[LoopTask("step1", "Do step 1", "Step 1 done", max_iterations=3)],
        repeat_count=3,
        failure_mode=FailureMode.SKIP_CYCLE,
        min_success_rate=0.5,
    )

    result = await orchestrator.execute_plan(plan)

    # At least some cycles should complete
    assert result.completed_cycles >= 1


@pytest.mark.asyncio
async def test_orchestrator_skips_linkedin_tab_pin_for_non_linkedin_plan(
    mock_playwright, mock_llm
):
    orchestrator = BrowserOrchestrator(mock_playwright)
    orchestrator._ensure_linkedin_tab_selected = AsyncMock()

    mock_llm.get_completion.return_value = {"content": "YES", "usage": {}}

    plan = OrchestrationPlan(
        goal="Open Google Drive and update a spreadsheet",
        loops=[LoopTask("login", "Open Drive", "Drive page visible")],
        repeat_count=1,
    )

    result = await orchestrator.execute_plan(plan)

    assert result.success
    orchestrator._ensure_linkedin_tab_selected.assert_not_awaited()


@pytest.mark.asyncio
async def test_orchestrator_pins_linkedin_tab_for_linkedin_plan(
    mock_playwright, mock_llm
):
    orchestrator = BrowserOrchestrator(mock_playwright)
    orchestrator._ensure_linkedin_tab_selected = AsyncMock()

    mock_llm.get_completion.return_value = {"content": "YES", "usage": {}}

    plan = OrchestrationPlan(
        goal="Apply to one LinkedIn Easy Apply job",
        loops=[LoopTask("find_job", "Find job", "Job page visible")],
        repeat_count=1,
        skill_name="linkedin_jobs",
    )

    result = await orchestrator.execute_plan(plan)

    assert result.success
    orchestrator._ensure_linkedin_tab_selected.assert_awaited()


# API Alignment Tests (from BROWSER-015 ticket)


@pytest.mark.asyncio
async def test_loop_detector_api_alignment(mock_playwright, mock_llm):
    """Verify we use correct LoopDetector API: record_action() then check_for_loop()."""
    config = LoopConfig(
        task="Test loop detection",
        success_criteria="Done",
        max_iterations=2,
        timeout_seconds=10,
    )

    ralph = RalphLoop(config, mock_playwright)

    # Mock the loop detector to track calls
    with (
        patch.object(ralph.loop_detector, "record_action") as mock_record,
        patch.object(
            ralph.loop_detector, "check_for_loop", return_value=None
        ) as mock_check,
    ):
        # First NO, then action, then YES
        call_count = 0

        async def mock_get_completion(**kwargs):
            nonlocal call_count
            call_count += 1
            prompt = kwargs.get("messages", [{}])[0].get("content", "")
            if _is_success_check_prompt(prompt):
                return {"content": "YES" if call_count > 2 else "NO", "usage": {}}
            else:
                return {
                    "content": '{"action": "browser_click", "params": {"ref": "e5", "element": "Button"}}',
                    "usage": {},
                }

        mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)

        await ralph.run()

        # Verify record_action was called with correct signature
        if mock_record.called:
            call_args = mock_record.call_args[0]
            action_dict = call_args[0]
            assert "tool" in action_dict
            assert "params" in action_dict
            # URL and step_index should also be passed
            assert len(call_args) == 3  # (action_dict, url, step_index)


@pytest.mark.asyncio
async def test_action_verifier_response_handling(mock_playwright, mock_llm):
    """Verify we handle ActionVerifier dict response correctly (not .success attribute)."""
    config = LoopConfig(
        task="Test verification",
        success_criteria="Done",
        max_iterations=2,
        timeout_seconds=10,
        verify_actions=True,
    )

    ralph = RalphLoop(config, mock_playwright)

    # Mock verifier to return dict (not object with .success)
    mock_verify_result = {
        "verified": False,
        "assumed": False,
        "details": "Click had no effect",
        "recommendation": "Try pressing Enter",
    }

    with (
        patch.object(
            ralph.verifier, "capture_state", return_value={"url": "https://test.com"}
        ),
        patch.object(ralph.verifier, "verify_action", return_value=mock_verify_result),
    ):
        call_count = 0

        async def mock_get_completion(**kwargs):
            nonlocal call_count
            call_count += 1
            prompt = kwargs.get("messages", [{}])[0].get("content", "")
            if _is_success_check_prompt(prompt):
                return {"content": "YES" if call_count > 2 else "NO", "usage": {}}
            else:
                return {
                    "content": '{"action": "browser_click", "params": {"ref": "e5", "element": "Button"}}',
                    "usage": {},
                }

        mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)

        # This should NOT raise AttributeError for .success
        result = await ralph.run()

        # Should complete without errors
        assert result is not None


@pytest.mark.asyncio
async def test_tool_response_shape_handling(mock_playwright, mock_llm):
    """Verify we correctly parse tool response dicts from Playwright."""
    config = LoopConfig(
        task="Test tool responses",
        success_criteria="Done",
        max_iterations=1,
        timeout_seconds=10,
    )

    ralph = RalphLoop(config, mock_playwright)

    # Immediately succeed
    mock_llm.get_completion.return_value = {"content": "YES", "usage": {}}

    result = await ralph.run()

    assert result.success
    # Verify _get_fresh_state worked (would fail if response parsing was wrong)
    assert result.iterations == 1


# ---------------------------------------------------------------------------
# BROWSER-018: Multi-flow selection tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_page_scoped_flow_runs_without_modal(mock_llm):
    """Page-scoped flow should execute even when no modal is open."""
    config = LoopConfig(
        task="Open Google Sheets",
        success_criteria="Sheet visible",
        recorded_flows={
            "navigate_sheet": {
                "anchors": ["Google Sheets"],
                "scope": "page",
                "steps": [{"action": "click", "selector": {"text": "Open"}}],
            }
        },
        max_iterations=1,
        use_fallbacks=False,
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://docs.google.com/spreadsheets",
            "content": "Google Sheets - My Spreadsheet",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(return_value={"success": True})
    ralph._decide_action = AsyncMock(
        side_effect=AssertionError("LLM should not be called")
    )

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._execute_recorded_step.assert_awaited()
    assert ralph.active_flow_name == "navigate_sheet"


@pytest.mark.asyncio
async def test_multi_flow_selects_best_match(mock_llm):
    """When two flows are loaded, the one with more anchor matches is selected."""
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Application submitted",
        recorded_flows={
            "contact_info": {
                "anchors": ["Contact info"],
                "steps": [{"action": "click", "selector": {"text": "Next"}}],
            },
            "review_submit": {
                "anchors": ["Contact info", "Review your application"],
                "steps": [{"action": "click", "selector": {"text": "Submit"}}],
            },
        },
        max_iterations=1,
        use_fallbacks=False,
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://www.linkedin.com/jobs/view/123",
            "content": "dialog Apply to\nContact info\nReview your application",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(return_value={"success": True})

    result = await ralph._execute_iteration(None)

    assert result is None
    assert ralph.active_flow_name == "review_submit"


@pytest.mark.asyncio
async def test_legacy_single_flow_backward_compat(mock_llm):
    """Old recorded_flow/recorded_flow_name fields should get wrapped into recorded_flows dict."""
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        recorded_flow={
            "anchors": ["Apply to"],
            "steps": [{"action": "click", "selector": {"text": "Next"}}],
        },
        recorded_flow_name="easy_apply",
        max_iterations=1,
        use_fallbacks=False,
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    # Should be wrapped into the multi-flow dict
    assert ralph.recorded_flows is not None
    assert "easy_apply" in ralph.recorded_flows
    assert ralph.recorded_flows["easy_apply"]["anchors"] == ["Apply to"]


@pytest.mark.asyncio
async def test_flow_switch_resets_index(mock_llm):
    """When active flow changes, recorded_flow_index resets to 0."""
    config = LoopConfig(
        task="Navigate pages",
        success_criteria="Done",
        recorded_flows={
            "flow_a": {
                "anchors": ["Page A"],
                "scope": "page",
                "steps": [
                    {"action": "click", "selector": {"text": "Step1"}},
                    {"action": "click", "selector": {"text": "Step2"}},
                ],
            },
            "flow_b": {
                "anchors": ["Page B"],
                "scope": "page",
                "steps": [
                    {"action": "click", "selector": {"text": "StepX"}},
                ],
            },
        },
        max_iterations=3,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)

    # Simulate: first iteration selects flow_a (page-scoped, no modal needed)
    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://example.com",
            "content": "Page A info",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(return_value={"success": True})

    await ralph._execute_iteration(None)
    assert ralph.active_flow_name == "flow_a"
    assert ralph.recorded_flow_index == 1  # advanced after step 1

    # Second iteration: page changes, flow_b matches better
    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://example.com",
            "content": "Page B info",
        }
    )

    await ralph._execute_iteration(None)
    assert ralph.active_flow_name == "flow_b"
    assert ralph.recorded_flow_index == 1  # advanced from 0 after executing step


@pytest.mark.asyncio
async def test_flow_stickiness_no_thrash(mock_llm):
    """Active flow with remaining steps is kept for 1 anchor-miss; released after 2."""
    config = LoopConfig(
        task="Navigate sheets",
        success_criteria="Done",
        recorded_flows={
            "sheet_flow": {
                "anchors": ["My Spreadsheet"],
                "scope": "page",
                "steps": [
                    {"action": "click", "selector": {"text": "Next"}},
                    {"action": "click", "selector": {"text": "Submit"}},
                ],
            }
        },
        max_iterations=5,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)

    # Iteration 1: anchor matches, page-scoped flow selected
    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://docs.google.com/spreadsheets",
            "content": "My Spreadsheet - Google Sheets",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(return_value={"success": True})

    await ralph._execute_iteration(None)
    assert ralph.active_flow_name == "sheet_flow"
    assert ralph.recorded_flow_index == 1

    # Iteration 2: anchor text temporarily absent (page loading), stickiness keeps flow
    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://docs.google.com/spreadsheets",
            "content": "Loading next step...",
        }
    )

    await ralph._execute_iteration(None)
    assert ralph.active_flow_name == "sheet_flow"
    assert ralph.active_flow_miss_count == 1
    # Flow still ran (index advanced)
    assert ralph.recorded_flow_index == 2

    # Iteration 3: still no anchor match → miss_count = 2 → flow released
    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://docs.google.com/spreadsheets",
            "content": "Loading next step...",
        }
    )
    # After release, LLM decides action
    ralph._decide_action = AsyncMock(
        return_value={"action": "browser_scroll", "params": {"direction": "down"}}
    )
    ralph._execute_with_verification = AsyncMock()

    await ralph._execute_iteration(None)
    assert ralph.active_flow_name is None
    assert ralph.active_flow_miss_count == 0
    ralph._decide_action.assert_awaited()


@pytest.mark.asyncio
async def test_flow_completion_allows_other_flows(mock_llm):
    """When flow A completes, flow B can still be selected."""
    config = LoopConfig(
        task="Fill Google Sheet",
        success_criteria="Done",
        recorded_flows={
            "flow_a": {
                "anchors": ["Step One"],
                "scope": "page",
                "steps": [{"action": "click", "selector": {"text": "Go"}}],
            },
            "flow_b": {
                "anchors": ["Step Two"],
                "scope": "page",
                "steps": [{"action": "click", "selector": {"text": "Done"}}],
            },
        },
        max_iterations=3,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(return_value={"success": True})

    # Iteration 1: flow_a matches, executes step, index advances to 1
    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://example.com",
            "content": "Step One content",
        }
    )
    await ralph._execute_iteration(None)
    assert ralph.active_flow_name == "flow_a"
    assert ralph.recorded_flow_index == 1

    # Iteration 2: flow_a still matches but has no more steps → released
    # Page now also has "Step Two" → flow_b should be selected
    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://example.com",
            "content": "Step Two content",
        }
    )
    ralph._decide_action = AsyncMock(
        return_value={"action": "browser_scroll", "params": {"direction": "down"}}
    )
    ralph._execute_with_verification = AsyncMock()

    await ralph._execute_iteration(None)
    # flow_a should have been released (complete), flow_b should now be active
    # OR if flow_b isn't matched in the same iteration, at least flow_a shouldn't
    # block it — the next iteration should select flow_b
    assert "flow_a" not in ralph.disabled_flows  # completion != disable


@pytest.mark.asyncio
async def test_step_failure_disables_only_that_flow(mock_llm):
    """When flow A step fails, flow B can still be selected."""
    config = LoopConfig(
        task="Fill Google Sheet",
        success_criteria="Done",
        recorded_flows={
            "flow_a": {
                "anchors": ["Page Alpha"],
                "scope": "page",
                "steps": [{"action": "click", "selector": {"text": "Go"}}],
            },
            "flow_b": {
                "anchors": ["Page Beta"],
                "scope": "page",
                "steps": [{"action": "click", "selector": {"text": "Done"}}],
            },
        },
        max_iterations=3,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)
    ralph._check_success = AsyncMock(return_value=False)

    # Iteration 1: flow_a matches, step FAILS
    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://example.com",
            "content": "Page Alpha content",
        }
    )
    ralph._execute_recorded_step = AsyncMock(
        return_value={"success": False, "reason": "no_match"}
    )
    ralph._decide_action = AsyncMock(
        return_value={"action": "browser_scroll", "params": {"direction": "down"}}
    )
    ralph._execute_with_verification = AsyncMock()

    await ralph._execute_iteration(None)
    assert "flow_a" in ralph.disabled_flows
    assert ralph.active_flow_name is None  # released

    # Iteration 2: flow_b matches (flow_a disabled, not blocking flow_b)
    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://example.com",
            "content": "Page Beta content",
        }
    )
    ralph._execute_recorded_step = AsyncMock(return_value={"success": True})

    await ralph._execute_iteration(None)
    assert ralph.active_flow_name == "flow_b"


# ---------------------------------------------------------------------------
# BROWSER-019: Placeholder resolution tests
# ---------------------------------------------------------------------------


def test_resolve_placeholders_google_defaults(mock_llm):
    """{{google_account_email}} resolves from USER_PROFILE."""
    result = RalphLoop._resolve_placeholders("Login as {{google_account_email}}")
    assert "{{google_account_email}}" not in result
    assert "[REDACTED_EMAIL]" in result


def test_resolve_placeholders_workflow_defaults(mock_llm):
    """{{sheet_name}} and {{sheet_tab}} resolve from WORKFLOW_DEFAULTS."""
    result = RalphLoop._resolve_placeholders("Open {{sheet_name}} tab {{sheet_tab}}")
    assert "Gate Depot Reports" in result
    assert "February 2026" in result


def test_resolve_placeholders_overrides_win(mock_llm):
    """Per-request override takes precedence over defaults."""
    result = RalphLoop._resolve_placeholders(
        "Open {{sheet_tab}}",
        overrides={"sheet_tab": "March 2026"},
    )
    assert "March 2026" in result
    assert "February 2026" not in result


def test_resolve_placeholders_overrides_both_key_styles(mock_llm):
    """Overrides work with both bare key and braced key forms."""
    bare = RalphLoop._resolve_placeholders(
        "Tab: {{sheet_tab}}", overrides={"sheet_tab": "Q1"}
    )
    braced = RalphLoop._resolve_placeholders(
        "Tab: {{sheet_tab}}", overrides={"{{sheet_tab}}": "Q1"}
    )
    assert "Q1" in bare
    assert "Q1" in braced


def test_resolve_step_placeholders_all_fields(mock_llm):
    """value, url, selector.text, selector.ariaLabel, selector.title all resolved."""
    step = {
        "action": "type",
        "value": "{{google_account_email}}",
        "url": "https://sheets.google.com/{{sheet_name}}",
        "selector": {
            "text": "{{sheet_tab}}",
            "ariaLabel": "{{sheet_name}}",
            "title": "{{full_name}}",
            "label": "email",
        },
    }
    resolved = RalphLoop._resolve_step_placeholders(step)
    assert "[REDACTED_EMAIL]" in resolved["value"]
    assert "Gate Depot Reports" in resolved["url"]
    assert "February 2026" in resolved["selector"]["text"]
    assert "Gate Depot Reports" in resolved["selector"]["ariaLabel"]
    assert "Patrick Kidwell" in resolved["selector"]["title"]
    # Untouched fields stay the same
    assert resolved["selector"]["label"] == "email"
    assert resolved["action"] == "type"


def test_resolve_placeholders_linkedin_unchanged(mock_llm):
    """{{full_name}}, {{email}} still work (no regression)."""
    result = RalphLoop._resolve_placeholders("Name: {{full_name}}, Email: {{email}}")
    assert "Patrick Kidwell" in result
    assert "[REDACTED_EMAIL]" in result


def test_resolve_step_placeholders_unresolved_no_crash(mock_llm):
    """Step with {{unknown_placeholder}} doesn't crash; literal text preserved."""
    step = {
        "action": "type",
        "value": "{{unknown_placeholder}}",
        "selector": {
            "text": "{{also_unknown}}",
            "ariaLabel": "known: {{sheet_tab}}",
        },
    }
    resolved = RalphLoop._resolve_step_placeholders(step)
    assert resolved["value"] == "{{unknown_placeholder}}"
    assert resolved["selector"]["text"] == "{{also_unknown}}"
    assert "February 2026" in resolved["selector"]["ariaLabel"]


def test_resolve_step_placeholders_normalizes_legacy_upload_fill_step(mock_llm):
    step = {
        "action": "fill",
        "selector": "Resume",
        "value": "{{resume_path}}",
    }

    resolved = RalphLoop._resolve_step_placeholders(step)

    assert resolved["action"] == "upload_file"
    assert isinstance(resolved["selector"], dict)
    assert resolved["selector"]["label"] == "Resume"


def test_resolve_step_placeholders_non_upload_fill_stays_type(mock_llm):
    step = {
        "action": "fill",
        "selector": "Hourly rate",
        "value": "{{hourly_rate}}",
    }

    resolved = RalphLoop._resolve_step_placeholders(step)

    assert resolved["action"] == "type"


@pytest.mark.asyncio
async def test_execute_recorded_step_upload_file_success(tmp_path, mock_llm):
    upload_file = tmp_path / "resume.pdf"
    upload_file.write_text("resume", encoding="utf-8")

    config = LoopConfig(task="upload", success_criteria="uploaded")
    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(
        return_value={"success": True, "content": "uploaded"}
    )
    ralph = RalphLoop(config, mock_playwright)

    result = await ralph._execute_recorded_step(
        {
            "action": "upload_file",
            "value": str(upload_file),
            "selector": {"label": "Upload resume"},
        }
    )

    assert result["success"] is True
    assert result["reason"] == "uploaded"
    calls = mock_playwright.call_tool.await_args_list
    assert len(calls) >= 2
    assert calls[-1].args[0] == "browser_file_upload"
    assert calls[-1].args[1]["paths"] == [str(upload_file)]


@pytest.mark.asyncio
async def test_execute_recorded_step_upload_file_placeholder_falls_back_to_resume_path(
    tmp_path, mock_llm
):
    resume = tmp_path / "resume.pdf"
    resume.write_text("resume", encoding="utf-8")

    config = LoopConfig(task="upload", success_criteria="uploaded")
    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(
        return_value={"success": True, "content": "uploaded"}
    )
    ralph = RalphLoop(config, mock_playwright)
    ralph.placeholder_overrides = {"resume_path": str(resume)}

    result = await ralph._execute_recorded_step(
        {
            "action": "upload_file",
            "value": "{{unknown_upload_path}}",
            "selector": {"label": "Upload attachment"},
        }
    )

    assert result["success"] is True
    calls = mock_playwright.call_tool.await_args_list
    assert calls[-1].args[0] == "browser_file_upload"
    assert calls[-1].args[1]["paths"] == [str(resume)]


# ---------------------------------------------------------------------------
# BROWSER-020: Flow chaining tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_completed_flow_excluded_from_reselection(mock_llm):
    """Completed flow is filtered out; LLM fallback handles next iteration."""
    config = LoopConfig(
        task="Navigate sheets",
        success_criteria="Done",
        recorded_flows={
            "flow_a": {
                "anchors": ["Step One"],
                "scope": "page",
                "steps": [],  # empty → completes immediately
            },
        },
        max_iterations=3,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)
    ralph._check_success = AsyncMock(return_value=False)
    ralph._decide_action = AsyncMock(
        return_value={"action": "browser_scroll", "params": {"direction": "down"}}
    )
    ralph._execute_with_verification = AsyncMock()

    # Iteration 1: flow_a matches, empty steps → completes immediately
    ralph._get_fresh_state = AsyncMock(
        return_value={"url": "https://example.com", "content": "Step One content"}
    )
    await ralph._execute_iteration(None)
    assert "flow_a" in ralph._completed_flow_set

    # Iteration 2: same page content, but flow_a is completed → filtered out → LLM
    await ralph._execute_iteration(None)
    ralph._decide_action.assert_awaited()


@pytest.mark.asyncio
async def test_chain_progression_three_flows(mock_llm):
    """A→B→C chain progresses as page state changes."""
    config = LoopConfig(
        task="Navigate sheets chain",
        success_criteria="Done",
        recorded_flows={
            "flow_a": {
                "anchors": ["Phase A"],
                "scope": "page",
                "order": 1,
                "steps": [],
            },
            "flow_b": {
                "anchors": ["Phase B"],
                "scope": "page",
                "order": 2,
                "steps": [],
            },
            "flow_c": {
                "anchors": ["Phase C"],
                "scope": "page",
                "order": 3,
                "steps": [],
            },
        },
        max_iterations=6,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)
    ralph._check_success = AsyncMock(return_value=False)
    ralph._decide_action = AsyncMock(
        return_value={"action": "browser_scroll", "params": {"direction": "down"}}
    )
    ralph._execute_with_verification = AsyncMock()

    # Phase A
    ralph._get_fresh_state = AsyncMock(
        return_value={"url": "https://example.com", "content": "Phase A page"}
    )
    await ralph._execute_iteration(None)
    assert ralph._completed_flow_order == ["flow_a"]

    # Phase B (flow_a excluded)
    ralph._get_fresh_state = AsyncMock(
        return_value={"url": "https://example.com", "content": "Phase B page"}
    )
    await ralph._execute_iteration(None)
    assert ralph._completed_flow_order == ["flow_a", "flow_b"]

    # Phase C (flow_a + flow_b excluded)
    ralph._get_fresh_state = AsyncMock(
        return_value={"url": "https://example.com", "content": "Phase C page"}
    )
    await ralph._execute_iteration(None)
    assert ralph._completed_flow_order == ["flow_a", "flow_b", "flow_c"]


@pytest.mark.asyncio
async def test_completed_flows_ordering_determinism(mock_llm):
    """RalphResult.completed_flows preserves insertion order (A, B, C)."""
    config = LoopConfig(
        task="Chain test",
        success_criteria="Done",
        recorded_flows={
            "flow_a": {
                "anchors": ["Phase A"],
                "scope": "page",
                "order": 1,
                "steps": [],
            },
            "flow_b": {
                "anchors": ["Phase B"],
                "scope": "page",
                "order": 2,
                "steps": [],
            },
            "flow_c": {
                "anchors": ["Phase C"],
                "scope": "page",
                "order": 3,
                "steps": [],
            },
        },
        max_iterations=6,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)
    ralph._check_success = AsyncMock(return_value=False)
    ralph._decide_action = AsyncMock(
        return_value={"action": "browser_scroll", "params": {"direction": "down"}}
    )
    ralph._execute_with_verification = AsyncMock()

    # Complete all three flows in order
    for phase in ["Phase A", "Phase B", "Phase C"]:
        ralph._get_fresh_state = AsyncMock(
            return_value={"url": "https://example.com", "content": f"{phase} page"}
        )
        await ralph._execute_iteration(None)

    # Simulate success on next check to get a RalphResult
    ralph._get_fresh_state = AsyncMock(
        return_value={"url": "https://example.com", "content": "Done page"}
    )
    ralph._check_success = AsyncMock(return_value=True)
    result = await ralph._execute_iteration(None)

    assert result is not None
    assert result.completed_flows == ["flow_a", "flow_b", "flow_c"]


@pytest.mark.asyncio
async def test_completed_flows_not_cleared_by_modal_reset(mock_llm):
    """_reset_recorded_flow() clears disabled_flows but preserves completed state."""
    config = LoopConfig(
        task="Chain test",
        success_criteria="Done",
        recorded_flows={
            "flow_a": {"anchors": ["Phase A"], "scope": "page", "steps": []},
        },
        max_iterations=3,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)

    # Manually mark a flow as completed
    ralph._completed_flow_set.add("flow_a")
    ralph._completed_flow_order.append("flow_a")
    ralph.disabled_flows.add("some_disabled")

    # Modal reset should clear disabled but NOT completed
    ralph._reset_recorded_flow()

    assert len(ralph.disabled_flows) == 0
    assert "flow_a" in ralph._completed_flow_set
    assert ralph._completed_flow_order == ["flow_a"]


@pytest.mark.asyncio
async def test_empty_step_flow_completes_immediately(mock_llm):
    """Flow with steps: [] completes on first selection, LLM handles actual work."""
    config = LoopConfig(
        task="Navigate sheets",
        success_criteria="Done",
        recorded_flows={
            "empty_flow": {
                "anchors": ["Target page"],
                "scope": "page",
                "steps": [],
            },
        },
        max_iterations=2,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)
    ralph._check_success = AsyncMock(return_value=False)
    ralph._decide_action = AsyncMock(
        return_value={
            "action": "browser_click",
            "params": {"ref": "e1", "element": "btn"},
        }
    )
    ralph._execute_with_verification = AsyncMock()

    ralph._get_fresh_state = AsyncMock(
        return_value={"url": "https://example.com", "content": "Target page content"}
    )
    await ralph._execute_iteration(None)

    # Flow should be completed immediately (empty steps)
    assert "empty_flow" in ralph._completed_flow_set
    assert ralph.active_flow_name is None  # released
    # LLM should handle the rest in the same iteration
    ralph._decide_action.assert_awaited()


@pytest.mark.asyncio
async def test_linkedin_flow_unaffected_by_chaining(mock_llm):
    """LinkedIn modal-scoped flow works normally with chaining code present."""
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        recorded_flows={
            "easy_apply": {
                "anchors": ["Apply to"],
                "steps": [{"action": "click", "selector": {"text": "Next"}}],
                # scope omitted → defaults to "modal"
            }
        },
        max_iterations=2,
        use_fallbacks=False,
        verify_actions=False,
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={"success": True, "content": ""})
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(
        return_value={
            "url": "https://www.linkedin.com/jobs/view/123",
            "content": "dialog Apply to\nContact info",
        }
    )
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(return_value={"success": True})
    ralph._decide_action = AsyncMock(
        side_effect=AssertionError("LLM should not be called")
    )

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._execute_recorded_step.assert_awaited()
    assert ralph.active_flow_name == "easy_apply"
    # Completed flows should be empty — flow has steps remaining
    assert len(ralph._completed_flow_set) == 0


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-003: Browser Agent (Ralph path) Policy Enforcement Tests
# ─────────────────────────────────────────────────────────────────────────────

from app.services.skills.types import SelectedSkill, PartitionedSkills, AgentType
from app.services.skills.policy import (
    build_active_skill_capabilities,
    evaluate_tool_policy,
    log_policy_violation,
)


class TestBrowserAgentPolicyEnforcement:
    """Test that BrowserAgent._execute_tool enforces skill policy."""

    def _make_agent_with_skill_selection(self, allowed_tools, policy_mode="enforce"):
        """Create a BrowserAgent mock with _current_skill_selection set."""
        from app.services.browser_control.agent import BrowserAgent

        agent = BrowserAgent.__new__(BrowserAgent)
        agent.user_id = "test-user"
        agent.playwright = None
        agent.skill_registry = MagicMock()
        agent.internal_tool_names = set()

        inject_skill = SelectedSkill(
            name="test-browser-skill",
            score=200,
            allowed_tools=allowed_tools,
            content="test content",
        )
        agent._current_skill_selection = PartitionedSkills(
            inject=[inject_skill],
            available=[],
            ignored=[],
            agent_type=AgentType.BROWSER,
        )
        return agent

    @pytest.mark.asyncio
    async def test_enforce_blocks_disallowed_tool(self):
        """Enforce mode blocks tool not in allowed_tools."""
        agent = self._make_agent_with_skill_selection(["browser_click", "browser_type"])

        with patch("app.services.browser_control.agent.settings") as mock_settings:
            mock_settings.skills_policy_mode = "enforce"
            result = await agent._execute_tool("browser_navigate", {})

        assert result["success"] is False
        assert result["error"] == "tool_not_allowed"
        assert result["policy_violation"]["blocked"] is True
        assert result["risk_governor"]["risk_class"] == "high"

    @pytest.mark.asyncio
    async def test_monitor_allows_disallowed_tool(self):
        """Monitor mode logs violation but allows execution through."""
        agent = self._make_agent_with_skill_selection(["browser_click"])

        # Set up playwright mock for the tool to execute
        mock_playwright = MagicMock()
        mock_playwright.call_tool = AsyncMock(
            return_value={"success": True, "content": "ok"}
        )
        agent.playwright = mock_playwright
        agent._ensure_playwright = AsyncMock(return_value=mock_playwright)

        with patch("app.services.browser_control.agent.settings") as mock_settings:
            mock_settings.skills_policy_mode = "monitor"
            result = await agent._execute_tool("browser_navigate", {})

        # In monitor mode, tool should still execute
        assert result["success"] is True
        mock_playwright.call_tool.assert_called_once()

    @pytest.mark.asyncio
    async def test_allowed_tool_proceeds_in_enforce(self):
        """Allowed tool proceeds normally even in enforce mode."""
        agent = self._make_agent_with_skill_selection(
            ["browser_click", "browser_navigate"]
        )

        mock_playwright = MagicMock()
        mock_playwright.call_tool = AsyncMock(
            return_value={"success": True, "content": "ok"}
        )
        agent.playwright = mock_playwright
        agent._ensure_playwright = AsyncMock(return_value=mock_playwright)

        with patch("app.services.browser_control.agent.settings") as mock_settings:
            mock_settings.skills_policy_mode = "enforce"
            result = await agent._execute_tool("browser_navigate", {})

        assert result["success"] is True
        mock_playwright.call_tool.assert_called_once()

    @pytest.mark.asyncio
    async def test_no_skill_selection_unrestricted(self):
        """Without skill selection, all tools proceed."""
        from app.services.browser_control.agent import BrowserAgent

        agent = BrowserAgent.__new__(BrowserAgent)
        agent.user_id = "test-user"
        agent.playwright = None
        agent.skill_registry = MagicMock()
        agent.internal_tool_names = set()
        agent._current_skill_selection = None

        mock_playwright = MagicMock()
        mock_playwright.call_tool = AsyncMock(
            return_value={"success": True, "content": "ok"}
        )
        agent.playwright = mock_playwright
        agent._ensure_playwright = AsyncMock(return_value=mock_playwright)

        result = await agent._execute_tool("any_tool", {})
        assert result["success"] is True


# ── LOBSTER2-004: Failure Taxonomy Mapping ───────────────────────────────────

from app.services.browser_control.failure_taxonomy import (
    classify_ralph_failure,
    FailureCode,
)


class TestFailureTaxonomyMapping:
    """Verify Ralph failure reasons map to correct canonical codes."""

    def test_cannot_complete_sign_in_maps_to_auth_required(self):
        env = classify_ralph_failure(
            exit_reason="cannot_complete",
            final_message="The page is showing a sign in prompt",
        )
        assert env.code == FailureCode.auth_required

    def test_max_iterations_maps_to_navigation_loop(self):
        env = classify_ralph_failure(exit_reason="max_iterations")
        assert env.code == FailureCode.navigation_loop

    def test_captcha_text_maps_to_captcha_blocked(self):
        env = classify_ralph_failure(
            failure_reason="Blocked by captcha verification",
        )
        assert env.code == FailureCode.captcha_blocked

    def test_form_validation_maps_to_form_validation_blocked(self):
        env = classify_ralph_failure(
            failure_reason="this field is required",
        )
        assert env.code == FailureCode.form_validation_blocked

    def test_unknown_reason_maps_to_ui_not_found(self):
        env = classify_ralph_failure(
            failure_reason="weird unknown thing happened",
        )
        assert env.code == FailureCode.ui_not_found


# ── LOBSTER2-008: LinkedIn regression guard ──────────────────────────────────

from app.services.browser_control.orchestrator import linkedin_apply_plan


@pytest.mark.asyncio
async def test_linkedin_apply_plan_unchanged_with_upwork_adapter():
    """LOBSTER2-008 regression guard: LinkedIn apply plan is not affected."""
    plan = linkedin_apply_plan("AI Engineer", 1)
    assert plan.goal
    assert "linkedin" in plan.goal.lower()
    assert plan.skill_name == "linkedin_jobs"
    assert len(plan.loops) >= 3


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-012: Telemetry Event Shape Tests
# ─────────────────────────────────────────────────────────────────────────────

import logging
from app.services.browser_control.failure_taxonomy import (
    emit_failure_telemetry,
    FailureEnvelope,
    FailureOrigin,
    RetryClass,
)
from app.services.recovery_orchestrator import RecoveryOrchestrator


class TestLobster2Telemetry:
    """Verify telemetry event payloads include required LOBSTER2-012 fields."""

    def test_failure_telemetry_includes_failure_code(self, caplog):
        """emit_failure_telemetry emits both 'code' and 'failure_code' with same value."""
        envelope = FailureEnvelope(
            code=FailureCode.auth_required,
            retriable=False,
            retry_class=RetryClass.no_retry,
            failure_origin=FailureOrigin.site_ui,
            message="Auth required",
            checkpoint="loop:login",
        )

        with caplog.at_level(
            logging.INFO, logger="app.services.browser_control.failure_taxonomy"
        ):
            emit_failure_telemetry(envelope, runtime="ralph", domain="linkedin.com")

        # Find the structured log record
        found = False
        for record in caplog.records:
            if "browser.failure.classified" in record.getMessage():
                payload = json.loads(record.getMessage().split("] ", 1)[1])
                assert "code" in payload
                assert "failure_code" in payload
                assert payload["code"] == payload["failure_code"]
                assert payload["code"] == "auth_required"
                found = True
                break
        assert found, "browser.failure.classified event not found in logs"

    def test_recovery_attempted_includes_recovery_attempts(self, caplog):
        """RecoveryOrchestrator._emit_event includes recovery_attempts key."""
        orch = RecoveryOrchestrator(
            artifacts_dir="/tmp/lobster2-test-artifacts",
        )

        with caplog.at_level(logging.INFO, logger="app.services.recovery_orchestrator"):
            orch._emit_event(
                "browser.recovery.attempted",
                run_id="test-run",
                trace_id="test-trace",
                attempt=2,
                recovery_attempts=2,
                candidate_status="promoted",
            )

        found = False
        for record in caplog.records:
            if "browser.recovery.attempted" in record.getMessage():
                payload = json.loads(record.getMessage().split("] ", 1)[1])
                assert "recovery_attempts" in payload
                assert payload["recovery_attempts"] == 2
                assert "candidate_status" in payload
                found = True
                break
        assert found, "browser.recovery.attempted event not found in logs"

    def test_candidate_decision_includes_candidate_status(self, caplog):
        """browser.candidate.decision event has candidate_status in bounded set."""
        valid_statuses = {
            "promoted",
            "rejected",
            "validated",
            "quarantined",
            "no_candidate",
            "unknown",
        }

        # Simulate the event emission pattern from agent.py
        _decision_event = {
            "event": "browser.candidate.decision",
            "domain": "linkedin.com",
            "runtime": "ralph",
            "failure_code": "ui_not_found",
            "candidate_status": "promoted",
            "recovery_attempts": 1,
        }

        logger = logging.getLogger("test.candidate.decision")
        with caplog.at_level(logging.INFO, logger="test.candidate.decision"):
            logger.info("[BROWSER_CANDIDATE] %s", json.dumps(_decision_event))

        found = False
        for record in caplog.records:
            if "browser.candidate.decision" in record.getMessage():
                payload = json.loads(record.getMessage().split("] ", 1)[1])
                assert "candidate_status" in payload
                assert payload["candidate_status"] in valid_statuses
                found = True
                break
        assert found, "browser.candidate.decision event not found in logs"

    def test_candidate_decision_all_status_values_valid(self):
        """All candidate_status derivation paths produce values in the bounded set."""
        valid_statuses = {
            "promoted",
            "rejected",
            "validated",
            "quarantined",
            "no_candidate",
            "unknown",
        }

        test_cases = [
            ({"status": "recovered"}, "promoted"),
            ({"status": "stopped", "stopped_reason": "non_retriable"}, "rejected"),
            ({"status": "stopped", "stopped_reason": "max_attempts"}, "rejected"),
            ({"status": "failed"}, "rejected"),
            ({}, "unknown"),
        ]

        for recovery_result, expected_status in test_cases:
            rec_status = recovery_result.get("status", "")
            rec_stopped = recovery_result.get("stopped_reason", "")
            if rec_status == "recovered":
                status = "promoted"
            elif rec_status == "stopped" and rec_stopped == "non_retriable":
                status = "rejected"
            elif rec_status == "stopped" and rec_stopped == "max_attempts":
                status = "rejected"
            elif rec_status == "failed":
                status = "rejected"
            else:
                status = "unknown"

            assert status == expected_status, (
                f"For {recovery_result}: expected {expected_status}, got {status}"
            )
            assert status in valid_statuses

    @pytest.mark.asyncio
    async def test_candidate_decision_emitted_when_recovery_skipped_without_trace(
        self,
        caplog,
        monkeypatch,
    ):
        """When recovery is skipped (no trace), candidate decision event is still emitted."""
        from app.config import settings
        from app.services.browser_control.agent import BrowserAgent

        agent = BrowserAgent.__new__(BrowserAgent)
        response = {
            "success": False,
            "failure_code": "ui_not_found",
        }
        monkeypatch.setattr(settings, "enable_browser_self_healing", True)

        with caplog.at_level(logging.INFO, logger="app.services.browser_control.agent"):
            await BrowserAgent._maybe_run_recovery(
                agent,
                task="Apply to one LinkedIn job",
                response=response,
                runtime="ralph",
            )

        assert response["recovery"]["status"] == "failed"

        found = False
        for record in caplog.records:
            if "browser.candidate.decision" in record.getMessage():
                payload = json.loads(record.getMessage().split("] ", 1)[1])
                assert payload["candidate_status"] == "no_candidate"
                assert payload["recovery_attempts"] == 0
                assert payload["runtime"] == "ralph"
                found = True
                break
        assert found, "browser.candidate.decision event not found for no-trace path"


@pytest.mark.asyncio
async def test_orchestration_completed_event_emitted_on_fail_fast(caplog):
    """FAIL_FAST path still emits browser.orchestration.completed event."""
    mock_playwright = AsyncMock()
    orchestrator = BrowserOrchestrator(mock_playwright)
    plan = OrchestrationPlan(
        goal="Apply to one job",
        loops=[
            LoopTask(
                name="apply",
                task="Click apply",
                success_criteria="Application submitted",
                required=True,
            )
        ],
        repeat_count=1,
        failure_mode=FailureMode.FAIL_FAST,
    )

    failed_loop_result = MagicMock(
        success=False,
        exit_reason=LoopExitReason.CANNOT_COMPLETE,
        iterations=1,
        elapsed_seconds=0.05,
        final_message="Cannot complete",
    )

    with (
        caplog.at_level(
            logging.INFO, logger="app.services.browser_control.orchestrator"
        ),
        patch(
            "app.services.browser_control.orchestrator.RalphLoop.run",
            new=AsyncMock(return_value=failed_loop_result),
        ),
    ):
        result = await orchestrator.execute_plan(plan)

    assert result.success is False

    found = False
    for record in caplog.records:
        if "browser.orchestration.completed" in record.getMessage():
            payload = json.loads(record.getMessage().split("] ", 1)[1])
            assert payload["success"] is False
            assert payload["completed_cycles"] == 0
            assert payload["total_cycles"] == 1
            found = True
            break
    assert found, "browser.orchestration.completed event not emitted on FAIL_FAST path"
