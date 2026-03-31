"""Routing and tool-exposure tests for GDU3-006.

Verifies that the coordinator prompt, skills, and runtime contracts
correctly expose and prefer the new Docs-native tools.
"""

import os
import re
import yaml
import pytest


# ---------------------------------------------------------------------------
# File paths
# ---------------------------------------------------------------------------

_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_COORDINATOR_PATH = os.path.join(_BACKEND_ROOT, "prompts", "coordinator.txt")
_GDF_SKILL_PATH = os.path.join(
    _BACKEND_ROOT, "skills", "google-docs-formatting", "SKILL.md"
)
_WORKSPACE_SKILL_PATH = os.path.join(
    _BACKEND_ROOT, "skills", "google-workspace-api", "SKILL.md"
)


def _read_file(path: str) -> str:
    with open(path, "r") as f:
        return f.read()


def _parse_skill_frontmatter(path: str) -> dict:
    """Parse YAML frontmatter from a SKILL.md file."""
    text = _read_file(path)
    # Extract between --- markers
    match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    assert match, f"No YAML frontmatter found in {path}"
    return yaml.safe_load(match.group(1))


# ---------------------------------------------------------------------------
# Tool exposure tests — skill allowed_tools
# ---------------------------------------------------------------------------


class TestGDFSkillToolExposure:
    """google-docs-formatting skill exposes the new Docs-native tools."""

    @pytest.fixture(autouse=True)
    def _load_skill(self):
        self.frontmatter = _parse_skill_frontmatter(_GDF_SKILL_PATH)
        self.allowed = self.frontmatter.get("allowed_tools", [])

    def test_has_compose_report(self):
        assert "gcloud_docs_compose_report" in self.allowed

    def test_has_append_to_section(self):
        assert "gcloud_docs_append_to_section" in self.allowed

    def test_has_qa_check(self):
        assert "gcloud_docs_qa_check" in self.allowed


class TestWorkspaceSkillToolExposure:
    """google-workspace-api skill exposes the new Docs-native tools."""

    @pytest.fixture(autouse=True)
    def _load_skill(self):
        self.frontmatter = _parse_skill_frontmatter(_WORKSPACE_SKILL_PATH)
        self.allowed = self.frontmatter.get("allowed_tools", [])

    def test_has_compose_report(self):
        assert "gcloud_docs_compose_report" in self.allowed

    def test_has_qa_check(self):
        assert "gcloud_docs_qa_check" in self.allowed

    def test_has_append_to_section(self):
        assert "gcloud_docs_append_to_section" in self.allowed

    def test_has_section_tools(self):
        assert "gcloud_docs_insert_section_after_heading" in self.allowed
        assert "gcloud_docs_replace_section_by_heading" in self.allowed


# ---------------------------------------------------------------------------
# Coordinator presence tests
# ---------------------------------------------------------------------------


class TestCoordinatorToolPresence:
    """Coordinator prompt mentions all new tools."""

    @pytest.fixture(autouse=True)
    def _load_prompt(self):
        self.prompt = _read_file(_COORDINATOR_PATH)

    def test_mentions_compose_report(self):
        assert "docs_compose_report" in self.prompt

    def test_mentions_append_to_section(self):
        assert "docs_append_to_section" in self.prompt

    def test_mentions_qa_check(self):
        assert "docs_qa_check" in self.prompt

    def test_tool_count_is_16(self):
        assert "(16 tools)" in self.prompt


# ---------------------------------------------------------------------------
# Stale guidance removal tests
# ---------------------------------------------------------------------------


class TestStaleGuidanceRemoved:
    """Old markdown-first patterns are downgraded, not primary."""

    @pytest.fixture(autouse=True)
    def _load_prompt(self):
        self.prompt = _read_file(_COORDINATOR_PATH)

    def test_compose_preferred_over_create_format(self):
        """Coordinator Report/Create workflow says 'Preferred' for compose_report."""
        # Find the Report/Create workflow section by its header
        workflow_start = self.prompt.index("REQUIRED Docs Report/Create Workflow")
        workflow_section = self.prompt[workflow_start:workflow_start + 800]

        assert "Preferred" in workflow_section
        assert "Fallback" in workflow_section
        assert "docs_compose_report" in workflow_section

        # compose_report should appear in the Preferred block, before Fallback
        pref_idx = workflow_section.index("Preferred")
        fallback_idx = workflow_section.index("Fallback")
        compose_idx = workflow_section.index("docs_compose_report")
        assert pref_idx < compose_idx < fallback_idx

    def test_edit_block_not_default_for_reports(self):
        """docs_edit_block is described as a fallback, not the default report-update path."""
        # Find edit_block description or workflow text
        edit_block_section = ""
        for line in self.prompt.split("\n"):
            if "docs_edit_block" in line.lower() or "edit_block" in line:
                edit_block_section += line + "\n"

        # Should contain language like "only for" or "single-block" or "precision"
        assert any(
            phrase in edit_block_section.lower()
            for phrase in ["only for", "single-block", "precision", "prefer section"]
        ), (
            f"edit_block should be described as a fallback, not default. "
            f"Found: {edit_block_section[:200]}"
        )


# ---------------------------------------------------------------------------
# Workflow preference tests — skill body text
# ---------------------------------------------------------------------------


class TestSkillWorkflowPreferences:
    """Skill body text conveys intent, not just tool lists."""

    def test_gdf_skill_prefers_compose_report(self):
        body = _read_file(_GDF_SKILL_PATH)
        # Should mention compose_report in body text (not just allowed_tools)
        assert "compose_report" in body
        # Body text (after frontmatter) should say "preferred" near compose_report
        # Split off frontmatter
        parts = body.split("---", 2)
        body_text = parts[2] if len(parts) > 2 else body
        lower = body_text.lower()
        assert "compose_report" in lower, "compose_report should appear in skill body"
        assert "preferred" in lower, "skill body should mention 'preferred'"
        # "preferred" should appear before the first compose_report mention in body
        compose_idx = lower.index("compose_report")
        pref_idx = lower.index("preferred")
        assert pref_idx < compose_idx + 200, (
            "google-docs-formatting skill should describe compose_report as preferred"
        )

    def test_gdf_skill_mentions_qa_for_verification(self):
        body = _read_file(_GDF_SKILL_PATH)
        assert "qa_check" in body
        lower = body.lower()
        # qa_check should appear in a verification/quality context
        assert any(
            phrase in lower
            for phrase in ["quality", "verification", "verify"]
        )

    def test_workspace_skill_prefers_compose_report(self):
        body = _read_file(_WORKSPACE_SKILL_PATH)
        assert "compose_report" in body
        lower = body.lower()
        assert "preferred" in lower


# ---------------------------------------------------------------------------
# Runtime contract tests
# ---------------------------------------------------------------------------


class TestRuntimeContracts:
    """Verify tool membership in write/verify/mutating sets."""

    def test_compose_report_in_write_tools(self):
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_compose_report" in DOCS_WRITE_TOOLS

    def test_append_to_section_in_write_tools(self):
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_append_to_section" in DOCS_WRITE_TOOLS

    def test_qa_check_in_verify_tools(self):
        from app.workers.task_executor import DOCS_VERIFY_TOOLS
        assert "gcloud_docs_qa_check" in DOCS_VERIFY_TOOLS

    def test_qa_check_not_in_write_tools(self):
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_qa_check" not in DOCS_WRITE_TOOLS

    def test_qa_check_not_in_mutating(self):
        from app.services.google_cloud.runtime import MUTATING_TOOLS
        assert "docs_qa_check" not in MUTATING_TOOLS
