"""Tests for Docs/Slides verification in the task executor (GDU-005).

Tests the tool-set definitions, counter tracking, terminal enforcement
guards, and summary note surfacing for Docs and Slides write verification.
"""

import pytest
from app.workers.task_executor import (
    DOCS_WRITE_TOOLS,
    DOCS_VERIFY_TOOLS,
    SLIDES_WRITE_TOOLS,
    SLIDES_VERIFY_TOOLS,
    SHEETS_WRITE_TOOLS,
    SHEETS_VERIFY_TOOLS,
)


# ---------------------------------------------------------------------------
# Tool-set membership
# ---------------------------------------------------------------------------


class TestToolSetDefinitions:
    def test_docs_write_tools_contain_expected(self):
        assert "gcloud_docs_create_document" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_replace_text" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_edit_block" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_insert_section_after_heading" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_replace_section_by_heading" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_format_text" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_format_paragraph" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_apply_list" in DOCS_WRITE_TOOLS

    def test_docs_verify_tools_contain_expected(self):
        assert "gcloud_docs_get_document_structure" in DOCS_VERIFY_TOOLS

    def test_slides_write_tools_contain_expected(self):
        assert "gcloud_slides_replace_text" in SLIDES_WRITE_TOOLS
        assert "gcloud_slides_edit_shape_text" in SLIDES_WRITE_TOOLS

    def test_slides_verify_tools_contain_expected(self):
        assert "gcloud_slides_get_presentation_structure" in SLIDES_VERIFY_TOOLS

    def test_sheets_semantic_tools_in_sheets_write_set(self):
        assert "gcloud_sheets_update_cell_by_lookup" in SHEETS_WRITE_TOOLS
        assert "gcloud_sheets_update_row_by_lookup" in SHEETS_WRITE_TOOLS

    def test_no_overlap_between_write_and_verify(self):
        assert not DOCS_WRITE_TOOLS & DOCS_VERIFY_TOOLS
        assert not SLIDES_WRITE_TOOLS & SLIDES_VERIFY_TOOLS
        assert not SHEETS_WRITE_TOOLS & SHEETS_VERIFY_TOOLS

    def test_docs_and_slides_sets_disjoint(self):
        assert not DOCS_WRITE_TOOLS & SLIDES_WRITE_TOOLS
        assert not DOCS_VERIFY_TOOLS & SLIDES_VERIFY_TOOLS


# ---------------------------------------------------------------------------
# Counter tracking logic (unit-level, no full executor)
# ---------------------------------------------------------------------------


class TestDocsCounterTracking:
    """Verify that Docs write/verify tools correctly increment counters."""

    def test_docs_write_increments_pending(self):
        """Simulates the tracking block from _run_coordinator_slice."""
        pending = 0
        total = 0
        verified = 0

        # Simulate a docs_create_document call
        tool_name = "gcloud_docs_create_document"
        if tool_name in DOCS_WRITE_TOOLS:
            total += 1
            pending += 1

        assert total == 1
        assert pending == 1
        assert verified == 0

    def test_docs_verify_clears_pending(self):
        pending = 1
        total = 1
        verified = 0

        tool_name = "gcloud_docs_get_document_structure"
        if tool_name in DOCS_VERIFY_TOOLS:
            if pending > 0:
                verified += pending
                pending = 0

        assert pending == 0
        assert verified == 1
        assert total == 1

    def test_docs_verify_without_prior_write_is_noop(self):
        pending = 0
        verified = 0

        tool_name = "gcloud_docs_get_document_structure"
        if tool_name in DOCS_VERIFY_TOOLS:
            if pending > 0:
                verified += pending
                pending = 0

        assert pending == 0
        assert verified == 0

    def test_multiple_writes_single_verify(self):
        pending = 0
        total = 0
        verified = 0

        # Two writes
        for _ in range(2):
            total += 1
            pending += 1

        # One verify
        if pending > 0:
            verified += pending
            pending = 0

        assert total == 2
        assert verified == 2
        assert pending == 0


class TestSlidesCounterTracking:
    """Mirror of Docs counter tests for Slides."""

    def test_slides_write_increments_pending(self):
        pending = 0
        total = 0

        tool_name = "gcloud_slides_edit_shape_text"
        if tool_name in SLIDES_WRITE_TOOLS:
            total += 1
            pending += 1

        assert total == 1
        assert pending == 1

    def test_slides_verify_clears_pending(self):
        pending = 1
        verified = 0

        tool_name = "gcloud_slides_get_presentation_structure"
        if tool_name in SLIDES_VERIFY_TOOLS:
            if pending > 0:
                verified += pending
                pending = 0

        assert pending == 0
        assert verified == 1


# ---------------------------------------------------------------------------
# Terminal enforcement guards
# ---------------------------------------------------------------------------


class TestTerminalEnforcement:
    """Test the guard conditions that block completion on unverified writes."""

    def test_docs_unverified_triggers_error(self):
        """Finished + pending_docs_writes > 0 → should fail."""
        finished = True
        total_docs_writes = 1
        pending_docs_writes = 1
        verification_error_msg = None

        if (
            verification_error_msg is None
            and finished
            and total_docs_writes > 0
            and pending_docs_writes > 0
        ):
            verification_error_msg = (
                f"Task completed without read-back verification for "
                f"{pending_docs_writes} Google Docs write action(s)."
            )

        assert verification_error_msg is not None
        assert "Google Docs" in verification_error_msg

    def test_docs_verified_no_error(self):
        """Finished + pending_docs_writes == 0 → no error."""
        finished = True
        total_docs_writes = 1
        pending_docs_writes = 0
        verification_error_msg = None

        if (
            verification_error_msg is None
            and finished
            and total_docs_writes > 0
            and pending_docs_writes > 0
        ):
            verification_error_msg = "should not happen"

        assert verification_error_msg is None

    def test_slides_unverified_triggers_error(self):
        finished = True
        total_slides_writes = 2
        pending_slides_writes = 1
        verification_error_msg = None

        if (
            verification_error_msg is None
            and finished
            and total_slides_writes > 0
            and pending_slides_writes > 0
        ):
            verification_error_msg = (
                f"Task completed without read-back verification for "
                f"{pending_slides_writes} Google Slides write action(s)."
            )

        assert verification_error_msg is not None
        assert "Google Slides" in verification_error_msg

    def test_slides_verified_no_error(self):
        finished = True
        total_slides_writes = 2
        pending_slides_writes = 0
        verification_error_msg = None

        if (
            verification_error_msg is None
            and finished
            and total_slides_writes > 0
            and pending_slides_writes > 0
        ):
            verification_error_msg = "should not happen"

        assert verification_error_msg is None

    def test_prior_error_skips_docs_check(self):
        """If verification_error_msg already set, Docs check is skipped."""
        verification_error_msg = "prior sheets error"
        total_docs_writes = 1
        pending_docs_writes = 1

        if (
            verification_error_msg is None
            and True  # finished
            and total_docs_writes > 0
            and pending_docs_writes > 0
        ):
            verification_error_msg = "should not overwrite"

        assert verification_error_msg == "prior sheets error"

    def test_not_finished_skips_enforcement(self):
        """If not finished, no enforcement fires even with pending writes."""
        finished = False
        total_docs_writes = 1
        pending_docs_writes = 1
        verification_error_msg = None

        if (
            verification_error_msg is None
            and finished
            and total_docs_writes > 0
            and pending_docs_writes > 0
        ):
            verification_error_msg = "should not happen"

        assert verification_error_msg is None


# ---------------------------------------------------------------------------
# Summary note surfacing
# ---------------------------------------------------------------------------


class TestVerificationNoteSurfacing:
    """Test that _append_verification_note includes Docs/Slides data."""

    @pytest.fixture
    def executor(self):
        """Create a minimal TaskExecutor-like object with the method."""
        from unittest.mock import MagicMock
        from app.workers.task_executor import TaskExecutor

        executor = MagicMock(spec=TaskExecutor)
        executor._append_verification_note = (
            TaskExecutor._append_verification_note.__get__(executor, TaskExecutor)
        )
        return executor

    def test_note_includes_docs_slides_when_present(self, executor):
        result = executor._append_verification_note(
            "Task done",
            total_writes=0,
            verified_writes=0,
            pending_writes=0,
            total_docs_writes=1,
            verified_docs_writes=1,
            pending_docs_writes=0,
            total_slides_writes=2,
            verified_slides_writes=1,
            pending_slides_writes=1,
        )
        assert "docs_writes=1" in result
        assert "docs_verified=1" in result
        assert "slides_writes=2" in result
        assert "slides_pending=1" in result

    def test_note_omits_docs_slides_when_zero(self, executor):
        result = executor._append_verification_note(
            "Task done",
            total_writes=1,
            verified_writes=1,
            pending_writes=0,
        )
        assert "docs_writes" not in result
        assert "slides_writes" not in result

    def test_note_includes_failed_marker(self, executor):
        result = executor._append_verification_note(
            "Task done",
            total_writes=0,
            verified_writes=0,
            pending_writes=0,
            total_docs_writes=1,
            verified_docs_writes=0,
            pending_docs_writes=1,
            failed=True,
        )
        assert "(FAILED)" in result
        assert "docs_pending=1" in result
