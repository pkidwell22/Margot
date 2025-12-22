# Ticket 09: Testing & Validation

## Summary

Comprehensive testing of the skills system including unit tests, integration tests, and end-to-end validation with a real Scout audit.

## Problem

The skills system introduces multiple moving parts:
- Skills Manager (discovery, parsing, loading)
- System prompt integration
- Tool invocation
- API endpoints
- Desktop app UI
- Actual Scout audit execution

Each component needs testing, plus the system needs end-to-end validation.

## Solution

1. Unit tests for each component (covered in individual tickets)
2. Integration tests for the complete flow
3. E2E test running a real audit with skills
4. Performance benchmarks

## Implementation

### Integration Test: Full Skills Flow

```python
# tests/integration/test_skills_integration.py
"""
Integration tests for the complete skills system.
"""

import pytest
import tempfile
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

from app.services.skills_manager import SkillsManager
from app.services.coordinator_prompts import build_coordinator_system_prompt
from app.mcp.tools.skill_tools import load_skill, list_skills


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
        """Complete system prompt includes skills."""
        with patch('app.services.coordinator_prompts.get_skills_manager') as mock:
            manager = SkillsManager(skills_directory)
            manager.discover_skills()
            mock.return_value = manager
            
            prompt = build_coordinator_system_prompt("Base prompt")
            
            assert "Base prompt" in prompt
            assert "<skills_system>" in prompt
            assert "scout-audit" in prompt
    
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


class TestAPIIntegration:
    """Test API endpoints with real skills."""
    
    @pytest.fixture
    def client(self, skills_directory):
        """Create test client with skills directory."""
        from fastapi.testclient import TestClient
        from app.main import app
        
        # Patch skills directory
        with patch('app.services.skills_manager._skills_manager', None):
            with patch.dict('os.environ', {'SKILLS_DIR': str(skills_directory)}):
                yield TestClient(app)
    
    def test_list_endpoint(self, client):
        """GET /skills returns discovered skills."""
        response = client.get("/skills")
        assert response.status_code == 200
        
        skills = response.json()
        names = [s["name"] for s in skills]
        assert "scout-audit" in names
    
    def test_get_skill_endpoint(self, client):
        """GET /skills/{name} returns skill details."""
        response = client.get("/skills/scout-audit")
        assert response.status_code == 200
        
        skill = response.json()
        assert skill["name"] == "scout-audit"
        assert "Workflow" in skill["content"]
    
    def test_update_and_refresh_flow(self, client, skills_directory):
        """Update skill via API and verify changes persist."""
        # Get current content
        response = client.get("/skills/scout-audit/raw")
        original = response.json()["content"]
        
        # Update with new content
        new_content = original.replace("# Scout Audit Skill", "# Modified Scout Audit Skill")
        response = client.put("/skills/scout-audit", json={"content": new_content})
        assert response.status_code == 200
        
        # Verify change
        response = client.get("/skills/scout-audit")
        assert "Modified" in response.json()["content"]
        
        # Restore original
        client.put("/skills/scout-audit", json={"content": original})


class TestPerformance:
    """Performance benchmarks for skills system."""
    
    def test_discovery_performance(self, skills_directory):
        """Discovery should complete quickly even with many skills."""
        import time
        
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
        
        assert len(skills) == 52  # 50 test + 2 original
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
```

### E2E Test: Scout Audit with Skills

```python
# tests/e2e/test_scout_with_skills.py
"""
End-to-end test: Run a Scout audit using the skills system.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch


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
    
    @pytest.fixture
    def mock_tools(self):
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
    
    @pytest.mark.asyncio
    async def test_complete_audit_flow(self, skills_directory, mock_tools):
        """Test complete audit from skill loading to task generation."""
        from app.services.skills_manager import SkillsManager
        from app.mcp.tools.skill_tools import load_skill
        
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
            # In real execution, coordinator would call these tools
            ga4_result = await mock_tools["run_report"]()
            assert len(ga4_result["rows"]) > 0
            
            psi_result = await mock_tools["pagespeed_analyze"]()
            assert psi_result["lighthouseResult"]["categories"]["performance"]["score"] > 0
    
    @pytest.mark.asyncio
    async def test_skill_modification_affects_execution(self, skills_directory):
        """Modifying a skill changes audit behavior."""
        from app.services.skills_manager import SkillsManager
        from app.mcp.tools.skill_tools import load_skill
        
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
```

### Validation Checklist Script

```python
# scripts/validate_skills.py
"""
Validation script for skills system.

Run before deployment to verify all components work correctly.
"""

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.skills_manager import get_skills_manager
from app.mcp.tools.skill_tools import load_skill, list_skills


async def validate():
    """Run all validation checks."""
    print("=" * 60)
    print("Skills System Validation")
    print("=" * 60)
    
    errors = []
    
    # Check 1: Skills discovery
    print("\n[1] Checking skills discovery...")
    try:
        manager = get_skills_manager()
        skills = manager.skills
        print(f"    ✓ Discovered {len(skills)} skills")
        for name in skills:
            print(f"      - {name}")
    except Exception as e:
        errors.append(f"Discovery failed: {e}")
        print(f"    ✗ Failed: {e}")
    
    # Check 2: Required skills exist
    print("\n[2] Checking required skills...")
    required = ["scout-audit", "audit-mappings", "gate-depot-config"]
    for skill in required:
        if skill in skills:
            print(f"    ✓ {skill} found")
        else:
            errors.append(f"Required skill missing: {skill}")
            print(f"    ✗ {skill} NOT FOUND")
    
    # Check 3: Skills load correctly
    print("\n[3] Checking skill loading...")
    for name in skills:
        try:
            result = await load_skill(name)
            if result["success"]:
                print(f"    ✓ {name} loads ({len(result['content'])} chars)")
            else:
                errors.append(f"Skill load failed: {name}: {result['error']}")
                print(f"    ✗ {name} failed: {result['error']}")
        except Exception as e:
            errors.append(f"Skill load error: {name}: {e}")
            print(f"    ✗ {name} error: {e}")
    
    # Check 4: System prompt generation
    print("\n[4] Checking system prompt generation...")
    try:
        prompt = manager.generate_system_prompt_section()
        if "<available_skills>" in prompt:
            print(f"    ✓ System prompt generated ({len(prompt)} chars)")
        else:
            errors.append("System prompt missing skills section")
            print("    ✗ Missing skills section")
    except Exception as e:
        errors.append(f"System prompt generation failed: {e}")
        print(f"    ✗ Failed: {e}")
    
    # Check 5: Frontmatter validation
    print("\n[5] Validating skill frontmatter...")
    for name, meta in skills.items():
        issues = []
        if len(meta.description) > 1024:
            issues.append("description > 1024 chars")
        if not meta.description.strip():
            issues.append("empty description")
        
        if issues:
            errors.append(f"{name}: {', '.join(issues)}")
            print(f"    ✗ {name}: {', '.join(issues)}")
        else:
            print(f"    ✓ {name} valid")
    
    # Summary
    print("\n" + "=" * 60)
    if errors:
        print(f"VALIDATION FAILED - {len(errors)} errors:")
        for error in errors:
            print(f"  • {error}")
        return False
    else:
        print("VALIDATION PASSED - All checks successful")
        return True


if __name__ == "__main__":
    success = asyncio.run(validate())
    sys.exit(0 if success else 1)
```

## Testing Checklist

### Unit Tests (from individual tickets)
- [ ] SkillsManager discovery
- [ ] Frontmatter parsing
- [ ] Name validation
- [ ] Skill loading and caching
- [ ] System prompt generation
- [ ] load_skill tool
- [ ] API endpoints

### Integration Tests
- [ ] Discovery → System prompt flow
- [ ] Skill loading via tool
- [ ] Chained skill loading
- [ ] API CRUD operations
- [ ] Update and refresh flow

### E2E Tests
- [ ] Complete audit flow with skills
- [ ] Skill modification affects behavior
- [ ] Error handling for missing skills

### Manual Testing
- [ ] Desktop app skills panel
- [ ] Edit skill in Monaco editor
- [ ] Create new skill
- [ ] Delete skill with confirmation
- [ ] Refresh after filesystem changes

### Performance
- [ ] Discovery < 1 second for 50+ skills
- [ ] < 150 tokens per skill in system prompt
- [ ] Skill loading < 100ms

## Acceptance Criteria

- [ ] All unit tests pass
- [ ] All integration tests pass
- [ ] E2E test demonstrates complete flow
- [ ] Validation script passes
- [ ] Manual testing checklist complete
- [ ] Performance benchmarks met

## Dependencies

All previous tickets (01-08)

## Estimated Effort

2 hours
