"""
Tests for the Skills Selector module.

Tests cover:
- Token estimation and truncation
- URL matching (domain, patterns)
- Trigger matching (exact, partial)
- Tag matching
- Skill scoring
- Skill selection with budget management
"""

import json
import logging
import pytest
from unittest.mock import MagicMock, patch

from app.services.skills import (
    SCORING_WEIGHTS,
    DEFAULT_SKILL_TOKEN_BUDGET,
    DEFAULT_SKILL_MAX_CONTEXT,
    AgentType,
    SkillMatch,
    SkillMatchReason,
    SelectedSkill,
    SkillSelectionResult,
    PartitionedSkills,
)
from app.services.skills_selector import (
    estimate_tokens,
    truncate_to_tokens,
    extract_domain,
    matches_domain,
    matches_url_pattern,
    find_trigger_matches,
    find_tag_matches,
    find_force_phrase_matches,
    find_slash_command_matches,
    score_skill,
    select_skills,
    partition_skills,
    execute_partitioned_selection,
)


# ─────────────────────────────────────────────────────────────────────────────
# Token Estimation Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestTokenEstimation:
    """Tests for token estimation."""

    def test_empty_string(self):
        assert estimate_tokens("") == 0

    def test_none_string(self):
        assert estimate_tokens(None) == 0

    def test_short_text(self):
        # 12 chars / 4 = 3 tokens
        assert estimate_tokens("Hello World!") == 3

    def test_longer_text(self):
        # 100 chars / 4 = 25 tokens
        text = "a" * 100
        assert estimate_tokens(text) == 25


class TestTokenTruncation:
    """Tests for token truncation."""

    def test_no_truncation_needed(self):
        text = "Short text"
        result, truncated = truncate_to_tokens(text, 1000)
        assert result == text
        assert truncated is False

    def test_truncation_at_paragraph(self):
        text = (
            "Para one with more text here.\n\nPara two with more text.\n\nPara three."
        )
        # 5 tokens = 20 chars, should trigger truncation
        result, truncated = truncate_to_tokens(text, 5)
        assert truncated is True
        # Result should be shorter than original
        assert len(result) < len(text)

    def test_empty_text(self):
        result, truncated = truncate_to_tokens("", 100)
        assert result == ""
        assert truncated is False


# ─────────────────────────────────────────────────────────────────────────────
# URL Matching Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestExtractDomain:
    """Tests for domain extraction."""

    def test_simple_url(self):
        assert extract_domain("https://example.com/path") == "example.com"

    def test_www_url(self):
        assert extract_domain("https://www.example.com/path") == "www.example.com"

    def test_subdomain(self):
        assert extract_domain("https://sub.example.com") == "sub.example.com"

    def test_no_scheme(self):
        assert extract_domain("example.com/path") == "example.com"

    def test_empty_url(self):
        assert extract_domain("") is None

    def test_none_url(self):
        assert extract_domain(None) is None


class TestMatchesDomain:
    """Tests for domain matching."""

    def test_exact_match(self):
        assert (
            matches_domain("https://linkedin.com/jobs", ["linkedin.com"])
            == "linkedin.com"
        )

    def test_www_match(self):
        assert (
            matches_domain("https://www.linkedin.com/jobs", ["linkedin.com"])
            == "linkedin.com"
        )

    def test_subdomain_match(self):
        assert (
            matches_domain("https://jobs.linkedin.com/search", ["linkedin.com"])
            == "linkedin.com"
        )

    def test_no_match(self):
        assert matches_domain("https://google.com", ["linkedin.com"]) is None

    def test_empty_domains(self):
        assert matches_domain("https://example.com", []) is None

    def test_empty_url(self):
        assert matches_domain("", ["example.com"]) is None


class TestMatchesUrlPattern:
    """Tests for URL pattern matching."""

    def test_exact_path(self):
        assert matches_url_pattern("https://example.com/jobs", ["/jobs"]) == "/jobs"

    def test_wildcard_single(self):
        # * matches anything except /
        assert (
            matches_url_pattern("https://example.com/jobs/123", ["/jobs/*"])
            == "/jobs/*"
        )

    def test_wildcard_double(self):
        # ** matches anything including /
        assert (
            matches_url_pattern("https://example.com/jobs/a/b/c", ["/jobs/**"])
            == "/jobs/**"
        )

    def test_no_match(self):
        assert matches_url_pattern("https://example.com/other", ["/jobs/*"]) is None

    def test_question_mark(self):
        assert matches_url_pattern("https://example.com/job1", ["/job?"]) == "/job?"

    def test_empty_patterns(self):
        assert matches_url_pattern("https://example.com/jobs", []) is None


# ─────────────────────────────────────────────────────────────────────────────
# Trigger Matching Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestFindTriggerMatches:
    """Tests for trigger phrase matching."""

    def test_exact_match(self):
        matches = find_trigger_matches("I want to search for jobs", ["search for jobs"])
        assert len(matches) == 1
        assert matches[0] == ("search for jobs", True)

    def test_partial_match(self):
        # Test partial matching with clear word overlap
        # Trigger "search for jobs" (3 words: search, for, jobs)
        # Task "search listings jobs" (3 words: search, listings, jobs)
        # 2 of 3 trigger words match = 66% > 60% threshold
        matches = find_trigger_matches("search listings jobs", ["search for jobs"])
        assert len(matches) == 1
        assert matches[0][1] is False  # Partial match (not exact)

    def test_no_match(self):
        matches = find_trigger_matches("buy groceries", ["search for jobs"])
        assert len(matches) == 0

    def test_case_insensitive(self):
        matches = find_trigger_matches("SEARCH FOR JOBS", ["search for jobs"])
        assert len(matches) == 1
        assert matches[0][1] is True

    def test_empty_task(self):
        matches = find_trigger_matches("", ["search for jobs"])
        assert len(matches) == 0

    def test_empty_triggers(self):
        matches = find_trigger_matches("search for jobs", [])
        assert len(matches) == 0

    def test_multiple_matches(self):
        matches = find_trigger_matches(
            "apply to jobs on linkedin",
            ["apply to jobs", "linkedin jobs", "job application"],
        )
        assert len(matches) >= 1


class TestExplicitInjectionMatches:
    """Tests for force phrase and slash alias matching."""

    def test_force_phrase_match(self):
        matches = find_force_phrase_matches(
            "Please use the marketing audit mode for this site",
            ["marketing audit mode"],
        )
        assert matches == ["marketing audit mode"]

    def test_slash_alias_match(self):
        matches = find_slash_command_matches(
            "/marketing-audit review lightexports.com",
            ["marketing-audit", "other"],
        )
        assert matches == ["marketing-audit"]


# ─────────────────────────────────────────────────────────────────────────────
# Tag Matching Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestFindTagMatches:
    """Tests for tag matching."""

    def test_simple_match(self):
        matches = find_tag_matches("search for jobs", ["job-search"])
        assert "job-search" in matches

    def test_hyphenated_tag(self):
        matches = find_tag_matches("apply to linkedin", ["linkedin", "job-search"])
        assert "linkedin" in matches

    def test_no_match(self):
        matches = find_tag_matches("buy groceries", ["job-search", "linkedin"])
        assert len(matches) == 0

    def test_empty_task(self):
        matches = find_tag_matches("", ["job-search"])
        assert len(matches) == 0

    def test_empty_tags(self):
        matches = find_tag_matches("search for jobs", [])
        assert len(matches) == 0


# ─────────────────────────────────────────────────────────────────────────────
# Skill Scoring Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestScoreSkill:
    """Tests for skill scoring."""

    @pytest.fixture
    def mock_skill(self):
        """Create a mock SkillMetadata."""
        skill = MagicMock()
        skill.name = "linkedin-jobs"
        skill.agent_types = ["browser"]
        skill.triggers = ["search for jobs", "find jobs"]
        skill.domains = ["linkedin.com"]
        skill.url_patterns = ["/jobs/*"]
        skill.tags = ["job-search", "linkedin"]
        skill.max_context_tokens = 1500
        skill.allowed_tools = ["browser_click"]
        return skill

    def test_score_with_trigger_match(self, mock_skill):
        match = score_skill(
            mock_skill, task="search for jobs", url=None, agent_type=AgentType.BROWSER
        )
        assert match.score >= SCORING_WEIGHTS["trigger_exact"]
        assert any(r.kind == "trigger_exact" for r in match.reasons)

    def test_score_with_domain_match(self, mock_skill):
        match = score_skill(
            mock_skill,
            task="do something",
            url="https://linkedin.com/jobs",
            agent_type=AgentType.BROWSER,
        )
        assert match.score >= SCORING_WEIGHTS["domain_match"]
        assert any(r.kind == "domain_match" for r in match.reasons)

    def test_score_with_url_pattern_match(self, mock_skill):
        match = score_skill(
            mock_skill,
            task="do something",
            url="https://linkedin.com/jobs/123",
            agent_type=AgentType.BROWSER,
        )
        assert any(r.kind == "url_pattern" for r in match.reasons)

    def test_score_with_tag_match(self, mock_skill):
        match = score_skill(
            mock_skill, task="linkedin task", url=None, agent_type=AgentType.BROWSER
        )
        assert any(r.kind == "tag_match" for r in match.reasons)

    def test_agent_type_mismatch(self, mock_skill):
        match = score_skill(
            mock_skill,
            task="search for jobs",
            url=None,
            agent_type=AgentType.COORDINATOR,  # Skill is for browser only
        )
        assert match.score == 0
        assert any(r.kind == "agent_type_mismatch" for r in match.reasons)

    def test_combined_score(self, mock_skill):
        match = score_skill(
            mock_skill,
            task="search for jobs on linkedin",
            url="https://linkedin.com/jobs/search",
            agent_type=AgentType.BROWSER,
        )
        # Should have multiple matches
        assert match.score > SCORING_WEIGHTS["trigger_exact"]
        assert len(match.reasons) > 1

    def test_force_phrase_adds_explicit_reason(self, mock_skill):
        mock_skill.force_inject_phrases = ["use linkedin closer"]
        mock_skill.slash_commands = None

        match = score_skill(
            mock_skill,
            task="Please use linkedin closer for this one",
            url=None,
            agent_type=AgentType.BROWSER,
        )

        assert any(r.kind == "force_phrase" for r in match.reasons)
        assert match.score >= 1000

    def test_slash_alias_adds_explicit_reason(self, mock_skill):
        mock_skill.force_inject_phrases = None
        mock_skill.slash_commands = ["linkedin-jobs"]

        match = score_skill(
            mock_skill,
            task="/linkedin-jobs help me apply",
            url=None,
            agent_type=AgentType.BROWSER,
        )

        assert any(r.kind == "slash_alias" for r in match.reasons)
        assert match.score >= 1000

    def test_explicit_override_survives_agent_type_mismatch(self, mock_skill):
        mock_skill.force_inject_phrases = None
        mock_skill.slash_commands = ["linkedin-jobs"]

        match = score_skill(
            mock_skill,
            task="/linkedin-jobs help me apply",
            url=None,
            agent_type=AgentType.COORDINATOR,
        )

        assert any(r.kind == "agent_type_mismatch" for r in match.reasons)
        assert any(r.kind == "slash_alias" for r in match.reasons)
        assert match.score >= 1000


# ─────────────────────────────────────────────────────────────────────────────
# Skill Selection Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestSelectSkills:
    """Tests for skill selection."""

    @pytest.fixture
    def mock_skills_manager(self):
        """Create a mock SkillsManager."""
        manager = MagicMock()

        # Create mock skill metadata
        skill1 = MagicMock()
        skill1.name = "linkedin-jobs"
        skill1.description = "LinkedIn job search"
        skill1.agent_types = ["browser"]
        skill1.triggers = ["search for jobs"]
        skill1.domains = ["linkedin.com"]
        skill1.url_patterns = ["/jobs/*"]
        skill1.tags = ["job-search"]
        skill1.max_context_tokens = 1500
        skill1.allowed_tools = ["browser_click"]

        skill2 = MagicMock()
        skill2.name = "generic-skill"
        skill2.description = "Generic skill"
        skill2.agent_types = None  # Available to all
        skill2.triggers = None
        skill2.domains = None
        skill2.url_patterns = None
        skill2.tags = None
        skill2.max_context_tokens = None
        skill2.allowed_tools = None

        manager.skills = {
            "linkedin-jobs": skill1,
            "generic-skill": skill2,
        }
        manager.list_skills_for_agent.return_value = [skill1, skill2]
        manager.get_skill_with_content.return_value = {
            "name": "linkedin-jobs",
            "description": "LinkedIn job search",
            "content": "# LinkedIn Jobs Skill\n\nInstructions here...",
        }

        return manager

    def test_select_with_matching_skill(self, mock_skills_manager):
        with patch(
            "app.services.skills_selector.get_skills_manager",
            return_value=mock_skills_manager,
        ):
            result = select_skills(
                task="search for jobs",
                url="https://linkedin.com/jobs",
                agent_type=AgentType.BROWSER,
                budget_tokens=2000,
                include_content=True,
            )

        assert result.has_skills
        assert len(result.selected) >= 1
        assert result.selected[0].name == "linkedin-jobs"

    def test_select_respects_budget(self, mock_skills_manager):
        with patch(
            "app.services.skills_selector.get_skills_manager",
            return_value=mock_skills_manager,
        ):
            result = select_skills(
                task="search for jobs",
                url=None,
                agent_type=AgentType.BROWSER,
                budget_tokens=10,  # Very small budget
                include_content=True,
            )

        # Should still work but may truncate
        assert result.budget_tokens == 10

    def test_select_returns_candidates(self, mock_skills_manager):
        with patch(
            "app.services.skills_selector.get_skills_manager",
            return_value=mock_skills_manager,
        ):
            result = select_skills(
                task="random task",
                url=None,
                agent_type=AgentType.BROWSER,
                include_zero_score=True,
            )

        # Should have candidates even if no skills selected
        assert len(result.candidates) >= 1


class TestPartitionSkills:
    """Tests for explicit injection partitioning behavior."""

    def test_available_only_slash_alias_still_injects(self):
        candidate = SkillMatch(
            name="marketing-audit",
            score=1000,
            reasons=[
                SkillMatchReason(
                    kind="slash_alias",
                    weight=1000,
                    detail="Slash alias: '/marketing-audit'",
                )
            ],
            max_context_tokens=1500,
        )
        setattr(candidate, "_available_only", True)
        setattr(candidate, "_force_inject", False)
        setattr(candidate, "_description", "Marketing audit skill")
        setattr(candidate, "_matched_force_phrase", False)
        setattr(candidate, "_matched_slash_alias", True)

        manager = MagicMock()
        manager.get_skill_with_content.return_value = {
            "name": "marketing-audit",
            "description": "Marketing audit skill",
            "content": "# Marketing Audit\n\nDo the audit.",
        }

        partitioned = partition_skills(
            [candidate],
            agent_type=AgentType.COORDINATOR,
            budget_tokens=2000,
            skills_manager=manager,
        )

        assert partitioned.inject_names == ["marketing-audit"]


# ─────────────────────────────────────────────────────────────────────────────
# Integration Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestAgentType:
    """Tests for AgentType enum."""

    def test_from_string_valid(self):
        assert AgentType.from_string("browser") == AgentType.BROWSER
        assert AgentType.from_string("BROWSER") == AgentType.BROWSER
        assert AgentType.from_string("coordinator") == AgentType.COORDINATOR

    def test_from_string_invalid(self):
        assert AgentType.from_string("invalid") is None
        assert AgentType.from_string("") is None


# ─────────────────────────────────────────────────────────────────────────────
# Browser Skill Selection Tests (T02-T05)
# ─────────────────────────────────────────────────────────────────────────────


class TestBrowserSkillSelection:
    """Tests for browser skill selection with real (migrated) skills."""

    def test_linkedin_selects_linkedin_skill(self):
        """LinkedIn tasks select at least one linkedin-* skill."""
        r = select_skills(
            task="apply to linkedin jobs",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            include_content=False,
        )
        names = [s.name for s in r.selected]
        assert any("linkedin" in n for n in names), f"No linkedin skill: {names}"

    def test_indeed_selects_job_boards(self):
        """Indeed tasks select job-boards skill."""
        r = select_skills(
            task="search jobs on indeed",
            url="https://indeed.com/jobs/",
            agent_type=AgentType.BROWSER,
            include_content=False,
        )
        names = [s.name for s in r.selected]
        assert "job-boards" in names, f"job-boards not selected: {names}"

    def test_no_match_no_exception(self):
        """Tasks with no skill match return empty selection, no error."""
        r = select_skills(
            task="random unrelated task xyz",
            agent_type=AgentType.BROWSER,
            include_content=False,
        )
        # May be empty or low-score; either is acceptable
        # Assert no exception was raised (implicit)
        assert isinstance(r, SkillSelectionResult)

    def test_token_budget_respected(self):
        """Selection stays within configured token budget."""
        r = select_skills(
            task="apply for job",
            agent_type=AgentType.BROWSER,
            budget_tokens=3000,
            include_content=True,
        )
        total = sum(s.token_estimate for s in r.selected)
        assert total <= 3000, f"Token budget exceeded: {total} > 3000"

    def test_v2_selection_returns_content(self):
        """V2 selection returns non-empty content for matching tasks."""
        r = select_skills(
            task="apply for job on indeed",
            url="https://indeed.com",
            agent_type=AgentType.BROWSER,
            include_content=True,
        )
        if r.has_skills:
            assert all(s.content for s in r.selected), (
                "Selected skill has empty content"
            )


class TestRegistryRuntimeFlag:
    """Verify registry reads enable_skills_v2 at call time, not import time."""

    def test_registry_reads_flag_at_call_time(self):
        """registry.load_skill() checks settings at call time, not import time."""
        from app.services.browser_control.skills.registry import SkillRegistry

        registry = SkillRegistry()
        # Patching settings at call time should be respected
        with patch(
            "app.services.browser_control.skills.registry.settings"
        ) as mock_settings:
            mock_settings.enable_unified_skill_runtime = False
            mock_settings.enable_skills_v2 = True
            # The V2 branch will try to import get_skills_manager -- we mock it
            with patch("app.services.skills_manager.get_skills_manager") as mock_mgr:
                mock_mgr.return_value.skills = {"test-skill": MagicMock()}
                mock_mgr.return_value.get_skill_content.return_value = "V2 content"
                result = registry.load_skill("test-skill")
                # V2 path was actually used and returned its content
                mock_mgr.assert_called_once()
                assert result == "V2 content"

    def test_registry_does_not_load_non_browser_canonical_skill(self):
        """Non-browser canonical skills are blocked even if V2 is enabled."""
        from app.services.browser_control.skills.registry import SkillRegistry

        registry = SkillRegistry()
        coordinator_only_entry = {
            "name": "coord-only-skill",
            "source_type": "static",
            "agent_types": ["coordinator"],
            "source_path": "skills/coord-only-skill",
        }

        with patch(
            "app.services.browser_control.skills.registry.settings"
        ) as mock_settings:
            mock_settings.enable_unified_skill_runtime = True
            mock_settings.enable_skills_v2 = True

            with (
                patch(
                    "app.services.skill_inventory.get_canonical_skill",
                    return_value=coordinator_only_entry,
                ),
                patch("app.services.skills_manager.get_skills_manager") as mock_mgr,
            ):
                mock_mgr.return_value.skills = {"coord-only-skill": MagicMock()}
                mock_mgr.return_value.get_skill_content.return_value = "should-not-load"

                result = registry.load_skill("coord-only-skill")

                assert result is None
                mock_mgr.assert_not_called()


class TestV2FailureDegradation:
    """Verify V2 selection failure degrades gracefully."""

    def test_initialize_for_task_catches_exception(self):
        """V2 selection failure returns empty string, no exception."""
        from app.services.browser_control.agent import BrowserAgent

        agent = BrowserAgent.__new__(BrowserAgent)
        agent._current_skill_selection = None
        agent._last_domain = None
        agent._consecutive_failures = 0

        with patch.object(
            agent, "_select_skills_for_task", side_effect=RuntimeError("boom")
        ):
            with patch("app.services.browser_control.agent.settings") as mock_settings:
                mock_settings.enable_skills_v2 = True
                result = agent.initialize_for_task("apply for job")
                assert result == ""


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-002: Shared Partitioned Selection Tests
# ─────────────────────────────────────────────────────────────────────────────


class TestExecutePartitionedSelection:
    """Tests for the shared execute_partitioned_selection() helper."""

    def test_returns_partitioned_skills(self):
        """Result is a PartitionedSkills instance."""
        result = execute_partitioned_selection(
            task="apply for jobs on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
        )
        assert isinstance(result, PartitionedSkills)

    def test_same_inputs_same_output(self):
        """Identical inputs produce identical inject_names ordering."""
        kwargs = dict(
            task="apply for jobs on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            budget_tokens=2000,
        )
        r1 = execute_partitioned_selection(**kwargs)
        r2 = execute_partitioned_selection(**kwargs)
        assert r1.inject_names == r2.inject_names

    def test_different_inputs_different_output(self):
        """Different task text can produce different results."""
        r1 = execute_partitioned_selection(
            task="apply for jobs on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
        )
        r2 = execute_partitioned_selection(
            task="random unrelated task xyz",
            agent_type=AgentType.BROWSER,
        )
        # At least one should differ (linkedin task matches linkedin skills)
        assert (
            r1.inject_names != r2.inject_names
            or r1.inject_names == r2.inject_names == []
        )

    def test_runtime_does_not_affect_ordering(self):
        """Same inputs with different runtime produce same inject_names."""
        kwargs = dict(
            task="apply for jobs on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            budget_tokens=2000,
        )
        r_coord = execute_partitioned_selection(**kwargs, runtime="coordinator")
        r_browser = execute_partitioned_selection(**kwargs, runtime="browser")
        assert r_coord.inject_names == r_browser.inject_names

    def test_telemetry_emitted(self, caplog):
        """Telemetry log contains required fields."""
        with caplog.at_level(logging.INFO, logger="app.services.skills_selector"):
            execute_partitioned_selection(
                task="apply for jobs on linkedin",
                url="https://linkedin.com/jobs/",
                agent_type=AgentType.BROWSER,
                runtime="browser",
            )

        # Find the skills.selection.executed log line
        executed_logs = [
            r for r in caplog.records if "skills.selection.executed" in r.getMessage()
        ]
        assert len(executed_logs) >= 1, "No skills.selection.executed log found"

        # Parse the JSON payload
        msg = executed_logs[0].getMessage()
        json_str = msg.split("[SKILLS_SELECTION] ", 1)[1]
        payload = json.loads(json_str)

        assert payload["event"] == "skills.selection.executed"
        assert payload["runtime"] == "browser"
        assert "task_hash" in payload
        assert "selected_names" in payload
        assert "inject_token_total" in payload
        assert "threshold_high" in payload
        assert "threshold_low" in payload

    def test_deterministic_task_hash_and_selection_id(self, caplog):
        """Repeated identical calls produce identical task_hash and selection_id."""
        kwargs = dict(
            task="apply for jobs on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            budget_tokens=2000,
            runtime="browser",
        )

        with caplog.at_level(logging.DEBUG, logger="app.services.skills_selector"):
            execute_partitioned_selection(**kwargs)
            execute_partitioned_selection(**kwargs)

        trace_logs = [
            r for r in caplog.records if "skills.selection.trace" in r.getMessage()
        ]
        assert len(trace_logs) >= 2, "Expected 2 trace logs"

        payloads = []
        for record in trace_logs:
            msg = record.getMessage()
            payloads.append(json.loads(msg.split("[SKILLS_SELECTION] ", 1)[1]))

        assert payloads[0]["task_hash"] == payloads[1]["task_hash"], (
            "task_hash not stable"
        )
        assert payloads[0]["selection_id"] == payloads[1]["selection_id"], (
            "selection_id not stable"
        )


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-003: Policy Enforcement Tests
# ─────────────────────────────────────────────────────────────────────────────

from app.services.skills.policy import (
    ActiveCapability,
    ActiveCapabilities,
    build_active_skill_capabilities,
    evaluate_tool_policy,
    log_policy_violation,
    EXEMPT_TOOLS,
)


class TestBuildActiveSkillCapabilities:
    """Tests for build_active_skill_capabilities."""

    def test_no_skills_returns_unrestricted(self):
        caps = build_active_skill_capabilities()
        assert caps.unrestricted is True
        assert caps.effective_allowed_tools == []

    def test_empty_lists_returns_unrestricted(self):
        caps = build_active_skill_capabilities(inject_skills=[], read_skills_meta=[])
        assert caps.unrestricted is True

    def test_skills_without_allowed_tools_returns_unrestricted(self):
        """Skills with no allowed_tools should not restrict anything."""
        caps = build_active_skill_capabilities(
            inject_skills=[SelectedSkill(name="test", score=100)],
        )
        assert caps.unrestricted is True

    def test_skills_with_empty_allowed_tools_returns_unrestricted(self):
        caps = build_active_skill_capabilities(
            inject_skills=[SelectedSkill(name="test", score=100, allowed_tools=[])],
        )
        assert caps.unrestricted is True

    def test_single_skill_with_allowed_tools(self):
        caps = build_active_skill_capabilities(
            inject_skills=[
                SelectedSkill(
                    name="linkedin-jobs",
                    score=200,
                    allowed_tools=["browser_click", "browser_type"],
                ),
            ],
        )
        assert caps.unrestricted is False
        assert caps.effective_allowed_tools == ["browser_click", "browser_type"]
        assert caps.first_skill_name == "linkedin-jobs"

    def test_multiple_skills_union_of_tools(self):
        caps = build_active_skill_capabilities(
            inject_skills=[
                SelectedSkill(
                    name="skill-b",
                    score=200,
                    allowed_tools=["browser_click", "browser_type"],
                ),
                SelectedSkill(
                    name="skill-a",
                    score=150,
                    allowed_tools=["browser_navigate", "browser_click"],
                ),
            ],
        )
        assert caps.unrestricted is False
        # Union, sorted
        assert caps.effective_allowed_tools == [
            "browser_click",
            "browser_navigate",
            "browser_type",
        ]
        # First skill name is deterministic (sorted)
        assert caps.first_skill_name == "skill-a"

    def test_dict_based_skills(self):
        """build_active_skill_capabilities should work with dicts too."""
        caps = build_active_skill_capabilities(
            inject_skills=[
                {"name": "my-skill", "allowed_tools": ["browser_click"]},
            ],
        )
        assert caps.unrestricted is False
        assert caps.effective_allowed_tools == ["browser_click"]
        assert caps.first_skill_name == "my-skill"

    def test_read_skills_meta(self):
        caps = build_active_skill_capabilities(
            read_skills_meta=[
                {"name": "read-skill", "allowed_tools": ["web_search"]},
            ],
        )
        assert caps.unrestricted is False
        assert caps.effective_allowed_tools == ["web_search"]


class TestEvaluateToolPolicy:
    """Tests for evaluate_tool_policy."""

    def _make_caps(self, tools, skill_name="test-skill"):
        return ActiveCapabilities(
            capabilities=[ActiveCapability(skill_name=skill_name, allowed_tools=tools)]
        )

    def test_unrestricted_allows_everything(self):
        caps = ActiveCapabilities(unrestricted=True)
        result = evaluate_tool_policy("any_tool", "enforce", caps)
        assert result["blocked"] is False
        assert result["risk_class"] == "low"
        assert result["reason"] == ""

    def test_allowed_tool_passes(self):
        caps = self._make_caps(["browser_click", "browser_type"])
        result = evaluate_tool_policy("browser_click", "enforce", caps)
        assert result["blocked"] is False
        assert result["risk_class"] == "low"

    def test_monitor_violation_not_blocked(self):
        caps = self._make_caps(["browser_click"])
        result = evaluate_tool_policy("browser_navigate", "monitor", caps)
        assert result["blocked"] is False
        assert result["risk_class"] == "medium"
        assert result["reason"] == "tool_not_allowed"
        assert result["tool_name"] == "browser_navigate"
        assert result["skill_name"] == "test-skill"
        assert result["mode"] == "monitor"
        assert result["policy_mode"] == "monitor"
        assert result["allowed_tools"] == ["browser_click"]

    def test_enforce_violation_blocked(self):
        caps = self._make_caps(["browser_click"])
        result = evaluate_tool_policy("browser_navigate", "enforce", caps)
        assert result["blocked"] is True
        assert result["risk_class"] == "high"
        assert result["reason"] == "tool_not_allowed"
        assert result["mode"] == "enforce"
        assert result["policy_mode"] == "enforce"

    def test_read_skill_always_exempt(self):
        caps = self._make_caps(["browser_click"])
        result = evaluate_tool_policy("read_skill", "enforce", caps)
        assert result["blocked"] is False
        assert result["risk_class"] == "low"

    def test_override_bypasses_policy(self):
        caps = self._make_caps(["browser_click"])
        result = evaluate_tool_policy(
            "browser_navigate", "enforce", caps, override=True
        )
        assert result["blocked"] is False
        assert result["risk_class"] == "low"

    def test_deterministic_union_across_skills(self):
        caps = ActiveCapabilities(
            capabilities=[
                ActiveCapability(
                    skill_name="b-skill", allowed_tools=["tool_z", "tool_a"]
                ),
                ActiveCapability(
                    skill_name="a-skill", allowed_tools=["tool_m", "tool_a"]
                ),
            ]
        )
        result = evaluate_tool_policy("tool_x", "enforce", caps)
        assert result["blocked"] is True
        # Union is sorted
        assert result["allowed_tools"] == ["tool_a", "tool_m", "tool_z"]
        # First skill name is deterministic (sorted)
        assert result["skill_name"] == "a-skill"

    def test_risk_governor_fields_present(self):
        caps = self._make_caps(["browser_click"])
        result = evaluate_tool_policy("bad_tool", "enforce", caps)
        # All required risk-governor fields
        assert "risk_class" in result
        assert "policy_mode" in result
        assert "blocked" in result
        assert "reason" in result
        assert result["risk_class"] == "high"
        assert result["policy_mode"] == "enforce"
        assert result["blocked"] is True
        assert result["reason"] == "tool_not_allowed"


class TestLogPolicyViolation:
    """Tests for log_policy_violation telemetry."""

    def test_logs_violation_event(self, caplog):
        payload = {
            "tool_name": "browser_navigate",
            "skill_name": "test-skill",
            "mode": "monitor",
            "blocked": False,
            "allowed_tools": ["browser_click"],
            "risk_class": "medium",
            "policy_mode": "monitor",
            "reason": "tool_not_allowed",
        }
        with caplog.at_level(logging.WARNING):
            log_policy_violation(payload, runtime="coordinator", user_id="user-1")

        assert len(caplog.records) >= 1
        log_msg = caplog.records[-1].getMessage()
        assert "skills.tool_policy_violation" in log_msg
        assert "browser_navigate" in log_msg
        assert "coordinator" in log_msg

    def test_logs_without_optional_context(self, caplog):
        payload = {
            "tool_name": "tool_x",
            "skill_name": "s",
            "mode": "enforce",
            "blocked": True,
            "allowed_tools": [],
            "risk_class": "high",
            "policy_mode": "enforce",
            "reason": "tool_not_allowed",
        }
        with caplog.at_level(logging.WARNING):
            log_policy_violation(payload)

        log_msg = caplog.records[-1].getMessage()
        assert "skills.tool_policy_violation" in log_msg
        # runtime should not appear when empty
        import json as _json

        parsed = _json.loads(log_msg.split("[SKILLS_POLICY] ", 1)[1])
        assert "runtime" not in parsed
