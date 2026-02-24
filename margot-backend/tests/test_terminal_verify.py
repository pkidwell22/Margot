"""Tests for TEACH-008: Strict terminal confirmation via success_signal."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.browser_control.ralph_loop import (
    LoopConfig,
    LoopExitReason,
    RalphLoop,
)


def _make_mock_playwright(
    page_content: str = "Proposal sent successfully",
    page_url: str = "https://example.com/confirmation",
):
    mock = MagicMock()

    async def _call_tool(tool_name, params=None):
        if tool_name == "browser_snapshot":
            return {
                "success": True,
                "content": f"URL: {page_url}\n{page_content}",
            }
        if tool_name == "browser_tabs":
            return {
                "success": True,
                "content": f"Tab 0: {page_url}",
            }
        if tool_name == "browser_evaluate":
            return {
                "success": True,
                "content": json.dumps({"success": True, "reason": "clicked"}),
            }
        return {"success": True}

    mock.call_tool = AsyncMock(side_effect=_call_tool)
    return mock


def _make_config(
    success_signal=None,
    checkpoints=None,
    steps=None,
):
    if steps is None:
        steps = [
            {"action": "click", "selector": {"text": "Submit", "role": "button"}},
        ]

    flow = {
        "anchors": ["Submit"],
        "steps": steps,
        "scope": "page",
    }
    if checkpoints is not None:
        flow["checkpoints"] = checkpoints
    if success_signal is not None:
        flow["success_signal"] = success_signal

    return LoopConfig(
        task="Submit form",
        success_criteria="See confirmation",
        max_iterations=10,
        recorded_flows={"test_flow": flow},
        verify_actions=False,
    )


@pytest.fixture(autouse=True)
def _enable_checkpoints():
    with patch("app.services.browser_control.ralph_loop.settings") as mock_settings:
        mock_settings.enable_checkpoint_execution = True
        mock_settings.browser_model = "test/model"
        mock_settings.browser_model_fallback = None
        yield mock_settings


class TestTerminalVerification:
    """Test success_signal verification after all flow steps complete."""

    @pytest.mark.asyncio
    async def test_terminal_passes(self, _enable_checkpoints):
        """success_signal matches page content → flow completes normally."""
        config = _make_config(
            success_signal={"text_present": "Proposal sent"},
            checkpoints=[],  # Empty but truthy to enable _use_checkpoints
        )
        # Need non-empty checkpoints for _use_checkpoints to activate
        config.recorded_flows["test_flow"]["checkpoints"] = [
            {"after_step": 0, "name": "cp", "expect": {}, "retry_budget": 1}
        ]

        mock_pw = _make_mock_playwright(
            page_content="Proposal sent successfully"
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        assert loop._use_checkpoints

        flow = loop.active_flow
        result = await loop._verify_terminal_signal(flow, page_state)
        assert result is None  # None = continue normally (flow completes)

    @pytest.mark.asyncio
    async def test_terminal_fails(self, _enable_checkpoints):
        """success_signal does NOT match → flow halted with blocker report."""
        config = _make_config(
            success_signal={"text_present": "Proposal sent"},
            checkpoints=[
                {"after_step": 0, "name": "cp", "expect": {}, "retry_budget": 1}
            ],
        )
        mock_pw = _make_mock_playwright(
            page_content="Error: submission failed"
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)

        flow = loop.active_flow
        result = await loop._verify_terminal_signal(flow, page_state)
        assert result is not None
        assert result.exit_reason == LoopExitReason.CHECKPOINT_BLOCKED
        assert result.blocker_report is not None
        assert result.blocker_report["blocked_at_checkpoint"] == "terminal_verification"
        assert "Proposal sent" in str(result.blocker_report["expected"])

    @pytest.mark.asyncio
    async def test_no_success_signal_skipped(self, _enable_checkpoints):
        """No success_signal declared → verification skipped, flow completes."""
        config = _make_config(
            success_signal=None,
            checkpoints=[
                {"after_step": 0, "name": "cp", "expect": {}, "retry_budget": 1}
            ],
        )
        mock_pw = _make_mock_playwright()
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)

        flow = loop.active_flow
        result = await loop._verify_terminal_signal(flow, page_state)
        assert result is None  # Skipped, flow continues

    @pytest.mark.asyncio
    async def test_terminal_multiple_clauses(self, _enable_checkpoints):
        """success_signal with multiple clauses — all must pass."""
        config = _make_config(
            success_signal={
                "text_present": "Proposal sent",
                "url_contains": "confirmation",
            },
            checkpoints=[
                {"after_step": 0, "name": "cp", "expect": {}, "retry_budget": 1}
            ],
        )
        mock_pw = _make_mock_playwright(
            page_content="Proposal sent!",
            page_url="https://example.com/confirmation",
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)

        flow = loop.active_flow
        result = await loop._verify_terminal_signal(flow, page_state)
        assert result is None  # All clauses pass

    @pytest.mark.asyncio
    async def test_terminal_partial_clause_failure(self, _enable_checkpoints):
        """success_signal with one failing clause → blocked."""
        config = _make_config(
            success_signal={
                "text_present": "Proposal sent",
                "url_contains": "success",  # Won't match
            },
            checkpoints=[
                {"after_step": 0, "name": "cp", "expect": {}, "retry_budget": 1}
            ],
        )
        mock_pw = _make_mock_playwright(
            page_content="Proposal sent!",
            page_url="https://example.com/confirmation",  # No "success" in URL
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)

        flow = loop.active_flow
        result = await loop._verify_terminal_signal(flow, page_state)
        assert result is not None
        assert result.exit_reason == LoopExitReason.CHECKPOINT_BLOCKED

    @pytest.mark.asyncio
    async def test_non_checkpoint_flow_skips_terminal(self, _enable_checkpoints):
        """Flows without checkpoint mode skip terminal verification entirely."""
        config = _make_config(
            success_signal={"text_present": "Should never check this"},
            checkpoints=None,  # No checkpoints → _use_checkpoints=False
        )
        mock_pw = _make_mock_playwright()
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        assert not loop._use_checkpoints

        # _verify_terminal_signal is only called when _use_checkpoints is True
        # (enforced in _execute_iteration), so the flow completes normally
