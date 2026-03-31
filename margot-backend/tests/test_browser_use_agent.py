"""Tests for the Browser Use agent wrapper (BAR-002)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.browser.agent import (
    BrowserUseAgent,
    _map_history_to_result,
    _map_exception_to_result,
    _format_skill_injection,
    _format_browser_metadata,
    _select_browser_skills,
    classify_browser_use_failure,
)
from app.services.browser_control.failure_taxonomy import FailureCode
from app.services.skills.types import AgentType, PartitionedSkills, SelectedSkill


# ---------------------------------------------------------------------------
# Config builder tests
# ---------------------------------------------------------------------------


class TestConfigBuilders:
    def test_build_primary_llm(self):
        from app.services.browser.config import build_primary_llm

        settings = MagicMock()
        settings.browser_model = "google/gemini-3-flash-preview"
        settings.openrouter_api_key = "test-key"

        llm = build_primary_llm(settings)
        assert llm.model_name == "google/gemini-3-flash-preview"

    def test_build_fallback_llm_configured(self):
        from app.services.browser.config import build_fallback_llm

        settings = MagicMock()
        settings.browser_model_fallback = "google/gemini-2.5-flash"
        settings.openrouter_api_key = "test-key"

        llm = build_fallback_llm(settings)
        assert llm is not None
        assert llm.model_name == "google/gemini-2.5-flash"

    def test_build_fallback_llm_empty(self):
        from app.services.browser.config import build_fallback_llm

        settings = MagicMock()
        settings.browser_model_fallback = ""
        settings.openrouter_api_key = "test-key"

        llm = build_fallback_llm(settings)
        assert llm is None

    def test_build_browser_cdp_url(self):
        from app.services.browser.config import build_browser

        settings = MagicMock()
        settings.browser_use_connection_strategy = "cdp_url"
        settings.browser_use_cdp_url = "http://localhost:9222"
        settings.browser_use_headless = False

        browser = build_browser(settings)
        assert browser is not None

    def test_build_browser_system_chrome(self):
        from browser_use import Browser
        from app.services.browser.config import build_browser

        settings = MagicMock()
        settings.browser_use_connection_strategy = "system_chrome"
        settings.browser_use_headless = False

        with patch.object(Browser, "from_system_chrome") as mock_fsc:
            mock_fsc.return_value = MagicMock()
            browser = build_browser(settings)
            mock_fsc.assert_called_once_with(headless=False)
            assert browser is not None


# ---------------------------------------------------------------------------
# Failure classification tests
# ---------------------------------------------------------------------------


class TestFailureClassification:
    def test_captcha_detected(self):
        envelope = classify_browser_use_failure(["Page shows a CAPTCHA challenge"])
        assert envelope.code == FailureCode.captcha_blocked
        assert envelope.retriable is False

    def test_recaptcha_detected(self):
        envelope = classify_browser_use_failure(["Blocked by reCAPTCHA verification"])
        assert envelope.code == FailureCode.captcha_blocked

    def test_auth_required(self):
        envelope = classify_browser_use_failure(["Login required to access this page"])
        assert envelope.code == FailureCode.auth_required
        assert envelope.retriable is False

    def test_session_expired(self):
        envelope = classify_browser_use_failure(["Error: session expired, please login again"])
        assert envelope.code == FailureCode.auth_required

    def test_permission_denied(self):
        envelope = classify_browser_use_failure(["403 Forbidden - access denied"])
        assert envelope.code == FailureCode.permission_blocked

    def test_form_validation(self):
        envelope = classify_browser_use_failure(["Required field 'email' is missing"])
        assert envelope.code == FailureCode.form_validation_blocked
        assert envelope.retriable is True

    def test_element_not_found(self):
        envelope = classify_browser_use_failure(
            ["Element not found: could not find the submit button"]
        )
        assert envelope.code == FailureCode.ui_not_found

    def test_timeout(self):
        envelope = classify_browser_use_failure(["Agent timed out after 75 steps"])
        assert envelope.code == FailureCode.navigation_loop
        assert envelope.retriable is True

    def test_max_steps(self):
        envelope = classify_browser_use_failure(["Reached max_steps limit"])
        assert envelope.code == FailureCode.navigation_loop

    def test_unclassified_preserves_raw_reason(self):
        envelope = classify_browser_use_failure(
            ["Some completely unexpected internal error xyz"]
        )
        # Unclassified defaults to navigation_loop as least-wrong bucket
        assert envelope.code == FailureCode.navigation_loop
        assert envelope.retriable is True
        assert "unexpected internal error" in envelope.raw_reason

    def test_empty_errors(self):
        envelope = classify_browser_use_failure([])
        assert envelope.code == FailureCode.navigation_loop
        assert envelope.raw_reason == "unknown browser_use failure"

    def test_none_errors(self):
        envelope = classify_browser_use_failure([None, None])
        assert envelope.code == FailureCode.navigation_loop


# ---------------------------------------------------------------------------
# Failure envelope serialization
# ---------------------------------------------------------------------------


class TestFailureEnvelopeSerialization:
    def test_to_dict_has_expected_keys(self):
        envelope = classify_browser_use_failure(["Element not found on page"])
        d = envelope.to_dict()
        assert "code" in d
        assert "retriable" in d
        assert "retry_class" in d
        assert "failure_origin" in d
        assert "message" in d
        assert "checkpoint" in d
        # Values are strings, not enums
        assert isinstance(d["code"], str)
        assert isinstance(d["retriable"], bool)
        assert isinstance(d["retry_class"], str)

    def test_raw_reason_preserved_in_dict(self):
        envelope = classify_browser_use_failure(["Weird error: foobar123"])
        d = envelope.to_dict()
        assert "raw_reason" in d
        assert "foobar123" in d["raw_reason"]


# ---------------------------------------------------------------------------
# Result mapping tests
# ---------------------------------------------------------------------------


def _mock_history(
    is_done=True,
    is_successful=True,
    final_result="Task completed",
    errors=None,
    steps=5,
    duration=12.3,
    actions=None,
):
    """Build a mock AgentHistoryList with the given state."""
    history = MagicMock()
    history.is_done.return_value = is_done
    history.is_successful.return_value = is_successful
    history.final_result.return_value = final_result
    history.errors.return_value = errors or [None, None, None]
    history.number_of_steps.return_value = steps
    history.total_duration_seconds.return_value = duration
    history.action_names.return_value = actions or ["navigate", "click", "input"]
    return history


class TestResultMapping:
    def test_success_case(self):
        history = _mock_history(is_successful=True, final_result="Found the article")
        result = _map_history_to_result(history)

        assert result["success"] is True
        assert result["result"] == "Found the article"
        assert result["completed"] == 1
        assert result["total"] == 1
        assert "failure_reason" not in result
        assert "failure_code" not in result

    def test_failure_case(self):
        history = _mock_history(
            is_successful=False,
            final_result=None,
            errors=[None, "Element not found on page", None],
        )
        result = _map_history_to_result(history)

        assert result["success"] is False
        assert result["completed"] == 0
        assert "failure_reason" in result
        assert "failure_code" in result
        assert "failure" in result
        assert isinstance(result["failure"], dict)
        assert result["failure"]["code"] == "ui_not_found"

    def test_none_successful_treated_as_false(self):
        history = _mock_history(is_successful=None, final_result=None)
        result = _map_history_to_result(history)
        assert result["success"] is False

    def test_result_has_callers_expected_keys(self):
        """chat_tools.py reads: success, result, message, failure_reason, error."""
        history = _mock_history(is_successful=True)
        result = _map_history_to_result(history)
        # success and result are always present
        assert "success" in result
        assert "result" in result

    def test_failure_result_has_caller_keys(self):
        history = _mock_history(
            is_successful=False, errors=["timeout after 75 steps"]
        )
        result = _map_history_to_result(history)
        assert "success" in result
        assert "result" in result
        assert "failure_reason" in result
        assert "failure_code" in result
        assert "failure" in result

    def test_exception_mapping(self):
        result = _map_exception_to_result(RuntimeError("Chrome crashed"))
        assert result["success"] is False
        assert "Chrome crashed" in result["error"]
        assert "failure_code" in result
        assert "failure" in result
        assert result["completed"] == 0


# ---------------------------------------------------------------------------
# Agent startup / no-browser tests
# ---------------------------------------------------------------------------


class TestAgentStartupFailure:
    @pytest.mark.asyncio
    async def test_cdp_preflight_failure(self, monkeypatch):
        """When CDP preflight fails, return error without crashing."""
        monkeypatch.setattr(
            "app.services.browser_control.connection.check_chrome_connection",
            AsyncMock(return_value=None),
        )

        agent = BrowserUseAgent(max_steps=10)
        result = await agent.run(task="Go to google.com")

        assert result["success"] is False
        assert "Chrome not connected" in (result.get("error") or result.get("message", ""))

    @pytest.mark.asyncio
    async def test_build_components_failure(self, monkeypatch):
        """When agent component building fails, return error gracefully."""
        monkeypatch.setattr(
            "app.services.browser_control.connection.check_chrome_connection",
            AsyncMock(return_value={"Browser": "Chrome"}),
        )
        monkeypatch.setattr(
            "app.services.browser.config.build_primary_llm",
            MagicMock(side_effect=ValueError("bad key")),
        )

        agent = BrowserUseAgent(max_steps=10)
        result = await agent.run(task="Go to google.com")

        assert result["success"] is False
        assert "bad key" in (result.get("error") or "")


# ---------------------------------------------------------------------------
# Fallback LLM wiring test
# ---------------------------------------------------------------------------


class TestFallbackLLMWiring:
    def test_fallback_passed_when_configured(self):
        from app.services.browser.config import build_primary_llm, build_fallback_llm

        settings = MagicMock()
        settings.browser_model = "google/gemini-3-flash-preview"
        settings.browser_model_fallback = "google/gemini-2.5-flash"
        settings.openrouter_api_key = "test-key"

        primary = build_primary_llm(settings)
        fallback = build_fallback_llm(settings)

        assert primary is not None
        assert fallback is not None
        assert primary.model_name != fallback.model_name

    def test_no_fallback_when_empty(self):
        from app.services.browser.config import build_fallback_llm

        settings = MagicMock()
        settings.browser_model_fallback = ""
        settings.openrouter_api_key = "test-key"

        assert build_fallback_llm(settings) is None


# ---------------------------------------------------------------------------
# Skill injection tests (BAR-004)
# ---------------------------------------------------------------------------


def _make_partitioned(inject=None, available=None, ignored=None):
    """Build a PartitionedSkills with given inject-tier skills."""
    return PartitionedSkills(
        inject=inject or [],
        available=available or [],
        ignored=ignored or [],
        high_threshold=120,
        low_threshold=40,
        agent_type=AgentType.BROWSER,
        inject_token_total=sum(len(s.content) for s in (inject or [])),
    )


def _make_skill(name, description="", content="", score=130, allowed_tools=None):
    """Build a SelectedSkill for testing."""
    return SelectedSkill(
        name=name,
        description=description,
        content=content,
        score=score,
        allowed_tools=allowed_tools,
    )


class TestSkillInjection:
    def test_linkedin_task_selects_skill(self):
        """Formatting includes skill name and content for a LinkedIn skill."""
        skill = _make_skill(
            name="linkedin-apply",
            description="LinkedIn Easy Apply workflows",
            content="## Phase 1: Job Selection\nClick job cards, then Easy Apply.",
            score=150,
        )
        partitioned = _make_partitioned(inject=[skill])

        # Mock skills_manager so metadata lookup works without real skills dir
        mock_manager = MagicMock()
        mock_manager.skills = {}  # No browser metadata for this test

        with patch(
            "app.services.skills_manager.get_skills_manager",
            return_value=mock_manager,
        ):
            result = _format_skill_injection(partitioned)

        assert result is not None
        assert "--- SKILL: linkedin-apply ---" in result
        assert "LinkedIn Easy Apply workflows" in result
        assert "Phase 1: Job Selection" in result

    def test_upwork_task_selects_skill(self):
        """Formatting works for Upwork skill domain."""
        skill = _make_skill(
            name="upwork-proposals",
            description="Upwork proposal submissions",
            content="Navigate to job listing and submit proposal.",
            score=140,
        )
        partitioned = _make_partitioned(inject=[skill])

        mock_manager = MagicMock()
        mock_manager.skills = {}

        with patch(
            "app.services.skills_manager.get_skills_manager",
            return_value=mock_manager,
        ):
            result = _format_skill_injection(partitioned)

        assert result is not None
        assert "--- SKILL: upwork-proposals ---" in result
        assert "proposal" in result.lower()

    def test_no_skill_selected(self):
        """Empty inject tier returns None."""
        partitioned = _make_partitioned(inject=[])
        result = _format_skill_injection(partitioned)
        assert result is None

    def test_explicit_override_combined_with_skill(self):
        """Explicit extend_system_message is combined with auto-selected skill."""
        agent = BrowserUseAgent(
            max_steps=10,
            extend_system_message="Custom override instructions",
        )

        skill = _make_skill(
            name="test-skill",
            description="Test",
            content="Skill body content",
        )
        partitioned = _make_partitioned(inject=[skill])

        mock_manager = MagicMock()
        mock_manager.skills = {}

        with patch(
            "app.services.skills_manager.get_skills_manager",
            return_value=mock_manager,
        ):
            skill_content = _format_skill_injection(partitioned)

        # Simulate the combination logic from run()
        msg_parts = [p for p in [agent.extend_system_message, skill_content] if p]
        effective = "\n\n".join(msg_parts) if msg_parts else None

        assert effective is not None
        assert "Custom override instructions" in effective
        assert "--- SKILL: test-skill ---" in effective
        # Override comes first
        assert effective.index("Custom override") < effective.index("SKILL: test-skill")

    def test_browser_metadata_appended(self):
        """Browser metadata from SkillMetadata.browser appears as hints."""
        skill = _make_skill(
            name="linkedin-apply",
            description="LinkedIn Easy Apply",
            content="Apply to jobs.",
        )
        partitioned = _make_partitioned(inject=[skill])

        mock_metadata = MagicMock()
        mock_metadata.browser = {
            "success_markers": ["Application submitted", "Applied"],
            "failure_markers": ["You've reached the weekly limit"],
            "guardrails": [
                "Do not click Easy Apply badges in job cards",
                "Stop if login wall appears",
            ],
        }

        mock_manager = MagicMock()
        mock_manager.skills = {"linkedin-apply": mock_metadata}

        with patch(
            "app.services.skills_manager.get_skills_manager",
            return_value=mock_manager,
        ):
            result = _format_skill_injection(partitioned)

        assert result is not None
        assert "BROWSER HINTS:" in result
        assert '"Application submitted"' in result
        assert '"Applied"' in result
        assert "weekly limit" in result
        assert "Do not click Easy Apply badges" in result
        assert "Stop if login wall appears" in result

    def test_skill_selection_integration(self):
        """Real skill selection matches a browser skill for a LinkedIn task."""
        partitioned = _select_browser_skills(
            task="apply to jobs on linkedin",
            url="https://linkedin.com",
        )

        # At least one browser skill should match
        assert len(partitioned.inject) > 0, (
            "Expected at least one browser skill to be injected for a LinkedIn task"
        )

        # Verify all injected skills are browser-compatible
        inject_names = [s.name for s in partitioned.inject]
        assert len(inject_names) > 0

    def test_allowed_tools_not_reintroduced(self):
        """allowed_tools from skill metadata must NOT appear in injection output.

        Browser Use manages its own tool set. The injection is guidance only.
        """
        skill = _make_skill(
            name="test-skill",
            description="Test skill",
            content="Do the thing on the page.",
            allowed_tools=["browser_click", "browser_navigate", "browser_type"],
        )
        partitioned = _make_partitioned(inject=[skill])

        mock_manager = MagicMock()
        mock_manager.skills = {}

        with patch(
            "app.services.skills_manager.get_skills_manager",
            return_value=mock_manager,
        ):
            result = _format_skill_injection(partitioned)

        assert result is not None
        # The formatted content must not contain allowed_tools gating
        assert "allowed_tools" not in result.lower()
        # Must not contain tool-name enforcement like "Use browser_click" or "Available tools:"
        assert "available tools:" not in result.lower()


class TestBrowserMetadataFormatting:
    def test_full_metadata(self):
        browser = {
            "success_markers": ["Done", "Complete"],
            "failure_markers": ["Error"],
            "guardrails": ["Do not X", "Always Y"],
        }
        result = _format_browser_metadata(browser)
        assert result is not None
        assert "BROWSER HINTS:" in result
        assert '"Done"' in result
        assert '"Error"' in result
        assert "Do not X; Always Y" in result

    def test_empty_metadata(self):
        result = _format_browser_metadata({})
        assert result is None

    def test_partial_metadata(self):
        browser = {"guardrails": ["Be careful"]}
        result = _format_browser_metadata(browser)
        assert result is not None
        assert "Guardrails: Be careful" in result
        assert "Success markers" not in result
