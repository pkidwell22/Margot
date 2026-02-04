"""
Tests for Ralph Wiggum Loop Pattern.

BROWSER-015: Tests for Ralph Loop and Orchestrator.
"""

import pytest
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch
from app.services.browser_control.ralph_loop import RalphLoop, LoopConfig, LoopExitReason
from app.services.browser_control.orchestrator import BrowserOrchestrator, OrchestrationPlan, LoopTask, FailureMode


@pytest.fixture
def mock_playwright():
    """Mock Playwright client with browser tool responses."""
    mock = AsyncMock()
    
    async def mock_call_tool(tool, params):
        """Return appropriate response based on tool name."""
        responses = {
            "browser_snapshot": {"success": True, "content": "<html>Mock Page</html>"},
            "browser_tab_list": {"success": True, "content": "Tab 1: https://example.com"},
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
            "usage": {"prompt_tokens": 100, "completion_tokens": 20}
        }
        yield client


@pytest.mark.asyncio
async def test_single_loop_success(mock_playwright, mock_llm):
    """Test Ralph loop exits on success criteria met."""
    config = LoopConfig(
        task="Click the button",
        success_criteria="Button clicked confirmation visible",
        max_iterations=5,
        timeout_seconds=10
    )
    
    ralph = RalphLoop(config, mock_playwright)
    
    # First call: success check returns NO, second call: action decision
    # Third call: success check returns YES
    call_count = 0
    async def mock_get_completion(**kwargs):
        nonlocal call_count
        call_count += 1
        prompt = kwargs.get("messages", [{}])[0].get("content", "")
        
        if "YES" in prompt or "NO" in prompt:  # Success check prompt
            if call_count >= 3:  # After first action, success
                return {"content": "YES", "usage": {}}
            return {"content": "NO", "usage": {}}
        else:  # Action decision prompt
            return {
                "content": '{"action": "browser_click", "params": {"ref": "e5", "element": "Button"}}',
                "usage": {}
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
        timeout_seconds=30
    )
    
    ralph = RalphLoop(config, mock_playwright)
    
    # Always return NO for success check, action for decision
    async def mock_get_completion(**kwargs):
        prompt = kwargs.get("messages", [{}])[0].get("content", "")
        if "YES" in prompt or "NO" in prompt:
            return {"content": "NO", "usage": {}}
        else:
            return {
                "content": '{"action": "browser_click", "params": {"ref": "e1", "element": "Element"}}',
                "usage": {}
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
        timeout_seconds=0.5  # Very short timeout
    )
    
    ralph = RalphLoop(config, mock_playwright)
    
    # Make LLM calls slow
    async def slow_completion(**kwargs):
        await asyncio.sleep(0.3)  # Slower than timeout allows for multiple iterations
        return {"content": "NO", "usage": {}}
    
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
        timeout_seconds=30
    )
    
    ralph = RalphLoop(config, mock_playwright)
    
    # Return cannot_complete on action decision
    async def mock_get_completion(**kwargs):
        prompt = kwargs.get("messages", [{}])[0].get("content", "")
        if "YES" in prompt or "NO" in prompt:
            return {"content": "NO", "usage": {}}
        else:
            return {
                "content": '{"cannot_complete": true, "reason": "No login credentials available"}',
                "usage": {}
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
        timeout_seconds=10
    )
    
    mock_executor = AsyncMock()
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)
    
    # First iteration: action, second: success
    call_count = 0
    async def mock_get_completion(**kwargs):
        nonlocal call_count
        call_count += 1
        prompt = kwargs.get("messages", [{}])[0].get("content", "")
        if "YES" in prompt or "NO" in prompt:
            return {"content": "YES" if call_count > 2 else "NO", "usage": {}}
        else:
            return {
                "content": '{"action": "internal_tool", "params": {"key": "value"}}',
                "usage": {}
            }
    
    mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)
    
    await ralph.run()
    
    # Verify tool_executor was called (not playwright directly for the action)
    mock_executor.assert_called()
    call_args = mock_executor.call_args
    assert call_args[0][0] == "internal_tool"
    assert call_args[0][1] == {"key": "value"}


@pytest.mark.asyncio
async def test_dom_easy_apply_click_success(mock_llm):
    config = LoopConfig(
        task="Click Easy Apply",
        success_criteria="Easy Apply dialog open"
    )

    mock_playwright = AsyncMock()
    payload = {
        "clicked": True,
        "candidates": 2,
        "elementText": "Easy Apply",
        "rect": {"x": 10, "y": 20, "width": 100, "height": 40}
    }
    mock_playwright.call_tool = AsyncMock(return_value={
        "success": True,
        "content": json.dumps(payload)
    })

    ralph = RalphLoop(config, mock_playwright)
    result = await ralph._try_dom_easy_apply_click()

    assert result["clicked"] is True
    assert result["elementText"] == "Easy Apply"
    assert result["candidates"] == 2


@pytest.mark.asyncio
async def test_dom_easy_apply_click_invalid_json(mock_llm):
    config = LoopConfig(
        task="Click Easy Apply",
        success_criteria="Easy Apply dialog open"
    )

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(return_value={
        "success": True,
        "content": "not-json"
    })

    ralph = RalphLoop(config, mock_playwright)
    result = await ralph._try_dom_easy_apply_click()

    assert result["clicked"] is False
    assert "parse" in result.get("error", "").lower()


@pytest.mark.asyncio
async def test_easy_apply_uses_dom_click_before_ref(mock_llm):
    config = LoopConfig(
        task="Apply to job",
        success_criteria="Easy Apply dialog open",
        use_fallbacks=False
    )

    async def call_tool(tool, params):
        if tool == "browser_snapshot":
            return {"success": True, "content": "dialog Apply to"}
        if tool == "browser_tabs":
            return {"success": True, "content": "Tab 1: https://www.linkedin.com/jobs/view/123"}
        return {"success": True, "content": ""}

    mock_playwright = AsyncMock()
    mock_playwright.call_tool = AsyncMock(side_effect=call_tool)

    mock_executor = AsyncMock()
    ralph = RalphLoop(config, mock_playwright, tool_executor=mock_executor)
    ralph._try_dom_easy_apply_click = AsyncMock(return_value={"clicked": True, "candidates": 1})

    await ralph._execute_with_verification(
        "browser_click",
        {"element": "Easy Apply"},
        "<html></html>"
    )

    ralph._try_dom_easy_apply_click.assert_awaited()
    assert not any(
        call.args[0] == "browser_click" for call in mock_executor.await_args_list
    )


@pytest.mark.asyncio
async def test_dom_easy_apply_click_debug_fields(mock_llm):
    config = LoopConfig(
        task="Click Easy Apply",
        success_criteria="Easy Apply dialog open"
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
        "bestScore": 4
    }
    mock_playwright.call_tool = AsyncMock(return_value={
        "success": True,
        "content": json.dumps(payload)
    })

    ralph = RalphLoop(config, mock_playwright)
    result = await ralph._try_dom_easy_apply_click()

    assert result["scannedFrames"] == 2
    assert result["scannedShadowRoots"] == 5
    assert result["scrolled"] is True
    assert result["scrollTarget"] == "job-details"


@pytest.mark.asyncio
async def test_dom_easy_apply_click_scroll_metadata(mock_llm):
    config = LoopConfig(
        task="Click Easy Apply",
        success_criteria="Easy Apply dialog open"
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
        "elementText": "Easy Apply"
    }
    mock_playwright.call_tool = AsyncMock(return_value={
        "success": True,
        "content": json.dumps(payload)
    })

    ralph = RalphLoop(config, mock_playwright)
    result = await ralph._try_dom_easy_apply_click()

    assert result["scrolled"] is False
    assert result["scrollTarget"] is None


def test_truncate_snapshot_modal_heuristic(mock_llm):
    config = LoopConfig(
        task="Apply",
        success_criteria="Easy Apply dialog open"
    )
    ralph = RalphLoop(config, AsyncMock())

    snapshot = "\n".join([
        "root",
        "main",
        "dialog \"Apply to Raft\" [active]",
        "Contact info",
        "First name",
        "Last name",
        "Field details: " + ("x" * 400),
        "Dialog content end.",
        "footer"
    ])

    truncated = ralph._truncate_snapshot(snapshot, max_chars=10000)
    assert "MODAL ACTIVE" in truncated
    assert "Contact info" in truncated


@pytest.mark.asyncio
async def test_get_modal_only_content_parsing(mock_llm):
    config = LoopConfig(
        task="Apply",
        success_criteria="Easy Apply dialog open"
    )
    mock_playwright = AsyncMock()
    payload = {
        "title": "Apply to Raft",
        "header": "Contact info",
        "text": "First name\nLast name\nLocation",
        "footer": "Next"
    }
    mock_playwright.call_tool = AsyncMock(return_value={
        "success": True,
        "content": json.dumps(payload)
    })

    ralph = RalphLoop(config, mock_playwright)
    content = await ralph._get_modal_only_content()

    assert "Apply to Raft" in content
    assert "Contact info" in content
    assert "Next" in content


@pytest.mark.asyncio
async def test_force_easy_apply_bypass_llm(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        max_iterations=1,
        use_fallbacks=False
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(return_value={
        "url": "https://www.linkedin.com/jobs/view/123",
        "content": "Easy Apply button is visible"
    })
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_with_verification = AsyncMock()
    ralph._decide_action = AsyncMock(side_effect=AssertionError("LLM should not be called"))

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._execute_with_verification.assert_awaited_with(
        "browser_click",
        {"element": "Easy Apply"},
        "Easy Apply button is visible"
    )


@pytest.mark.asyncio
async def test_force_easy_apply_skips_when_dialog_present(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        max_iterations=1,
        use_fallbacks=False
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(return_value={
        "url": "https://www.linkedin.com/jobs/view/123",
        "content": "dialog Apply to"
    })
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_with_verification = AsyncMock()
    ralph._decide_action = AsyncMock(return_value={"action": "browser_press_key", "params": {"key": "Escape"}})

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._decide_action.assert_awaited()
    ralph._execute_with_verification.assert_awaited_with(
        "browser_press_key",
        {"key": "Escape"},
        "dialog Apply to"
    )


@pytest.mark.asyncio
async def test_force_easy_apply_skips_when_not_visible(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        max_iterations=1,
        use_fallbacks=False
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(return_value={
        "url": "https://www.linkedin.com/jobs/view/123",
        "content": "No apply button here"
    })
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_with_verification = AsyncMock()
    ralph._decide_action = AsyncMock(return_value={"action": "browser_press_key", "params": {"key": "Escape"}})

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._decide_action.assert_awaited()
    ralph._execute_with_verification.assert_awaited_with(
        "browser_press_key",
        {"key": "Escape"},
        "No apply button here"
    )


@pytest.mark.asyncio
async def test_recorded_flow_runs_before_llm(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        recorded_flow={
            "anchors": ["Apply to"],
            "steps": [{"action": "click", "selector": {"text": "Next"}}]
        },
        recorded_flow_name="easy_apply",
        max_iterations=1,
        use_fallbacks=False
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(return_value={
        "url": "https://www.linkedin.com/jobs/view/123",
        "content": "dialog Apply to\nContact info"
    })
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(return_value={"success": True})
    ralph._decide_action = AsyncMock(side_effect=AssertionError("LLM should not be called"))

    result = await ralph._execute_iteration(None)

    assert result is None
    ralph._execute_recorded_step.assert_awaited()


@pytest.mark.asyncio
async def test_recorded_flow_failure_falls_back_to_llm(mock_llm):
    config = LoopConfig(
        task="Apply to the job on LinkedIn",
        success_criteria="Easy Apply dialog open",
        recorded_flow={
            "anchors": ["Apply to"],
            "steps": [{"action": "click", "selector": {"text": "Next"}}]
        },
        recorded_flow_name="easy_apply",
        max_iterations=1,
        use_fallbacks=False
    )

    mock_playwright = AsyncMock()
    ralph = RalphLoop(config, mock_playwright)

    ralph._get_fresh_state = AsyncMock(return_value={
        "url": "https://www.linkedin.com/jobs/view/123",
        "content": "dialog Apply to\nContact info"
    })
    ralph._check_success = AsyncMock(return_value=False)
    ralph._execute_recorded_step = AsyncMock(return_value={"success": False, "reason": "no_match"})
    ralph._decide_action = AsyncMock(return_value={"action": "browser_press_key", "params": {"key": "Escape"}})
    ralph._execute_with_verification = AsyncMock()

    result = await ralph._execute_iteration(None)

    assert result is None
    assert ralph.recorded_flow_disabled is True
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
            LoopTask("step2", "Do step 2", "Step 2 done")
        ],
        repeat_count=1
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
                "usage": {}
            }
    
    mock_llm.get_completion = AsyncMock(side_effect=mock_get_completion)
    
    plan = OrchestrationPlan(
        goal="Test Failure",
        loops=[
            LoopTask("step1", "Do step 1", "Step 1 done", max_iterations=1),
            LoopTask("step2", "Do step 2", "Step 2 done", max_iterations=1, required=True)
        ],
        repeat_count=3,
        failure_mode=FailureMode.FAIL_FAST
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
        loops=[
            LoopTask("step1", "Do step 1", "Step 1 done", max_iterations=3)
        ],
        repeat_count=3,
        failure_mode=FailureMode.SKIP_CYCLE,
        min_success_rate=0.5
    )
    
    result = await orchestrator.execute_plan(plan)
    
    # At least some cycles should complete
    assert result.completed_cycles >= 1


# API Alignment Tests (from BROWSER-015 ticket)

@pytest.mark.asyncio
async def test_loop_detector_api_alignment(mock_playwright, mock_llm):
    """Verify we use correct LoopDetector API: record_action() then check_for_loop()."""
    config = LoopConfig(
        task="Test loop detection",
        success_criteria="Done",
        max_iterations=2,
        timeout_seconds=10
    )
    
    ralph = RalphLoop(config, mock_playwright)
    
    # Mock the loop detector to track calls
    with patch.object(ralph.loop_detector, 'record_action') as mock_record, \
         patch.object(ralph.loop_detector, 'check_for_loop', return_value=None) as mock_check:
        
        # First NO, then action, then YES
        call_count = 0
        async def mock_get_completion(**kwargs):
            nonlocal call_count
            call_count += 1
            prompt = kwargs.get("messages", [{}])[0].get("content", "")
            if "YES" in prompt or "NO" in prompt:
                return {"content": "YES" if call_count > 2 else "NO", "usage": {}}
            else:
                return {
                    "content": '{"action": "browser_click", "params": {"ref": "e5", "element": "Button"}}',
                    "usage": {}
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
        verify_actions=True
    )
    
    ralph = RalphLoop(config, mock_playwright)
    
    # Mock verifier to return dict (not object with .success)
    mock_verify_result = {
        "verified": False,
        "assumed": False,
        "details": "Click had no effect",
        "recommendation": "Try pressing Enter"
    }
    
    with patch.object(ralph.verifier, 'capture_state', return_value={"url": "https://test.com"}), \
         patch.object(ralph.verifier, 'verify_action', return_value=mock_verify_result):
        
        call_count = 0
        async def mock_get_completion(**kwargs):
            nonlocal call_count
            call_count += 1
            prompt = kwargs.get("messages", [{}])[0].get("content", "")
            if "YES" in prompt or "NO" in prompt:
                return {"content": "YES" if call_count > 2 else "NO", "usage": {}}
            else:
                return {
                    "content": '{"action": "browser_click", "params": {"ref": "e5", "element": "Button"}}',
                    "usage": {}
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
        timeout_seconds=10
    )
    
    ralph = RalphLoop(config, mock_playwright)
    
    # Immediately succeed
    mock_llm.get_completion.return_value = {"content": "YES", "usage": {}}
    
    result = await ralph.run()
    
    assert result.success
    # Verify _get_fresh_state worked (would fail if response parsing was wrong)
    assert result.iterations == 1
