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


# ─────────────────────────────────────────────────────────────────────────────
# LOBSTER2-001: Canonical Inventory Tests
# ─────────────────────────────────────────────────────────────────────────────

import tempfile
import json
from unittest.mock import patch
import app.services.skill_inventory as skill_inventory_mod


def _reset_inventory_module():
    """Reset skill_inventory module state between tests."""
    skill_inventory_mod._inventory = []
    skill_inventory_mod._initialized = False
    skill_inventory_mod._inventory_version = 0
    skill_inventory_mod._inventory_hash = ""


def _make_test_manager(temp_dir):
    """Create a SkillsManager with a test skill in a temp dir."""
    skill_dir = temp_dir / "test-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("""---
name: test-skill
description: A test skill
agent-types:
  - browser
  - coordinator
tags:
  - testing
---

# Test Skill

Test content.
""")
    manager = SkillsManager(temp_dir)
    manager.discover_skills()
    return manager


class TestCanonicalItemSchema:
    """Tests for LOBSTER2-001 canonical inventory schema and behavior."""

    def test_canonical_schema_fields(self):
        """All required fields present on every entry with correct types."""
        with tempfile.TemporaryDirectory() as tmpdir, \
             tempfile.TemporaryDirectory() as artifacts_dir:
            tmp_path = Path(tmpdir)
            manager = _make_test_manager(tmp_path)

            _reset_inventory_module()

            with patch('app.services.skill_inventory._collect_static_skills') as mock_static, \
                 patch('app.services.skill_inventory._collect_generated_skills', return_value=[]), \
                 patch.object(skill_inventory_mod, '_ARTIFACTS_DIR', Path(artifacts_dir)), \
                 patch.object(skill_inventory_mod, '_STATE_FILE', Path(artifacts_dir) / "inventory_state.json"):

                mock_static.return_value = [{
                    "name": "test-skill",
                    "description": "A test skill",
                    "source": "static_skill",
                    "source_type": "static",
                    "source_path": str(tmp_path / "test-skill"),
                    "resolved_via": "skills_manager",
                    "agent_types": ["browser", "coordinator"],
                    "allowed_tools": [],
                    "tags": ["testing"],
                    "domains": [],
                    "url_patterns": [],
                    "max_context_tokens": 0,
                }]

                result = skill_inventory_mod.refresh_canonical_inventory()
                entries = skill_inventory_mod.list_canonical_skills(include_legacy_aliases=True)

            required_fields = {
                "name", "description", "source", "source_type", "source_path",
                "resolved_via", "agent_types", "allowed_tools", "tags", "domains",
                "url_patterns", "max_context_tokens", "inventory_version", "inventory_hash",
            }

            for entry in entries:
                for field in required_fields:
                    assert field in entry, f"Missing field: {field} in entry {entry.get('name')}"

                # List fields must be lists, not None
                for list_field in ["agent_types", "allowed_tools", "tags", "domains", "url_patterns"]:
                    assert isinstance(entry[list_field], list), \
                        f"{list_field} should be list, got {type(entry[list_field])}"

                assert isinstance(entry["max_context_tokens"], int)
                assert isinstance(entry["inventory_version"], int)
                assert isinstance(entry["inventory_hash"], str)

            assert result["inventory_version"] == 1
            # Hash is 64-char hex (SHA-256)
            assert len(entries[0]["inventory_hash"]) == 64

    def test_inventory_version_increments(self):
        """Two refreshes yield version 1 then 2."""
        with tempfile.TemporaryDirectory() as artifacts_dir:
            _reset_inventory_module()

            with patch('app.services.skill_inventory._collect_static_skills', return_value=[]), \
                 patch('app.services.skill_inventory._collect_generated_skills', return_value=[]), \
                 patch.object(skill_inventory_mod, '_ARTIFACTS_DIR', Path(artifacts_dir)), \
                 patch.object(skill_inventory_mod, '_STATE_FILE', Path(artifacts_dir) / "inventory_state.json"):

                r1 = skill_inventory_mod.refresh_canonical_inventory()
                assert r1["inventory_version"] == 1

                r2 = skill_inventory_mod.refresh_canonical_inventory()
                assert r2["inventory_version"] == 2

    def test_inventory_hash_deterministic(self):
        """Same content produces same hash across refreshes."""
        with tempfile.TemporaryDirectory() as artifacts_dir:
            _reset_inventory_module()

            static_entry = [{
                "name": "stable-skill",
                "description": "Always the same",
                "source": "static_skill",
                "source_type": "static",
                "source_path": "/fake",
                "resolved_via": "skills_manager",
                "agent_types": [],
                "allowed_tools": [],
                "tags": [],
                "domains": [],
                "url_patterns": [],
                "max_context_tokens": 0,
            }]

            with patch('app.services.skill_inventory._collect_static_skills', return_value=static_entry), \
                 patch('app.services.skill_inventory._collect_generated_skills', return_value=[]), \
                 patch.object(skill_inventory_mod, '_ARTIFACTS_DIR', Path(artifacts_dir)), \
                 patch.object(skill_inventory_mod, '_STATE_FILE', Path(artifacts_dir) / "inventory_state.json"):

                r1 = skill_inventory_mod.refresh_canonical_inventory()
                r2 = skill_inventory_mod.refresh_canonical_inventory()
                assert r1["inventory_hash"] == r2["inventory_hash"]

    def test_inventory_hash_changes_with_content(self):
        """Adding a skill changes the hash."""
        with tempfile.TemporaryDirectory() as artifacts_dir:
            _reset_inventory_module()

            one_skill = [{
                "name": "skill-a",
                "description": "First",
                "source": "static_skill",
                "source_type": "static",
                "source_path": "",
                "resolved_via": "skills_manager",
                "agent_types": [],
                "allowed_tools": [],
                "tags": [],
                "domains": [],
                "url_patterns": [],
                "max_context_tokens": 0,
            }]
            two_skills = one_skill + [{
                "name": "skill-b",
                "description": "Second",
                "source": "static_skill",
                "source_type": "static",
                "source_path": "",
                "resolved_via": "skills_manager",
                "agent_types": [],
                "allowed_tools": [],
                "tags": [],
                "domains": [],
                "url_patterns": [],
                "max_context_tokens": 0,
            }]

            with patch('app.services.skill_inventory._collect_generated_skills', return_value=[]), \
                 patch.object(skill_inventory_mod, '_ARTIFACTS_DIR', Path(artifacts_dir)), \
                 patch.object(skill_inventory_mod, '_STATE_FILE', Path(artifacts_dir) / "inventory_state.json"):

                with patch('app.services.skill_inventory._collect_static_skills', return_value=one_skill):
                    r1 = skill_inventory_mod.refresh_canonical_inventory()

                with patch('app.services.skill_inventory._collect_static_skills', return_value=two_skills):
                    r2 = skill_inventory_mod.refresh_canonical_inventory()

                assert r1["inventory_hash"] != r2["inventory_hash"]

    def test_merge_precedence_static_wins(self):
        """Static skill 'foo' beats generated skill 'foo'."""
        with tempfile.TemporaryDirectory() as artifacts_dir:
            _reset_inventory_module()

            static = [{
                "name": "foo",
                "description": "Static foo",
                "source": "static_skill",
                "source_type": "static",
                "source_path": "/static",
                "resolved_via": "skills_manager",
                "agent_types": [],
                "allowed_tools": [],
                "tags": [],
                "domains": [],
                "url_patterns": [],
                "max_context_tokens": 0,
            }]
            generated = [{
                "name": "foo",
                "description": "Generated foo",
                "source": "generated_skill",
                "source_type": "generated",
                "source_path": "/generated",
                "resolved_via": "skill_registry",
                "agent_types": [],
                "allowed_tools": [],
                "tags": [],
                "domains": [],
                "url_patterns": [],
                "max_context_tokens": 0,
            }]

            with patch('app.services.skill_inventory._collect_static_skills', return_value=static), \
                 patch('app.services.skill_inventory._collect_generated_skills', return_value=generated), \
                 patch.object(skill_inventory_mod, '_ARTIFACTS_DIR', Path(artifacts_dir)), \
                 patch.object(skill_inventory_mod, '_STATE_FILE', Path(artifacts_dir) / "inventory_state.json"):

                import logging
                with patch.object(skill_inventory_mod.logger, 'warning') as mock_warn:
                    skill_inventory_mod.refresh_canonical_inventory()
                    # Check that a duplicate warning was logged
                    assert mock_warn.called
                    warn_msg = mock_warn.call_args[0][0]
                    assert "Duplicate" in warn_msg or "duplicate" in warn_msg.lower() or "Duplicate" in str(mock_warn.call_args)

                entries = skill_inventory_mod.list_canonical_skills()
                foo_entries = [e for e in entries if e["name"] == "foo"]
                assert len(foo_entries) == 1
                assert foo_entries[0]["source_type"] == "static"

    def test_version_persisted_across_reset(self):
        """Persisted version is loaded after module state reset."""
        with tempfile.TemporaryDirectory() as artifacts_dir:
            artifacts_path = Path(artifacts_dir)
            _reset_inventory_module()

            with patch('app.services.skill_inventory._collect_static_skills', return_value=[]), \
                 patch('app.services.skill_inventory._collect_generated_skills', return_value=[]), \
                 patch.object(skill_inventory_mod, '_ARTIFACTS_DIR', artifacts_path), \
                 patch.object(skill_inventory_mod, '_STATE_FILE', artifacts_path / "inventory_state.json"):

                skill_inventory_mod.refresh_canonical_inventory()
                assert skill_inventory_mod._inventory_version == 1

                # Reset module but keep artifact file
                _reset_inventory_module()

                # Re-initialize — should load persisted version=1, then refresh to version=2
                skill_inventory_mod._ensure_initialized()
                assert skill_inventory_mod._inventory_version == 2

    def test_persisted_version_resumes_then_increments(self):
        """Persist version=3, reset, refresh → version becomes 4."""
        with tempfile.TemporaryDirectory() as artifacts_dir:
            artifacts_path = Path(artifacts_dir)
            _reset_inventory_module()

            # Write a fake persisted state with version 3
            artifacts_path.mkdir(parents=True, exist_ok=True)
            state_file = artifacts_path / "inventory_state.json"
            state_file.write_text(json.dumps({
                "inventory_version": 3,
                "inventory_hash": "fakehash",
            }))

            with patch('app.services.skill_inventory._collect_static_skills', return_value=[]), \
                 patch('app.services.skill_inventory._collect_generated_skills', return_value=[]), \
                 patch.object(skill_inventory_mod, '_ARTIFACTS_DIR', artifacts_path), \
                 patch.object(skill_inventory_mod, '_STATE_FILE', state_file):

                skill_inventory_mod._ensure_initialized()
                # Should have loaded version=3 from persisted state, then refresh increments to 4
                assert skill_inventory_mod._inventory_version == 4
