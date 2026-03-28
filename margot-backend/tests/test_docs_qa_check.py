"""Unit tests for GDU3-005: docs_qa_check."""

import pytest
from unittest.mock import Mock, MagicMock, patch
from app.services.google_cloud.tools.docs_tools import DocsTools


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_credentials():
    creds = Mock()
    creds.valid = True
    return creds


def _para(start, end, text, style="NORMAL_TEXT"):
    return {
        "startIndex": start,
        "endIndex": end,
        "paragraph": {
            "paragraphStyle": {"namedStyleType": style},
            "elements": [
                {
                    "startIndex": start,
                    "endIndex": end,
                    "textRun": {"content": text, "textStyle": {}},
                }
            ],
        },
    }


def _build_doc(paragraphs, doc_id="doc_qa"):
    content = [_para(*p) for p in paragraphs]
    return {
        "documentId": doc_id,
        "title": "QA Test",
        "revisionId": "rev_1",
        "body": {"content": content},
    }


# A clean report doc (should pass all checks)
CLEAN_DOC = _build_doc([
    (1, 14, "Report Title\n", "TITLE"),
    (14, 32, "Executive Summary\n", "HEADING_2"),
    (32, 55, "Summary content here.\n", "NORMAL_TEXT"),
    (55, 73, "Traffic Analysis\n", "HEADING_2"),
    (73, 96, "Analysis content here.\n", "NORMAL_TEXT"),
])


@pytest.fixture
def docs_tools(mock_credentials):
    with patch("app.services.google_cloud.tools.docs_tools.build") as mock_build:
        mock_docs = MagicMock()
        mock_drive = MagicMock()
        mock_build.side_effect = [mock_docs, mock_drive]
        tools = DocsTools(credentials=mock_credentials)
        tools.service = mock_docs
        tools.drive_service = mock_drive
        yield tools


# ---------------------------------------------------------------------------
# Clean doc passes all checks
# ---------------------------------------------------------------------------


class TestCleanDoc:
    """A well-formed doc should pass all QA checks."""

    def test_clean_doc_passes(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check("doc_qa")

        assert result["passed"] is True
        assert result["document_id"] == "doc_qa"
        for name, check in result["checks"].items():
            assert check["passed"] is True, f"Check {name} should pass"

    def test_summary_shows_all_passed(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check("doc_qa")
        assert "7/7" in result["summary"]
        assert "passed" in result["summary"]


# ---------------------------------------------------------------------------
# Check 1: Markdown remnants
# ---------------------------------------------------------------------------


class TestMarkdownRemnants:
    def test_detects_bold(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Section Heading\n", "HEADING_2"),
            (32, 60, "This has **bold text** here.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["markdown_remnants"]["passed"] is False
        assert result["passed"] is False

    def test_detects_heading_markers(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "## Still Markdown\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["markdown_remnants"]["passed"] is False

    def test_detects_table_separator(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Section\n", "HEADING_2"),
            (32, 50, "|---|---|\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["markdown_remnants"]["passed"] is False

    def test_detects_inline_code(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Section\n", "HEADING_2"),
            (32, 60, "Use `some_function()` here.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["markdown_remnants"]["passed"] is False

    def test_detects_link_syntax(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Section\n", "HEADING_2"),
            (32, 70, "Click [here](https://example.com) for more.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["markdown_remnants"]["passed"] is False


# ---------------------------------------------------------------------------
# Check 2: Escaped newlines
# ---------------------------------------------------------------------------


class TestEscapedNewlines:
    def test_detects_literal_backslash_n(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Section\n", "HEADING_2"),
            (32, 60, "Text with\\n escaped newline.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["escaped_newlines"]["passed"] is False
        assert result["passed"] is False

    def test_real_newline_does_not_trigger(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["escaped_newlines"]["passed"] is True


# ---------------------------------------------------------------------------
# Check 3: Residual anchors
# ---------------------------------------------------------------------------


class TestResidualAnchors:
    def test_detects_margot_anchor(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Section\n", "HEADING_2"),
            (32, 80, "@@MARGOT_S0_HEADING_9F3A@@Leftover anchor.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["residual_anchors"]["passed"] is False
        assert result["passed"] is False

    def test_no_anchors_passes(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["residual_anchors"]["passed"] is True


# ---------------------------------------------------------------------------
# Check 4: Heading hierarchy
# ---------------------------------------------------------------------------


class TestHeadingHierarchy:
    def test_detects_skipped_level(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Section\n", "HEADING_2"),
            (32, 50, "Content.\n", "NORMAL_TEXT"),
            (50, 70, "Deep Subsection\n", "HEADING_4"),  # skipped H3
            (70, 88, "More content.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["heading_hierarchy"]["passed"] is False
        findings = result["checks"]["heading_hierarchy"]["findings"]
        assert any("H2 -> H4" in f for f in findings)

    def test_valid_hierarchy_passes(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["heading_hierarchy"]["passed"] is True


# ---------------------------------------------------------------------------
# Check 5: Expected sections
# ---------------------------------------------------------------------------


class TestExpectedSections:
    def test_detects_missing_section(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check(
            "doc_qa", expected_sections=["Executive Summary", "Recommendations"]
        )

        assert result["checks"]["expected_sections"]["passed"] is False
        assert "Recommendations" in result["checks"]["expected_sections"]["missing"]

    def test_all_sections_present(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check(
            "doc_qa", expected_sections=["Executive Summary", "Traffic Analysis"]
        )

        assert result["checks"]["expected_sections"]["passed"] is True
        assert result["checks"]["expected_sections"]["missing"] == []

    def test_no_expected_sections_passes(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["expected_sections"]["passed"] is True

    def test_case_insensitive_match(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check(
            "doc_qa", expected_sections=["executive summary"]
        )
        assert result["checks"]["expected_sections"]["passed"] is True


# ---------------------------------------------------------------------------
# Check 6: Empty sections
# ---------------------------------------------------------------------------


class TestEmptySections:
    def test_detects_empty_section(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Section One\n", "HEADING_2"),
            # No body content before next heading
            (32, 50, "Section Two\n", "HEADING_2"),
            (50, 68, "Some content.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["empty_sections"]["passed"] is False
        findings = result["checks"]["empty_sections"]["findings"]
        assert any("Section One" in f["heading"] for f in findings)

    def test_no_empty_sections_passes(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["empty_sections"]["passed"] is True

    def test_subtitle_not_treated_as_empty_section(self, docs_tools):
        """SUBTITLE followed by H2 should not be flagged as empty section."""
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 28, "March 2026\n", "SUBTITLE"),
            (28, 46, "Executive Summary\n", "HEADING_2"),
            (46, 69, "Summary content here.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert result["checks"]["empty_sections"]["passed"] is True
        # SUBTITLE should be excluded from the empty-section scan entirely
        empty_headings = [
            f["heading"] for f in result["checks"]["empty_sections"]["findings"]
        ]
        assert "March 2026" not in empty_headings


# ---------------------------------------------------------------------------
# Check 7: Style compliance (advisory)
# ---------------------------------------------------------------------------


class TestStyleCompliance:
    def test_advisory_does_not_affect_passed(self, docs_tools):
        """Style compliance findings should not cause overall failure."""
        # Doc without a title heading as first block
        doc = _build_doc([
            (1, 20, "Just a paragraph.\n", "NORMAL_TEXT"),
            (20, 38, "Some Section\n", "HEADING_2"),
            (38, 56, "Content here.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")

        # Style compliance should have findings but still pass
        style = result["checks"]["style_compliance"]
        assert style["passed"] is True  # advisory — always True
        assert len(style["findings"]) > 0  # but has observations
        # Overall passed should still be True (style doesn't affect it)
        assert result["passed"] is True


# ---------------------------------------------------------------------------
# Summary string
# ---------------------------------------------------------------------------


class TestSummaryString:
    def test_all_passed_summary(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = CLEAN_DOC

        result = docs_tools.qa_check("doc_qa")
        assert "7/7" in result["summary"]

    def test_failed_summary_names_issues(self, docs_tools):
        doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Section\n", "HEADING_2"),
            (32, 60, "Has **markdown** remnant.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = doc

        result = docs_tools.qa_check("doc_qa")
        assert "markdown_remnants" in result["summary"]


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------


class TestQACheckRegistration:
    def test_in_docs_verify_tools(self):
        from app.workers.task_executor import DOCS_VERIFY_TOOLS
        assert "gcloud_docs_qa_check" in DOCS_VERIFY_TOOLS

    def test_not_in_docs_write_tools(self):
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_qa_check" not in DOCS_WRITE_TOOLS

    def test_not_in_mutating_tools(self):
        from app.services.google_cloud.runtime import MUTATING_TOOLS
        assert "docs_qa_check" not in MUTATING_TOOLS

    def test_in_tool_connection_type(self):
        from app.services.google_cloud.credential_provider import TOOL_CONNECTION_TYPE
        assert TOOL_CONNECTION_TYPE["docs_qa_check"] == "productivity"

    def test_method_exists(self):
        assert hasattr(DocsTools, "qa_check")
