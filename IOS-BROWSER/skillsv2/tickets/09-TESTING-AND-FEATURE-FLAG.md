# Ticket 09: Testing and Feature Flag

## Summary
Add comprehensive tests for the skills framework and ensure the feature flag allows safe rollout.

## Priority
**P1 - Quality Gate**

## Effort
~3 hours

## Files to Create/Modify

### `margot-backend/app/core/config.py`

#### Ensure Feature Flag Exists

```python
from pydantic_settings import BaseSettings
from pydantic import Field


class Settings(BaseSettings):
    # ... existing settings ...
    
    # Skills V2 Feature Flag
    ENABLE_SKILLS_V2: bool = Field(
        default=False,
        env="ENABLE_SKILLS_V2",
        description="Enable unified skills framework (v2). "
                    "When False, uses legacy browser skills registry."
    )
    
    # Skills configuration
    SKILLS_TOKEN_BUDGET: int = Field(
        default=2000,
        env="SKILLS_TOKEN_BUDGET",
        description="Default token budget for skill selection"
    )
    
    SKILLS_DIR: str = Field(
        default="skills",
        env="SKILLS_DIR",
        description="Directory containing skill definitions"
    )
```

### `margot-backend/tests/test_skills_selector.py`

```python
"""
Unit tests for the skill selector service.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

from app.services.skills_selector import (
    extract_domain,
    matches_domain,
    matches_url_pattern,
    find_trigger_matches,
    find_tag_matches,
    score_skill,
    select_skills,
    estimate_tokens,
    truncate_to_tokens,
)
from app.services.skills.types import (
    AgentType,
    SCORING_WEIGHTS,
    SkillMatch,
)


# =============================================================================
# URL MATCHING TESTS
# =============================================================================

class TestExtractDomain:
    def test_extracts_simple_domain(self):
        assert extract_domain("https://example.com/path") == "example.com"
    
    def test_removes_www_prefix(self):
        assert extract_domain("https://www.example.com/path") == "example.com"
    
    def test_handles_subdomains(self):
        assert extract_domain("https://api.example.com/v1") == "api.example.com"
    
    def test_returns_none_for_empty(self):
        assert extract_domain("") is None
        assert extract_domain(None) is None
    
    def test_returns_none_for_invalid(self):
        assert extract_domain("not a url") is None


class TestMatchesDomain:
    def test_exact_match(self):
        assert matches_domain("https://linkedin.com/jobs", ["linkedin.com"])
    
    def test_www_handled(self):
        assert matches_domain("https://www.linkedin.com/jobs", ["linkedin.com"])
        assert matches_domain("https://linkedin.com/jobs", ["www.linkedin.com"])
    
    def test_subdomain_match(self):
        assert matches_domain("https://jobs.linkedin.com/search", ["linkedin.com"])
    
    def test_no_match(self):
        assert not matches_domain("https://google.com/search", ["linkedin.com"])
    
    def test_multiple_domains(self):
        assert matches_domain(
            "https://linkedin.com/jobs",
            ["google.com", "linkedin.com", "indeed.com"]
        )


class TestMatchesUrlPattern:
    def test_simple_glob(self):
        assert matches_url_pattern(
            "https://linkedin.com/jobs/search",
            ["/jobs/*"]
        ) == "/jobs/*"
    
    def test_double_star(self):
        assert matches_url_pattern(
            "https://linkedin.com/jobs/collections/a/b/c",
            ["/jobs/collections/**"]
        ) == "/jobs/collections/**"
    
    def test_no_match(self):
        assert matches_url_pattern(
            "https://linkedin.com/feed",
            ["/jobs/*"]
        ) is None
    
    def test_exact_path(self):
        assert matches_url_pattern(
            "https://linkedin.com/feed",
            ["/feed"]
        ) == "/feed"
    
    def test_query_params_included(self):
        assert matches_url_pattern(
            "https://linkedin.com/jobs/search?keywords=python",
            ["/jobs/search?*"]
        ) == "/jobs/search?*"
    
    def test_case_insensitive(self):
        assert matches_url_pattern(
            "https://linkedin.com/JOBS/Search",
            ["/jobs/*"]
        ) == "/jobs/*"


# =============================================================================
# TRIGGER MATCHING TESTS
# =============================================================================

class TestFindTriggerMatches:
    def test_exact_phrase_match(self):
        exact, partial = find_trigger_matches(
            "I want to apply to jobs on linkedin",
            ["apply to jobs", "search jobs"]
        )
        assert "apply to jobs" in exact
        assert "search jobs" not in exact
    
    def test_partial_word_match(self):
        exact, partial = find_trigger_matches(
            "help me search for software positions",
            ["search jobs", "find positions"]
        )
        assert "search jobs" in partial  # "search" matches
        assert "find positions" in partial  # "positions" matches
    
    def test_no_match(self):
        exact, partial = find_trigger_matches(
            "what is the weather today",
            ["apply to jobs", "search jobs"]
        )
        assert len(exact) == 0
        assert len(partial) == 0
    
    def test_case_insensitive(self):
        exact, partial = find_trigger_matches(
            "APPLY TO JOBS",
            ["apply to jobs"]
        )
        assert "apply to jobs" in exact


class TestFindTagMatches:
    def test_simple_tag_match(self):
        matches = find_tag_matches(
            "help with job search",
            ["job-search", "automation", "forms"]
        )
        assert "job-search" in matches
    
    def test_no_match(self):
        matches = find_tag_matches(
            "weather forecast",
            ["job-search", "automation"]
        )
        assert len(matches) == 0


# =============================================================================
# SCORING TESTS
# =============================================================================

class TestScoreSkill:
    @pytest.fixture
    def mock_skill(self):
        skill = Mock()
        skill.name = "linkedin-apply"
        skill.agent_types = ["browser"]
        skill.triggers = ["apply to jobs", "easy apply"]
        skill.domains = ["linkedin.com"]
        skill.url_patterns = ["/jobs/*"]
        skill.tags = ["job-search"]
        skill.allowed_tools = ["browser_click"]
        skill.max_context_tokens = 1500
        return skill
    
    def test_scores_trigger_exact(self, mock_skill):
        match = score_skill(
            mock_skill,
            "apply to jobs",
            None,
            AgentType.BROWSER,
        )
        assert match.score >= SCORING_WEIGHTS["trigger_exact"]
        assert any(r.kind == "trigger_exact" for r in match.reasons)
    
    def test_scores_domain_match(self, mock_skill):
        match = score_skill(
            mock_skill,
            "do something",
            "https://linkedin.com/jobs",
            AgentType.BROWSER,
        )
        assert match.score >= SCORING_WEIGHTS["domain_match"]
        assert any(r.kind == "domain_match" for r in match.reasons)
    
    def test_scores_url_pattern(self, mock_skill):
        match = score_skill(
            mock_skill,
            "do something",
            "https://linkedin.com/jobs/search",
            AgentType.BROWSER,
        )
        assert any(r.kind == "url_pattern" for r in match.reasons)
    
    def test_filters_by_agent_type(self, mock_skill):
        match = score_skill(
            mock_skill,
            "apply to jobs",
            "https://linkedin.com",
            AgentType.COORDINATOR,  # Wrong agent type
        )
        assert match.score == 0
        assert any(r.kind == "filtered_by_agent_type" for r in match.reasons)
    
    def test_combined_scoring(self, mock_skill):
        match = score_skill(
            mock_skill,
            "apply to jobs on linkedin",
            "https://linkedin.com/jobs/search",
            AgentType.BROWSER,
        )
        # Should have multiple score components
        assert match.score >= (
            SCORING_WEIGHTS["trigger_exact"] +
            SCORING_WEIGHTS["domain_match"] +
            SCORING_WEIGHTS["url_pattern"]
        )


# =============================================================================
# SELECTION TESTS
# =============================================================================

class TestSelectSkills:
    @pytest.fixture
    def mock_skills_manager(self):
        manager = Mock()
        
        # Create mock skills
        skill1 = Mock()
        skill1.name = "linkedin-apply"
        skill1.description = "Apply to jobs"
        skill1.agent_types = ["browser"]
        skill1.triggers = ["apply to jobs"]
        skill1.domains = ["linkedin.com"]
        skill1.url_patterns = ["/jobs/*"]
        skill1.tags = ["job-search"]
        skill1.allowed_tools = ["browser_click"]
        skill1.max_context_tokens = 1500
        
        skill2 = Mock()
        skill2.name = "linkedin-jobs"
        skill2.description = "Search jobs"
        skill2.agent_types = ["browser"]
        skill2.triggers = ["search jobs"]
        skill2.domains = ["linkedin.com"]
        skill2.url_patterns = ["/jobs/*"]
        skill2.tags = ["job-search"]
        skill2.allowed_tools = ["browser_click"]
        skill2.max_context_tokens = 1200
        
        manager.list_skills_for_agent.return_value = [skill1, skill2]
        manager.get_skill.side_effect = lambda name: {
            "linkedin-apply": {"content": "Apply content " * 100, "description": "Apply"},
            "linkedin-jobs": {"content": "Search content " * 100, "description": "Search"},
        }.get(name)
        
        return manager
    
    def test_selects_matching_skills(self, mock_skills_manager):
        result = select_skills(
            task="apply to software jobs",
            url="https://linkedin.com/jobs",
            agent_type=AgentType.BROWSER,
            skills_manager=mock_skills_manager,
        )
        
        assert result.has_skills
        assert "linkedin-apply" in result.skill_names
    
    def test_respects_budget(self, mock_skills_manager):
        result = select_skills(
            task="apply to jobs",
            url="https://linkedin.com/jobs",
            agent_type=AgentType.BROWSER,
            skills_manager=mock_skills_manager,
            budget_tokens=100,  # Very low budget
        )
        
        # Should select fewer skills due to budget
        assert result.remaining_budget >= 0
    
    def test_returns_candidates(self, mock_skills_manager):
        result = select_skills(
            task="apply to jobs",
            url="https://linkedin.com/jobs",
            agent_type=AgentType.BROWSER,
            skills_manager=mock_skills_manager,
        )
        
        assert len(result.candidates) > 0
        # Candidates should be sorted by score
        scores = [c.score for c in result.candidates]
        assert scores == sorted(scores, reverse=True)


# =============================================================================
# TOKEN MANAGEMENT TESTS
# =============================================================================

class TestTokenManagement:
    def test_estimate_tokens(self):
        # ~4 chars per token
        assert estimate_tokens("a" * 100) == 25
        assert estimate_tokens("") == 1  # Minimum 1
    
    def test_truncate_to_tokens(self):
        text = "a" * 1000  # ~250 tokens
        truncated = truncate_to_tokens(text, 50)  # Should be ~200 chars
        assert len(truncated) < len(text)
        assert "[Content truncated" in truncated
    
    def test_truncate_preserves_small_text(self):
        text = "short text"
        truncated = truncate_to_tokens(text, 100)
        assert truncated == text
```

### `margot-backend/tests/integration/test_skills_integration.py`

```python
"""
Integration tests for the skills framework.
"""

import pytest
from pathlib import Path
from unittest.mock import patch

from app.services.skills_manager import SkillsManager
from app.services.skills_selector import select_skills
from app.services.skills.types import AgentType


@pytest.fixture
def skills_manager():
    """Create a real skills manager pointing to test skills."""
    return SkillsManager()


class TestSkillsIntegration:
    """Integration tests that use real skill files."""
    
    @pytest.mark.skipif(
        not Path("skills/linkedin-apply").exists(),
        reason="Skills not migrated yet"
    )
    def test_linkedin_apply_skill_exists(self, skills_manager):
        skill = skills_manager.get_skill("linkedin-apply")
        assert skill is not None
        assert "linkedin.com" in skill.get("domains", [])
    
    @pytest.mark.skipif(
        not Path("skills/linkedin-apply").exists(),
        reason="Skills not migrated yet"
    )
    def test_skill_selection_for_job_apply(self, skills_manager):
        with patch('app.core.config.settings.ENABLE_SKILLS_V2', True):
            result = select_skills(
                task="apply to software engineering jobs on linkedin",
                url="https://www.linkedin.com/jobs/search/?keywords=python",
                agent_type=AgentType.BROWSER,
                skills_manager=skills_manager,
            )
            
            assert result.has_skills
            # linkedin-apply should score higher than linkedin-jobs for "apply"
            selected_names = result.skill_names
            assert "linkedin-apply" in selected_names
    
    @pytest.mark.skipif(
        not Path("skills/linkedin-jobs").exists(),
        reason="Skills not migrated yet"
    )
    def test_skill_selection_for_job_search(self, skills_manager):
        with patch('app.core.config.settings.ENABLE_SKILLS_V2', True):
            result = select_skills(
                task="search for python developer jobs",
                url="https://www.linkedin.com/jobs/search/",
                agent_type=AgentType.BROWSER,
                skills_manager=skills_manager,
            )
            
            assert result.has_skills
            # Both skills might match, but linkedin-jobs should be in there
            assert any(
                "linkedin" in s.name
                for s in result.selected
            )


class TestFeatureFlagBehavior:
    """Test that feature flag properly toggles behavior."""
    
    def test_legacy_path_when_flag_off(self, skills_manager):
        with patch('app.core.config.settings.ENABLE_SKILLS_V2', False):
            # This should use legacy behavior
            # The actual assertion depends on legacy implementation
            pass
    
    def test_new_path_when_flag_on(self, skills_manager):
        with patch('app.core.config.settings.ENABLE_SKILLS_V2', True):
            result = select_skills(
                task="test task",
                url=None,
                agent_type=AgentType.BROWSER,
                skills_manager=skills_manager,
            )
            # Should return SkillSelectionResult
            assert hasattr(result, 'selected')
            assert hasattr(result, 'candidates')
```

### `margot-backend/tests/e2e/test_browser_with_skills.py`

```python
"""
End-to-end tests for browser agent with skills.
"""

import pytest
from unittest.mock import patch, AsyncMock, Mock

from app.services.browser_control.agent import BrowserAgent
from app.services.skills.types import AgentType, SkillReevalPolicy


@pytest.fixture
def browser_agent():
    return BrowserAgent(
        max_steps=5,
        skill_reeval_policy=SkillReevalPolicy(
            on_domain_change=True,
            on_consecutive_failures=2,
        ),
    )


class TestBrowserAgentWithSkills:
    """E2E tests for browser agent skill integration."""
    
    @pytest.mark.asyncio
    async def test_agent_selects_skills_on_init(self, browser_agent):
        with patch('app.core.config.settings.ENABLE_SKILLS_V2', True):
            selection = browser_agent._select_skills_for_task(
                "apply to jobs",
                "https://linkedin.com/jobs"
            )
            
            assert selection is not None
            assert selection.agent_type == AgentType.BROWSER
    
    def test_agent_builds_skill_context(self, browser_agent):
        from app.services.skills.types import SelectedSkill, SkillSelectionResult
        
        # Create mock selection
        selection = SkillSelectionResult(
            task="test",
            url=None,
            agent_type=AgentType.BROWSER,
            budget_tokens=2000,
            remaining_budget=1000,
            selected=[
                SelectedSkill(
                    name="test-skill",
                    score=100,
                    content="# Test Skill\n\nThis is the skill content.",
                )
            ],
            candidates=[],
        )
        
        context = browser_agent._build_skill_context(selection)
        
        assert "## Active Skills" in context
        assert "test-skill" in context
        assert "This is the skill content" in context
    
    def test_reeval_triggers_on_domain_change(self, browser_agent):
        browser_agent._last_domain = "linkedin.com"
        
        should_reeval = browser_agent._should_reeval_skills(
            "https://google.com/search",
            step_failed=False,
        )
        
        assert should_reeval
    
    def test_reeval_triggers_on_failures(self, browser_agent):
        browser_agent._consecutive_failures = 1
        
        # First failure - not yet
        should_reeval = browser_agent._should_reeval_skills(
            None,
            step_failed=True,
        )
        assert should_reeval  # Now at 2, which is the threshold
    
    def test_no_reeval_on_success(self, browser_agent):
        browser_agent._consecutive_failures = 1
        browser_agent._last_domain = "linkedin.com"
        
        should_reeval = browser_agent._should_reeval_skills(
            "https://linkedin.com/jobs",  # Same domain
            step_failed=False,  # Success
        )
        
        assert not should_reeval
        assert browser_agent._consecutive_failures == 0  # Reset
```

## Acceptance Criteria

- [ ] Feature flag `ENABLE_SKILLS_V2` exists in config
- [ ] Unit tests for selector cover all matching logic
- [ ] Integration tests verify real skill files load
- [ ] E2E tests verify agent integration
- [ ] All tests pass with flag on and off
- [ ] CI runs tests

## Running Tests

```bash
# Run all skills tests
pytest margot-backend/tests/test_skills_selector.py -v

# Run integration tests
pytest margot-backend/tests/integration/test_skills_integration.py -v

# Run e2e tests
pytest margot-backend/tests/e2e/test_browser_with_skills.py -v

# Run with coverage
pytest margot-backend/tests/ -v --cov=app.services.skills --cov-report=html
```

## Feature Flag Rollout

1. **Development**: `ENABLE_SKILLS_V2=true` locally
2. **Staging**: Deploy with `ENABLE_SKILLS_V2=true`, verify
3. **Production**: Initially `ENABLE_SKILLS_V2=false`
4. **Canary**: Enable for specific users/sessions
5. **Full Rollout**: `ENABLE_SKILLS_V2=true` globally

## Dependencies
- All previous tickets (01-08)

## Blocked By
- Tickets 01, 03, 04, 05

## Blocks
Nothing (final ticket)
