"""Tests for google-workspace-api skill discovery and selection routing (GDU-006)."""

import pytest
from app.services.skills_manager import get_skills_manager
from app.services.skills_selector import select_skills, AgentType


class TestWorkspaceApiSkillDiscovery:
    """Verify google-workspace-api skill is discoverable with correct metadata."""

    @pytest.fixture(autouse=True)
    def skills(self):
        sm = get_skills_manager()
        self._all = sm.discover_skills()
        self._api = self._all.get("google-workspace-api")
        self._browser = self._all.get("google-workspace")

    def test_skill_exists(self):
        assert self._api is not None, "google-workspace-api skill not discovered"

    def test_agent_type_is_coordinator(self):
        assert self._api.agent_types == ["coordinator"]

    def test_browser_skill_is_browser(self):
        assert self._browser is not None
        assert self._browser.agent_types == ["browser"]

    def test_no_agent_type_overlap(self):
        api_types = set(self._api.agent_types)
        browser_types = set(self._browser.agent_types)
        assert not api_types & browser_types

    def test_slash_commands(self):
        cmds = self._api.slash_commands
        assert "google-workspace-api" in cmds
        assert "gdocs" in cmds
        assert "gslides" in cmds
        assert "gsheets-semantic" in cmds

    def test_domains(self):
        assert "docs.google.com" in self._api.domains
        assert "sheets.google.com" in self._api.domains
        assert "slides.google.com" in self._api.domains

    def test_max_context_tokens(self):
        assert self._api.max_context_tokens == 2000

    def test_has_triggers(self):
        assert len(self._api.triggers) >= 10

    def test_force_inject_false(self):
        assert self._api.force_inject is False

    def test_available_only_false(self):
        assert self._api.available_only is False


class TestWorkspaceApiSkillSelection:
    """Verify skill selector routes correctly between API and browser skills."""

    def test_coordinator_edit_doc_selects_api_skill(self):
        result = select_skills("edit this Google Doc", agent_type=AgentType.COORDINATOR)
        names = [s.name for s in result.selected]
        assert "google-workspace-api" in names
        assert "google-workspace" not in names

    def test_coordinator_update_slides_selects_api_skill(self):
        result = select_skills("update slides presentation", agent_type=AgentType.COORDINATOR)
        names = [s.name for s in result.selected]
        assert "google-workspace-api" in names

    def test_coordinator_find_row_selects_api_skill(self):
        result = select_skills("find row in sheet where status is done", agent_type=AgentType.COORDINATOR)
        names = [s.name for s in result.selected]
        assert "google-workspace-api" in names

    def test_coordinator_attach_drive_file_selects_api_skill(self):
        result = select_skills("attach drive file to email", agent_type=AgentType.COORDINATOR)
        names = [s.name for s in result.selected]
        assert "google-workspace-api" in names

    def test_browser_does_not_select_api_skill(self):
        result = select_skills("edit google doc", agent_type=AgentType.BROWSER)
        names = [s.name for s in result.selected]
        assert "google-workspace-api" not in names

    def test_browser_selects_browser_skill(self):
        result = select_skills("open google doc", agent_type=AgentType.BROWSER)
        names = [s.name for s in result.selected]
        assert "google-workspace" in names

    def test_api_skill_scores_higher_than_browser_for_coordinator(self):
        result = select_skills("edit google doc", agent_type=AgentType.COORDINATOR)
        api_score = next(
            (s.score for s in result.selected if s.name == "google-workspace-api"), 0
        )
        browser_score = next(
            (s.score for s in result.selected if s.name == "google-workspace"), 0
        )
        assert api_score > browser_score


class TestBrowserSkillFallbackNote:
    """Verify the browser skill body includes the fallback note."""

    def test_fallback_note_present(self):
        sm = get_skills_manager()
        content = sm.get_skill_content("google-workspace")
        assert "google-workspace-api" in content
        assert "visual formatting" in content.lower() or "formatting" in content.lower()
