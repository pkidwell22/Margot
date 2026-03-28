"""Unit tests for Google Docs MCP tools."""

import pytest
from unittest.mock import Mock, MagicMock, patch
from app.services.google_cloud.tools.docs_tools import DocsTools
from app.services.google_cloud.tools.workspace_helpers import (
    AnchorResolutionError,
    ExpectedTextMismatchError,
)


@pytest.fixture
def mock_credentials():
    """Create mock OAuth credentials."""
    creds = Mock()
    creds.valid = True
    return creds


@pytest.fixture
def docs_tools(mock_credentials):
    """Create DocsTools instance with mocked credentials."""
    with patch("app.services.google_cloud.tools.docs_tools.build") as mock_build:
        mock_service = MagicMock()
        mock_build.return_value = mock_service
        tools = DocsTools(credentials=mock_credentials)
        tools.service = mock_service
        yield tools


# ---------------------------------------------------------------------------
# Sample Docs API response fixtures
# ---------------------------------------------------------------------------

SAMPLE_DOC_RESPONSE = {
    "title": "Test Document",
    "revisionId": "rev_123",
    "body": {
        "content": [
            {
                "startIndex": 1,
                "endIndex": 17,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_1"},
                    "elements": [
                        {
                            "textRun": {
                                "content": "Document Title\n",
                                "textStyle": {"bold": True},
                            }
                        }
                    ],
                },
            },
            {
                "startIndex": 17,
                "endIndex": 50,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "textRun": {
                                "content": "First paragraph content.\n",
                                "textStyle": {},
                            }
                        }
                    ],
                },
            },
            {
                "startIndex": 50,
                "endIndex": 85,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "textRun": {
                                "content": "Second ",
                                "textStyle": {"bold": True},
                            }
                        },
                        {
                            "textRun": {
                                "content": "paragraph content.\n",
                                "textStyle": {},
                            }
                        },
                    ],
                },
            },
        ]
    },
}


# ---------------------------------------------------------------------------
# create_document
# ---------------------------------------------------------------------------


class TestCreateDocument:
    def test_create_document_with_content(self, docs_tools):
        docs_tools.service.documents().create().execute.return_value = {
            "documentId": "doc_123"
        }
        docs_tools.drive_service.files().get().execute.return_value = {
            "id": "doc_123",
            "name": "Gate Depot Report",
            "parents": ["root_parent"],
            "webViewLink": "https://docs.google.com/document/d/doc_123/edit",
            "mimeType": "application/vnd.google-apps.document",
        }
        docs_tools.drive_service.files().update().execute.return_value = {
            "id": "doc_123",
            "name": "Gate Depot Report",
            "parents": ["folder_456"],
            "webViewLink": "https://docs.google.com/document/d/doc_123/edit",
            "mimeType": "application/vnd.google-apps.document",
        }
        docs_tools.service.documents().get().execute.return_value = {
            "title": "Gate Depot Report",
            "revisionId": "rev_1",
        }

        result = docs_tools.create_document(
            "Gate Depot Report",
            "Monthly findings go here.",
            parent_folder_id="folder_456",
        )

        assert result["document_id"] == "doc_123"
        assert result["title"] == "Gate Depot Report"
        assert result["parent_folder_id"] == "folder_456"
        assert result["mime_type"] == "application/vnd.google-apps.document"
        docs_tools.service.documents().batchUpdate.assert_called_once()
        docs_tools.drive_service.files().update.assert_any_call(
            fileId="doc_123",
            addParents="folder_456",
            fields="id,name,parents,webViewLink,mimeType",
            removeParents="root_parent",
        )

    def test_create_document_without_content_or_folder(self, docs_tools):
        docs_tools.service.documents().create().execute.return_value = {
            "documentId": "doc_456"
        }
        docs_tools.drive_service.files().get().execute.return_value = {
            "id": "doc_456",
            "name": "Quick Note",
            "parents": ["root_parent"],
            "webViewLink": "https://docs.google.com/document/d/doc_456/edit",
            "mimeType": "application/vnd.google-apps.document",
        }
        docs_tools.service.documents().get().execute.return_value = {
            "title": "Quick Note",
            "revisionId": "rev_2",
        }

        result = docs_tools.create_document("Quick Note")

        assert result["document_id"] == "doc_456"
        assert result["parent_folder_id"] is None
        docs_tools.service.documents().batchUpdate.assert_not_called()
        docs_tools.drive_service.files().update.assert_not_called()


# ---------------------------------------------------------------------------
# get_document_structure
# ---------------------------------------------------------------------------


class TestGetDocumentStructure:
    def test_basic_structure(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SAMPLE_DOC_RESPONSE

        result = docs_tools.get_document_structure("doc_123")

        assert result["document_id"] == "doc_123"
        assert result["title"] == "Test Document"
        assert result["revision_id"] == "rev_123"
        assert result["block_count"] == 3

    def test_block_fields(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SAMPLE_DOC_RESPONSE

        result = docs_tools.get_document_structure("doc_123")
        blocks = result["blocks"]

        # Heading block
        assert blocks[0]["block_index"] == 0
        assert blocks[0]["type"] == "heading"
        assert blocks[0]["heading_level"] == 1
        assert blocks[0]["text"] == "Document Title"  # trailing \n stripped
        assert blocks[0]["start_index"] == 1
        assert blocks[0]["end_index"] == 17
        assert blocks[0]["style"]["bold"] is True

    def test_multi_run_text_concatenation(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SAMPLE_DOC_RESPONSE

        result = docs_tools.get_document_structure("doc_123")
        blocks = result["blocks"]

        # Third block has two text runs: "Second " + "paragraph content.\n"
        assert blocks[2]["text"] == "Second paragraph content."
        assert blocks[2]["style"]["bold"] is True  # from first run

    def test_paragraph_type_classification(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SAMPLE_DOC_RESPONSE

        result = docs_tools.get_document_structure("doc_123")
        blocks = result["blocks"]

        assert blocks[0]["type"] == "heading"
        assert blocks[1]["type"] == "paragraph"
        assert blocks[2]["type"] == "paragraph"

    def test_list_item_classification(self, docs_tools):
        """Test that bullet paragraphs are classified as list_item."""
        doc = {
            "title": "Test",
            "revisionId": "r1",
            "body": {
                "content": [
                    {
                        "startIndex": 1,
                        "endIndex": 10,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "bullet": {"listId": "list_1"},
                            "elements": [
                                {"textRun": {"content": "Item one\n", "textStyle": {}}}
                            ],
                        },
                    }
                ]
            },
        }
        docs_tools.service.documents().get().execute.return_value = doc

        result = docs_tools.get_document_structure("doc_123")
        assert result["blocks"][0]["type"] == "list_item"

    def test_empty_paragraphs_filtered(self, docs_tools):
        """Test that empty/whitespace-only paragraphs are excluded from blocks."""
        doc = {
            "title": "Spaced Doc",
            "revisionId": "r1",
            "body": {
                "content": [
                    {
                        "startIndex": 1,
                        "endIndex": 10,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "HEADING_1"},
                            "elements": [
                                {"textRun": {"content": "Heading\n", "textStyle": {}}}
                            ],
                        },
                    },
                    {
                        "startIndex": 10,
                        "endIndex": 11,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [
                                {"textRun": {"content": "\n", "textStyle": {}}}
                            ],
                        },
                    },
                    {
                        "startIndex": 11,
                        "endIndex": 25,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [
                                {
                                    "textRun": {
                                        "content": "Real content\n",
                                        "textStyle": {},
                                    }
                                }
                            ],
                        },
                    },
                ]
            },
        }
        docs_tools.service.documents().get().execute.return_value = doc

        result = docs_tools.get_document_structure("doc_123")
        # Empty paragraph should be filtered out
        assert result["block_count"] == 2
        assert result["blocks"][0]["text"] == "Heading"
        assert result["blocks"][0]["block_index"] == 0
        assert result["blocks"][1]["text"] == "Real content"
        assert result["blocks"][1]["block_index"] == 1  # contiguous numbering

    def test_table_cell_extraction(self, docs_tools):
        """Test that table cells are extracted as separate blocks."""
        doc = {
            "title": "Table Doc",
            "revisionId": "r1",
            "body": {
                "content": [
                    {
                        "table": {
                            "tableRows": [
                                {
                                    "tableCells": [
                                        {
                                            "content": [
                                                {
                                                    "startIndex": 5,
                                                    "endIndex": 15,
                                                    "paragraph": {
                                                        "elements": [
                                                            {
                                                                "textRun": {
                                                                    "content": "Cell A1\n",
                                                                    "textStyle": {},
                                                                }
                                                            }
                                                        ]
                                                    },
                                                }
                                            ]
                                        },
                                        {
                                            "content": [
                                                {
                                                    "startIndex": 15,
                                                    "endIndex": 25,
                                                    "paragraph": {
                                                        "elements": [
                                                            {
                                                                "textRun": {
                                                                    "content": "Cell B1\n",
                                                                    "textStyle": {},
                                                                }
                                                            }
                                                        ]
                                                    },
                                                }
                                            ]
                                        },
                                    ]
                                }
                            ]
                        }
                    }
                ]
            },
        }
        docs_tools.service.documents().get().execute.return_value = doc

        result = docs_tools.get_document_structure("doc_123")
        assert result["block_count"] == 2
        assert result["blocks"][0]["type"] == "table_cell"
        assert result["blocks"][0]["text"] == "Cell A1"
        assert result["blocks"][1]["text"] == "Cell B1"


# ---------------------------------------------------------------------------
# replace_text
# ---------------------------------------------------------------------------


class TestReplaceText:
    def test_replace_text_success(self, docs_tools):
        docs_tools.service.documents().batchUpdate().execute.return_value = {
            "replies": [{"replaceAllText": {"occurrencesChanged": 3}}]
        }
        docs_tools.service.documents().get().execute.return_value = {
            "revisionId": "rev_456"
        }

        result = docs_tools.replace_text("doc_123", "old", "new", match_case=True)

        assert result["document_id"] == "doc_123"
        assert result["replacements_made"] == 3
        assert result["revision_id"] == "rev_456"

    def test_replace_text_no_matches(self, docs_tools):
        docs_tools.service.documents().batchUpdate().execute.return_value = {
            "replies": [{"replaceAllText": {"occurrencesChanged": 0}}]
        }
        docs_tools.service.documents().get().execute.return_value = {
            "revisionId": "rev_789"
        }

        result = docs_tools.replace_text("doc_123", "missing", "new")

        assert result["replacements_made"] == 0


# ---------------------------------------------------------------------------
# edit_block
# ---------------------------------------------------------------------------


class TestEditBlock:
    def test_edit_block_by_block_index(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SAMPLE_DOC_RESPONSE
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        # After edit, re-fetch returns updated revision
        docs_tools.service.documents().get().execute.side_effect = [
            SAMPLE_DOC_RESPONSE,  # Initial fetch for anchor resolution
            {"revisionId": "rev_new"},  # Post-edit revision fetch
        ]

        result = docs_tools.edit_block(
            document_id="doc_123",
            anchor={"block_index": 1},
            expected_text="First paragraph content.",
            new_text="Updated content.",
        )

        assert result["document_id"] == "doc_123"
        assert result["old_text"] == "First paragraph content."
        assert result["new_text"] == "Updated content."
        assert result["anchor_resolved"]["block_index"] == 1
        assert result["revision_id"] == "rev_new"

    def test_edit_block_by_contains_text(self, docs_tools):
        docs_tools.service.documents().get().execute.side_effect = [
            SAMPLE_DOC_RESPONSE,
            {"revisionId": "rev_new"},
        ]
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.edit_block(
            document_id="doc_123",
            anchor={"contains_text": "Second"},
            expected_text="Second paragraph content.",
            new_text="New text.",
        )

        assert result["anchor_resolved"]["block_index"] == 2
        assert result["old_text"] == "Second paragraph content."

    def test_edit_block_expected_text_mismatch(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SAMPLE_DOC_RESPONSE

        with pytest.raises(ExpectedTextMismatchError) as exc_info:
            docs_tools.edit_block(
                document_id="doc_123",
                anchor={"block_index": 1},
                expected_text="WRONG TEXT",
                new_text="New text.",
            )
        assert exc_info.value.expected == "WRONG TEXT"
        assert exc_info.value.actual == "First paragraph content."

    def test_edit_block_ambiguous_anchor(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SAMPLE_DOC_RESPONSE

        with pytest.raises(AnchorResolutionError) as exc_info:
            docs_tools.edit_block(
                document_id="doc_123",
                anchor={"contains_text": "paragraph"},
                expected_text="anything",
                new_text="New text.",
            )
        assert exc_info.value.matches == 2

    def test_edit_block_no_match(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SAMPLE_DOC_RESPONSE

        with pytest.raises(AnchorResolutionError) as exc_info:
            docs_tools.edit_block(
                document_id="doc_123",
                anchor={"contains_text": "NONEXISTENT"},
                expected_text="anything",
                new_text="New text.",
            )
        assert exc_info.value.matches == 0

    def test_edit_block_refuses_table_cell(self, docs_tools):
        """Table cell blocks are read-only in v1 — edit_block should refuse."""
        table_doc = {
            "title": "Table Doc",
            "revisionId": "r1",
            "body": {
                "content": [
                    {
                        "table": {
                            "tableRows": [
                                {
                                    "tableCells": [
                                        {
                                            "content": [
                                                {
                                                    "startIndex": 5,
                                                    "endIndex": 15,
                                                    "paragraph": {
                                                        "elements": [
                                                            {
                                                                "textRun": {
                                                                    "content": "Cell A1\n",
                                                                    "textStyle": {},
                                                                }
                                                            }
                                                        ]
                                                    },
                                                }
                                            ]
                                        }
                                    ]
                                }
                            ]
                        }
                    }
                ]
            },
        }
        docs_tools.service.documents().get().execute.return_value = table_doc

        with pytest.raises(AnchorResolutionError) as exc_info:
            docs_tools.edit_block(
                document_id="doc_123",
                anchor={"block_index": 0},
                expected_text="Cell A1",
                new_text="Updated cell",
            )
        assert (
            "table_cell" in str(exc_info.value).lower()
            or "table cell" in str(exc_info.value).lower()
        )


# ---------------------------------------------------------------------------
# Higher-level section editing
# ---------------------------------------------------------------------------


SECTION_DOC_RESPONSE = {
    "title": "Structured Report",
    "revisionId": "rev_sections",
    "body": {
        "content": [
            {
                "startIndex": 1,
                "endIndex": 14,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_1"},
                    "elements": [
                        {"textRun": {"content": "Report Title\n", "textStyle": {}}}
                    ],
                },
            },
            {
                "startIndex": 14,
                "endIndex": 33,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_2"},
                    "elements": [
                        {"textRun": {"content": "Executive Summary\n", "textStyle": {}}}
                    ],
                },
            },
            {
                "startIndex": 33,
                "endIndex": 55,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "textRun": {
                                "content": "Summary body text.\n",
                                "textStyle": {},
                            }
                        }
                    ],
                },
            },
            {
                "startIndex": 55,
                "endIndex": 69,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_2"},
                    "elements": [
                        {"textRun": {"content": "Recommendations\n", "textStyle": {}}}
                    ],
                },
            },
            {
                "startIndex": 69,
                "endIndex": 89,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "textRun": {
                                "content": "Current recs text.\n",
                                "textStyle": {},
                            }
                        }
                    ],
                },
            },
        ]
    },
}


class TestSectionEditing:
    def test_insert_section_after_heading(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SECTION_DOC_RESPONSE
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        docs_tools.format_markdown = Mock(
            return_value={"actions": ["Heading 2 applied"]}
        )

        result = docs_tools.insert_section_after_heading(
            document_id="doc_123",
            after_heading="Executive Summary",
            section_heading="GA4 Correlation",
            content="Traffic context and revenue impact.",
            heading_level=2,
        )

        request_body = docs_tools.service.documents().batchUpdate.call_args.kwargs[
            "body"
        ]
        insert_request = request_body["requests"][0]["insertText"]
        assert insert_request["location"]["index"] == 55
        assert (
            insert_request["text"]
            == "## GA4 Correlation\n\nTraffic context and revenue impact.\n\n"
        )
        assert result["insert_at_resolved"] == 55
        assert result["format_actions"] == ["Heading 2 applied"]

    def test_replace_section_by_heading_replaces_body_only(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SECTION_DOC_RESPONSE
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        docs_tools.format_markdown = Mock(
            return_value={"actions": ["Section spacing applied"]}
        )

        result = docs_tools.replace_section_by_heading(
            document_id="doc_123",
            section_heading="Recommendations",
            content="Updated recommendation bullets.",
        )

        requests = docs_tools.service.documents().batchUpdate.call_args.kwargs["body"][
            "requests"
        ]
        assert requests[0]["deleteContentRange"]["range"] == {
            "startIndex": 69,
            "endIndex": 88,
        }
        assert requests[1]["insertText"] == {
            "location": {"index": 69},
            "text": "Updated recommendation bullets.",
        }
        assert result["body_replaced"] is True
        assert result["heading_rewritten"] is False

    def test_replace_section_by_heading_can_rewrite_heading(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = SECTION_DOC_RESPONSE
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        docs_tools.format_markdown = Mock(return_value={"actions": []})

        result = docs_tools.replace_section_by_heading(
            document_id="doc_123",
            section_heading="Recommendations",
            content="Refined action plan.",
            new_heading="GA4 Correlation",
            heading_level=3,
        )

        requests = docs_tools.service.documents().batchUpdate.call_args.kwargs["body"][
            "requests"
        ]
        assert requests[0]["deleteContentRange"]["range"] == {
            "startIndex": 55,
            "endIndex": 88,
        }
        assert requests[1]["insertText"] == {
            "location": {"index": 55},
            "text": "### GA4 Correlation\n\nRefined action plan.\n\n",
        }
        assert result["heading_rewritten"] is True

    def test_insert_section_after_heading_ambiguous_heading(self, docs_tools):
        ambiguous_doc = {
            "title": "Ambiguous",
            "revisionId": "rev_amb",
            "body": {
                "content": [
                    {
                        "startIndex": 1,
                        "endIndex": 12,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "HEADING_2"},
                            "elements": [
                                {"textRun": {"content": "Summary A\n", "textStyle": {}}}
                            ],
                        },
                    },
                    {
                        "startIndex": 12,
                        "endIndex": 23,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "HEADING_2"},
                            "elements": [
                                {"textRun": {"content": "Summary B\n", "textStyle": {}}}
                            ],
                        },
                    },
                ]
            },
        }
        docs_tools.service.documents().get().execute.return_value = ambiguous_doc

        with pytest.raises(AnchorResolutionError):
            docs_tools.insert_section_after_heading(
                document_id="doc_123",
                after_heading="Summary",
                section_heading="Next",
                content="Body",
            )
