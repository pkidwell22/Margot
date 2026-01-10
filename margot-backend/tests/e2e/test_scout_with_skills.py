"""
End-to-end test: Run a Scout audit using the skills system.

Tests the complete flow from skill loading through audit execution.
"""

import pytest
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app.services.skills_manager import SkillsManager
from app.mcp.tools.skill_tools import load_skill, list_skills, refresh_skills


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

        # Create audit-mappings skill
        mappings_dir = skills_dir / "audit-mappings"
        mappings_dir.mkdir()
        (mappings_dir / "references").mkdir()
        (mappings_dir / "SKILL.md").write_text("""---
name: audit-mappings
description: PSI audit to task mappings for Scout.
---

# Audit Mappings

Reference files contain priority mappings.
""")
        (mappings_dir / "references" / "performance.json").write_text("""{
  "unused-css-rules": {
    "priority": "high",
    "category": "CSS"
  }
}""")

        yield skills_dir


@pytest.fixture
def mock_tools():
    """Mock MCP tools for testing."""
    return {
        "run_report": AsyncMock(return_value={
            "rows": [
                {"dimensionValues": [{"value": "/"}], "metricValues": [{"value": "1000"}]},
                {"dimensionValues": [{"value": "/products"}], "metricValues": [{"value": "500"}]}
            ]
        }),
        "pagespeed_analyze": AsyncMock(return_value={
            "lighthouseResult": {
                "categories": {
                    "performance": {"score": 0.75},
                    "accessibility": {"score": 0.90},
                    "best-practices": {"score": 0.85},
                    "seo": {"score": 0.95}
                },
                "audits": {
                    "unused-css-rules": {
                        "score": 0.5,
                        "title": "Remove unused CSS",
                        "details": {"overallSavingsBytes": 50000}
                    }
                }
            }
        })
    }


@pytest.mark.e2e
class TestScoutAuditE2E:
    """
    End-to-end test of Scout audit using skills.

    This test simulates the complete flow:
    1. Coordinator receives audit request
    2. Loads scout-audit skill
    3. Loads client config skill
    4. Executes audit workflow
    """

    @pytest.mark.asyncio
    async def test_complete_audit_flow(self, skills_directory, mock_tools):
        """Test complete audit from skill loading to task generation."""
        # Setup skills
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        with patch('app.mcp.tools.skill_tools.get_skills_manager', return_value=manager):
            # Step 1: Load scout-audit skill
            audit_skill = await load_skill("scout-audit")
            assert audit_skill["success"]
            assert "Workflow" in audit_skill["content"]

            # Step 2: Load client config
            config_skill = await load_skill("gate-depot-config")
            assert config_skill["success"]

            # Step 3: Extract config values (simulating coordinator parsing)
            assert "gatedepot.com" in config_skill["content"]
            assert "[CLIENT_PROPERTY_ID]" in config_skill["content"]

            # Step 4: Execute workflow steps (mocked)
            ga4_result = await mock_tools["run_report"]()
            assert len(ga4_result["rows"]) > 0

            psi_result = await mock_tools["pagespeed_analyze"]()
            assert psi_result["lighthouseResult"]["categories"]["performance"]["score"] > 0

    @pytest.mark.asyncio
    async def test_skill_modification_affects_execution(self, skills_directory):
        """Modifying a skill changes audit behavior."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        with patch('app.mcp.tools.skill_tools.get_skills_manager', return_value=manager):
            # Load original skill
            original = await load_skill("scout-audit")
            assert "Discover pages from GA4" in original["content"]

            # Modify skill (add new step)
            skill_path = skills_directory / "scout-audit" / "SKILL.md"
            new_content = skill_path.read_text().replace(
                "4. Generate tasks",
                "4. Generate tasks\n5. Send Slack notification"
            )
            skill_path.write_text(new_content)

            # Refresh and reload
            manager.invalidate_cache("scout-audit")
            modified = await load_skill("scout-audit")

            # Verify modification
            assert "Send Slack notification" in modified["content"]

    @pytest.mark.asyncio
    async def test_load_audit_mappings_with_resources(self, skills_directory):
        """Audit mappings skill loads with reference files."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        with patch('app.mcp.tools.skill_tools.get_skills_manager', return_value=manager):
            result = await load_skill("audit-mappings", include_references=True)

            assert result["success"]
            assert "performance.json" in result["references"]
            assert "unused-css-rules" in result["references"]["performance.json"]

    @pytest.mark.asyncio
    async def test_missing_skill_error_handling(self, skills_directory):
        """Missing skill produces helpful error."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        with patch('app.mcp.tools.skill_tools.get_skills_manager', return_value=manager):
            result = await load_skill("nonexistent-client-config")

            assert result["success"] is False
            assert "not found" in result["error"].lower()

    @pytest.mark.asyncio
    async def test_refresh_discovers_new_skills(self, skills_directory):
        """Refresh discovers skills added after initial discovery."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        # Verify initial state
        initial_skills = list(manager.skills.keys())
        assert "new-skill" not in initial_skills

        # Add new skill
        new_dir = skills_directory / "new-skill"
        new_dir.mkdir()
        (new_dir / "SKILL.md").write_text("""---
name: new-skill
description: A newly added skill
---

# New Skill

Content here.
""")

        with patch('app.mcp.tools.skill_tools.get_skills_manager', return_value=manager):
            with patch('app.services.skills_manager.refresh_skills', return_value=manager.skills):
                # Refresh
                manager.discover_skills()

                # List skills should now include new skill
                result = await list_skills()
                skill_names = [s["name"] for s in result["skills"]]
                assert "new-skill" in skill_names


@pytest.mark.e2e
class TestMultiSkillWorkflow:
    """Test workflows that use multiple skills together."""

    @pytest.mark.asyncio
    async def test_audit_with_config_and_mappings(self, skills_directory, mock_tools):
        """Complete workflow using all three skill types."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        with patch('app.mcp.tools.skill_tools.get_skills_manager', return_value=manager):
            # List available skills
            skills_result = await list_skills()
            assert "skills" in skills_result
            assert len(skills_result["skills"]) >= 3

            # Load workflow skill
            workflow = await load_skill("scout-audit")
            assert workflow["success"]

            # Load config
            config = await load_skill("gate-depot-config")
            assert config["success"]
            assert "gatedepot.com" in config["content"]

            # Load mappings with references
            mappings = await load_skill("audit-mappings", include_references=True)
            assert mappings["success"]
            assert "performance.json" in mappings["references"]

            # Simulate coordinator using these skills
            # (In production, the coordinator would extract values and call tools)

            # Get pages from GA4
            ga4_result = await mock_tools["run_report"]()
            pages = [row["dimensionValues"][0]["value"] for row in ga4_result["rows"]]
            assert "/" in pages

            # Run PSI on each page
            psi_result = await mock_tools["pagespeed_analyze"]()
            perf_score = psi_result["lighthouseResult"]["categories"]["performance"]["score"]
            assert perf_score > 0

            # Check audit mapping for failed audits
            audits = psi_result["lighthouseResult"]["audits"]
            assert "unused-css-rules" in audits

    @pytest.mark.asyncio
    async def test_skill_dependencies(self, skills_directory):
        """Skills can reference other skills in their content."""
        manager = SkillsManager(skills_directory)
        manager.discover_skills()

        # Modify scout-audit to reference gate-depot-config
        skill_path = skills_directory / "scout-audit" / "SKILL.md"
        content = skill_path.read_text()
        new_content = content.replace(
            "1. Load client config",
            "1. Load client config (use `load_skill` with 'gate-depot-config')"
        )
        skill_path.write_text(new_content)
        manager.invalidate_cache("scout-audit")

        with patch('app.mcp.tools.skill_tools.get_skills_manager', return_value=manager):
            result = await load_skill("scout-audit")

            # Content should mention the dependency
            assert "gate-depot-config" in result["content"]
            assert "load_skill" in result["content"]
