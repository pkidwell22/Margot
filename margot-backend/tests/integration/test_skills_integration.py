"""
Integration tests for the complete skills system.

Tests the flow from discovery to system prompt generation to tool execution.
Includes V2 browser skill selection integration tests (Tickets 02-05).
"""

import pytest
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from app.services.skills_manager import SkillsManager
from app.services.coordinator_prompts import build_system_prompt, register_section
import app.services.coordinator_prompts as coordinator_prompts_mod
from app.mcp.tools.skill_tools import load_skill, list_skills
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
    """Test the complete skills flow from discovery to execution."""

    def test_discovery_to_system_prompt(self, skills_directory):
        """Skills are discovered and included in system prompt."""
        # Discover skills
        manager = SkillsManager(skills_directory)
        skills = manager.discover_skills()

        assert "scout-audit" in skills
        assert "gate-depot-config" in skills

        # Generate system prompt section
        prompt_section = manager.generate_system_prompt_section()

        assert "<available_skills>" in prompt_section
        assert "scout-audit" in prompt_section
        assert "gate-depot-config" in prompt_section

    def test_full_system_prompt_assembly(self, skills_directory):
        """Complete system prompt includes registered sections."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        # Save and restore registry state around this test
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

    @pytest.mark.asyncio
    async def test_skill_loading_via_tool(self, skills_directory):
        """Skills can be loaded via the load_skill tool."""
        with patch('app.mcp.tools.skill_tools.get_skills_manager') as mock:
            manager = SkillsManager(skills_directory)
            manager.discover_skills()
            mock.return_value = manager

            result = await load_skill("scout-audit")

            assert result["success"] is True
            assert "Workflow" in result["content"]
            assert "Load client config" in result["content"]

    @pytest.mark.asyncio
    async def test_chained_skill_loading(self, skills_directory):
        """Multiple skills can be loaded in sequence."""
        with patch('app.mcp.tools.skill_tools.get_skills_manager') as mock:
            manager = SkillsManager(skills_directory)
            manager.discover_skills()
            mock.return_value = manager

            # Load audit skill
            audit_result = await load_skill("scout-audit")
            assert audit_result["success"] is True

            # Load config skill
            config_result = await load_skill("gate-depot-config")
            assert config_result["success"] is True
            assert "gatedepot.com" in config_result["content"]

    @pytest.mark.asyncio
    async def test_list_skills_tool(self, skills_directory):
        """list_skills tool returns all discovered skills."""
        with patch('app.mcp.tools.skill_tools.get_skills_manager') as mock:
            manager = SkillsManager(skills_directory)
            manager.discover_skills()
            mock.return_value = manager

            result = await list_skills()

            assert "skills" in result
            assert result["count"] == 3
            skill_names = [s["name"] for s in result["skills"]]
            assert "scout-audit" in skill_names
            assert "gate-depot-config" in skill_names
            assert "scripted-skill" in skill_names

    @pytest.mark.asyncio
    async def test_load_skill_with_resources(self, skills_directory):
        """Skills with scripts load correctly with include_scripts."""
        with patch('app.mcp.tools.skill_tools.get_skills_manager') as mock:
            manager = SkillsManager(skills_directory)
            manager.discover_skills()
            mock.return_value = manager

            result = await load_skill("scripted-skill", include_scripts=True)

            assert result["success"] is True
            assert "helper.py" in result["scripts"]
            assert "calculate" in result["scripts"]["helper.py"]

    @pytest.mark.asyncio
    async def test_skill_not_found_error(self, skills_directory):
        """Loading nonexistent skill returns appropriate error."""
        with patch('app.mcp.tools.skill_tools.get_skills_manager') as mock:
            manager = SkillsManager(skills_directory)
            manager.discover_skills()
            mock.return_value = manager

            result = await load_skill("nonexistent-skill")

            assert result["success"] is False
            assert "not found" in result["error"].lower()


class TestPerformance:
    """Performance benchmarks for skills system."""

    def test_discovery_performance(self, skills_directory):
        """Discovery should complete quickly even with many skills."""
        # Add more skills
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

    @pytest.mark.asyncio
    async def test_skill_loading_performance(self, skills_directory):
        """Skill loading should be fast."""
        with patch('app.mcp.tools.skill_tools.get_skills_manager') as mock:
            manager = SkillsManager(skills_directory)
            manager.discover_skills()
            mock.return_value = manager

            start = time.time()
            for _ in range(10):
                await load_skill("scout-audit")
            elapsed = time.time() - start

            # 10 loads should complete in under 1 second
            assert elapsed < 1.0
            # Average should be under 100ms
            assert (elapsed / 10) < 0.1


class TestCacheBehavior:
    """Test caching behavior in integrated flow."""

    @pytest.mark.asyncio
    async def test_cache_invalidation_flow(self, skills_directory):
        """Modifying skill file and invalidating cache updates content."""
        with patch('app.mcp.tools.skill_tools.get_skills_manager') as mock:
            manager = SkillsManager(skills_directory)
            manager.discover_skills()
            mock.return_value = manager

            # Load original
            result1 = await load_skill("scout-audit")
            assert "Generate tasks" in result1["content"]

            # Modify file
            skill_path = skills_directory / "scout-audit" / "SKILL.md"
            content = skill_path.read_text()
            new_content = content.replace("Generate tasks", "Generate prioritized tasks")
            skill_path.write_text(new_content)

            # Still cached - should have old content
            result2 = await load_skill("scout-audit")
            assert "Generate tasks" in result2["content"]

            # Invalidate cache
            manager.invalidate_cache("scout-audit")

            # Now should have new content
            result3 = await load_skill("scout-audit")
            assert "Generate prioritized tasks" in result3["content"]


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
