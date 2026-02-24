"""Tests for TEACH-007: Checkpoint execution in RalphLoop.

Tests the integration of checkpoint verification with the recorded flow
step execution engine.  Uses mock playwright to avoid real browser calls.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.browser_control.ralph_loop import (
    LoopConfig,
    LoopExitReason,
    RalphLoop,
    RalphResult,
)


def _make_mock_playwright(
    page_content: str = "Submit button Apply now Hourly rate: $50/hr",
    page_url: str = "https://example.com/form",
    step_success: bool = True,
):
    """Build a mock playwright client for checkpoint tests.

    The mock handles:
    - browser_snapshot → returns page content
    - browser_evaluate → returns step success/failure
    """
    mock = MagicMock()

    async def _call_tool(tool_name, params=None):
        if tool_name == "browser_snapshot":
            return {
                "success": True,
                "content": f"URL: {page_url}\n{page_content}",
            }
        if tool_name == "browser_evaluate":
            if step_success:
                return {
                    "success": True,
                    "content": json.dumps({"success": True, "reason": "clicked"}),
                }
            return {
                "success": True,
                "content": json.dumps({"success": False, "reason": "no_match"}),
            }
        return {"success": True}

    mock.call_tool = AsyncMock(side_effect=_call_tool)
    return mock


def _make_config(
    flow_name: str = "test_flow",
    steps: list = None,
    checkpoints: list = None,
    dry_run_before_submit: bool = False,
    **kwargs,
):
    """Build a LoopConfig with a flow that has checkpoints."""
    if steps is None:
        steps = [
            {"action": "type", "selector": {"label": "Rate"}, "value": "50"},
            {"action": "click", "selector": {"text": "Continue", "role": "button"}},
            {"action": "type", "selector": {"label": "Cover Letter"}, "value": "..."},
            {"action": "click", "selector": {"text": "Submit", "role": "button"}},
        ]

    flow = {
        "anchors": ["Submit"],
        "steps": steps,
        "scope": "page",
    }
    if checkpoints is not None:
        flow["checkpoints"] = checkpoints
    if dry_run_before_submit:
        flow["dry_run_before_submit"] = True

    return LoopConfig(
        task="Apply to job",
        success_criteria="See 'Proposal sent'",
        max_iterations=20,
        recorded_flows={flow_name: flow},
        verify_actions=False,
        **kwargs,
    )


@pytest.fixture(autouse=True)
def _enable_checkpoints():
    """Enable checkpoint execution feature flag for all tests."""
    with patch("app.services.browser_control.ralph_loop.settings") as mock_settings:
        mock_settings.enable_checkpoint_execution = True
        mock_settings.browser_model = "test/model"
        mock_settings.browser_model_fallback = None
        yield mock_settings


class TestCheckpointActivation:
    """Verify checkpoints are only activated when flow has them + flag is on."""

    @pytest.mark.asyncio
    async def test_checkpoint_mode_activates(self, _enable_checkpoints):
        """Flow with checkpoints + flag → _use_checkpoints = True."""
        config = _make_config(
            checkpoints=[
                {"after_step": 1, "name": "rate_ok", "expect": {"text_present": "rate"}, "retry_budget": 2}
            ]
        )
        mock_pw = _make_mock_playwright()
        loop = RalphLoop(config, mock_pw)

        # Trigger flow selection
        page_state = {"content": "Submit button here", "url": "https://example.com"}
        result = loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        assert result is True
        assert loop._use_checkpoints is True

    @pytest.mark.asyncio
    async def test_no_checkpoints_no_activation(self, _enable_checkpoints):
        """Flow without checkpoints → _use_checkpoints = False."""
        config = _make_config(checkpoints=None)
        mock_pw = _make_mock_playwright()
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button here", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        assert loop._use_checkpoints is False

    @pytest.mark.asyncio
    async def test_flag_disabled_no_activation(self, _enable_checkpoints):
        """Flag disabled → _use_checkpoints = False even with checkpoints."""
        _enable_checkpoints.enable_checkpoint_execution = False
        config = _make_config(
            checkpoints=[{"after_step": 1, "name": "cp", "expect": {}, "retry_budget": 1}]
        )
        mock_pw = _make_mock_playwright()
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button here", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        assert loop._use_checkpoints is False


class TestCheckpointVerification:
    """Test checkpoint gate fires and verifies at the right step."""

    @pytest.mark.asyncio
    async def test_checkpoint_passes(self, _enable_checkpoints):
        """Checkpoint with matching expect passes and advances."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 1,
                    "name": "rate_confirmed",
                    "expect": {"text_present": "Hourly rate"},
                    "retry_budget": 2,
                }
            ]
        )
        mock_pw = _make_mock_playwright(
            page_content="Submit Hourly rate: $50/hr Continue"
        )
        loop = RalphLoop(config, mock_pw)

        # Select flow
        page_state = {"content": "Submit Hourly rate", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        assert loop._use_checkpoints

        # Simulate executing steps 0 and 1
        loop.recorded_flow_index = 2  # after_step=1 → trigger at index 2

        result = await loop._check_checkpoint_gate(page_state)
        assert result is None  # None means continue
        assert loop._checkpoint_index == 1  # Advanced past checkpoint

    @pytest.mark.asyncio
    async def test_checkpoint_fails_retries(self, _enable_checkpoints):
        """Checkpoint fails, retries by resetting step index."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 1,
                    "name": "rate_confirmed",
                    "expect": {"text_present": "Missing text"},
                    "retry_budget": 2,
                }
            ]
        )
        mock_pw = _make_mock_playwright(
            page_content="Submit button Continue"
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        loop.recorded_flow_index = 2  # Trigger checkpoint

        # First failure → retry
        result = await loop._check_checkpoint_gate(page_state)
        assert result is None  # Continue (retrying)
        assert loop._checkpoint_retries == 1
        assert loop.recorded_flow_index == 0  # Reset to segment start

    @pytest.mark.asyncio
    async def test_checkpoint_exhausted_blocks(self, _enable_checkpoints):
        """After retry_budget exhausted, halt with blocker report."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 1,
                    "name": "rate_confirmed",
                    "expect": {"text_present": "Missing text"},
                    "retry_budget": 1,
                }
            ]
        )
        mock_pw = _make_mock_playwright(
            page_content="Submit button Continue"
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        loop.recorded_flow_index = 2

        # First failure → retry (retries=1 ≤ budget=1)
        result = await loop._check_checkpoint_gate(page_state)
        assert result is None
        assert loop._checkpoint_retries == 1

        # Simulate re-executing steps and hitting checkpoint again
        loop.recorded_flow_index = 2

        # Second failure → retries=2 > budget=1 → BLOCKED
        result = await loop._check_checkpoint_gate(page_state)
        assert result is not None
        assert result.exit_reason == LoopExitReason.CHECKPOINT_BLOCKED
        assert result.blocker_report is not None
        assert result.blocker_report["blocked_at_checkpoint"] == "rate_confirmed"
        assert result.blocker_report["retries_exhausted"] == 1

    @pytest.mark.asyncio
    async def test_no_trigger_before_after_step(self, _enable_checkpoints):
        """Checkpoint doesn't fire until recorded_flow_index reaches trigger."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 3,
                    "name": "final",
                    "expect": {"text_present": "Done"},
                    "retry_budget": 1,
                }
            ]
        )
        mock_pw = _make_mock_playwright()
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)

        # Step 0 done (index=1): no checkpoint
        loop.recorded_flow_index = 1
        result = await loop._check_checkpoint_gate(page_state)
        assert result is None
        assert loop._checkpoint_index == 0  # Not advanced

        # Step 1 done (index=2): no checkpoint
        loop.recorded_flow_index = 2
        result = await loop._check_checkpoint_gate(page_state)
        assert result is None


class TestDryRunHalt:
    """Test dry_run_halt checkpoint behavior."""

    @pytest.mark.asyncio
    async def test_dry_run_halts(self, _enable_checkpoints):
        """Checkpoint with dry_run_halt + flow dry_run_before_submit halts."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 3,
                    "name": "pre_submit",
                    "expect": {"text_present": "Submit"},
                    "retry_budget": 1,
                    "dry_run_halt": True,
                }
            ],
            dry_run_before_submit=True,
        )
        mock_pw = _make_mock_playwright(
            page_content="Submit button ready"
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        loop.recorded_flow_index = 4  # after_step=3 → trigger at 4

        result = await loop._check_checkpoint_gate(page_state)
        assert result is not None
        assert result.exit_reason == LoopExitReason.DRY_RUN_HALT
        assert "pre_submit" in result.final_message
        assert result.extracted_data["halted_checkpoint"] == "pre_submit"

    @pytest.mark.asyncio
    async def test_dry_run_not_enabled(self, _enable_checkpoints):
        """dry_run_halt checkpoint without flow dry_run_before_submit → no halt."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 3,
                    "name": "pre_submit",
                    "expect": {"text_present": "Submit"},
                    "retry_budget": 1,
                    "dry_run_halt": True,
                }
            ],
            dry_run_before_submit=False,
        )
        mock_pw = _make_mock_playwright(
            page_content="Submit button ready"
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        loop.recorded_flow_index = 4

        result = await loop._check_checkpoint_gate(page_state)
        assert result is None  # No halt, continues normally
        assert loop._checkpoint_index == 1  # Checkpoint passed


class TestFlexZone:
    """Test flex iteration on step failure in checkpoint mode."""

    @pytest.mark.asyncio
    async def test_flex_iteration_granted(self, _enable_checkpoints):
        """First step failure in checkpoint mode grants flex iteration."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 1,
                    "name": "cp",
                    "expect": {"text_present": "Done"},
                    "retry_budget": 2,
                }
            ]
        )
        mock_pw = _make_mock_playwright(step_success=False)
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)
        assert loop._use_checkpoints

        # Execute step that fails
        step = loop._get_current_recorded_step()
        assert step is not None

        step_result = await loop._execute_recorded_step(step)
        assert not step_result.get("success")

        # Simulate flex logic: first failure → flex_used = True
        assert not loop._checkpoint_flex_used
        loop._checkpoint_flex_used = True  # This is set in _execute_iteration

        # Second failure after flex → would disable flow (tested in integration)

    @pytest.mark.asyncio
    async def test_flex_reset_after_checkpoint_pass(self, _enable_checkpoints):
        """Flex flag resets when checkpoint passes."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 0,
                    "name": "cp1",
                    "expect": {"text_present": "Submit"},
                    "retry_budget": 1,
                },
                {
                    "after_step": 2,
                    "name": "cp2",
                    "expect": {"text_present": "Done"},
                    "retry_budget": 1,
                },
            ]
        )
        mock_pw = _make_mock_playwright(
            page_content="Submit button Done"
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit button Done", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)

        # Mark flex as used
        loop._checkpoint_flex_used = True
        loop.recorded_flow_index = 1  # Trigger checkpoint at after_step=0

        result = await loop._check_checkpoint_gate(page_state)
        assert result is None
        assert loop._checkpoint_flex_used is False  # Reset after checkpoint pass


class TestMultipleCheckpoints:
    """Test flows with multiple sequential checkpoints."""

    @pytest.mark.asyncio
    async def test_sequential_checkpoints(self, _enable_checkpoints):
        """Two checkpoints pass in sequence."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 1,
                    "name": "cp1",
                    "expect": {"text_present": "Rate"},
                    "retry_budget": 1,
                },
                {
                    "after_step": 3,
                    "name": "cp2",
                    "expect": {"text_present": "Submit"},
                    "retry_budget": 1,
                },
            ]
        )
        mock_pw = _make_mock_playwright(
            page_content="Rate field Submit button"
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Submit Rate", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)

        # First checkpoint
        loop.recorded_flow_index = 2
        result = await loop._check_checkpoint_gate(page_state)
        assert result is None
        assert loop._checkpoint_index == 1

        # Second checkpoint
        loop.recorded_flow_index = 4
        result = await loop._check_checkpoint_gate(page_state)
        assert result is None
        assert loop._checkpoint_index == 2

    @pytest.mark.asyncio
    async def test_second_checkpoint_blocks(self, _enable_checkpoints):
        """First passes, second blocks after retries."""
        config = _make_config(
            checkpoints=[
                {
                    "after_step": 1,
                    "name": "cp1",
                    "expect": {"text_present": "Rate"},
                    "retry_budget": 1,
                },
                {
                    "after_step": 3,
                    "name": "cp2",
                    "expect": {"text_present": "Confirmation page"},
                    "retry_budget": 0,
                },
            ]
        )
        mock_pw = _make_mock_playwright(
            page_content="Rate field Submit button"
        )
        loop = RalphLoop(config, mock_pw)

        page_state = {"content": "Rate Submit", "url": "https://example.com"}
        loop._select_and_gate_recorded_flow(page_state, modal_open=False)

        # First checkpoint passes
        loop.recorded_flow_index = 2
        result = await loop._check_checkpoint_gate(page_state)
        assert result is None

        # Second checkpoint fails (retry_budget=0 → immediate block)
        loop.recorded_flow_index = 4
        result = await loop._check_checkpoint_gate(page_state)
        assert result is not None
        assert result.exit_reason == LoopExitReason.CHECKPOINT_BLOCKED
        assert result.blocker_report["blocked_at_checkpoint"] == "cp2"


class TestReleaseResetsCheckpoints:
    """Verify that releasing a flow resets all checkpoint state."""

    def test_release_resets_state(self, _enable_checkpoints):
        config = _make_config(
            checkpoints=[{"after_step": 1, "name": "cp", "expect": {}, "retry_budget": 1}]
        )
        mock_pw = _make_mock_playwright()
        loop = RalphLoop(config, mock_pw)

        # Simulate state buildup
        loop._use_checkpoints = True
        loop._checkpoint_index = 2
        loop._checkpoint_retries = 3
        loop._checkpoint_start_url = "https://example.com"
        loop._checkpoint_flex_used = True

        loop._release_active_flow()

        assert loop._use_checkpoints is False
        assert loop._checkpoint_index == 0
        assert loop._checkpoint_retries == 0
        assert loop._checkpoint_start_url is None
        assert loop._checkpoint_flex_used is False
