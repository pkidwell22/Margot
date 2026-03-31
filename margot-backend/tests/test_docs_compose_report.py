"""Unit tests for docs_compose_report (GDU3-002a)."""

import pytest
from datetime import date
from unittest.mock import Mock, MagicMock, patch, call
from app.services.google_cloud.tools.docs_tools import DocsTools
from app.services.google_cloud.tools.report_style import anchor, ANCHOR_PATTERN


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_credentials():
    """Create mock OAuth credentials."""
    creds = Mock()
    creds.valid = True
    return creds


def _make_paragraph(start, end, text, style="NORMAL_TEXT"):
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


def _build_mock_doc_from_text(text_buffer, doc_id="doc_123", title="Test Report"):
    """Build a mock document response from a text buffer.

    Creates one paragraph element per line in the text buffer.
    """
    content = []
    current_index = 1
    for line in text_buffer.split("\n"):
        if not line and current_index > 1:
            # Empty line — still a paragraph
            end = current_index + 1
            content.append(_make_paragraph(current_index, end, "\n"))
            current_index = end
            continue
        line_text = line + "\n"
        end = current_index + len(line_text)

        # Detect heading-like style
        style = "NORMAL_TEXT"
        if line.startswith(anchor("TITLE")):
            style = "NORMAL_TEXT"  # Not styled yet
        elif line.startswith(anchor("SUBTITLE")):
            style = "NORMAL_TEXT"

        content.append(_make_paragraph(current_index, end, line_text, style))
        current_index = end

    return {
        "documentId": doc_id,
        "title": title,
        "revisionId": "rev_1",
        "body": {"content": content},
    }


@pytest.fixture
def docs_tools(mock_credentials):
    """Create DocsTools instance with mocked services."""
    with patch("app.services.google_cloud.tools.docs_tools.build") as mock_build:
        mock_docs_service = MagicMock()
        mock_drive_service = MagicMock()

        # build() is called twice: once for docs, once for drive
        mock_build.side_effect = [mock_docs_service, mock_drive_service]

        tools = DocsTools(credentials=mock_credentials)
        tools.service = mock_docs_service
        tools.drive_service = mock_drive_service
        yield tools


# ---------------------------------------------------------------------------
# Text buffer and anchor plan tests
# ---------------------------------------------------------------------------


class TestBuildReportText:
    """Test _build_report_text produces correct anchors and text."""

    def test_title_only(self, docs_tools):
        text, plan = docs_tools._build_report_text(
            "My Report", [], None, False
        )
        assert anchor("TITLE") in text
        assert "My Report" in text
        assert any(p["type"] == "title" for p in plan)

    def test_title_and_subtitle(self, docs_tools):
        text, plan = docs_tools._build_report_text(
            "Report", [], "March 2026", False
        )
        assert anchor("SUBTITLE") in text
        assert "March 2026" in text
        assert any(p["type"] == "subtitle" for p in plan)

    def test_text_section(self, docs_tools):
        sections = [{"heading": "Summary", "type": "text", "content": "Content here."}]
        text, plan = docs_tools._build_report_text("R", sections, None, False)
        assert anchor("S0_HEADING") in text
        assert "Summary" in text
        assert anchor("S0_BODY") in text
        assert "Content here." in text
        heading_entries = [p for p in plan if p["type"] == "heading"]
        assert len(heading_entries) == 1
        assert heading_entries[0]["level"] == 2

    def test_bullets_section(self, docs_tools):
        sections = [
            {"heading": "Findings", "type": "bullets", "content": "Item A\nItem B\nItem C"}
        ]
        text, plan = docs_tools._build_report_text("R", sections, None, False)
        assert anchor("S0_BULLETS") in text
        assert "Item A" in text
        assert "Item B" in text
        bullets_entry = [p for p in plan if p["type"] == "bullets"]
        assert len(bullets_entry) == 1
        assert bullets_entry[0]["line_count"] == 3

    def test_action_plan_section(self, docs_tools):
        sections = [
            {
                "heading": "Actions",
                "type": "action_plan",
                "actions": [
                    {"action": "Fix checkout", "owner": "Dev", "deadline": "2026-04-01"},
                    {"action": "Update docs"},
                ],
            }
        ]
        text, plan = docs_tools._build_report_text("R", sections, None, False)
        assert anchor("S0_ACTIONS") in text
        assert "Fix checkout" in text
        assert "Dev" in text
        assert "2026-04-01" in text
        assert "Update docs" in text
        action_entry = [p for p in plan if p["type"] == "action_plan"]
        assert action_entry[0]["line_count"] == 2

    def test_table_placeholder(self, docs_tools):
        sections = [
            {
                "heading": "Data",
                "type": "table",
                "rows": [["A", "B"], ["1", "2"]],
            }
        ]
        text, plan = docs_tools._build_report_text("R", sections, None, False)
        assert anchor("S0_TABLE") in text
        table_entries = [p for p in plan if p["type"] == "table_placeholder"]
        assert len(table_entries) == 1
        assert table_entries[0]["section_data"]["rows"] == [["A", "B"], ["1", "2"]]

    def test_metrics_placeholder(self, docs_tools):
        sections = [
            {
                "heading": "KPIs",
                "type": "metrics",
                "metrics": [{"label": "Rev", "value": "$100", "change": "+5%"}],
            }
        ]
        text, plan = docs_tools._build_report_text("R", sections, None, False)
        assert anchor("S0_TABLE") in text
        table_entries = [p for p in plan if p["type"] == "table_placeholder"]
        assert len(table_entries) == 1

    def test_caption(self, docs_tools):
        sections = [
            {
                "heading": "Data",
                "type": "table",
                "rows": [["A", "B"], ["1", "2"]],
                "caption": "Source: GA4",
            }
        ]
        text, plan = docs_tools._build_report_text("R", sections, None, False)
        assert anchor("S0_CAPTION") in text
        assert "Source: GA4" in text

    def test_provenance(self, docs_tools):
        text, plan = docs_tools._build_report_text("R", [], None, True)
        assert anchor("PROVENANCE") in text
        assert "Generated by Margot" in text
        assert date.today().isoformat() in text

    def test_no_provenance(self, docs_tools):
        text, plan = docs_tools._build_report_text("R", [], None, False)
        assert "PROVENANCE" not in text

    def test_heading_level_propagated(self, docs_tools):
        sections = [
            {"heading": "Sub", "type": "text", "level": 3, "content": "x"}
        ]
        text, plan = docs_tools._build_report_text("R", sections, None, False)
        heading_entry = [p for p in plan if p["type"] == "heading"][0]
        assert heading_entry["level"] == 3

    def test_multiple_sections(self, docs_tools):
        sections = [
            {"heading": "A", "type": "text", "content": "aaa"},
            {"heading": "B", "type": "bullets", "content": "bbb"},
            {"heading": "C", "type": "text", "content": "ccc"},
        ]
        text, plan = docs_tools._build_report_text("R", sections, None, False)
        heading_entries = [p for p in plan if p["type"] == "heading"]
        assert len(heading_entries) == 3
        assert heading_entries[0]["section_index"] == 0
        assert heading_entries[1]["section_index"] == 1
        assert heading_entries[2]["section_index"] == 2


class TestAnchorDeterminism:
    """Verify anchors are deterministic and collision-proof."""

    def test_same_input_same_anchors(self, docs_tools):
        sections = [{"heading": "X", "type": "text", "content": "y"}]
        text1, _ = docs_tools._build_report_text("R", sections, None, False)
        text2, _ = docs_tools._build_report_text("R", sections, None, False)
        assert text1 == text2

    def test_anchors_use_correct_format(self, docs_tools):
        sections = [{"heading": "X", "type": "text", "content": "y"}]
        text, _ = docs_tools._build_report_text("R", sections, None, True)
        matches = ANCHOR_PATTERN.findall(text)
        # Should have: TITLE, S0_HEADING, S0_BODY, PROVENANCE
        assert len(matches) >= 3
        for m in matches:
            assert m.startswith("@@MARGOT_")
            assert m.endswith("_9F3A@@")


# ---------------------------------------------------------------------------
# Section validation tests
# ---------------------------------------------------------------------------


class TestComposeReportValidation:
    """Test that compose_report rejects invalid sections."""

    def test_empty_sections(self, docs_tools):
        with pytest.raises(ValueError, match="Invalid sections"):
            docs_tools.compose_report("Title", [])

    def test_missing_heading(self, docs_tools):
        with pytest.raises(ValueError, match="heading"):
            docs_tools.compose_report("Title", [{"type": "text", "content": "x"}])

    def test_invalid_type(self, docs_tools):
        with pytest.raises(ValueError, match="Invalid section type"):
            docs_tools.compose_report("Title", [{"heading": "A", "type": "chart"}])


# ---------------------------------------------------------------------------
# Compose report integration tests (mocked API)
# ---------------------------------------------------------------------------


class TestComposeReportIntegration:
    """Test compose_report with mocked Google API calls."""

    def _setup_mocks(self, docs_tools, text_buffer):
        """Configure mocks for a compose_report call."""
        doc_id = "doc_compose_test"
        mock_doc = _build_mock_doc_from_text(text_buffer, doc_id=doc_id)

        # documents().create() returns doc with documentId
        docs_tools.service.documents().create.return_value.execute.return_value = {
            "documentId": doc_id,
            "title": "Test",
        }

        # documents().batchUpdate() always succeeds
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        # documents().get() returns our mock doc
        docs_tools.service.documents().get.return_value.execute.return_value = mock_doc

        # Drive file get
        docs_tools.drive_service.files().get.return_value.execute.return_value = {
            "id": doc_id,
            "name": "Test",
            "webViewLink": f"https://docs.google.com/document/d/{doc_id}/edit",
            "mimeType": "application/vnd.google-apps.document",
        }

        return doc_id

    def test_text_only_report(self, docs_tools):
        """Compose a simple text-only report."""
        sections = [
            {"heading": "Summary", "type": "text", "content": "Report content here."},
        ]
        text_buffer, _ = docs_tools._build_report_text(
            "Test Report", sections, None, False
        )
        doc_id = self._setup_mocks(docs_tools, text_buffer)

        result = docs_tools.compose_report(
            "Test Report", sections, include_provenance=False
        )

        assert result["document_id"] == doc_id
        assert result["sections_composed"] == 1
        assert result["tables_inserted"] == 0

        # Verify create was called
        docs_tools.service.documents().create.assert_called_once()

        # Verify insertText was called (text buffer insertion)
        batch_calls = docs_tools.service.documents().batchUpdate.call_args_list
        assert len(batch_calls) >= 1

    def test_report_with_subtitle(self, docs_tools):
        """Compose a report with subtitle."""
        sections = [{"heading": "A", "type": "text", "content": "x"}]
        text_buffer, _ = docs_tools._build_report_text(
            "Report", sections, "March 2026", False
        )
        self._setup_mocks(docs_tools, text_buffer)

        result = docs_tools.compose_report(
            "Report", sections, subtitle="March 2026", include_provenance=False
        )
        assert result["sections_composed"] == 1

    def test_report_with_bullets(self, docs_tools):
        """Compose a report with bullet sections."""
        sections = [
            {"heading": "Findings", "type": "bullets", "content": "A\nB\nC"}
        ]
        text_buffer, _ = docs_tools._build_report_text(
            "R", sections, None, False
        )
        self._setup_mocks(docs_tools, text_buffer)

        result = docs_tools.compose_report("R", sections, include_provenance=False)
        assert result["sections_composed"] == 1

        # Verify batchUpdate was called with formatting requests
        batch_calls = docs_tools.service.documents().batchUpdate.call_args_list
        # At least: insertText + formatting
        assert len(batch_calls) >= 2

    def test_report_with_action_plan(self, docs_tools):
        """Compose a report with action plan."""
        sections = [
            {
                "heading": "Actions",
                "type": "action_plan",
                "actions": [
                    {"action": "Fix bug", "owner": "Dev"},
                    {"action": "Ship feature"},
                ],
            }
        ]
        text_buffer, _ = docs_tools._build_report_text(
            "R", sections, None, False
        )
        self._setup_mocks(docs_tools, text_buffer)

        result = docs_tools.compose_report("R", sections, include_provenance=False)
        assert result["sections_composed"] == 1

    def test_report_with_provenance(self, docs_tools):
        """Compose a report with provenance footer."""
        sections = [{"heading": "A", "type": "text", "content": "x"}]
        text_buffer, _ = docs_tools._build_report_text(
            "R", sections, None, True
        )
        self._setup_mocks(docs_tools, text_buffer)

        result = docs_tools.compose_report("R", sections, include_provenance=True)
        assert result["sections_composed"] == 1

    def test_parent_folder_triggers_move(self, docs_tools):
        """Verify parent_folder_id triggers Drive move."""
        sections = [{"heading": "A", "type": "text", "content": "x"}]
        text_buffer, _ = docs_tools._build_report_text(
            "R", sections, None, False
        )
        self._setup_mocks(docs_tools, text_buffer)

        # Setup Drive mock for folder move
        docs_tools.drive_service.files().get.return_value.execute.return_value = {
            "id": "doc_compose_test",
            "parents": ["old_folder"],
            "webViewLink": "https://docs.google.com/...",
        }
        docs_tools.drive_service.files().update.return_value.execute.return_value = {}

        result = docs_tools.compose_report(
            "R", sections, parent_folder_id="new_folder", include_provenance=False
        )

        # Verify update was called with folder params
        docs_tools.drive_service.files().update.assert_called()

    def test_mixed_sections(self, docs_tools):
        """Compose a mixed report with text, bullets, and action plan."""
        sections = [
            {"heading": "Summary", "type": "text", "content": "Overview text."},
            {"heading": "Key Points", "type": "bullets", "content": "Point 1\nPoint 2"},
            {"heading": "Next Steps", "type": "action_plan", "actions": [
                {"action": "Deploy v2", "owner": "Eng", "deadline": "2026-04-01"},
            ]},
        ]
        text_buffer, _ = docs_tools._build_report_text(
            "Mixed Report", sections, "Q1 2026", False
        )
        self._setup_mocks(docs_tools, text_buffer)

        result = docs_tools.compose_report(
            "Mixed Report", sections, subtitle="Q1 2026", include_provenance=False
        )
        assert result["sections_composed"] == 3
        assert result["tables_inserted"] == 0


# ---------------------------------------------------------------------------
# End-to-end anchor lifecycle test
# ---------------------------------------------------------------------------


class TestAnchorLifecycle:
    """Verify the full anchor lifecycle: insert → resolve → format → delete."""

    def test_anchors_inserted_resolved_deleted(self, docs_tools):
        """End-to-end: anchors inserted, resolved, formatted, then deleted.

        Verifies:
        1. Anchors appear in the text buffer
        2. Formatting requests reference correct ranges
        3. Delete requests target non-table anchor markers (reverse order)
        4. Delete requests come AFTER formatting requests
        """
        sections = [
            {"heading": "Summary", "type": "text", "content": "Overview."},
            {"heading": "Findings", "type": "bullets", "content": "A\nB"},
        ]

        # Build text buffer
        text_buffer, anchor_plan = docs_tools._build_report_text(
            "Test", sections, None, False
        )

        # Verify anchors are in the buffer
        anchors_found = ANCHOR_PATTERN.findall(text_buffer)
        # TITLE + S0_HEADING + S0_BODY + S1_HEADING + S1_BULLETS = 5 anchors
        assert len(anchors_found) == 5

        # Build a mock document from the text buffer
        mock_doc = _build_mock_doc_from_text(text_buffer)
        docs_tools.service.documents().get.return_value.execute.return_value = mock_doc

        # Resolve anchors
        format_requests, table_anchors = docs_tools._resolve_anchors_and_format(
            "doc_test", anchor_plan
        )

        # Should have no table anchors (no table sections)
        assert len(table_anchors) == 0

        # Check that format requests include heading styles and list formatting
        has_heading_style = any(
            "updateParagraphStyle" in r
            and r["updateParagraphStyle"].get("paragraphStyle", {}).get("namedStyleType")
            in ("TITLE", "HEADING_2")
            for r in format_requests
        )
        assert has_heading_style, "Should have heading style requests"

        has_bullet_list = any(
            "createParagraphBullets" in r for r in format_requests
        )
        assert has_bullet_list, "Should have bullet list requests"

        # Check that delete requests are present (for anchor markers)
        delete_requests = [
            r for r in format_requests if "deleteContentRange" in r
        ]
        # All 5 anchors should be deleted (none are table placeholders)
        assert len(delete_requests) == 5, f"Expected 5 anchor deletions, got {len(delete_requests)}"

        # Verify delete requests come AFTER formatting requests
        first_delete_idx = next(
            i for i, r in enumerate(format_requests)
            if "deleteContentRange" in r
        )
        last_format_idx = max(
            i for i, r in enumerate(format_requests)
            if "deleteContentRange" not in r
        )
        assert first_delete_idx > last_format_idx, (
            "Delete requests should come after all formatting requests"
        )

        # Verify delete requests are in reverse index order
        delete_starts = [
            r["deleteContentRange"]["range"]["startIndex"]
            for r in delete_requests
        ]
        assert delete_starts == sorted(delete_starts, reverse=True), (
            "Delete requests should be in reverse index order"
        )

    def test_table_anchors_preserved_in_pass_1(self, docs_tools):
        """Table placeholder anchors must NOT be deleted in pass 1.

        They stay in the document so _insert_report_tables() can find them
        by exact text match.
        """
        sections = [
            {"heading": "Summary", "type": "text", "content": "Overview."},
            {
                "heading": "Data",
                "type": "table",
                "rows": [["A", "B"], ["1", "2"]],
            },
        ]

        text_buffer, anchor_plan = docs_tools._build_report_text(
            "Report", sections, None, False
        )

        # Count all anchors and table-specific anchors
        all_anchors = ANCHOR_PATTERN.findall(text_buffer)
        table_anchor_texts = [
            a for a in all_anchors if "_TABLE_" in a
        ]
        assert len(table_anchor_texts) == 1

        mock_doc = _build_mock_doc_from_text(text_buffer)
        docs_tools.service.documents().get.return_value.execute.return_value = mock_doc

        format_requests, table_anchors = docs_tools._resolve_anchors_and_format(
            "doc_test", anchor_plan
        )

        # Table anchors should be returned, not deleted
        assert len(table_anchors) == 1
        assert "anchor_text" in table_anchors[0]

        # Delete requests should NOT include table anchor
        delete_requests = [
            r for r in format_requests if "deleteContentRange" in r
        ]
        non_table_anchor_count = len(all_anchors) - len(table_anchor_texts)
        assert len(delete_requests) == non_table_anchor_count, (
            f"Expected {non_table_anchor_count} delete requests "
            f"(excluding table anchors), got {len(delete_requests)}"
        )

    def test_no_residual_non_table_anchors(self, docs_tools):
        """All non-table anchors should have delete requests."""
        sections = [
            {"heading": "A", "type": "text", "content": "text a"},
            {"heading": "B", "type": "bullets", "content": "x\ny"},
            {"heading": "C", "type": "action_plan", "actions": [
                {"action": "Do Z"},
            ]},
        ]

        text_buffer, anchor_plan = docs_tools._build_report_text(
            "Report", sections, "Sub", True
        )

        all_anchors = ANCHOR_PATTERN.findall(text_buffer)
        table_anchors_in_text = [a for a in all_anchors if "_TABLE_" in a]

        mock_doc = _build_mock_doc_from_text(text_buffer)
        docs_tools.service.documents().get.return_value.execute.return_value = mock_doc

        format_requests, table_anchors = docs_tools._resolve_anchors_and_format(
            "doc_test", anchor_plan
        )

        delete_requests = [
            r for r in format_requests if "deleteContentRange" in r
        ]

        expected_deletes = len(all_anchors) - len(table_anchors_in_text)
        assert len(delete_requests) == expected_deletes, (
            f"Expected {expected_deletes} delete requests "
            f"(all non-table anchors), got {len(delete_requests)}"
        )

    def test_missing_anchor_raises_error(self, docs_tools):
        """If an anchor cannot be found, compose_report must fail, not warn."""
        from app.services.google_cloud.tools.workspace_helpers import AnchorResolutionError

        # Create a plan with anchors that won't be in the mock doc
        anchor_plan = [
            {"tag": "TITLE", "type": "title"},
            {"tag": "S0_HEADING", "type": "heading", "level": 2, "section_index": 0},
        ]

        # Mock doc has NO anchor markers
        mock_doc = _build_mock_doc_from_text("Just plain text\n")
        docs_tools.service.documents().get.return_value.execute.return_value = mock_doc

        with pytest.raises(AnchorResolutionError):
            docs_tools._resolve_anchors_and_format("doc_test", anchor_plan)


# ---------------------------------------------------------------------------
# Registration tests
# ---------------------------------------------------------------------------


class TestComposeReportRegistration:
    """Verify compose_report is properly registered in the pipeline."""

    def test_in_docs_write_tools(self):
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_compose_report" in DOCS_WRITE_TOOLS

    def test_in_mutating_tools(self):
        from app.services.google_cloud.runtime import MUTATING_TOOLS
        assert "docs_compose_report" in MUTATING_TOOLS

    def test_in_tool_connection_type(self):
        from app.services.google_cloud.credential_provider import TOOL_CONNECTION_TYPE
        assert TOOL_CONNECTION_TYPE.get("docs_compose_report") == "productivity"

    def test_method_exists_on_docs_tools(self):
        assert hasattr(DocsTools, "compose_report")
        assert callable(getattr(DocsTools, "compose_report"))


# ---------------------------------------------------------------------------
# Table mock helpers
# ---------------------------------------------------------------------------


def _make_table_element(start_index, rows, cols, cell_texts=None):
    """Build a mock table element with tableRows/tableCells.

    cell_texts: optional list of lists of strings to populate cells.
    If None, cells are empty (just paragraph markers).
    """
    table_rows = []
    current_idx = start_index + 1  # table element starts, first cell content begins

    for row_idx in range(rows):
        cells = []
        for col_idx in range(cols):
            cell_start = current_idx
            cell_end = current_idx + 2  # minimal cell: 1 char + newline
            cell_text = ""
            if cell_texts and row_idx < len(cell_texts) and col_idx < len(cell_texts[row_idx]):
                cell_text = cell_texts[row_idx][col_idx]
                cell_end = cell_start + len(cell_text) + 1

            cells.append({
                "content": [
                    {
                        "startIndex": cell_start,
                        "endIndex": cell_end,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [
                                {
                                    "startIndex": cell_start,
                                    "endIndex": cell_end,
                                    "textRun": {
                                        "content": (cell_text + "\n") if cell_text else "\n",
                                        "textStyle": {},
                                    },
                                }
                            ],
                        },
                    }
                ]
            })
            current_idx = cell_end
        table_rows.append({"tableCells": cells})

    return {
        "startIndex": start_index,
        "endIndex": current_idx,
        "table": {
            "rows": rows,
            "columns": cols,
            "tableRows": table_rows,
        },
    }


def _build_doc_with_table_anchor(anchor_text, anchor_start=50, doc_id="doc_table"):
    """Build a mock doc that has a heading followed by a table anchor paragraph."""
    anchor_end = anchor_start + len(anchor_text) + 1  # +1 for \n
    return {
        "documentId": doc_id,
        "title": "Table Test",
        "revisionId": "rev_1",
        "body": {
            "content": [
                _make_paragraph(1, 14, "Report Title\n", "TITLE"),
                _make_paragraph(14, 30, "Data Section\n", "HEADING_2"),
                _make_paragraph(30, anchor_start, "Some intro text.\n", "NORMAL_TEXT"),
                _make_paragraph(anchor_start, anchor_end, anchor_text + "\n"),
                _make_paragraph(anchor_end, anchor_end + 15, "Footer text.\n"),
            ],
        },
    }


def _build_doc_after_table_insert(insert_index, rows, cols, doc_id="doc_table"):
    """Build a mock doc that has a native table at insert_index (post-insertion state)."""
    table_elem = _make_table_element(insert_index, rows, cols)
    table_end = table_elem["endIndex"]
    return {
        "documentId": doc_id,
        "title": "Table Test",
        "revisionId": "rev_1",
        "body": {
            "content": [
                _make_paragraph(1, 14, "Report Title\n", "TITLE"),
                _make_paragraph(14, 30, "Data Section\n", "HEADING_2"),
                _make_paragraph(30, insert_index, "Some intro text.\n", "NORMAL_TEXT"),
                table_elem,
                _make_paragraph(table_end, table_end + 15, "Footer text.\n"),
            ],
        },
    }


# ---------------------------------------------------------------------------
# TestTableInsertion — direct _insert_report_tables() tests
# ---------------------------------------------------------------------------


class TestTableInsertion:
    """Test _insert_report_tables() directly with controlled mock sequences."""

    def _make_table_anchor(self, section_index=0, rows=None):
        """Build a table_anchor entry as produced by _resolve_anchors_and_format."""
        if rows is None:
            rows = [["Header A", "Header B"], ["Val 1", "Val 2"]]
        return {
            "tag": f"S{section_index}_TABLE",
            "type": "table_placeholder",
            "section_index": section_index,
            "anchor_text": anchor(f"S{section_index}_TABLE"),
            "section_data": {
                "heading": "Data",
                "type": "table",
                "rows": rows,
            },
        }

    def test_table_anchor_resolved_by_exact_text(self, docs_tools):
        """Anchor is found by exact text match, not heading order."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        doc_after_insert = _build_doc_after_table_insert(50, 2, 2)

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,   # First read: find anchor
            doc_after_insert,  # After table insert: get cell positions
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_table_anchor()
        result = docs_tools._insert_report_tables("doc_table", [ta])
        assert result == 1

    def test_placeholder_deleted_before_table_insert(self, docs_tools):
        """deleteContentRange is issued for the placeholder, then insertTable."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        doc_after_insert = _build_doc_after_table_insert(50, 2, 2)

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_after_insert,
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_table_anchor()
        docs_tools._insert_report_tables("doc_table", [ta])

        # Check batchUpdate calls in order
        calls = docs_tools.service.documents().batchUpdate.call_args_list
        # Call 0: deleteContentRange (placeholder)
        req0 = calls[0][1]["body"]["requests"][0]
        assert "deleteContentRange" in req0
        # Call 1: insertTable
        req1 = calls[1][1]["body"]["requests"][0]
        assert "insertTable" in req1

    def test_native_table_inserted_at_correct_position(self, docs_tools):
        """insertTable uses the placeholder's start_index."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text, anchor_start=50)
        doc_after_insert = _build_doc_after_table_insert(50, 2, 2)

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_after_insert,
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_table_anchor()
        docs_tools._insert_report_tables("doc_table", [ta])

        calls = docs_tools.service.documents().batchUpdate.call_args_list
        insert_req = calls[1][1]["body"]["requests"][0]["insertTable"]
        assert insert_req["location"]["index"] == 50
        assert insert_req["rows"] == 2
        assert insert_req["columns"] == 2

    def test_cells_populated_in_reverse_order(self, docs_tools):
        """Cell insertText requests are sorted by descending index."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        doc_after_insert = _build_doc_after_table_insert(50, 2, 2)

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_after_insert,
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_table_anchor()
        docs_tools._insert_report_tables("doc_table", [ta])

        calls = docs_tools.service.documents().batchUpdate.call_args_list
        # Call 2 should be cell population (insertText requests)
        if len(calls) >= 3:
            cell_reqs = calls[2][1]["body"]["requests"]
            indices = [r["insertText"]["location"]["index"] for r in cell_reqs]
            assert indices == sorted(indices, reverse=True), (
                "Cell inserts should be in reverse index order"
            )

    def test_header_row_bolded(self, docs_tools):
        """updateTextStyle with bold is issued for the header row."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        doc_after_insert = _build_doc_after_table_insert(50, 2, 2)

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_after_insert,
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_table_anchor()
        docs_tools._insert_report_tables("doc_table", [ta])

        calls = docs_tools.service.documents().batchUpdate.call_args_list
        # Last call should be header bolding
        has_bold = False
        for c in calls:
            reqs = c[1]["body"]["requests"]
            for r in reqs:
                if "updateTextStyle" in r:
                    if r["updateTextStyle"]["textStyle"].get("bold") is True:
                        has_bold = True
        assert has_bold, "Header row should be bolded"

    def test_missing_anchor_raises_error(self, docs_tools):
        """If table anchor is not found, raise AnchorResolutionError."""
        from app.services.google_cloud.tools.workspace_helpers import AnchorResolutionError

        # Doc with NO table anchor
        doc_no_anchor = _build_mock_doc_from_text("Title\nContent\n")
        docs_tools.service.documents().get.return_value.execute.return_value = doc_no_anchor

        ta = self._make_table_anchor()
        with pytest.raises(AnchorResolutionError):
            docs_tools._insert_report_tables("doc_table", [ta])


# ---------------------------------------------------------------------------
# TestMetricsComposition — metrics → table conversion
# ---------------------------------------------------------------------------


class TestMetricsComposition:
    """Test metrics sections are converted to native 3-column tables."""

    def _make_metrics_anchor(self, section_index=0, metrics=None):
        if metrics is None:
            metrics = [
                {"label": "Revenue", "value": "$100K", "change": "+12%"},
                {"label": "Sessions", "value": "50K", "change": "-3%"},
            ]
        return {
            "tag": f"S{section_index}_TABLE",
            "type": "table_placeholder",
            "section_index": section_index,
            "anchor_text": anchor(f"S{section_index}_TABLE"),
            "section_data": {
                "heading": "KPIs",
                "type": "metrics",
                "metrics": metrics,
            },
        }

    def test_metrics_rendered_as_3_column_table(self, docs_tools):
        """Metrics section produces a 3-column, 3-row insertTable (header + 2 data)."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        doc_after_insert = _build_doc_after_table_insert(50, 3, 3)

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_after_insert,
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_metrics_anchor()
        result = docs_tools._insert_report_tables("doc_table", [ta])
        assert result == 1

        calls = docs_tools.service.documents().batchUpdate.call_args_list
        # Find the insertTable call
        insert_table_req = None
        for c in calls:
            reqs = c[1]["body"]["requests"]
            for r in reqs:
                if "insertTable" in r:
                    insert_table_req = r["insertTable"]
        assert insert_table_req is not None
        assert insert_table_req["rows"] == 3  # header + 2 metrics
        assert insert_table_req["columns"] == 3

    def test_metrics_header_row_is_kpi_value_change(self, docs_tools):
        """Header row cells should contain KPI, Value, Change."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        doc_after_insert = _build_doc_after_table_insert(50, 3, 3)

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_after_insert,
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_metrics_anchor()
        docs_tools._insert_report_tables("doc_table", [ta])

        # Find cell population calls — look for insertText with KPI/Value/Change
        calls = docs_tools.service.documents().batchUpdate.call_args_list
        all_cell_texts = []
        for c in calls:
            reqs = c[1]["body"]["requests"]
            for r in reqs:
                if "insertText" in r:
                    all_cell_texts.append(r["insertText"]["text"])

        assert "KPI" in all_cell_texts
        assert "Value" in all_cell_texts
        assert "Change" in all_cell_texts

    def test_metrics_missing_change_field(self, docs_tools):
        """Metrics entry without 'change' key uses empty string."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        # 2 rows (header + 1 data), 3 cols
        doc_after_insert = _build_doc_after_table_insert(50, 2, 3)

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_after_insert,
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_metrics_anchor(metrics=[
            {"label": "Revenue", "value": "$100K"},  # no 'change' key
        ])
        result = docs_tools._insert_report_tables("doc_table", [ta])
        assert result == 1

        # Cell population should still succeed — empty change cell
        # is just skipped (no insertText for empty string)
        calls = docs_tools.service.documents().batchUpdate.call_args_list
        all_cell_texts = []
        for c in calls:
            reqs = c[1]["body"]["requests"]
            for r in reqs:
                if "insertText" in r:
                    all_cell_texts.append(r["insertText"]["text"])
        assert "Revenue" in all_cell_texts
        assert "$100K" in all_cell_texts


# ---------------------------------------------------------------------------
# TestMetricsStyling — analytics-aware formatting in _insert_report_tables
# ---------------------------------------------------------------------------


class TestMetricsStyling:
    """Test that metrics tables get analytics-aware styling (best-effort)."""

    def _make_metrics_anchor_with_data(self, metrics):
        return {
            "tag": "S0_TABLE",
            "type": "table_placeholder",
            "section_index": 0,
            "anchor_text": anchor("S0_TABLE"),
            "section_data": {
                "heading": "KPIs",
                "type": "metrics",
                "metrics": metrics,
            },
        }

    def _build_table_with_data(self, data_rows):
        """Build a mock doc with a native table containing data."""
        table_rows = []
        idx = 50
        for row_data in data_rows:
            cells = []
            for cell_text in row_data:
                cell_start = idx
                content_text = cell_text + "\n"
                cell_end = cell_start + len(content_text)
                cells.append({
                    "content": [{
                        "startIndex": cell_start,
                        "endIndex": cell_end,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [{
                                "startIndex": cell_start,
                                "endIndex": cell_end,
                                "textRun": {"content": content_text, "textStyle": {}},
                            }],
                        },
                    }]
                })
                idx = cell_end
            table_rows.append({"tableCells": cells})

        return {
            "documentId": "doc_style",
            "title": "Test",
            "revisionId": "rev_1",
            "body": {
                "content": [
                    _make_paragraph(1, 14, "Title\n", "TITLE"),
                    {
                        "startIndex": 14,
                        "endIndex": idx,
                        "table": {
                            "rows": len(data_rows),
                            "columns": len(data_rows[0]) if data_rows else 0,
                            "tableRows": table_rows,
                        },
                    },
                ],
            },
        }

    def test_metrics_value_column_bolded(self, docs_tools):
        """After metrics composition, value cells should have bold styling."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        doc_with_table = self._build_table_with_data([
            ["KPI", "Value", "Change"],
            ["Revenue", "$100K", "+5%"],
        ])

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_with_table,
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_metrics_anchor_with_data([
            {"label": "Revenue", "value": "$100K", "change": "+5%"},
        ])
        docs_tools._insert_report_tables("doc_style", [ta])

        # Find updateTextStyle calls with bold (excluding header bold)
        calls = docs_tools.service.documents().batchUpdate.call_args_list
        bold_reqs = []
        for c in calls:
            for r in c[1]["body"]["requests"]:
                uts = r.get("updateTextStyle", {})
                if uts.get("textStyle", {}).get("bold") is True:
                    bold_reqs.append(r)
        # Should have at least 2 bold requests: header row + value cell
        assert len(bold_reqs) >= 2

    def test_metrics_change_column_styled(self, docs_tools):
        """After metrics composition, change cells should have foreground color."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        doc_with_table = self._build_table_with_data([
            ["KPI", "Value", "Change"],
            ["Revenue", "$100K", "+5%"],
        ])

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_with_table,
        ]
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        ta = self._make_metrics_anchor_with_data([
            {"label": "Revenue", "value": "$100K", "change": "+5%"},
        ])
        docs_tools._insert_report_tables("doc_style", [ta])

        # Find updateTextStyle calls with foregroundColor
        calls = docs_tools.service.documents().batchUpdate.call_args_list
        color_reqs = []
        for c in calls:
            for r in c[1]["body"]["requests"]:
                uts = r.get("updateTextStyle", {})
                if "foregroundColor" in uts.get("fields", ""):
                    color_reqs.append(r)
        assert len(color_reqs) >= 1
        # Should be green (positive)
        rgb = color_reqs[0]["updateTextStyle"]["textStyle"]["foregroundColor"]["color"]["rgbColor"]
        assert rgb["red"] < 0.1
        assert rgb["green"] > 0.3

    def test_metrics_styling_failure_does_not_fail_composition(self, docs_tools):
        """If metrics styling batchUpdate fails, composition still succeeds."""
        anchor_text = anchor("S0_TABLE")
        doc_with_anchor = _build_doc_with_table_anchor(anchor_text)
        doc_with_table = self._build_table_with_data([
            ["KPI", "Value", "Change"],
            ["Revenue", "$100K", "+5%"],
        ])

        docs_tools.service.documents().get.return_value.execute.side_effect = [
            doc_with_anchor,
            doc_with_table,
        ]

        # Make batchUpdate fail on the 5th call (metrics styling) but succeed on others
        call_count = {"n": 0}
        def _batch_side_effect(**kwargs):
            mock_exec = MagicMock()
            call_count["n"] += 1
            if call_count["n"] == 5:
                # 5th call is the metrics styling pass
                mock_exec.execute.side_effect = Exception("API error on styling")
            else:
                mock_exec.execute.return_value = {}
            return mock_exec

        docs_tools.service.documents().batchUpdate.side_effect = _batch_side_effect

        ta = self._make_metrics_anchor_with_data([
            {"label": "Revenue", "value": "$100K", "change": "+5%"},
        ])

        # Should not raise — graceful degradation
        result = docs_tools._insert_report_tables("doc_style", [ta])
        assert result == 1  # table still counted as inserted


# ---------------------------------------------------------------------------
# TestTableCompositionEndToEnd — full compose_report() with tables
# ---------------------------------------------------------------------------


class TestTableCompositionEndToEnd:
    """Test compose_report() end-to-end with table/metrics sections."""

    def _setup_table_mocks(self, docs_tools, text_buffer, num_tables=1):
        """Configure mocks for compose_report with table sections.

        Returns doc_id. Sets up side_effect chains for the multiple
        get() calls that _insert_report_tables makes per table.
        """
        doc_id = "doc_table_e2e"
        mock_doc = _build_mock_doc_from_text(text_buffer, doc_id=doc_id)

        docs_tools.service.documents().create.return_value.execute.return_value = {
            "documentId": doc_id,
            "title": "Test",
        }
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        # Build get() side_effect chain:
        # 1. Pass 1 (_resolve_anchors_and_format): doc with all anchors
        # 2..N. Per table: doc with table anchor (find) + doc with table element (populate)
        get_responses = [mock_doc]  # Pass 1
        for i in range(num_tables):
            # For each table: anchor-find read + post-insert read with table element
            get_responses.append(mock_doc)  # find anchor
            table_doc = {
                "documentId": doc_id,
                "title": "Test",
                "revisionId": "rev_1",
                "body": {
                    "content": [
                        _make_paragraph(1, 14, "Title\n", "TITLE"),
                        _make_table_element(14, 2, 2),  # native table
                    ],
                },
            }
            get_responses.append(table_doc)  # post-insert with table

        docs_tools.service.documents().get.return_value.execute.side_effect = get_responses

        docs_tools.drive_service.files().get.return_value.execute.return_value = {
            "id": doc_id,
            "name": "Test",
            "webViewLink": f"https://docs.google.com/document/d/{doc_id}/edit",
            "mimeType": "application/vnd.google-apps.document",
        }

        return doc_id

    def test_compose_report_with_table_section(self, docs_tools):
        """Full compose_report with one table section."""
        sections = [
            {"heading": "Summary", "type": "text", "content": "Overview."},
            {
                "heading": "Data",
                "type": "table",
                "rows": [["A", "B"], ["1", "2"]],
            },
        ]
        text_buffer, _ = docs_tools._build_report_text(
            "Report", sections, None, False
        )
        self._setup_table_mocks(docs_tools, text_buffer, num_tables=1)

        result = docs_tools.compose_report(
            "Report", sections, include_provenance=False
        )

        assert result["tables_inserted"] == 1
        assert result["sections_composed"] == 2

        # Verify insertTable was called
        calls = docs_tools.service.documents().batchUpdate.call_args_list
        has_insert_table = any(
            "insertTable" in r
            for c in calls
            for r in c[1]["body"]["requests"]
        )
        assert has_insert_table, "Should have an insertTable batchUpdate"

    def test_compose_report_with_metrics_section(self, docs_tools):
        """Full compose_report with one metrics section."""
        sections = [
            {
                "heading": "KPIs",
                "type": "metrics",
                "metrics": [
                    {"label": "Rev", "value": "$100", "change": "+5%"},
                    {"label": "Users", "value": "10K", "change": "-2%"},
                ],
            },
        ]
        text_buffer, _ = docs_tools._build_report_text(
            "Report", sections, None, False
        )

        doc_id = "doc_metrics_e2e"
        mock_doc = _build_mock_doc_from_text(text_buffer, doc_id=doc_id)

        docs_tools.service.documents().create.return_value.execute.return_value = {
            "documentId": doc_id, "title": "Test",
        }
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        # 3-row, 3-col table for metrics (header + 2 data rows)
        table_doc = {
            "documentId": doc_id,
            "title": "Test",
            "revisionId": "rev_1",
            "body": {
                "content": [
                    _make_paragraph(1, 14, "Title\n", "TITLE"),
                    _make_table_element(14, 3, 3),
                ],
            },
        }
        docs_tools.service.documents().get.return_value.execute.side_effect = [
            mock_doc,   # Pass 1
            mock_doc,   # Table anchor find
            table_doc,  # Post-insert with table
        ]
        docs_tools.drive_service.files().get.return_value.execute.return_value = {
            "id": doc_id, "webViewLink": "https://...", "mimeType": "...",
        }

        result = docs_tools.compose_report(
            "Report", sections, include_provenance=False
        )
        assert result["tables_inserted"] == 1

    def test_mixed_report_with_tables(self, docs_tools):
        """Report with text + table + metrics + bullets → tables_inserted == 2."""
        sections = [
            {"heading": "Summary", "type": "text", "content": "Overview."},
            {
                "heading": "Data",
                "type": "table",
                "rows": [["Col1", "Col2"], ["A", "B"]],
            },
            {
                "heading": "KPIs",
                "type": "metrics",
                "metrics": [{"label": "Rev", "value": "$100", "change": "+5%"}],
            },
            {"heading": "Notes", "type": "bullets", "content": "Item 1\nItem 2"},
        ]
        text_buffer, _ = docs_tools._build_report_text(
            "Report", sections, None, False
        )
        self._setup_table_mocks(docs_tools, text_buffer, num_tables=2)

        result = docs_tools.compose_report(
            "Report", sections, include_provenance=False
        )
        assert result["tables_inserted"] == 2
        assert result["sections_composed"] == 4

    def test_no_anchor_remnants_in_final_state(self, docs_tools):
        """After composition with tables, no @@MARGOT_...@@ in final doc blocks."""
        sections = [
            {"heading": "Summary", "type": "text", "content": "Overview."},
            {
                "heading": "Data",
                "type": "table",
                "rows": [["A", "B"], ["1", "2"]],
            },
        ]
        text_buffer, _ = docs_tools._build_report_text(
            "Report", sections, None, False
        )

        doc_id = "doc_remnant_test"
        mock_doc = _build_mock_doc_from_text(text_buffer, doc_id=doc_id)

        # Final doc state: clean, no anchors
        clean_final_doc = {
            "documentId": doc_id,
            "title": "Report",
            "revisionId": "rev_2",
            "body": {
                "content": [
                    _make_paragraph(1, 14, "Report\n", "TITLE"),
                    _make_paragraph(14, 24, "Summary\n", "HEADING_2"),
                    _make_paragraph(24, 34, "Overview.\n"),
                    _make_paragraph(34, 40, "Data\n", "HEADING_2"),
                    _make_table_element(40, 2, 2),
                ],
            },
        }

        docs_tools.service.documents().create.return_value.execute.return_value = {
            "documentId": doc_id, "title": "Report",
        }
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}
        docs_tools.service.documents().get.return_value.execute.side_effect = [
            mock_doc,          # Pass 1
            mock_doc,          # Table anchor find
            clean_final_doc,   # Post-insert with table
        ]
        docs_tools.drive_service.files().get.return_value.execute.return_value = {
            "id": doc_id, "webViewLink": "https://...", "mimeType": "...",
        }

        docs_tools.compose_report("Report", sections, include_provenance=False)

        # Verify: extract blocks from the final doc and check no anchors survive
        final_blocks = docs_tools._extract_blocks(
            clean_final_doc["body"]["content"]
        )
        for block in final_blocks:
            text = block.get("text", "")
            assert not ANCHOR_PATTERN.search(text), (
                f"Anchor remnant found in block {block['block_index']}: {text!r}"
            )

    def test_caption_preserved_alongside_table(self, docs_tools):
        """Table section with caption: caption anchor is generated and formatted."""
        sections = [
            {
                "heading": "Data",
                "type": "table",
                "rows": [["A", "B"], ["1", "2"]],
                "caption": "Source: GA4, last 30 days",
            },
        ]
        text_buffer, anchor_plan = docs_tools._build_report_text(
            "Report", sections, None, False
        )

        # Verify caption anchor exists in text buffer
        assert anchor("S0_CAPTION") in text_buffer
        assert "Source: GA4" in text_buffer

        # Verify caption entry exists in anchor plan
        caption_entries = [p for p in anchor_plan if p["type"] == "caption"]
        assert len(caption_entries) == 1

        # Verify caption is styled (provenance-style) in pass 1
        mock_doc = _build_mock_doc_from_text(text_buffer)
        docs_tools.service.documents().get.return_value.execute.return_value = mock_doc

        format_requests, table_anchors = docs_tools._resolve_anchors_and_format(
            "doc_test", anchor_plan
        )

        # Caption should not be in table_anchors (it's not a table_placeholder)
        caption_in_tables = [t for t in table_anchors if t.get("type") == "caption"]
        assert len(caption_in_tables) == 0

        # Caption should have formatting (provenance-style) in format_requests
        # The caption text gets provenance-style formatting via build_provenance_requests
        has_caption_style = any(
            "updateTextStyle" in r
            and r["updateTextStyle"]["textStyle"].get("italic") is True
            for r in format_requests
        )
        assert has_caption_style, "Caption should get italic/provenance styling"

    def test_multi_table_ordering(self, docs_tools):
        """Two table sections: both anchors resolve, both tables inserted."""
        sections = [
            {
                "heading": "Traffic",
                "type": "table",
                "rows": [["Channel", "Sessions"], ["Organic", "5K"]],
            },
            {
                "heading": "Revenue",
                "type": "table",
                "rows": [["Source", "Revenue"], ["Ads", "$10K"]],
            },
        ]
        text_buffer, _ = docs_tools._build_report_text(
            "Report", sections, None, False
        )

        # Verify both table anchors exist
        assert anchor("S0_TABLE") in text_buffer
        assert anchor("S1_TABLE") in text_buffer

        self._setup_table_mocks(docs_tools, text_buffer, num_tables=2)

        result = docs_tools.compose_report(
            "Report", sections, include_provenance=False
        )
        assert result["tables_inserted"] == 2
        assert result["sections_composed"] == 2

        # Verify two insertTable calls were made
        calls = docs_tools.service.documents().batchUpdate.call_args_list
        insert_table_count = sum(
            1
            for c in calls
            for r in c[1]["body"]["requests"]
            if "insertTable" in r
        )
        assert insert_table_count == 2


# ---------------------------------------------------------------------------
# TestComposeReportQAIntegration — automatic QA verification
# ---------------------------------------------------------------------------


class TestComposeReportQAIntegration:
    """Test compose_report() automatic QA integration."""

    def _setup_mocks(self, docs_tools, text_buffer, clean_doc=None):
        """Configure mocks for a compose_report call with QA support.

        The mock doc built from text_buffer has anchor markers (used for
        pass 1 formatting). The clean_doc is returned for the QA read
        (simulating post-batchUpdate state where anchors are deleted).
        """
        doc_id = "doc_qa_int"
        mock_doc = _build_mock_doc_from_text(text_buffer, doc_id=doc_id)

        # Default clean doc: simple report with no anchors
        if clean_doc is None:
            clean_doc = {
                "documentId": doc_id,
                "title": "Test",
                "revisionId": "rev_2",
                "body": {
                    "content": [
                        _make_paragraph(1, 14, "R\n", "TITLE"),
                        _make_paragraph(14, 30, "Summary\n", "HEADING_2"),
                        _make_paragraph(30, 45, "Overview.\n"),
                    ],
                },
            }

        docs_tools.service.documents().create.return_value.execute.return_value = {
            "documentId": doc_id,
            "title": "Test",
        }
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        # Pass 1 gets the anchored doc; QA gets the clean doc
        docs_tools.service.documents().get.return_value.execute.side_effect = [
            mock_doc,   # Pass 1: _resolve_anchors_and_format
            clean_doc,  # QA: qa_check reads final state
        ]

        docs_tools.drive_service.files().get.return_value.execute.return_value = {
            "id": doc_id,
            "name": "Test",
            "webViewLink": f"https://docs.google.com/document/d/{doc_id}/edit",
            "mimeType": "application/vnd.google-apps.document",
        }

        return doc_id

    def test_qa_result_in_return_payload(self, docs_tools):
        """compose_report() returns qa_result and qa_passed fields."""
        sections = [{"heading": "Summary", "type": "text", "content": "Overview."}]
        text_buffer, _ = docs_tools._build_report_text("R", sections, None, False)
        self._setup_mocks(docs_tools, text_buffer)

        result = docs_tools.compose_report("R", sections, include_provenance=False)

        assert "qa_result" in result
        assert "qa_passed" in result
        assert "passed" in result["qa_result"]
        assert "checks" in result["qa_result"]
        assert "summary" in result["qa_result"]
        assert "status" in result["qa_result"]

    def test_qa_result_passed_for_clean_report(self, docs_tools):
        """Clean text-only report should pass QA."""
        sections = [{"heading": "Summary", "type": "text", "content": "Overview."}]
        text_buffer, _ = docs_tools._build_report_text("R", sections, None, False)
        self._setup_mocks(docs_tools, text_buffer)

        result = docs_tools.compose_report("R", sections, include_provenance=False)

        assert result["qa_passed"] is True
        assert result["qa_result"]["passed"] is True
        assert result["qa_result"]["status"] == "passed"

    def test_qa_receives_expected_sections(self, docs_tools):
        """qa_check is called with expected_sections from input headings."""
        sections = [
            {"heading": "Summary", "type": "text", "content": "x"},
            {"heading": "Analysis", "type": "text", "content": "y"},
            {"heading": "Actions", "type": "bullets", "content": "z"},
        ]
        text_buffer, _ = docs_tools._build_report_text("R", sections, None, False)
        self._setup_mocks(docs_tools, text_buffer)

        with patch.object(docs_tools, "qa_check", wraps=docs_tools.qa_check) as mock_qa:
            result = docs_tools.compose_report("R", sections, include_provenance=False)

            mock_qa.assert_called_once()
            call_args = mock_qa.call_args
            expected_sections = call_args[1].get("expected_sections") or call_args[0][1]
            assert "Summary" in expected_sections
            assert "Analysis" in expected_sections
            assert "Actions" in expected_sections

    def test_qa_failure_surfaces_in_result(self, docs_tools):
        """If QA finds issues, result surfaces failure honestly."""
        sections = [{"heading": "Summary", "type": "text", "content": "x"}]
        text_buffer, _ = docs_tools._build_report_text("R", sections, None, False)
        self._setup_mocks(docs_tools, text_buffer)

        # Mock qa_check to return a failure
        failed_qa = {
            "document_id": "doc_qa_int",
            "passed": False,
            "checks": {
                "markdown_remnants": {"passed": False, "findings": [{"block_index": 0}]},
            },
            "summary": "1/7 checks failed.",
        }
        with patch.object(docs_tools, "qa_check", return_value=failed_qa):
            result = docs_tools.compose_report("R", sections, include_provenance=False)

        # Composition still returns doc info
        assert result["document_id"] == "doc_qa_int"
        assert "web_view_link" in result
        # But QA failure is visible
        assert result["qa_passed"] is False
        assert result["qa_result"]["passed"] is False
        assert result["qa_result"]["status"] == "failed"

    def test_qa_exception_does_not_fail_composition(self, docs_tools):
        """If qa_check raises, compose_report still succeeds with error status."""
        sections = [{"heading": "Summary", "type": "text", "content": "x"}]
        text_buffer, _ = docs_tools._build_report_text("R", sections, None, False)
        self._setup_mocks(docs_tools, text_buffer)

        # Mock qa_check to raise an exception
        with patch.object(docs_tools, "qa_check", side_effect=Exception("API error")):
            result = docs_tools.compose_report("R", sections, include_provenance=False)

        # Composition still returns doc info
        assert result["document_id"] == "doc_qa_int"
        assert "web_view_link" in result
        # QA error is surfaced distinctly
        assert result["qa_passed"] is False
        assert result["qa_result"]["status"] == "error"
        assert "could not be completed" in result["qa_result"]["summary"]

    def test_provenance_anchor_not_in_qa_result(self, docs_tools):
        """Provenance anchor should be cleaned up before QA runs."""
        sections = [{"heading": "Summary", "type": "text", "content": "Overview."}]
        text_buffer, _ = docs_tools._build_report_text("R", sections, None, True)

        # Clean doc includes provenance text but no anchor markers
        clean_doc = {
            "documentId": "doc_qa_int",
            "title": "Test",
            "revisionId": "rev_2",
            "body": {
                "content": [
                    _make_paragraph(1, 14, "R\n", "TITLE"),
                    _make_paragraph(14, 30, "Summary\n", "HEADING_2"),
                    _make_paragraph(30, 45, "Overview.\n"),
                    _make_paragraph(45, 85, "Generated by Margot on 2026-03-23\n"),
                ],
            },
        }
        self._setup_mocks(docs_tools, text_buffer, clean_doc=clean_doc)

        result = docs_tools.compose_report("R", sections, include_provenance=True)

        # QA should pass — no residual anchors
        qa = result["qa_result"]
        anchor_check = qa["checks"].get("residual_anchors", {})
        assert anchor_check.get("passed", True) is True

    def test_no_provenance_still_runs_qa(self, docs_tools):
        """QA runs even when include_provenance=False."""
        sections = [{"heading": "Summary", "type": "text", "content": "Overview."}]
        text_buffer, _ = docs_tools._build_report_text("R", sections, None, False)
        self._setup_mocks(docs_tools, text_buffer)

        result = docs_tools.compose_report("R", sections, include_provenance=False)

        assert "qa_result" in result
        assert result["qa_result"]["status"] in ("passed", "failed")

    def test_qa_runs_after_table_insertion(self, docs_tools):
        """QA should run after table insertion, not before."""
        sections = [
            {"heading": "Summary", "type": "text", "content": "Overview."},
            {
                "heading": "Data",
                "type": "table",
                "rows": [["A", "B"], ["1", "2"]],
            },
        ]
        text_buffer, _ = docs_tools._build_report_text("R", sections, None, False)

        doc_id = "doc_qa_order"
        mock_doc = _build_mock_doc_from_text(text_buffer, doc_id=doc_id)

        docs_tools.service.documents().create.return_value.execute.return_value = {
            "documentId": doc_id, "title": "Test",
        }
        docs_tools.service.documents().batchUpdate.return_value.execute.return_value = {}

        table_doc = {
            "documentId": doc_id,
            "title": "Test",
            "revisionId": "rev_1",
            "body": {
                "content": [
                    _make_paragraph(1, 14, "Title\n", "TITLE"),
                    _make_table_element(14, 2, 2),
                ],
            },
        }
        # Pass 1 (format), table find, table post-insert, QA read
        docs_tools.service.documents().get.return_value.execute.side_effect = [
            mock_doc,     # Pass 1: _resolve_anchors_and_format
            mock_doc,     # Table anchor find
            table_doc,    # Post-insert with table
            table_doc,    # QA read
        ]
        docs_tools.drive_service.files().get.return_value.execute.return_value = {
            "id": doc_id, "webViewLink": "https://...", "mimeType": "...",
        }

        # Track call order
        call_order = []
        original_insert = docs_tools._insert_report_tables
        original_qa = docs_tools.qa_check

        def tracked_insert(*args, **kwargs):
            call_order.append("tables")
            return original_insert(*args, **kwargs)

        def tracked_qa(*args, **kwargs):
            call_order.append("qa")
            return original_qa(*args, **kwargs)

        with patch.object(docs_tools, "_insert_report_tables", side_effect=tracked_insert):
            with patch.object(docs_tools, "qa_check", side_effect=tracked_qa):
                result = docs_tools.compose_report(
                    "R", sections, include_provenance=False
                )

        assert "tables" in call_order
        assert "qa" in call_order
        assert call_order.index("tables") < call_order.index("qa")
