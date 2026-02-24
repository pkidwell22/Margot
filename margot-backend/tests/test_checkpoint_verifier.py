"""Tests for TEACH-007: Checkpoint verifier — each ExpectClause type."""

import pytest

from app.services.browser_control.checkpoint_verifier import (
    CheckpointResult,
    BlockerReport,
    verify_checkpoint,
    build_blocker_report,
)


# ── selector_visible ──────────────────────────────────────────────────


class TestSelectorVisible:
    """selector_visible: element matching descriptor present in snapshot."""

    def test_string_match(self):
        cp = {"name": "rate_visible", "expect": {"selector_visible": "Hourly rate"}}
        result = verify_checkpoint(cp, "Some text Hourly rate: $50/hr", "https://example.com")
        assert result.passed
        assert result.clause_results["selector_visible"] is True

    def test_string_no_match(self):
        cp = {"name": "rate_visible", "expect": {"selector_visible": "Hourly rate"}}
        result = verify_checkpoint(cp, "Cover letter section", "https://example.com")
        assert not result.passed
        assert result.clause_results["selector_visible"] is False

    def test_dict_all_keys_match(self):
        cp = {"name": "btn", "expect": {"selector_visible": {"label": "Submit", "text": "Apply"}}}
        result = verify_checkpoint(cp, "Submit button Apply now", "https://example.com")
        assert result.passed

    def test_dict_partial_mismatch(self):
        cp = {"name": "btn", "expect": {"selector_visible": {"label": "Submit", "text": "Cancel"}}}
        result = verify_checkpoint(cp, "Submit button Apply now", "https://example.com")
        assert not result.passed

    def test_case_insensitive(self):
        cp = {"name": "ci", "expect": {"selector_visible": "hourly RATE"}}
        result = verify_checkpoint(cp, "Hourly Rate field", "https://example.com")
        assert result.passed


# ── value_contains ────────────────────────────────────────────────────


class TestValueContains:
    def test_present(self):
        cp = {"name": "v", "expect": {"value_contains": "50"}}
        result = verify_checkpoint(cp, "Rate: $50/hr", "https://example.com")
        assert result.passed

    def test_absent(self):
        cp = {"name": "v", "expect": {"value_contains": "100"}}
        result = verify_checkpoint(cp, "Rate: $50/hr", "https://example.com")
        assert not result.passed


# ── value_not_empty ───────────────────────────────────────────────────


class TestValueNotEmpty:
    def test_label_with_content(self):
        cp = {"name": "ne", "expect": {"value_not_empty": "Cover Letter"}}
        result = verify_checkpoint(
            cp, "Cover Letter: Dear Hiring Manager...", "https://example.com"
        )
        assert result.passed

    def test_label_with_nothing(self):
        cp = {"name": "ne", "expect": {"value_not_empty": "Cover Letter"}}
        # Label exists but nothing after it (end of content)
        result = verify_checkpoint(cp, "Cover Letter", "https://example.com")
        assert not result.passed

    def test_label_not_found(self):
        cp = {"name": "ne", "expect": {"value_not_empty": "Resume"}}
        result = verify_checkpoint(cp, "Cover Letter: text", "https://example.com")
        assert not result.passed


# ── url_contains ──────────────────────────────────────────────────────


class TestUrlContains:
    def test_match(self):
        cp = {"name": "u", "expect": {"url_contains": "confirmation"}}
        result = verify_checkpoint(cp, "content", "https://example.com/confirmation")
        assert result.passed

    def test_no_match(self):
        cp = {"name": "u", "expect": {"url_contains": "success"}}
        result = verify_checkpoint(cp, "content", "https://example.com/form")
        assert not result.passed

    def test_case_insensitive(self):
        cp = {"name": "u", "expect": {"url_contains": "CONFIRM"}}
        result = verify_checkpoint(cp, "content", "https://example.com/confirmation")
        assert result.passed


# ── url_changed ───────────────────────────────────────────────────────


class TestUrlChanged:
    def test_changed(self):
        cp = {"name": "nav", "expect": {"url_changed": True}}
        result = verify_checkpoint(
            cp, "content", "https://example.com/page2",
            checkpoint_start_url="https://example.com/page1",
        )
        assert result.passed

    def test_same(self):
        cp = {"name": "nav", "expect": {"url_changed": True}}
        result = verify_checkpoint(
            cp, "content", "https://example.com/page1",
            checkpoint_start_url="https://example.com/page1",
        )
        assert not result.passed

    def test_no_start_url(self):
        """Without a start URL, pass optimistically."""
        cp = {"name": "nav", "expect": {"url_changed": True}}
        result = verify_checkpoint(cp, "content", "https://example.com/page2")
        assert result.passed


# ── element_absent ────────────────────────────────────────────────────


class TestElementAbsent:
    def test_absent_string(self):
        cp = {"name": "modal_closed", "expect": {"element_absent": "Apply dialog"}}
        result = verify_checkpoint(cp, "Main page content", "https://example.com")
        assert result.passed

    def test_present_string(self):
        cp = {"name": "modal_closed", "expect": {"element_absent": "Apply dialog"}}
        result = verify_checkpoint(
            cp, "Apply dialog: Submit application", "https://example.com"
        )
        assert not result.passed

    def test_absent_dict(self):
        cp = {"name": "mc", "expect": {"element_absent": {"text": "Error message"}}}
        result = verify_checkpoint(cp, "Success! All done.", "https://example.com")
        assert result.passed

    def test_present_dict(self):
        cp = {"name": "mc", "expect": {"element_absent": {"text": "Error message"}}}
        result = verify_checkpoint(
            cp, "Error message: something failed", "https://example.com"
        )
        assert not result.passed


# ── text_present ──────────────────────────────────────────────────────


class TestTextPresent:
    def test_present(self):
        cp = {"name": "tp", "expect": {"text_present": "Proposal sent"}}
        result = verify_checkpoint(cp, "Proposal sent successfully!", "https://example.com")
        assert result.passed

    def test_absent(self):
        cp = {"name": "tp", "expect": {"text_present": "Proposal sent"}}
        result = verify_checkpoint(cp, "Submit your proposal", "https://example.com")
        assert not result.passed


# ── Multiple clauses ──────────────────────────────────────────────────


class TestMultipleClauses:
    def test_all_pass(self):
        cp = {
            "name": "multi",
            "expect": {
                "text_present": "Rate confirmed",
                "url_contains": "step2",
            },
        }
        result = verify_checkpoint(
            cp, "Rate confirmed at $50/hr", "https://example.com/step2"
        )
        assert result.passed
        assert all(result.clause_results.values())

    def test_partial_fail(self):
        cp = {
            "name": "multi",
            "expect": {
                "text_present": "Rate confirmed",
                "url_contains": "step3",
            },
        }
        result = verify_checkpoint(
            cp, "Rate confirmed at $50/hr", "https://example.com/step2"
        )
        assert not result.passed
        assert result.clause_results["text_present"] is True
        assert result.clause_results["url_contains"] is False

    def test_all_fail(self):
        cp = {
            "name": "multi",
            "expect": {
                "text_present": "Done",
                "url_contains": "success",
            },
        }
        result = verify_checkpoint(cp, "Form page", "https://example.com/form")
        assert not result.passed


# ── Empty / missing expect ────────────────────────────────────────────


class TestEdgeCases:
    def test_no_expect(self):
        cp = {"name": "empty"}
        result = verify_checkpoint(cp, "content", "https://example.com")
        assert result.passed

    def test_empty_expect(self):
        cp = {"name": "empty", "expect": {}}
        result = verify_checkpoint(cp, "content", "https://example.com")
        assert result.passed

    def test_unknown_clause(self):
        cp = {"name": "unk", "expect": {"nonexistent_clause": "val"}}
        result = verify_checkpoint(cp, "content", "https://example.com")
        assert not result.passed


# ── Blocker report ────────────────────────────────────────────────────


class TestBlockerReport:
    def test_basic_report(self):
        cp = {
            "name": "rate_check",
            "expect": {"selector_visible": "Hourly rate", "text_present": "$50"},
        }
        result = CheckpointResult(
            checkpoint_name="rate_check",
            passed=False,
            clause_results={"selector_visible": False, "text_present": False},
        )
        report = build_blocker_report(
            cp, result, retries=2,
            page_url="https://example.com/form",
            page_content="Some other content here",
        )
        assert report.blocked_at_checkpoint == "rate_check"
        assert report.retries_exhausted == 2
        assert "Hourly rate" in report.suggestion
        assert "$50" in report.suggestion
        assert report.actual_state["page_url"] == "https://example.com/form"

    def test_url_changed_suggestion(self):
        cp = {"name": "nav", "expect": {"url_changed": True}}
        result = CheckpointResult(
            checkpoint_name="nav", passed=False,
            clause_results={"url_changed": False},
        )
        report = build_blocker_report(cp, result, 1, "https://x.com", "")
        assert "transition" in report.suggestion.lower() or "URL" in report.suggestion
