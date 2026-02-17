"""
Integration tests for the skills system.

Tests discovery, system prompt generation, performance, and V2 browser skill selection.
"""

import pytest
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from app.services.skills_manager import SkillsManager
from app.services.coordinator_prompts import build_system_prompt, register_section
import app.services.coordinator_prompts as coordinator_prompts_mod
from app.services.skills_selector import select_skills
from app.services.skills.types import AgentType


@pytest.fixture
def skills_directory():
    """Create a temporary skills directory with test skills."""
    with tempfile.TemporaryDirectory() as tmpdir:
        skills_dir = Path(tmpdir)

        # Create scout-audit skill
        scout_dir = skills_dir / "scout-audit"
        scout_dir.mkdir()
        (scout_dir / "SKILL.md").write_text("""---
name: scout-audit
description: Run PageSpeed Insights audits on client websites.
---

# Scout Audit Skill

## Workflow

1. Load client config
2. Discover pages from GA4
3. Run PSI analysis
4. Generate tasks
""")

        # Create gate-depot-config skill
        gd_dir = skills_dir / "gate-depot-config"
        gd_dir.mkdir()
        (gd_dir / "SKILL.md").write_text("""---
name: gate-depot-config
description: Configuration for Gate Depot website audits.
---

# Gate Depot Configuration

| Field | Value |
|-------|-------|
| Website | https://gatedepot.com |
| GA4 Property | [CLIENT_PROPERTY_ID] |
""")

        # Create skill with scripts
        scripted_dir = skills_dir / "scripted-skill"
        scripted_dir.mkdir()
        (scripted_dir / "scripts").mkdir()
        (scripted_dir / "SKILL.md").write_text("""---
name: scripted-skill
description: A skill with helper scripts.
---

# Scripted Skill

Uses scripts for calculations.
""")
        (scripted_dir / "scripts" / "helper.py").write_text("def calculate(): return 42")

        yield skills_dir


class TestSkillsIntegration:
    """Test the skills flow from discovery to system prompt generation."""

    def test_discovery_to_system_prompt(self, skills_directory):
        """Skills are discovered and included in system prompt."""
        manager = SkillsManager(skills_directory)
        skills = manager.discover_skills()

        assert "scout-audit" in skills
        assert "gate-depot-config" in skills

        prompt_section = manager.generate_system_prompt_section()

        assert "<available_skills>" in prompt_section
        assert "scout-audit" in prompt_section
        assert "gate-depot-config" in prompt_section

    def test_full_system_prompt_assembly(self, skills_directory):
        """Complete system prompt includes registered sections."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        original_registry = dict(coordinator_prompts_mod._section_registry)
        try:
            register_section(
                "test-skills", 20,
                lambda: manager.generate_system_prompt_section(),
            )
            prompt = build_system_prompt()

            assert "Margot" in prompt  # base prompt from disk
            assert "scout-audit" in prompt  # registered section content
        finally:
            coordinator_prompts_mod._section_registry = original_registry


class TestPerformance:
    """Performance benchmarks for skills system."""

    def test_discovery_performance(self, skills_directory):
        """Discovery should complete quickly even with many skills."""
        for i in range(50):
            skill_dir = skills_directory / f"test-skill-{i}"
            skill_dir.mkdir()
            (skill_dir / "SKILL.md").write_text(f"""---
name: test-skill-{i}
description: Test skill number {i}
---

# Test Skill {i}

Content here.
""")

        manager = SkillsManager(skills_directory)

        start = time.time()
        skills = manager.discover_skills()
        elapsed = time.time() - start

        assert len(skills) == 53  # 50 test + 3 original
        assert elapsed < 1.0  # Should complete in under 1 second

    def test_system_prompt_token_estimate(self, skills_directory):
        """Estimate token usage for skills in system prompt."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        prompt = manager.generate_system_prompt_section()

        # Rough estimate: 4 chars per token
        estimated_tokens = len(prompt) / 4

        # Each skill should add ~50-100 tokens
        per_skill = estimated_tokens / len(manager.skills)

        print(f"Total estimated tokens: {estimated_tokens:.0f}")
        print(f"Per skill: {per_skill:.0f}")

        assert per_skill < 150  # Should be efficient


# ─────────────────────────────────────────────────────────────────────────────
# V2 Browser Skill Selection Integration Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestV2BrowserSkillIntegration:
    """Integration tests for V2 browser skill selection with real skills."""

    def test_v2_linkedin_selection(self):
        """V2 mode selects linkedin skills for LinkedIn tasks."""
        r = select_skills(
            task="apply to linkedin jobs",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            include_content=False,
        )
        names = [s.name for s in r.selected]
        assert any("linkedin" in n for n in names), f"No linkedin skill: {names}"

    def test_v2_indeed_selection(self):
        """V2 mode selects job-boards for Indeed tasks."""
        r = select_skills(
            task="search jobs on indeed",
            url="https://indeed.com/jobs/",
            agent_type=AgentType.BROWSER,
            include_content=False,
        )
        names = [s.name for s in r.selected]
        assert "job-boards" in names, f"job-boards not selected: {names}"

    def test_v2_generic_no_crash(self):
        """Generic tasks complete without error."""
        r = select_skills(
            task="check the weather",
            url="https://weather.com",
            agent_type=AgentType.BROWSER,
            include_content=False,
        )
        assert isinstance(r.selected, list)

    def test_v2_budget_enforcement(self):
        """Token budget is respected across selections."""
        r = select_skills(
            task="apply for job on linkedin",
            url="https://linkedin.com/jobs/",
            agent_type=AgentType.BROWSER,
            budget_tokens=3000,
            include_content=True,
        )
        total = sum(s.token_estimate for s in r.selected)
        assert total <= 3000, f"Budget exceeded: {total} > 3000"

    def test_v2_selection_with_content(self):
        """V2 selection with include_content=True returns skill markdown."""
        r = select_skills(
            task="fill out a form on a website",
            agent_type=AgentType.BROWSER,
            include_content=True,
        )
        if r.has_skills:
            for s in r.selected:
                assert s.content, f"Skill {s.name} has empty content"
                assert len(s.content) > 10, f"Skill {s.name} content too short"
