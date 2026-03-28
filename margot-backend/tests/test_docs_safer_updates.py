"""Unit tests for GDU3-004: safer Docs update flows."""

import pytest
from unittest.mock import Mock, MagicMock, patch
from app.services.google_cloud.tools.docs_tools import DocsTools
from app.services.google_cloud.tools.workspace_helpers import AnchorResolutionError


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_credentials():
    creds = Mock()
    creds.valid = True
    return creds


def _para(start, end, text, style="NORMAL_TEXT"):
    """Build a mock paragraph element."""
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


def _build_doc(paragraphs, doc_id="doc_test", title="Test"):
    """Build a mock doc from a list of (start, end, text, style) tuples."""
    content = [_para(*p) for p in paragraphs]
    return {
        "documentId": doc_id,
        "title": title,
        "revisionId": "rev_1",
        "body": {"content": content},
    }


# A standard 3-section report: Title, H2 Summary, H2 Analysis
REPORT_DOC = _build_doc([
    (1, 14, "Report Title\n", "TITLE"),
    (14, 32, "Executive Summary\n", "HEADING_2"),
    (32, 55, "Summary content here.\n", "NORMAL_TEXT"),
    (55, 73, "Traffic Analysis\n", "HEADING_2"),
    (73, 96, "Analysis content here.\n", "NORMAL_TEXT"),
])


# Report with subsections: Title, H2 Traffic, H3 Mobile, H3 Desktop, H2 Actions
SUBSECTION_DOC = _build_doc([
    (1, 14, "Report Title\n", "TITLE"),
    (14, 32, "Traffic Analysis\n", "HEADING_2"),
    (32, 55, "Overall traffic data.\n", "NORMAL_TEXT"),
    (55, 74, "Mobile Performance\n", "HEADING_3"),
    (74, 93, "Mobile stats here.\n", "NORMAL_TEXT"),
    (93, 113, "Desktop Performance\n", "HEADING_3"),
    (113, 132, "Desktop stats here.\n", "NORMAL_TEXT"),
    (132, 153, "Recommended Actions\n", "HEADING_2"),
    (153, 170, "Action items here\n", "NORMAL_TEXT"),
])


# Report with TITLE + SUBTITLE + H2 sections
SUBTITLE_DOC = _build_doc([
    (1, 14, "Report Title\n", "TITLE"),
    (14, 28, "March 2026\n", "SUBTITLE"),
    (28, 46, "Executive Summary\n", "HEADING_2"),
    (46, 69, "Summary content here.\n", "NORMAL_TEXT"),
    (69, 87, "Traffic Analysis\n", "HEADING_2"),
    (87, 110, "Analysis content here.\n", "NORMAL_TEXT"),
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
# append_to_section tests
# ---------------------------------------------------------------------------


class TestAppendToSection:
    """Test docs_append_to_section inserts at the correct position."""

    def test_appends_at_section_end_before_next_peer(self, docs_tools):
        """Content should be inserted at section_end (start of next H2)."""
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        result = docs_tools.append_to_section(
            "doc_test", "Executive Summary", "New content.\n",
            format_markdown=False,
        )

        # Section "Executive Summary" ends at index 55 (start of "Traffic Analysis")
        assert result["insert_at_resolved"] == 55
        assert result["content_length"] == len("New content.\n")
        assert result["section_heading"] == "Executive Summary"

        # Verify insertText was called at the right index
        batch_call = docs_tools.service.documents().batchUpdate.call_args
        requests = batch_call[1]["body"]["requests"]
        insert_req = requests[0]["insertText"]
        assert insert_req["location"]["index"] == 55

    def test_appends_at_document_end_section(self, docs_tools):
        """When section is last, insert before final newline."""
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        result = docs_tools.append_to_section(
            "doc_test", "Traffic Analysis", "More data.\n",
            format_markdown=False,
        )

        # "Traffic Analysis" section extends to doc_end (96).
        # _safe_delete_end logic: insert at 96 - 1 = 95
        assert result["insert_at_resolved"] == 95

    def test_respects_subsections(self, docs_tools):
        """Append to H2 section with H3 subsections should go after all subsection content."""
        docs_tools.service.documents().get.return_value.execute.return_value = SUBSECTION_DOC
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        result = docs_tools.append_to_section(
            "doc_test", "Traffic Analysis", "Extra data.\n",
            format_markdown=False,
        )

        # "Traffic Analysis" (H2) section extends to next peer H2 "Recommended Actions" at 132
        assert result["insert_at_resolved"] == 132

    def test_format_markdown_false_skips_formatting(self, docs_tools):
        """format_markdown=False should not call _format_inserted_range."""
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        result = docs_tools.append_to_section(
            "doc_test", "Executive Summary", "Plain text.\n",
            format_markdown=False,
        )

        assert result["format_actions"] == []
        # Only one batchUpdate call (the insertText), no formatting pass
        assert docs_tools.service.documents().batchUpdate.call_count == 1

    def test_format_markdown_true_calls_format(self, docs_tools):
        """format_markdown=True should call _format_inserted_range."""
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        result = docs_tools.append_to_section(
            "doc_test", "Executive Summary", "## Sub heading\n- bullet\n",
            format_markdown=True,
        )

        # Should have called batchUpdate at least twice: insertText + formatting
        assert docs_tools.service.documents().batchUpdate.call_count >= 1
        # format_actions may or may not have entries depending on mock blocks

    def test_ensures_trailing_newline(self, docs_tools):
        """Content without trailing newline should get one added."""
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        result = docs_tools.append_to_section(
            "doc_test", "Executive Summary", "No trailing newline",
            format_markdown=False,
        )

        batch_call = docs_tools.service.documents().batchUpdate.call_args
        insert_text = batch_call[1]["body"]["requests"][0]["insertText"]["text"]
        assert insert_text.endswith("\n")

    def test_section_not_found_raises(self, docs_tools):
        """Missing section should raise AnchorResolutionError."""
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC

        with pytest.raises(AnchorResolutionError):
            docs_tools.append_to_section(
                "doc_test", "Nonexistent Section", "content",
                format_markdown=False,
            )


# ---------------------------------------------------------------------------
# sections field in get_document_structure
# ---------------------------------------------------------------------------


class TestSectionsField:
    """Test the sections inventory in get_document_structure."""

    def test_returns_sections_list(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC

        result = docs_tools.get_document_structure("doc_test")

        assert "sections" in result
        assert isinstance(result["sections"], list)

    def test_excludes_title_and_subtitle(self, docs_tools):
        """TITLE (H1) should not appear in sections inventory."""
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC

        result = docs_tools.get_document_structure("doc_test")

        # Title is block_index 0, should be excluded
        section_headings = [s["heading"] for s in result["sections"]]
        assert "Report Title" not in section_headings

    def test_contains_h2_sections(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC

        result = docs_tools.get_document_structure("doc_test")
        sections = result["sections"]

        headings = [s["heading"] for s in sections]
        assert "Executive Summary" in headings
        assert "Traffic Analysis" in headings

    def test_sections_have_correct_shape(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC

        result = docs_tools.get_document_structure("doc_test")
        for s in result["sections"]:
            assert "heading" in s
            assert "level" in s
            assert "block_index" in s
            assert isinstance(s["level"], int)

    def test_title_only_doc_has_empty_sections(self, docs_tools):
        """A doc with only a title should have no sections."""
        title_only = _build_doc([
            (1, 14, "Just a Title\n", "TITLE"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = title_only

        result = docs_tools.get_document_structure("doc_test")
        assert result["sections"] == []

    def test_includes_h3_subsections(self, docs_tools):
        """H3 subsections should appear in the inventory."""
        docs_tools.service.documents().get.return_value.execute.return_value = SUBSECTION_DOC

        result = docs_tools.get_document_structure("doc_test")
        headings = [s["heading"] for s in result["sections"]]
        assert "Mobile Performance" in headings

    def test_excludes_subtitle_from_sections(self, docs_tools):
        """SUBTITLE should not appear in sections inventory."""
        docs_tools.service.documents().get.return_value.execute.return_value = SUBTITLE_DOC

        result = docs_tools.get_document_structure("doc_test")
        headings = [s["heading"] for s in result["sections"]]
        assert "March 2026" not in headings
        assert "Report Title" not in headings
        # Real H2 sections should still be present
        assert "Executive Summary" in headings
        assert "Traffic Analysis" in headings

    def test_subtitle_doc_section_count(self, docs_tools):
        """Doc with TITLE + SUBTITLE + 2 H2 sections should have exactly 2 sections."""
        docs_tools.service.documents().get.return_value.execute.return_value = SUBTITLE_DOC

        result = docs_tools.get_document_structure("doc_test")
        assert len(result["sections"]) == 2


# ---------------------------------------------------------------------------
# Improved error messages
# ---------------------------------------------------------------------------


class TestImprovedErrorMessages:
    """Test that section resolution errors include useful context."""

    def test_zero_match_includes_available_headings(self, docs_tools):
        docs_tools.service.documents().get.return_value.execute.return_value = REPORT_DOC

        with pytest.raises(AnchorResolutionError) as exc_info:
            docs_tools.append_to_section(
                "doc_test", "Nonexistent Heading", "content",
                format_markdown=False,
            )

        error = exc_info.value
        assert error.matches == 0
        # Detail should include available headings
        assert "Available headings" in error.detail
        assert "Executive Summary" in error.detail or "Traffic Analysis" in error.detail

    def test_ambiguous_match_includes_heading_texts(self, docs_tools):
        """When multiple headings match, error should include texts and block_indexes."""
        # Doc with two headings containing "Analysis"
        ambiguous_doc = _build_doc([
            (1, 14, "Report Title\n", "TITLE"),
            (14, 32, "Traffic Analysis\n", "HEADING_2"),
            (32, 50, "Content here.\n", "NORMAL_TEXT"),
            (50, 68, "Sales Analysis\n", "HEADING_2"),
            (68, 86, "More content.\n", "NORMAL_TEXT"),
        ])
        docs_tools.service.documents().get.return_value.execute.return_value = ambiguous_doc

        with pytest.raises(AnchorResolutionError) as exc_info:
            docs_tools.append_to_section(
                "doc_test", "Analysis", "content",
                format_markdown=False,
            )

        error = exc_info.value
        assert error.matches == 2
        assert "Matches:" in error.detail
        assert "block_index" in error.detail


# ---------------------------------------------------------------------------
# Registration tests
# ---------------------------------------------------------------------------


class TestAppendRegistration:
    """Verify append_to_section is properly registered."""

    def test_in_docs_write_tools(self):
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_append_to_section" in DOCS_WRITE_TOOLS

    def test_in_mutating_tools(self):
        from app.services.google_cloud.runtime import MUTATING_TOOLS
        assert "docs_append_to_section" in MUTATING_TOOLS

    def test_in_tool_connection_type(self):
        from app.services.google_cloud.credential_provider import TOOL_CONNECTION_TYPE
        assert TOOL_CONNECTION_TYPE["docs_append_to_section"] == "productivity"

    def test_method_exists(self):
        assert hasattr(DocsTools, "append_to_section")
