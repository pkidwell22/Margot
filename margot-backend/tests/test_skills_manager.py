"""
Tests for Skills Manager — Agent Skills Discovery & Loading
"""

import pytest
import tempfile
from pathlib import Path
from app.services.skills_manager import (
    SkillsManager, SkillMetadata, SkillValidationError, LoadedSkill
)


@pytest.fixture
def temp_skills_dir():
    """Create a temporary skills directory."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def valid_skill(temp_skills_dir):
    """Create a valid skill for testing."""
    skill_dir = temp_skills_dir / "test-skill"
    skill_dir.mkdir()

    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text("""---
name: test-skill
description: A test skill for unit testing
---

# Test Skill

This is the skill body.

## Instructions

1. Do this
2. Do that
""")

    return skill_dir


class TestFrontmatterParsing:
    def test_valid_frontmatter(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "my-skill"
        skill_dir.mkdir()

        (skill_dir / "SKILL.md").write_text("""---
name: my-skill
description: This is a valid skill
---

# Content here
""")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        assert "my-skill" in skills
        assert skills["my-skill"].description == "This is a valid skill"

    def test_missing_frontmatter(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "bad-skill"
        skill_dir.mkdir()

        (skill_dir / "SKILL.md").write_text("# No frontmatter here")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        assert "bad-skill" not in skills

    def test_missing_required_field(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "incomplete-skill"
        skill_dir.mkdir()

        (skill_dir / "SKILL.md").write_text("""---
name: incomplete-skill
---

# Missing description
""")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        assert "incomplete-skill" not in skills

    def test_unexpected_field_rejected(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "extra-fields"
        skill_dir.mkdir()

        (skill_dir / "SKILL.md").write_text("""---
name: extra-fields
description: Has extra fields
version: 1.0.0
author: Test
---

# Content
""")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        # Should be rejected due to unexpected fields
        assert "extra-fields" not in skills

    def test_allowed_optional_fields(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "full-skill"
        skill_dir.mkdir()

        (skill_dir / "SKILL.md").write_text("""---
name: full-skill
description: Has all allowed fields
license: MIT
allowed-tools: Bash, Read, Write
metadata:
  category: testing
  priority: high
---

# Content
""")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        assert "full-skill" in skills
        assert skills["full-skill"].license == "MIT"
        assert skills["full-skill"].allowed_tools == ["Bash", "Read", "Write"]
        assert skills["full-skill"].metadata == {"category": "testing", "priority": "high"}


class TestNameValidation:
    def test_name_must_match_directory(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "directory-name"
        skill_dir.mkdir()

        (skill_dir / "SKILL.md").write_text("""---
name: different-name
description: Name doesn't match directory
---

# Content
""")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        assert "different-name" not in skills

    def test_name_must_be_hyphen_case(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "CamelCase"
        skill_dir.mkdir()

        (skill_dir / "SKILL.md").write_text("""---
name: CamelCase
description: Invalid name format
---

# Content
""")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        assert "CamelCase" not in skills

    def test_valid_hyphen_case_names(self, temp_skills_dir):
        valid_names = ["my-skill", "skill123", "a", "test-skill-v2"]

        for name in valid_names:
            skill_dir = temp_skills_dir / name
            skill_dir.mkdir()

            (skill_dir / "SKILL.md").write_text(f"""---
name: {name}
description: Valid skill name
---

# Content
""")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        for name in valid_names:
            assert name in skills, f"Expected {name} to be valid"


class TestSkillLoading:
    def test_load_skill_content(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        content = manager.get_skill_content("test-skill")

        assert "# Test Skill" in content
        assert "This is the skill body" in content
        assert "---" not in content  # Frontmatter stripped

    def test_load_with_resources(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "resource-skill"
        skill_dir.mkdir()
        (skill_dir / "scripts").mkdir()
        (skill_dir / "references").mkdir()

        (skill_dir / "SKILL.md").write_text("""---
name: resource-skill
description: Has scripts and references
---

# Content
""")

        (skill_dir / "scripts" / "helper.py").write_text("print('hello')")
        (skill_dir / "references" / "docs.md").write_text("# Documentation")

        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        loaded = manager.load_skill("resource-skill", include_resources=True)

        assert "helper.py" in loaded.scripts
        assert "docs.md" in loaded.references
        assert loaded.scripts["helper.py"] == "print('hello')"

    def test_skill_not_found(self, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)

        with pytest.raises(KeyError):
            manager.get_skill_content("nonexistent")


class TestSystemPromptGeneration:
    def test_generates_xml_format(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        prompt = manager.generate_system_prompt_section()

        assert "<available_skills>" in prompt
        assert "</available_skills>" in prompt
        assert "<skill>" in prompt
        assert "<name>test-skill</name>" in prompt
        assert "<description>" in prompt

    def test_empty_when_no_skills(self, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        prompt = manager.generate_system_prompt_section()

        assert prompt == ""


class TestCaching:
    def test_caches_loaded_skills(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        # Load twice
        content1 = manager.get_skill_content("test-skill")
        content2 = manager.get_skill_content("test-skill")

        assert content1 == content2
        assert len(manager._loaded_cache) == 1

    def test_invalidate_specific_skill(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        manager.get_skill_content("test-skill")
        assert len(manager._loaded_cache) == 1

        manager.invalidate_cache("test-skill")
        assert len(manager._loaded_cache) == 0

    def test_invalidate_all(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        manager.get_skill_content("test-skill")
        manager.invalidate_cache()

        assert len(manager._loaded_cache) == 0


class TestListSkills:
    def test_returns_skill_info(self, valid_skill, temp_skills_dir):
        manager = SkillsManager(temp_skills_dir)
        manager.discover_skills()

        skills_list = manager.list_skills()

        assert len(skills_list) == 1
        assert skills_list[0]["name"] == "test-skill"
        assert skills_list[0]["description"] == "A test skill for unit testing"
        assert "last_modified" in skills_list[0]


class TestDescriptionValidation:
    def test_description_length_limit(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "long-desc"
        skill_dir.mkdir()

        long_description = "x" * 1025  # Exceeds 1024 limit

        (skill_dir / "SKILL.md").write_text(f"""---
name: long-desc
description: {long_description}
---

# Content
""")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        assert "long-desc" not in skills

    def test_description_at_limit(self, temp_skills_dir):
        skill_dir = temp_skills_dir / "max-desc"
        skill_dir.mkdir()

        max_description = "x" * 1024  # Exactly at limit

        (skill_dir / "SKILL.md").write_text(f"""---
name: max-desc
description: {max_description}
---

# Content
""")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        assert "max-desc" in skills


class TestBrowserSkillsDiscovery:
    """Tests for browser skills after migration from february-sprint."""

    def test_browser_skills_discoverable(self):
        """All moved browser skills are discovered and valid."""
        m = SkillsManager('skills')
        s = m.discover_skills(validate=True)
        browser = {
            n for n, meta in s.items()
            if meta.agent_types and 'browser' in meta.agent_types
        }
        required = {
            'job-boards', 'wait-strategies', 'form-filling',
            'modal-dialog', 'error-recovery', 'authentication-login',
            'navigation-tabs',
        }
        missing = required - browser
        assert not missing, f'Missing browser skills: {missing}'

    def test_post_migration_skill_count(self):
        """At least 31 browser skills present after migration."""
        m = SkillsManager('skills')
        s = m.discover_skills(validate=True)
        browser = {
            n for n, meta in s.items()
            if meta.agent_types and 'browser' in meta.agent_types
        }
        assert len(browser) >= 31, f'Expected >=31 browser skills, got {len(browser)}'


class TestEmptySkillsDirectory:
    def test_creates_directory_if_missing(self, temp_skills_dir):
        nonexistent = temp_skills_dir / "does-not-exist"

        manager = SkillsManager(nonexistent)
        skills = manager.discover_skills()

        assert nonexistent.exists()
        assert skills == {}

    def test_ignores_files_in_skills_dir(self, temp_skills_dir):
        # Create a file instead of a directory
        (temp_skills_dir / "not-a-skill.txt").write_text("Just a file")

        manager = SkillsManager(temp_skills_dir)
        skills = manager.discover_skills()

        assert skills == {}
