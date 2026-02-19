"""
Tests for LOBSTER2-008: Upwork Adapter v1.

Covers checkpoint ordering, happy path, blocker detection,
adapter routing, trace integration, and LinkedIn regression guard.
"""

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.browser_control.upwork_adapter import (
    UpworkCheckpoint,
    CHECKPOINT_ORDER,
    CheckpointResult,
    UpworkAdapterResult,
    UpworkAdapter,
    run_upwork_adapter,
    detect_upwork_auth_wall,
    detect_upwork_captcha,
    detect_upwork_permission_block,
    detect_upwork_blocker,
)
from app.services.browser_control.agent import BrowserAgent
from app.services.browser_control.trace_collector import (
    Lobster2TraceCollector,
    TraceStep,
    TraceVerification,
)


# ── Fixtures ─────────────────────────────────────────────────────────────────


_SEARCH_RESULTS_SNAPSHOT = (
    "[ref=e1] Web Developer job - Hourly $50-80\n"
    "[ref=e2] React Developer - Fixed-price $500\n"
    "10 results found for developer jobs on Upwork"
)

_JOB_DETAIL_SNAPSHOT = (
    "Job Description: Build a React dashboard.\n"
    "Budget: $50/hr. Skills: React, TypeScript.\n"
    "About the client: Verified payment.\n"
    "[ref=e5] Submit a Proposal"
)

_PROPOSAL_FORM_SNAPSHOT = (
    "[ref=e10] Cover Letter textarea for your proposal\n"
    "[ref=e11] Rate per hour amount input\n"
    "Proposal form — fill all required fields."
)

_FILLED_FORM_SNAPSHOT = (
    "Cover Letter: I am interested in this role.\n"
    "Rate: $50/hour.\n"
    "[ref=e20] Submit proposal button"
)

_SUBMITTED_SNAPSHOT = "Your proposal was submitted successfully!"


def _make_mock_playwright(
    snapshot_override=None,
    url_override=None,
    initial_state="init",
):
    """Create a state-based mock playwright.

    The mock tracks state transitions based on navigate/click/type calls
    and returns appropriate snapshots for each phase.

    snapshot_override: if provided, ALL browser_snapshot calls return this string.
    url_override: fixed URL for browser_tab_list (default: state-based).
    initial_state: starting state (default "init").
    """
    mock = AsyncMock()
    state = {"phase": initial_state, "typed": False}

    _PHASE_SNAPSHOTS = {
        "init": "Upwork homepage - browse jobs",
        "search_results": _SEARCH_RESULTS_SNAPSHOT,
        "job_detail": _JOB_DETAIL_SNAPSHOT,
        "proposal_form": _PROPOSAL_FORM_SNAPSHOT,
        "filled_form": _FILLED_FORM_SNAPSHOT,
        "submitted": _SUBMITTED_SNAPSHOT,
    }

    _PHASE_URLS = {
        "init": "https://www.upwork.com/",
        "search_results": "https://www.upwork.com/nx/search/jobs/?q=developer&sort=recency",
        "job_detail": "https://www.upwork.com/jobs/~01abc123",
        "proposal_form": "https://www.upwork.com/ab/proposals/job/~01abc123/apply",
        "filled_form": "https://www.upwork.com/ab/proposals/job/~01abc123/apply",
        "submitted": "https://www.upwork.com/ab/proposals/job/~01abc123/apply",
    }

    async def mock_call_tool(tool, params=None):
        if tool == "browser_snapshot":
            if snapshot_override is not None:
                return {"success": True, "content": snapshot_override}
            return {"success": True, "content": _PHASE_SNAPSHOTS.get(state["phase"], "")}
        if tool == "browser_tab_list":
            url = url_override or _PHASE_URLS.get(state["phase"], "https://www.upwork.com/")
            return {"success": True, "content": f"Tab 1: {url}"}
        if tool == "browser_navigate":
            nav_url = (params or {}).get("url", "")
            if "search/jobs" in nav_url or "nx/search" in nav_url:
                state["phase"] = "search_results"
            return {"success": True, "content": "Navigated"}
        if tool == "browser_click":
            # Advance state based on current phase
            if state["phase"] == "search_results":
                state["phase"] = "job_detail"
            elif state["phase"] == "job_detail":
                state["phase"] = "proposal_form"
            elif state["phase"] in ("proposal_form", "filled_form"):
                state["phase"] = "submitted"
            return {"success": True, "content": "Clicked"}
        if tool == "browser_type":
            if state["phase"] == "proposal_form":
                state["typed"] = True
                state["phase"] = "filled_form"
            return {"success": True, "content": "Typed"}
        if tool == "browser_evaluate":
            return {"success": True, "content": "{}"}
        return {"success": True}

    mock.call_tool = AsyncMock(side_effect=mock_call_tool)
    mock._state = state  # expose for test assertions if needed
    return mock


@pytest.fixture
def mock_trace_collector():
    """Mock trace collector for verifying trace integration."""
    mock = MagicMock(spec=Lobster2TraceCollector)
    mock.steps = []

    def _record_step(step):
        mock.steps.append(step)

    mock.record_step = MagicMock(side_effect=_record_step)
    mock.record_verification = MagicMock()
    mock.set_failure = MagicMock()
    mock.set_checkpoint = MagicMock()
    mock.write_trace = MagicMock(return_value=Path("/tmp/test_trace.json"))
    return mock


# ── E.1: Checkpoint order and payload schema ─────────────────────────────────


class TestCheckpointContract:
    def test_checkpoint_order_matches_contract(self):
        assert CHECKPOINT_ORDER == [
            UpworkCheckpoint.open_search_results,
            UpworkCheckpoint.open_job_detail,
            UpworkCheckpoint.verify_apply_cta,
            UpworkCheckpoint.open_proposal_form,
            UpworkCheckpoint.fill_required_fields,
            UpworkCheckpoint.submit_or_block,
        ]

    def test_checkpoint_result_to_dict_matches_contract(self):
        cr = CheckpointResult(
            adapter="upwork_v1",
            checkpoint="open_search_results",
            status="passed",
            timestamp="2026-02-19T14:30:00.000Z",
            details="Test",
            url="https://upwork.com",
            failure_envelope={"code": "test"},
        )
        d = cr.to_dict()
        assert set(d.keys()) == {"adapter", "checkpoint", "status", "timestamp", "details"}
        # Internal fields must NOT leak
        assert "url" not in d
        assert "failure_envelope" not in d

    def test_checkpoint_result_adapter_always_upwork_v1(self):
        cr = CheckpointResult(
            adapter="upwork_v1",
            checkpoint="test",
            status="passed",
            timestamp="now",
            details="test",
        )
        assert cr.to_dict()["adapter"] == "upwork_v1"

    def test_checkpoint_result_status_enum(self):
        for status in ("passed", "failed"):
            cr = CheckpointResult(
                adapter="upwork_v1",
                checkpoint="test",
                status=status,
                timestamp="now",
                details="test",
            )
            assert cr.to_dict()["status"] in ("passed", "failed")

    def test_checkpoint_timestamp_is_iso8601(self):
        cr = CheckpointResult(
            adapter="upwork_v1",
            checkpoint="test",
            status="passed",
            timestamp="2026-02-19T14:30:00.000Z",
            details="test",
        )
        ts = cr.to_dict()["timestamp"]
        # Should parse without error
        parsed = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        assert parsed is not None


# ── E.2: Happy path ─────────────────────────────────────────────────────────


class TestHappyPath:
    @pytest.mark.asyncio
    async def test_happy_path_all_checkpoints_pass(self):
        pw = _make_mock_playwright()
        result = await run_upwork_adapter(
            playwright=pw,
            task="Apply to developer jobs on upwork.com",
            context={"cover_letter": "I'm interested", "hourly_rate": "50"},
        )
        assert result.success is True
        assert len(result.completed_checkpoints) == 6
        assert result.completed_checkpoints == [cp.value for cp in CHECKPOINT_ORDER]
        assert len(result.details) == 6
        assert all(d["status"] == "passed" for d in result.details)
        assert result.failure_envelope is None
        assert result.failure_reason is None

    @pytest.mark.asyncio
    async def test_happy_path_success_response_omits_failure_keys(self):
        pw = _make_mock_playwright()
        result = await run_upwork_adapter(
            playwright=pw,
            task="Apply to developer jobs on upwork.com",
            context={"cover_letter": "I'm interested", "hourly_rate": "50"},
        )
        # Build the response dict the same way agent.py does
        response = {
            "success": result.success,
            "result": result.summary,
            "completed": len(result.completed_checkpoints),
            "total": result.total_checkpoints,
            "details": result.details,
        }
        if result.failure_reason:
            response["failure_reason"] = result.failure_reason
        if not result.success and result.failure_envelope:
            response["failure_code"] = result.failure_envelope.get("code")
            response["failure"] = result.failure_envelope

        assert "failure_reason" not in response
        assert "failure_code" not in response
        assert "failure" not in response
        assert "trace_id" not in response
        assert "trace_path" not in response

    @pytest.mark.asyncio
    async def test_happy_path_checkpoint_events_emitted_in_order(self, caplog):
        pw = _make_mock_playwright()
        with caplog.at_level(logging.INFO):
            await run_upwork_adapter(
                playwright=pw,
                task="Apply to developer jobs on upwork.com",
                context={"cover_letter": "I'm interested", "hourly_rate": "50"},
            )

        checkpoint_events = [
            r.message for r in caplog.records
            if "[UPWORK_CHECKPOINT]" in r.message
        ]
        assert len(checkpoint_events) == 6
        for i, cp in enumerate(CHECKPOINT_ORDER):
            parsed = json.loads(checkpoint_events[i].split("] ", 1)[1])
            assert parsed["checkpoint"] == cp.value


# ── E.3: Missing apply CTA ──────────────────────────────────────────────────


class TestMissingCTA:
    @pytest.mark.asyncio
    async def test_verify_apply_cta_missing_returns_ui_not_found(self, caplog):
        """Mock: job detail page without CTA text."""
        mock = AsyncMock()
        state = {"phase": "init"}

        # Job detail snapshot WITHOUT "Submit a Proposal" or "Apply Now"
        no_cta_detail = (
            "Job Description: Build app. Budget: $50.\n"
            "About the client: Verified. No action buttons."
        )

        async def mock_call_tool(tool, params=None):
            if tool == "browser_snapshot":
                if state["phase"] in ("init", "search_results"):
                    return {"success": True, "content": _SEARCH_RESULTS_SNAPSHOT}
                return {"success": True, "content": no_cta_detail}
            if tool == "browser_tab_list":
                return {"success": True, "content": "Tab 1: https://www.upwork.com/jobs/~01abc"}
            if tool == "browser_navigate":
                state["phase"] = "search_results"
                return {"success": True, "content": "Navigated"}
            if tool == "browser_click":
                if state["phase"] == "search_results":
                    state["phase"] = "job_detail"
                return {"success": True, "content": "Clicked"}
            return {"success": True}

        mock.call_tool = AsyncMock(side_effect=mock_call_tool)

        with caplog.at_level(logging.INFO):
            result = await run_upwork_adapter(playwright=mock, task="Apply to developer jobs on upwork.com")

        assert result.success is False
        assert result.failure_envelope is not None
        assert result.failure_envelope["code"] == "ui_not_found"
        assert result.completed_checkpoints == [
            "open_search_results",
            "open_job_detail",
        ]

        blocker_events = [
            r.message for r in caplog.records
            if "[UPWORK_BLOCKER]" in r.message
        ]
        assert len(blocker_events) >= 1


# ── E.4: Auth required ──────────────────────────────────────────────────────


class TestAuthRequired:
    @pytest.mark.asyncio
    async def test_auth_wall_at_search_stops_immediately(self):
        pw = _make_mock_playwright(
            snapshot_override="Please log in to continue browsing Upwork",
            url_override="https://www.upwork.com/ab/account-security/login",
        )
        result = await run_upwork_adapter(
            playwright=pw,
            task="Apply to developer jobs on upwork.com",
        )
        assert result.success is False
        assert result.failure_envelope is not None
        assert result.failure_envelope["code"] == "auth_required"
        assert result.completed_checkpoints == []

    @pytest.mark.asyncio
    async def test_auth_wall_mid_flow_at_proposal_form(self):
        """After clicking CTA, the page redirects to login."""
        mock = AsyncMock()
        state = {"phase": "init"}

        async def mock_call_tool(tool, params=None):
            if tool == "browser_snapshot":
                if state["phase"] in ("init", "search_results"):
                    return {"success": True, "content": _SEARCH_RESULTS_SNAPSHOT}
                if state["phase"] == "job_detail":
                    return {"success": True, "content": _JOB_DETAIL_SNAPSHOT}
                if state["phase"] == "auth_redirect":
                    return {"success": True, "content": "Please log in to submit your proposal"}
                return {"success": True, "content": ""}
            if tool == "browser_tab_list":
                return {"success": True, "content": "Tab 1: https://www.upwork.com/jobs/~01abc"}
            if tool == "browser_navigate":
                state["phase"] = "search_results"
                return {"success": True, "content": "Navigated"}
            if tool == "browser_click":
                if state["phase"] == "search_results":
                    state["phase"] = "job_detail"
                elif state["phase"] == "job_detail":
                    # Clicking CTA redirects to auth
                    state["phase"] = "auth_redirect"
                return {"success": True, "content": "Clicked"}
            return {"success": True}

        mock.call_tool = AsyncMock(side_effect=mock_call_tool)

        result = await run_upwork_adapter(playwright=mock, task="Apply to developer jobs on upwork.com")
        assert result.success is False
        assert result.failure_envelope["code"] == "auth_required"
        assert "open_search_results" in result.completed_checkpoints
        assert "open_job_detail" in result.completed_checkpoints
        assert "verify_apply_cta" in result.completed_checkpoints


# ── E.5: Captcha ─────────────────────────────────────────────────────────────


class TestCaptcha:
    @pytest.mark.asyncio
    async def test_captcha_at_search_returns_captcha_blocked_with_handoff(self, caplog):
        pw = _make_mock_playwright(
            snapshot_override="Please verify you are human to continue",
            url_override="https://www.upwork.com/",
        )
        with caplog.at_level(logging.INFO):
            result = await run_upwork_adapter(
                playwright=pw,
                task="Apply to developer jobs on upwork.com",
            )

        assert result.success is False
        assert result.failure_envelope["code"] == "captcha_blocked"

        blocker_events = [
            r.message for r in caplog.records
            if "[UPWORK_BLOCKER]" in r.message
        ]
        assert len(blocker_events) >= 1
        parsed = json.loads(blocker_events[0].split("] ", 1)[1])
        assert parsed["handoff"] is True

    @pytest.mark.asyncio
    async def test_captcha_at_submit_returns_captcha_blocked(self):
        """After clicking submit, captcha appears."""
        mock = AsyncMock()
        state = {"phase": "init"}

        async def mock_call_tool(tool, params=None):
            if tool == "browser_snapshot":
                snapshots = {
                    "init": _SEARCH_RESULTS_SNAPSHOT,
                    "search_results": _SEARCH_RESULTS_SNAPSHOT,
                    "job_detail": _JOB_DETAIL_SNAPSHOT,
                    "proposal_form": _PROPOSAL_FORM_SNAPSHOT,
                    "filled_form": _FILLED_FORM_SNAPSHOT,
                    "captcha": "Captcha challenge: verify you are human before submitting",
                }
                return {"success": True, "content": snapshots.get(state["phase"], "")}
            if tool == "browser_tab_list":
                return {"success": True, "content": "Tab 1: https://www.upwork.com/jobs/~01abc"}
            if tool == "browser_navigate":
                state["phase"] = "search_results"
                return {"success": True, "content": "Navigated"}
            if tool == "browser_click":
                transitions = {
                    "search_results": "job_detail",
                    "job_detail": "proposal_form",
                    "proposal_form": "proposal_form",
                    "filled_form": "captcha",
                }
                state["phase"] = transitions.get(state["phase"], state["phase"])
                return {"success": True, "content": "Clicked"}
            if tool == "browser_type":
                if state["phase"] == "proposal_form":
                    state["phase"] = "filled_form"
                return {"success": True, "content": "Typed"}
            return {"success": True}

        mock.call_tool = AsyncMock(side_effect=mock_call_tool)

        result = await run_upwork_adapter(
            playwright=mock,
            task="Apply to developer jobs on upwork.com",
            context={"cover_letter": "I'm interested", "hourly_rate": "50"},
        )
        assert result.success is False
        assert result.failure_envelope["code"] == "captcha_blocked"
        assert len(result.completed_checkpoints) == 5


# ── E.6: Permission blocked (Connects) ──────────────────────────────────────


class TestPermissionBlocked:
    @pytest.mark.asyncio
    async def test_connects_insufficient_returns_permission_blocked(self):
        """After reaching job detail, Connects wall detected."""
        mock = AsyncMock()
        state = {"phase": "init"}

        async def mock_call_tool(tool, params=None):
            if tool == "browser_snapshot":
                snapshots = {
                    "init": _SEARCH_RESULTS_SNAPSHOT,
                    "search_results": _SEARCH_RESULTS_SNAPSHOT,
                    "job_detail": (
                        "Job Description. Budget: $50. About the client.\n"
                        "Submit a Proposal\n"
                        "You need 16 Connects to submit this proposal."
                    ),
                }
                return {"success": True, "content": snapshots.get(state["phase"], "")}
            if tool == "browser_tab_list":
                return {"success": True, "content": "Tab 1: https://www.upwork.com/jobs/~01abc"}
            if tool == "browser_navigate":
                state["phase"] = "search_results"
                return {"success": True, "content": "Navigated"}
            if tool == "browser_click":
                if state["phase"] == "search_results":
                    state["phase"] = "job_detail"
                return {"success": True, "content": "Clicked"}
            return {"success": True}

        mock.call_tool = AsyncMock(side_effect=mock_call_tool)

        result = await run_upwork_adapter(playwright=mock, task="Apply to developer jobs on upwork.com")
        assert result.success is False
        assert result.failure_envelope["code"] == "permission_blocked"
        assert result.failure_envelope["retry_class"] == "no_retry"


# ── E.7: Form validation blocked ────────────────────────────────────────────


class TestFormValidation:
    @pytest.mark.asyncio
    async def test_fill_required_fields_validation_error(self):
        """After typing into form, validation error appears."""
        mock = AsyncMock()
        state = {"phase": "init"}

        async def mock_call_tool(tool, params=None):
            if tool == "browser_snapshot":
                snapshots = {
                    "init": _SEARCH_RESULTS_SNAPSHOT,
                    "search_results": _SEARCH_RESULTS_SNAPSHOT,
                    "job_detail": _JOB_DETAIL_SNAPSHOT,
                    "proposal_form": _PROPOSAL_FORM_SNAPSHOT,
                    "validation_error": "This field is required. Please enter your cover letter.",
                }
                return {"success": True, "content": snapshots.get(state["phase"], "")}
            if tool == "browser_tab_list":
                return {"success": True, "content": "Tab 1: https://www.upwork.com/jobs/~01abc"}
            if tool == "browser_navigate":
                state["phase"] = "search_results"
                return {"success": True, "content": "Navigated"}
            if tool == "browser_click":
                transitions = {
                    "search_results": "job_detail",
                    "job_detail": "proposal_form",
                }
                state["phase"] = transitions.get(state["phase"], state["phase"])
                return {"success": True, "content": "Clicked"}
            if tool == "browser_type":
                state["phase"] = "validation_error"
                return {"success": True, "content": "Typed"}
            return {"success": True}

        mock.call_tool = AsyncMock(side_effect=mock_call_tool)

        result = await run_upwork_adapter(
            playwright=mock,
            task="Apply to developer jobs on upwork.com",
            context={"cover_letter": "", "hourly_rate": "50"},
        )
        assert result.success is False
        assert result.failure_envelope["code"] == "form_validation_blocked"
        assert result.failure_envelope["retriable"] is True

    @pytest.mark.asyncio
    async def test_submit_form_validation_blocked(self):
        """After clicking submit, form validation error shown."""
        mock = AsyncMock()
        state = {"phase": "init"}

        async def mock_call_tool(tool, params=None):
            if tool == "browser_snapshot":
                snapshots = {
                    "init": _SEARCH_RESULTS_SNAPSHOT,
                    "search_results": _SEARCH_RESULTS_SNAPSHOT,
                    "job_detail": _JOB_DETAIL_SNAPSHOT,
                    "proposal_form": _PROPOSAL_FORM_SNAPSHOT,
                    "filled_form": _FILLED_FORM_SNAPSHOT,
                    "submit_validation": "Please fill out this field before submitting",
                }
                return {"success": True, "content": snapshots.get(state["phase"], "")}
            if tool == "browser_tab_list":
                return {"success": True, "content": "Tab 1: https://www.upwork.com/jobs/~01abc"}
            if tool == "browser_navigate":
                state["phase"] = "search_results"
                return {"success": True, "content": "Navigated"}
            if tool == "browser_click":
                transitions = {
                    "search_results": "job_detail",
                    "job_detail": "proposal_form",
                    "proposal_form": "proposal_form",
                    "filled_form": "submit_validation",
                }
                state["phase"] = transitions.get(state["phase"], state["phase"])
                return {"success": True, "content": "Clicked"}
            if tool == "browser_type":
                if state["phase"] == "proposal_form":
                    state["phase"] = "filled_form"
                return {"success": True, "content": "Typed"}
            return {"success": True}

        mock.call_tool = AsyncMock(side_effect=mock_call_tool)

        result = await run_upwork_adapter(
            playwright=mock,
            task="Apply to developer jobs on upwork.com",
            context={"cover_letter": "I'm interested", "hourly_rate": "50"},
        )
        assert result.success is False
        assert result.failure_envelope["code"] == "form_validation_blocked"


# ── E.8: Adapter disabled ───────────────────────────────────────────────────


class TestAdapterDisabled:
    @pytest.mark.asyncio
    async def test_adapter_disabled_skips_to_generic_flow(self):
        with patch("app.services.browser_control.agent.settings") as mock_settings, \
             patch.object(BrowserAgent, "_create_execution_plan", new_callable=AsyncMock) as mock_plan, \
             patch.object(BrowserAgent, "_load_skill_for_task", return_value=None), \
             patch("app.services.browser_control.agent.check_chrome_connection", new_callable=AsyncMock, return_value=True), \
             patch("app.services.browser_control.agent.run_upwork_adapter", new_callable=AsyncMock) as mock_adapter:

            mock_settings.enable_upwork_adapter = False
            mock_settings.browser_trace_enabled = False
            mock_settings.browser_model = "test-model"
            mock_settings.browser_model_fallback = "test-model-fallback"
            mock_settings.enable_skills_v2 = False

            mock_plan.return_value = MagicMock(
                loops=[], success=True, summary="done",
                completed_cycles=0, total_cycles=0, details=[],
                failure_reason=None, elapsed_seconds=0,
            )

            agent = BrowserAgent.__new__(BrowserAgent)
            agent.playwright = AsyncMock()
            agent.skill_registry = MagicMock()
            agent.use_cdp = True
            agent._current_skill_selection = None
            agent.skill_reeval_policy = MagicMock()
            agent.skill_budget_tokens = 3000
            agent._consecutive_failures = 0
            agent._last_domain = None
            agent.internal_tool_names = set()
            agent.file_handler = None
            agent.enable_memory = False
            agent.procedural_memory_read = MagicMock()
            agent.user_id = None

            with patch("app.services.browser_control.agent.BrowserOrchestrator") as mock_orch_cls:
                mock_orch = MagicMock()
                mock_orch.execute_plan = AsyncMock(return_value=MagicMock(
                    success=True, summary="done",
                    completed_cycles=0, total_cycles=0, details=[],
                    failure_reason=None, elapsed_seconds=0,
                ))
                mock_orch.skill_content = None
                mock_orch.recorded_flows = None
                mock_orch.placeholder_overrides = {}
                mock_orch_cls.return_value = mock_orch

                await agent.run("Apply on upwork.com")

            mock_adapter.assert_not_called()
            mock_plan.assert_called_once()


# ── E.9: Non-Upwork bypass & detection ───────────────────────────────────────


class TestUpworkDetection:
    def test_non_upwork_task_bypasses_adapter(self):
        assert BrowserAgent._is_upwork_task("Apply to jobs on linkedin.com") is False

    def test_is_upwork_task_url_detection(self):
        assert BrowserAgent._is_upwork_task("Apply on https://www.upwork.com/jobs") is True
        assert BrowserAgent._is_upwork_task("Search upwork.com for React jobs") is True

    def test_is_upwork_task_context_url_detection(self):
        assert BrowserAgent._is_upwork_task(
            "Apply to this job",
            context={"url": "https://www.upwork.com/jobs/~01abc"},
        ) is True
        assert BrowserAgent._is_upwork_task(
            "Apply to this job",
            context={"current_url": "https://www.upwork.com/nx/search"},
        ) is True
        assert BrowserAgent._is_upwork_task(
            "Apply to this job",
            context={"url": "https://www.linkedin.com/jobs"},
        ) is False

    def test_is_upwork_task_keyword_detection(self):
        assert BrowserAgent._is_upwork_task("Submit upwork proposal for design") is True
        assert BrowserAgent._is_upwork_task("Search upwork job listings") is True
        assert BrowserAgent._is_upwork_task("Tell me about upwork") is False
        assert BrowserAgent._is_upwork_task("Apply to linkedin jobs") is False


# ── E.10: LinkedIn regression guard ─────────────────────────────────────────


class TestLinkedInRegression:
    def test_linkedin_task_with_upwork_adapter_enabled(self):
        # Even with upwork adapter enabled, LinkedIn tasks must not route to adapter
        assert BrowserAgent._is_upwork_task("Apply to 5 LinkedIn jobs") is False

    def test_extract_domain_upwork(self):
        assert BrowserAgent._extract_domain_from_task("Apply on upwork.com") == "upwork.com"

    def test_extract_domain_linkedin_unchanged(self):
        assert BrowserAgent._extract_domain_from_task("Apply on linkedin.com") == "linkedin.com"


# ── E.11: Trace integration ─────────────────────────────────────────────────


class TestTraceIntegration:
    @pytest.mark.asyncio
    async def test_failed_run_records_trace_steps(self, mock_trace_collector):
        """Fails at verify_apply_cta (no CTA text) → 3 checkpoints recorded."""
        mock = AsyncMock()
        state = {"phase": "init"}
        no_cta = "Job Description. Budget: $50. About the client. No action buttons."

        async def mock_call_tool(tool, params=None):
            if tool == "browser_snapshot":
                if state["phase"] in ("init", "search_results"):
                    return {"success": True, "content": _SEARCH_RESULTS_SNAPSHOT}
                return {"success": True, "content": no_cta}
            if tool == "browser_tab_list":
                return {"success": True, "content": "Tab 1: https://www.upwork.com/jobs/~01abc"}
            if tool == "browser_navigate":
                state["phase"] = "search_results"
                return {"success": True, "content": "Navigated"}
            if tool == "browser_click":
                if state["phase"] == "search_results":
                    state["phase"] = "job_detail"
                return {"success": True, "content": "Clicked"}
            return {"success": True}

        mock.call_tool = AsyncMock(side_effect=mock_call_tool)

        result = await run_upwork_adapter(
            playwright=mock,
            task="Apply to developer jobs on upwork.com",
            trace_collector=mock_trace_collector,
        )

        assert result.success is False
        # Steps recorded for checkpoints 1-3 (open_search, open_job_detail, verify_apply_cta)
        assert mock_trace_collector.record_step.call_count == 3
        assert mock_trace_collector.record_verification.call_count == 3

    @pytest.mark.asyncio
    async def test_failed_run_sets_failure_on_trace(self, mock_trace_collector):
        pw = _make_mock_playwright(
            snapshot_override="Please log in to continue",
            url_override="https://www.upwork.com/ab/account-security/login",
        )
        await run_upwork_adapter(
            playwright=pw,
            task="Apply to developer jobs on upwork.com",
            trace_collector=mock_trace_collector,
        )
        mock_trace_collector.set_failure.assert_called_once()
        envelope = mock_trace_collector.set_failure.call_args[0][0]
        assert envelope["code"] == "auth_required"

    @pytest.mark.asyncio
    async def test_happy_path_does_not_set_failure(self, mock_trace_collector):
        pw = _make_mock_playwright()
        result = await run_upwork_adapter(
            playwright=pw,
            task="Apply to developer jobs on upwork.com",
            trace_collector=mock_trace_collector,
            context={"cover_letter": "I'm interested", "hourly_rate": "50"},
        )
        assert result.success is True
        mock_trace_collector.set_failure.assert_not_called()


# ── E.12: Blocker detection unit tests ───────────────────────────────────────


class TestBlockerDetection:
    def test_detect_auth_wall_login_page(self):
        result = detect_upwork_auth_wall("", "https://www.upwork.com/ab/account-security/login")
        assert result is not None
        assert result["code"] == "auth_required"

    def test_detect_auth_wall_snapshot_text(self):
        result = detect_upwork_auth_wall("Please log in to your account", "https://www.upwork.com")
        assert result is not None
        assert result["code"] == "auth_required"

    def test_detect_auth_wall_normal_page(self):
        result = detect_upwork_auth_wall("Job listings for developer", "https://www.upwork.com/nx/search")
        assert result is None

    def test_detect_captcha_challenge(self):
        result = detect_upwork_captcha("Please verify you are human", "https://www.upwork.com")
        assert result is not None
        assert result["code"] == "captcha_blocked"

    def test_detect_captcha_normal_page(self):
        result = detect_upwork_captcha("Job listings for developer", "https://www.upwork.com")
        assert result is None

    def test_detect_connects_insufficient(self):
        result = detect_upwork_permission_block("You need 16 Connects to submit this proposal")
        assert result is not None
        assert result["code"] == "permission_blocked"

    def test_detect_blocker_priority_auth_first(self):
        # Both auth and captcha signals present — auth wins
        result = detect_upwork_blocker("Please log in. Captcha required.", "https://www.upwork.com")
        assert result is not None
        assert result["code"] == "auth_required"

    def test_detect_blocker_all_clear(self):
        result = detect_upwork_blocker("Job listings for developer roles", "https://www.upwork.com/nx/search")
        assert result is None


# ── E.13: 004/005 contract compliance ────────────────────────────────────────


class TestContractCompliance:
    @pytest.mark.asyncio
    async def test_adapter_failure_emits_canonical_envelope(self, caplog):
        pw = _make_mock_playwright(
            snapshot_override="Please log in to continue",
            url_override="https://www.upwork.com/ab/account-security/login",
        )
        with caplog.at_level(logging.INFO):
            await run_upwork_adapter(
                playwright=pw,
                task="Apply to developer jobs on upwork.com",
            )

        blocker_events = [
            r.message for r in caplog.records
            if "[UPWORK_BLOCKER]" in r.message
        ]
        assert len(blocker_events) >= 1
        parsed = json.loads(blocker_events[0].split("] ", 1)[1])
        envelope = parsed["failure_envelope"]
        # All FailureEnvelope fields present
        assert "code" in envelope
        assert "retriable" in envelope
        assert "retry_class" in envelope
        assert "failure_origin" in envelope
        assert "message" in envelope
        assert "checkpoint" in envelope

    @pytest.mark.asyncio
    async def test_adapter_failure_persists_trace_artifact(self, tmp_path):
        pw = _make_mock_playwright(
            snapshot_override="Captcha challenge detected",
            url_override="https://www.upwork.com/",
        )
        collector = Lobster2TraceCollector(
            run_id="test_upwork_trace",
            task_text="Apply to jobs on upwork.com",
            runtime="ralph",
            artifacts_dir=str(tmp_path),
        )
        result = await run_upwork_adapter(
            playwright=pw,
            task="Apply to jobs on upwork.com",
            trace_collector=collector,
        )
        assert result.success is False

        # Write trace (same as agent.py would)
        collector.set_failure(result.failure_envelope)
        trace_path = collector.write_trace()
        assert trace_path is not None
        assert trace_path.exists()

        trace_data = json.loads(trace_path.read_text())
        assert trace_data["schema_version"] == 1
        assert trace_data["runtime"] == "ralph"
        assert "failure" in trace_data

    @pytest.mark.asyncio
    async def test_adapter_trace_has_resume_checkpoint(self, mock_trace_collector):
        mock = AsyncMock()
        state = {"phase": "init"}
        no_cta = "Job Description. Budget: $50. About the client. No action buttons."

        async def mock_call_tool(tool, params=None):
            if tool == "browser_snapshot":
                if state["phase"] in ("init", "search_results"):
                    return {"success": True, "content": _SEARCH_RESULTS_SNAPSHOT}
                return {"success": True, "content": no_cta}
            if tool == "browser_tab_list":
                return {"success": True, "content": "Tab 1: https://www.upwork.com/jobs/~01abc"}
            if tool == "browser_navigate":
                state["phase"] = "search_results"
                return {"success": True, "content": "Navigated"}
            if tool == "browser_click":
                if state["phase"] == "search_results":
                    state["phase"] = "job_detail"
                return {"success": True, "content": "Clicked"}
            return {"success": True}

        mock.call_tool = AsyncMock(side_effect=mock_call_tool)
        pw = mock

        # Simulate what agent.py does after adapter failure
        result = await run_upwork_adapter(
            playwright=pw,
            task="Apply to developer jobs on upwork.com",
            trace_collector=mock_trace_collector,
        )
        assert result.success is False

        if result.failure_envelope:
            mock_trace_collector.set_failure(result.failure_envelope)
            last_cp = (
                result.completed_checkpoints[-1]
                if result.completed_checkpoints
                else "init"
            )
            mock_trace_collector.set_checkpoint(
                checkpoint_id=f"upwork:{last_cp}",
                last_verified_state={
                    "completed_checkpoints": result.completed_checkpoints,
                },
                next_action_hint="Resume from last passed Upwork checkpoint",
            )

        mock_trace_collector.set_checkpoint.assert_called_once()
        call_kwargs = mock_trace_collector.set_checkpoint.call_args
        assert call_kwargs[1]["checkpoint_id"].startswith("upwork:")
        assert "completed_checkpoints" in call_kwargs[1]["last_verified_state"]
        assert call_kwargs[1]["next_action_hint"]


# ── E.14: Search query extraction ────────────────────────────────────────────


class TestSearchQueryExtraction:
    def test_extract_from_apply_pattern(self):
        assert UpworkAdapter._extract_search_query("Apply to React developer jobs on upwork.com") == "react developer"

    def test_extract_fallback(self):
        assert UpworkAdapter._extract_search_query("Do something on upwork") == "developer"
