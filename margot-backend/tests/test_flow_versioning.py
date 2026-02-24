"""Tests for TEACH-004: JSON-first flow storage with versioning."""

import json
import tempfile
from pathlib import Path

import pytest

from app.services.browser_control.skills.recorded_flows import (
    archive_flow_version,
    list_flow_versions,
    load_all_flows_json,
    load_flow_json,
    load_flows_with_precedence,
    migrate_markdown_to_json,
    parse_recorded_flows_from_text,
    rollback_flow,
    save_flow_json,
    upsert_recorded_flow,
)


@pytest.fixture
def skill_dir(tmp_path):
    """Create a temp skill directory with a SKILL.md file."""
    skill_md = tmp_path / "SKILL.md"
    skill_md.write_text("# Test Skill\n\nSome content.\n")
    return tmp_path


@pytest.fixture
def skill_path(skill_dir):
    return skill_dir / "SKILL.md"


class TestJsonFlowStorage:
    def test_save_and_load_flow(self, skill_path):
        flow_data = {"anchors": ["Submit"], "steps": [{"action": "click", "selector": "#btn"}]}
        json_path, archived = save_flow_json(skill_path, "my_flow", flow_data, archive_previous=False)

        assert json_path.exists()
        assert archived is None

        loaded = load_flow_json(skill_path, "my_flow")
        assert loaded == flow_data

    def test_load_nonexistent_flow(self, skill_path):
        assert load_flow_json(skill_path, "nope") is None

    def test_load_all_flows(self, skill_path):
        save_flow_json(skill_path, "flow_a", {"anchors": ["A"], "steps": []}, archive_previous=False)
        save_flow_json(skill_path, "flow_b", {"anchors": ["B"], "steps": []}, archive_previous=False)

        all_flows = load_all_flows_json(skill_path)
        assert "flow_a" in all_flows
        assert "flow_b" in all_flows

    def test_save_regenerates_markdown(self, skill_path):
        flow_data = {"anchors": ["Rate"], "steps": [{"action": "fill", "selector": "#rate", "value": "50"}]}
        save_flow_json(skill_path, "apply", flow_data, archive_previous=False)

        content = skill_path.read_text()
        assert "## Deterministic Flows (Recorded)" in content
        assert '"Rate"' in content


class TestVersionArchiving:
    def test_archive_on_save(self, skill_path):
        flow_v1 = {"anchors": ["A"], "steps": [{"action": "click", "selector": "#a"}]}
        flow_v2 = {"anchors": ["B"], "steps": [{"action": "click", "selector": "#b"}]}

        save_flow_json(skill_path, "my_flow", flow_v1, archive_previous=False)
        _, archived_version = save_flow_json(skill_path, "my_flow", flow_v2, archive_previous=True)

        assert archived_version == 1
        loaded = load_flow_json(skill_path, "my_flow")
        assert loaded == flow_v2

    def test_version_increments(self, skill_path):
        for i in range(3):
            save_flow_json(
                skill_path, "my_flow",
                {"anchors": [f"v{i}"], "steps": []},
                archive_previous=(i > 0),
            )

        versions = list_flow_versions(skill_path, "my_flow")
        assert len(versions) == 2  # v1 and v2 archived, v3 is current
        assert versions[0]["version"] == 1
        assert versions[1]["version"] == 2

    def test_list_versions_empty(self, skill_path):
        assert list_flow_versions(skill_path, "nonexistent") == []


class TestRollback:
    def test_rollback_to_v1(self, skill_path):
        flow_v1 = {"anchors": ["Original"], "steps": [{"action": "click", "selector": "#original"}]}
        flow_v2 = {"anchors": ["Updated"], "steps": [{"action": "click", "selector": "#updated"}]}

        save_flow_json(skill_path, "my_flow", flow_v1, archive_previous=False)
        save_flow_json(skill_path, "my_flow", flow_v2, archive_previous=True)

        restored = rollback_flow(skill_path, "my_flow", target_version=1)
        assert restored is not None
        assert restored["anchors"] == ["Original"]

        # Current should now be the restored v1 content
        current = load_flow_json(skill_path, "my_flow")
        assert current["anchors"] == ["Original"]

    def test_rollback_nonexistent_version(self, skill_path):
        save_flow_json(skill_path, "my_flow", {"anchors": [], "steps": []}, archive_previous=False)
        assert rollback_flow(skill_path, "my_flow", target_version=99) is None


class TestPrecedence:
    def test_json_takes_precedence_over_markdown(self, skill_path):
        # Write markdown flows
        md_content = skill_path.read_text()
        md_content += '\n## Deterministic Flows (Recorded)\n```json\n{"md_flow": {"anchors": ["MD"], "steps": []}}\n```\n'
        skill_path.write_text(md_content)

        # Write JSON flow
        save_flow_json(skill_path, "json_flow", {"anchors": ["JSON"], "steps": []}, archive_previous=False)

        flows = load_flows_with_precedence(skill_path)
        assert "json_flow" in flows
        # JSON flows take precedence, so md_flow may or may not be here
        # depending on whether JSON directory has files (it does)
        assert flows["json_flow"]["anchors"] == ["JSON"]

    def test_markdown_fallback_when_no_json(self, skill_path):
        md_content = skill_path.read_text()
        md_content += '\n## Deterministic Flows (Recorded)\n```json\n{"legacy_flow": {"anchors": ["Legacy"], "steps": []}}\n```\n'
        skill_path.write_text(md_content)

        flows = load_flows_with_precedence(skill_path)
        assert "legacy_flow" in flows
        assert flows["legacy_flow"]["anchors"] == ["Legacy"]

    def test_empty_when_nothing_exists(self, skill_path):
        flows = load_flows_with_precedence(skill_path)
        assert flows == {}


class TestMigration:
    def test_migrate_markdown_to_json(self, skill_path):
        md_content = skill_path.read_text()
        md_content += '\n## Deterministic Flows (Recorded)\n```json\n{"old_flow": {"anchors": ["Old"], "steps": [{"action": "click"}]}}\n```\n'
        skill_path.write_text(md_content)

        count = migrate_markdown_to_json(skill_path)
        assert count == 1

        # JSON file should exist now
        loaded = load_flow_json(skill_path, "old_flow")
        assert loaded is not None
        assert loaded["anchors"] == ["Old"]

    def test_migration_skips_if_json_exists(self, skill_path):
        # Write JSON first
        save_flow_json(skill_path, "existing", {"anchors": [], "steps": []}, archive_previous=False)

        # Add markdown
        md_content = skill_path.read_text()
        md_content += '\n## Deterministic Flows (Recorded)\n```json\n{"other": {"anchors": ["X"], "steps": []}}\n```\n'
        skill_path.write_text(md_content)

        count = migrate_markdown_to_json(skill_path)
        assert count == 0  # Should skip since JSON already exists

    def test_migration_does_nothing_when_no_flows(self, skill_path):
        count = migrate_markdown_to_json(skill_path)
        assert count == 0


class TestUpsertBackwardCompat:
    def test_upsert_creates_json_and_markdown(self, skill_path):
        upsert_recorded_flow(
            "test_flow",
            ["Anchor1"],
            [{"action": "click", "selector": "#btn"}],
            skill_path=skill_path,
        )

        # JSON should exist
        loaded = load_flow_json(skill_path, "test_flow")
        assert loaded is not None
        assert loaded["anchors"] == ["Anchor1"]

        # Markdown should also be updated
        content = skill_path.read_text()
        assert "## Deterministic Flows (Recorded)" in content

    def test_upsert_archives_previous(self, skill_path):
        upsert_recorded_flow("f", ["A"], [{"action": "click"}], skill_path=skill_path)
        upsert_recorded_flow("f", ["B"], [{"action": "fill"}], skill_path=skill_path)

        versions = list_flow_versions(skill_path, "f")
        assert len(versions) == 1  # v1 archived
        current = load_flow_json(skill_path, "f")
        assert current["anchors"] == ["B"]
