"""Unit tests for Google Docs formatting tools (Phase 2 MVP)."""

import pytest
from unittest.mock import Mock, MagicMock, patch
from app.services.google_cloud.tools.docs_tools import DocsTools, _parse_hex_color
from app.services.google_cloud.tools.workspace_helpers import (
    AnchorResolutionError,
    resolve_formatting_target,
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
# Sample document fixtures
# ---------------------------------------------------------------------------

SAMPLE_FORMAT_DOC = {
    "title": "Format Test",
    "revisionId": "rev_fmt",
    "body": {
        "content": [
            {
                "startIndex": 1,
                "endIndex": 14,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_1"},
                    "elements": [
                        {
                            "startIndex": 1,
                            "endIndex": 14,
                            "textRun": {
                                "content": "Introduction\n",
                                "textStyle": {"bold": True},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 14,
                "endIndex": 55,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 14,
                            "endIndex": 30,
                            "textRun": {
                                "content": "The key metric ",
                                "textStyle": {},
                            },
                        },
                        {
                            "startIndex": 30,
                            "endIndex": 55,
                            "textRun": {
                                "content": "is revenue growth rate.\n",
                                "textStyle": {},
                            },
                        },
                    ],
                },
            },
            {
                "startIndex": 55,
                "endIndex": 72,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_2"},
                    "elements": [
                        {
                            "startIndex": 55,
                            "endIndex": 72,
                            "textRun": {
                                "content": "Recommendations\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 72,
                "endIndex": 100,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 72,
                            "endIndex": 100,
                            "textRun": {
                                "content": "Increase key metric by 20%.\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 100,
                "endIndex": 112,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_2"},
                    "elements": [
                        {
                            "startIndex": 100,
                            "endIndex": 112,
                            "textRun": {
                                "content": "Conclusion\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 112,
                "endIndex": 130,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 112,
                            "endIndex": 130,
                            "textRun": {
                                "content": "Final thoughts.\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
        ]
    },
}


def _mock_doc_response(docs_tools):
    """Set up mock to return SAMPLE_FORMAT_DOC for documents().get()."""
    docs_tools.service.documents().get().execute.return_value = SAMPLE_FORMAT_DOC
    docs_tools.service.documents().batchUpdate().execute.return_value = {}


# ---------------------------------------------------------------------------
# TestFormatText
# ---------------------------------------------------------------------------


class TestFormatText:
    def test_format_text_bold(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.format_text(
            "doc_123", target={"block_index": 1}, bold=True
        )

        assert result["document_id"] == "doc_123"
        assert result["target_resolved"]["start_index"] == 14
        assert result["target_resolved"]["end_index"] == 55
        assert "bold" in result["fields_updated"]
        docs_tools.service.documents().batchUpdate.assert_called()

    def test_format_text_italic_and_underline(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.format_text(
            "doc_123", target={"block_index": 0}, italic=True, underline=True
        )

        assert "italic" in result["fields_updated"]
        assert "underline" in result["fields_updated"]
        assert len(result["fields_updated"]) == 2

    def test_format_text_font_size(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.format_text(
            "doc_123", target={"block_index": 0}, font_size=18
        )

        assert "fontSize" in result["fields_updated"]
        # Verify the batchUpdate request shape
        call_args = docs_tools.service.documents().batchUpdate.call_args
        body = call_args[1]["body"] if "body" in call_args[1] else call_args[0][0]
        request = body["requests"][0]["updateTextStyle"]
        assert request["textStyle"]["fontSize"] == {"magnitude": 18, "unit": "PT"}

    def test_format_text_foreground_color(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.format_text(
            "doc_123", target={"block_index": 0}, foreground_color="#FF0000"
        )

        assert "foregroundColor" in result["fields_updated"]

    def test_format_text_link(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.format_text(
            "doc_123",
            target={"text": "key metric", "occurrence": 1},
            link_url="https://example.com",
        )

        assert "link" in result["fields_updated"]
        # Exact text span targeting: "key metric" starts at index 18 in the run
        # "The key metric " starts at 14, "key metric" is at offset 4 → abs 18
        assert result["target_resolved"]["start_index"] == 18
        assert result["target_resolved"]["end_index"] == 28

    def test_format_text_by_exact_text_span(self, docs_tools):
        """text target resolves to exact substring, not block-wide."""
        _mock_doc_response(docs_tools)

        result = docs_tools.format_text(
            "doc_123", target={"text": "revenue growth rate"}, bold=True
        )

        # Concatenated paragraph: "The key metric is revenue growth rate.\n"
        # starts at abs 14, "revenue" at offset 18 → abs 32
        assert result["target_resolved"]["start_index"] == 32
        assert result["target_resolved"]["end_index"] == 51

    def test_format_text_by_text_with_occurrence(self, docs_tools):
        """occurrence parameter selects the Nth match."""
        _mock_doc_response(docs_tools)

        # "key metric" appears in both block 1 and block 3
        result = docs_tools.format_text(
            "doc_123",
            target={"text": "key metric", "occurrence": 2},
            bold=True,
        )

        # Second occurrence is in "Increase key metric by 20%.\n"
        # run starts at 72, "Increase " is 9 chars → 81
        assert result["target_resolved"]["start_index"] == 81
        assert result["target_resolved"]["end_index"] == 91

    def test_format_text_by_text_with_section_heading_scope(self, docs_tools):
        """section_heading scopes search to heading section."""
        _mock_doc_response(docs_tools)

        result = docs_tools.format_text(
            "doc_123",
            target={
                "text": "key metric",
                "occurrence": 1,
                "section_heading": "Recommendations",
            },
            bold=True,
        )

        # Only the "key metric" within Recommendations section should match
        assert result["target_resolved"]["start_index"] == 81
        assert result["target_resolved"]["end_index"] == 91

    def test_format_text_ambiguous_target_fails_without_occurrence(self, docs_tools):
        """Multiple matches without explicit occurrence must fail."""
        _mock_doc_response(docs_tools)

        # "key metric" appears twice — without occurrence, must fail
        with pytest.raises(AnchorResolutionError) as exc_info:
            docs_tools.format_text(
                "doc_123", target={"text": "key metric"}, bold=True
            )
        assert exc_info.value.matches == 2

    def test_format_text_no_match(self, docs_tools):
        _mock_doc_response(docs_tools)

        with pytest.raises(AnchorResolutionError) as exc_info:
            docs_tools.format_text(
                "doc_123", target={"text": "NONEXISTENT"}, bold=True
            )
        assert exc_info.value.matches == 0

    def test_format_text_fields_mask_only_includes_set_params(self, docs_tools):
        """Only non-None params appear in fields mask."""
        _mock_doc_response(docs_tools)

        result = docs_tools.format_text(
            "doc_123", target={"block_index": 0}, bold=True
        )

        assert result["fields_updated"] == ["bold"]

    def test_format_text_no_params_returns_empty(self, docs_tools):
        """No formatting params = no batchUpdate call, empty fields."""
        _mock_doc_response(docs_tools)

        result = docs_tools.format_text(
            "doc_123", target={"block_index": 0}
        )

        assert result["fields_updated"] == []
        # batchUpdate should NOT be called for the format request
        # (it may be called for doc fetch though)


# ---------------------------------------------------------------------------
# TestFormatParagraph
# ---------------------------------------------------------------------------


class TestFormatParagraph:
    def test_format_paragraph_heading_level(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.format_paragraph(
            "doc_123", target={"block_index": 1}, named_style="HEADING_2"
        )

        assert result["document_id"] == "doc_123"
        assert "namedStyleType" in result["fields_updated"]
        call_args = docs_tools.service.documents().batchUpdate.call_args
        body = call_args[1]["body"] if "body" in call_args[1] else call_args[0][0]
        request = body["requests"][0]["updateParagraphStyle"]
        assert request["paragraphStyle"]["namedStyleType"] == "HEADING_2"
        assert request["fields"] == "namedStyleType"

    def test_format_paragraph_alignment(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.format_paragraph(
            "doc_123", target={"block_index": 0}, alignment="CENTER"
        )

        assert "alignment" in result["fields_updated"]

    def test_format_paragraph_spacing(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.format_paragraph(
            "doc_123",
            target={"block_index": 1},
            line_spacing=1.5,
            space_above=12,
            space_below=6,
        )

        assert "lineSpacing" in result["fields_updated"]
        assert "spaceAbove" in result["fields_updated"]
        assert "spaceBelow" in result["fields_updated"]
        call_args = docs_tools.service.documents().batchUpdate.call_args
        body = call_args[1]["body"] if "body" in call_args[1] else call_args[0][0]
        para_style = body["requests"][0]["updateParagraphStyle"]["paragraphStyle"]
        assert para_style["lineSpacing"] == 150  # 1.5 * 100

    def test_format_paragraph_by_heading_section(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.format_paragraph(
            "doc_123",
            target={"heading_section": "Recommendations"},
            alignment="JUSTIFIED",
        )

        # Recommendations section: start=55, extends to Conclusion heading at 100
        assert result["target_resolved"]["start_index"] == 55
        assert result["target_resolved"]["end_index"] == 100

    def test_format_paragraph_heading_section_extends_to_next_heading(self, docs_tools):
        """heading_section stops at next same-or-higher level heading."""
        _mock_doc_response(docs_tools)

        result = docs_tools.format_paragraph(
            "doc_123",
            target={"heading_section": "Introduction"},
            alignment="START",
        )

        # Introduction is H1 (level 1), next heading is Recommendations H2 (level 2)
        # H2 is lower level than H1, so section extends past it
        # Next H1 or same-level heading... there is none, so extends to doc end
        # Actually: H1 level=1, H2 level=2. 2 > 1, so NOT same-or-higher.
        # Section extends to end of doc.
        assert result["target_resolved"]["start_index"] == 1
        assert result["target_resolved"]["end_index"] == 130

    def test_format_paragraph_ambiguous_heading(self, docs_tools):
        """Two headings with same text raises error."""
        _mock_doc_response(docs_tools)

        # No duplicate headings in sample, but we can test non-existent
        with pytest.raises(AnchorResolutionError):
            docs_tools.format_paragraph(
                "doc_123",
                target={"heading_section": "NONEXISTENT"},
                named_style="HEADING_1",
            )


# ---------------------------------------------------------------------------
# TestApplyList
# ---------------------------------------------------------------------------


class TestApplyList:
    def test_apply_list_bullet(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.apply_list(
            "doc_123", target={"block_index": 3}, list_type="BULLET"
        )

        assert result["document_id"] == "doc_123"
        assert result["list_type"] == "BULLET"
        call_args = docs_tools.service.documents().batchUpdate.call_args
        body = call_args[1]["body"] if "body" in call_args[1] else call_args[0][0]
        request = body["requests"][0]
        assert "createParagraphBullets" in request
        assert request["createParagraphBullets"]["bulletPreset"] == "BULLET_DISC_CIRCLE_SQUARE"

    def test_apply_list_numbered(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.apply_list(
            "doc_123", target={"block_index": 3}, list_type="NUMBER"
        )

        assert result["list_type"] == "NUMBER"
        call_args = docs_tools.service.documents().batchUpdate.call_args
        body = call_args[1]["body"] if "body" in call_args[1] else call_args[0][0]
        request = body["requests"][0]
        assert request["createParagraphBullets"]["bulletPreset"] == "NUMBERED_DECIMAL_ALPHA_ROMAN"

    def test_apply_list_remove(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.apply_list(
            "doc_123", target={"block_index": 3}, list_type="REMOVE"
        )

        assert result["list_type"] == "REMOVE"
        call_args = docs_tools.service.documents().batchUpdate.call_args
        body = call_args[1]["body"] if "body" in call_args[1] else call_args[0][0]
        request = body["requests"][0]
        assert "deleteParagraphBullets" in request

    def test_apply_list_by_block_index(self, docs_tools):
        _mock_doc_response(docs_tools)

        result = docs_tools.apply_list(
            "doc_123", target={"block_index": 1}
        )

        assert result["target_resolved"]["start_index"] == 14
        assert result["target_resolved"]["end_index"] == 55


# ---------------------------------------------------------------------------
# TestTargetResolution (via workspace_helpers.resolve_formatting_target)
# ---------------------------------------------------------------------------


def _extract_blocks_and_content():
    """Extract blocks and content from SAMPLE_FORMAT_DOC for direct testing."""
    from app.services.google_cloud.tools.docs_tools import DocsTools
    content = SAMPLE_FORMAT_DOC["body"]["content"]
    # Use a temporary instance to extract blocks
    with patch("app.services.google_cloud.tools.docs_tools.build"):
        tools = DocsTools(credentials=Mock())
        blocks = tools._extract_blocks(content)
    doc_end = content[-1]["endIndex"]
    return blocks, content, doc_end


class TestTargetResolution:
    def test_resolve_range_target(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        start, end = resolve_formatting_target(
            blocks, {"start_index": 14, "end_index": 55}, content, doc_end
        )
        assert start == 14
        assert end == 55

    def test_resolve_range_out_of_bounds(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        with pytest.raises(AnchorResolutionError):
            resolve_formatting_target(
                blocks, {"start_index": 0, "end_index": 9999}, content, doc_end
            )

    def test_resolve_block_index_target(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        start, end = resolve_formatting_target(
            blocks, {"block_index": 2}, content, doc_end
        )
        # Block 2 is "Recommendations" heading
        assert start == 55
        assert end == 72

    def test_resolve_block_index_not_found(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_formatting_target(
                blocks, {"block_index": 99}, content, doc_end
            )
        assert exc_info.value.matches == 0

    def test_resolve_text_exact_span(self):
        """text target resolves to exact substring char offsets."""
        blocks, content, doc_end = _extract_blocks_and_content()
        start, end = resolve_formatting_target(
            blocks, {"text": "revenue growth rate"}, content, doc_end
        )
        # Concatenated paragraph: "The key metric is revenue growth rate.\n"
        # para starts at abs 14, "revenue" at offset 18 → abs 32
        assert start == 32
        assert end == 51

    def test_resolve_text_occurrence_2(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        start, end = resolve_formatting_target(
            blocks,
            {"text": "key metric", "occurrence": 2},
            content,
            doc_end,
        )
        # Second occurrence in "Increase key metric by 20%.\n" at run start 72
        # "Increase " = 9 chars → 81
        assert start == 81
        assert end == 91

    def test_resolve_text_occurrence_too_high(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_formatting_target(
                blocks,
                {"text": "key metric", "occurrence": 5},
                content,
                doc_end,
            )
        assert exc_info.value.matches == 2  # only 2 exist

    def test_resolve_text_section_scoped(self):
        """section_heading scoping limits search to that heading's section."""
        blocks, content, doc_end = _extract_blocks_and_content()
        start, end = resolve_formatting_target(
            blocks,
            {"text": "key metric", "section_heading": "Recommendations"},
            content,
            doc_end,
        )
        # Only the occurrence inside Recommendations section (55-100)
        assert start == 81
        assert end == 91

    def test_resolve_heading_section_target(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        start, end = resolve_formatting_target(
            blocks, {"heading_section": "Recommendations"}, content, doc_end
        )
        # Recommendations (H2) extends until Conclusion (H2)
        assert start == 55
        assert end == 100

    def test_resolve_heading_section_to_end_of_doc(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        start, end = resolve_formatting_target(
            blocks, {"heading_section": "Conclusion"}, content, doc_end
        )
        # Conclusion (H2) is last heading — extends to end of doc
        assert start == 100
        assert end == doc_end

    def test_resolve_ambiguous_heading_fails(self):
        """Two headings matching the same text should fail."""
        # Create blocks with duplicate heading text
        blocks = [
            {"block_index": 0, "type": "heading", "heading_level": 2,
             "text": "Section", "start_index": 1, "end_index": 10},
            {"block_index": 1, "type": "paragraph", "heading_level": None,
             "text": "Content", "start_index": 10, "end_index": 20},
            {"block_index": 2, "type": "heading", "heading_level": 2,
             "text": "Section", "start_index": 20, "end_index": 30},
        ]
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_formatting_target(
                blocks, {"heading_section": "Section"}, [], 30
            )
        assert exc_info.value.matches == 2

    def test_resolve_out_of_range_fails(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        with pytest.raises(AnchorResolutionError):
            resolve_formatting_target(
                blocks, {"start_index": -1, "end_index": 50}, content, doc_end
            )

    def test_idempotent_heading_format(self, docs_tools):
        """Applying same heading level twice should not error."""
        _mock_doc_response(docs_tools)

        # First application
        result1 = docs_tools.format_paragraph(
            "doc_123", target={"block_index": 0}, named_style="HEADING_1"
        )
        assert result1["fields_updated"] == ["namedStyleType"]

        # Second application (idempotent)
        result2 = docs_tools.format_paragraph(
            "doc_123", target={"block_index": 0}, named_style="HEADING_1"
        )
        assert result2["fields_updated"] == ["namedStyleType"]


# ---------------------------------------------------------------------------
# TestParseHexColor
# ---------------------------------------------------------------------------


class TestParseHexColor:
    def test_valid_hex(self):
        rgb = _parse_hex_color("#FF0000")
        assert abs(rgb["red"] - 1.0) < 0.01
        assert abs(rgb["green"] - 0.0) < 0.01
        assert abs(rgb["blue"] - 0.0) < 0.01

    def test_valid_hex_no_hash(self):
        rgb = _parse_hex_color("00FF00")
        assert abs(rgb["green"] - 1.0) < 0.01

    def test_invalid_hex(self):
        with pytest.raises(ValueError):
            _parse_hex_color("#GG0000")

    def test_short_hex(self):
        with pytest.raises(ValueError):
            _parse_hex_color("#FFF")


# ---------------------------------------------------------------------------
# TestAmbiguousTextTargeting
# ---------------------------------------------------------------------------


class TestAmbiguousTextTargeting:
    """Verify that multi-match text targets fail without explicit occurrence."""

    def test_multi_match_without_occurrence_fails(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_formatting_target(
                blocks, {"text": "key metric"}, content, doc_end
            )
        assert exc_info.value.matches == 2
        assert "occurrence" in exc_info.value.detail.lower()

    def test_multi_match_with_explicit_occurrence_succeeds(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        start, end = resolve_formatting_target(
            blocks, {"text": "key metric", "occurrence": 1}, content, doc_end
        )
        assert start == 18
        assert end == 28

    def test_single_match_without_occurrence_succeeds(self):
        blocks, content, doc_end = _extract_blocks_and_content()
        # "revenue growth rate" appears only once — no ambiguity
        start, end = resolve_formatting_target(
            blocks, {"text": "revenue growth rate"}, content, doc_end
        )
        assert start == 32
        assert end == 51


# ---------------------------------------------------------------------------
# TestCrossRunMatching
# ---------------------------------------------------------------------------

CROSS_RUN_DOC = {
    "title": "Cross Run Doc",
    "revisionId": "rev_cr",
    "body": {
        "content": [
            {
                "startIndex": 1,
                "endIndex": 30,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 1,
                            "endIndex": 11,
                            "textRun": {
                                "content": "Click the ",
                                "textStyle": {},
                            },
                        },
                        {
                            "startIndex": 11,
                            "endIndex": 17,
                            "textRun": {
                                "content": "submit",
                                "textStyle": {"bold": True},
                            },
                        },
                        {
                            "startIndex": 17,
                            "endIndex": 30,
                            "textRun": {
                                "content": " button now.\n",
                                "textStyle": {},
                            },
                        },
                    ],
                },
            },
        ]
    },
}


class TestCrossRunMatching:
    """Text matches spanning adjacent runs must resolve correctly."""

    def test_match_spanning_two_runs(self):
        """'the submit' spans run boundary between 'Click the ' and 'submit'."""
        content = CROSS_RUN_DOC["body"]["content"]
        with patch("app.services.google_cloud.tools.docs_tools.build"):
            tools = DocsTools(credentials=Mock())
            blocks = tools._extract_blocks(content)
        doc_end = content[-1]["endIndex"]

        start, end = resolve_formatting_target(
            blocks, {"text": "the submit"}, content, doc_end
        )
        # "the " ends run 1 at offset 7 in "Click the " → abs 8
        # "submit" starts run 2 at abs 11
        # Concatenated: "Click the submit button now.\n"
        # "the submit" starts at offset 6 in concat → abs 1 + 6 = 7
        assert start == 7
        assert end == 17

    def test_match_spanning_three_runs(self):
        """'submit button' spans the bold run and next run."""
        content = CROSS_RUN_DOC["body"]["content"]
        with patch("app.services.google_cloud.tools.docs_tools.build"):
            tools = DocsTools(credentials=Mock())
            blocks = tools._extract_blocks(content)
        doc_end = content[-1]["endIndex"]

        start, end = resolve_formatting_target(
            blocks, {"text": "submit button"}, content, doc_end
        )
        assert start == 11
        assert end == 24


# ---------------------------------------------------------------------------
# TestListTypeValidation
# ---------------------------------------------------------------------------


class TestListTypeValidation:
    def test_invalid_list_type_raises(self, docs_tools):
        _mock_doc_response(docs_tools)
        with pytest.raises(ValueError, match="Invalid list_type"):
            docs_tools.apply_list(
                "doc_123", target={"block_index": 1}, list_type="CHECKBOX"
            )

    def test_valid_list_types(self, docs_tools):
        for lt in ["BULLET", "NUMBER", "REMOVE", "bullet", "number", "remove"]:
            _mock_doc_response(docs_tools)
            result = docs_tools.apply_list(
                "doc_123", target={"block_index": 1}, list_type=lt
            )
            assert result["list_type"] == lt.upper()


# ---------------------------------------------------------------------------
# TestTextRunsVerification
# ---------------------------------------------------------------------------


class TestTextRunsVerification:
    """Verify that get_document_structure returns run-level formatting detail."""

    def test_text_runs_present_in_blocks(self, docs_tools):
        _mock_doc_response(docs_tools)
        result = docs_tools.get_document_structure("doc_123")
        block = result["blocks"][0]  # Introduction heading
        assert "text_runs" in block
        assert len(block["text_runs"]) >= 1

    def test_text_runs_contain_style_detail(self, docs_tools):
        _mock_doc_response(docs_tools)
        result = docs_tools.get_document_structure("doc_123")
        # Block 0: Introduction heading, bold
        run = result["blocks"][0]["text_runs"][0]
        assert run["bold"] is True
        assert "start_index" in run
        assert "end_index" in run
        assert "text" in run

    def test_text_runs_multi_run_block(self, docs_tools):
        _mock_doc_response(docs_tools)
        result = docs_tools.get_document_structure("doc_123")
        # Block 1 has two runs: "The key metric " (plain) + "is revenue growth rate." (plain)
        block1 = result["blocks"][1]
        assert len(block1["text_runs"]) == 2

    def test_cross_run_doc_style_detail(self, docs_tools):
        """Verify bold/plain runs are correctly reported."""
        docs_tools.service.documents().get().execute.return_value = CROSS_RUN_DOC
        result = docs_tools.get_document_structure("doc_123")
        runs = result["blocks"][0]["text_runs"]
        # Run 1: "Click the " — not bold
        assert runs[0]["bold"] is False
        # Run 2: "submit" — bold
        assert runs[1]["bold"] is True
        assert runs[1]["text"] == "submit"
        # Run 3: " button now." — not bold
        assert runs[2]["bold"] is False


# ---------------------------------------------------------------------------
# TestDocsWriteTools
# ---------------------------------------------------------------------------


class TestDocsWriteTools:
    """Verify formatting tools are in DOCS_WRITE_TOOLS for verify-after-write."""

    def test_formatting_tools_in_docs_write_tools(self):
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_format_text" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_format_paragraph" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_apply_list" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_format_markdown" in DOCS_WRITE_TOOLS


# ---------------------------------------------------------------------------
# TestFormatMarkdown — end-to-end markdown cleanup
# ---------------------------------------------------------------------------

MARKDOWN_REPORT_DOC = {
    "title": "Light Exports Performance Report",
    "revisionId": "rev_md",
    "body": {
        "content": [
            {
                "startIndex": 1,
                "endIndex": 50,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 1,
                            "endIndex": 50,
                            "textRun": {
                                "content": "# Light Exports Performance Report: 2024 vs 2025\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 50,
                "endIndex": 54,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 50,
                            "endIndex": 54,
                            "textRun": {
                                "content": "---\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 54,
                "endIndex": 76,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 54,
                            "endIndex": 76,
                            "textRun": {
                                "content": "## Executive Summary\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 76,
                "endIndex": 130,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 76,
                            "endIndex": 130,
                            "textRun": {
                                "content": "Revenue grew by **20%** with *strong* Q4 performance.\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 130,
                "endIndex": 152,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 130,
                            "endIndex": 152,
                            "textRun": {
                                "content": "### Key Achievements\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 152,
                "endIndex": 177,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 152,
                            "endIndex": 177,
                            "textRun": {
                                "content": "- Expanded to 3 markets\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 177,
                "endIndex": 200,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 177,
                            "endIndex": 200,
                            "textRun": {
                                "content": "- Reduced churn by 15%\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 200,
                "endIndex": 220,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 200,
                            "endIndex": 220,
                            "textRun": {
                                "content": "1. Launch campaign\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
            {
                "startIndex": 220,
                "endIndex": 260,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [
                        {
                            "startIndex": 220,
                            "endIndex": 260,
                            "textRun": {
                                "content": "| Metric | 2024 | 2025 | Change |\n",
                                "textStyle": {},
                            },
                        }
                    ],
                },
            },
        ]
    },
}


class TestFormatMarkdown:
    """Test the deterministic markdown-to-Docs cleanup pass."""

    def test_heading_markers_removed(self, docs_tools):
        """# and ## markers should trigger heading style + marker deletion."""
        docs_tools.service.documents().get().execute.return_value = MARKDOWN_REPORT_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.format_markdown("doc_123")

        assert result["document_id"] == "doc_123"
        # Should have heading actions
        heading_actions = [a for a in result["actions"] if "Heading" in a]
        assert len(heading_actions) >= 3  # H1, H2, H3

        # Verify batchUpdate was called
        assert docs_tools.service.documents().batchUpdate.call_count >= 1

        # Collect all requests from all batchUpdate calls
        all_requests = []
        for call in docs_tools.service.documents().batchUpdate.call_args_list:
            body = call.kwargs.get("body") or (call.args[0] if call.args else {})
            if isinstance(body, dict) and "requests" in body:
                all_requests.extend(body["requests"])

        # Should contain updateParagraphStyle for headings
        para_style_requests = [
            r for r in all_requests if "updateParagraphStyle" in r
        ]
        assert len(para_style_requests) >= 3

        # Should contain deleteContentRange for marker removal
        delete_requests = [
            r for r in all_requests if "deleteContentRange" in r
        ]
        assert len(delete_requests) >= 3  # heading markers + hr line

    def test_horizontal_rule_removed(self, docs_tools):
        """Standalone --- lines should be deleted."""
        docs_tools.service.documents().get().execute.return_value = MARKDOWN_REPORT_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.format_markdown("doc_123")

        hr_actions = [a for a in result["actions"] if "horizontal rule" in a.lower()]
        assert len(hr_actions) >= 1

    def test_bullet_list_converted(self, docs_tools):
        """Lines starting with - should become native bullets."""
        docs_tools.service.documents().get().execute.return_value = MARKDOWN_REPORT_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.format_markdown("doc_123")

        bullet_actions = [a for a in result["actions"] if "Bullet" in a]
        assert len(bullet_actions) >= 2  # "- Expanded..." and "- Reduced..."

        # Verify createParagraphBullets in requests
        all_requests = []
        for call in docs_tools.service.documents().batchUpdate.call_args_list:
            body = call.kwargs.get("body") or (call.args[0] if call.args else {})
            if isinstance(body, dict) and "requests" in body:
                all_requests.extend(body["requests"])
        bullet_requests = [
            r for r in all_requests if "createParagraphBullets" in r
        ]
        assert len(bullet_requests) >= 2

    def test_numbered_list_converted(self, docs_tools):
        """Lines starting with 1. should become native numbered lists."""
        docs_tools.service.documents().get().execute.return_value = MARKDOWN_REPORT_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.format_markdown("doc_123")

        numbered_actions = [a for a in result["actions"] if "Numbered" in a]
        assert len(numbered_actions) >= 1

    def test_inline_emphasis_converted(self, docs_tools):
        """**bold** and *italic* markers should be converted."""
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        # Multiple get() calls: initial check, structural, tables, inline, code blocks, polish
        docs_tools.service.documents().get().execute.side_effect = [
            MARKDOWN_REPORT_DOC,  # initial markdown check
            MARKDOWN_REPORT_DOC,  # structural cleanup
            MARKDOWN_REPORT_DOC,  # table conversion
            MARKDOWN_REPORT_DOC,  # inline transforms
            MARKDOWN_REPORT_DOC,  # code blocks
            MARKDOWN_REPORT_DOC,  # report layout polish
        ]

        result = docs_tools.format_markdown("doc_123")

        bold_actions = [a for a in result["actions"] if "Bold" in a]
        italic_actions = [a for a in result["actions"] if "Italic" in a]
        assert len(bold_actions) >= 1  # **20%**
        assert len(italic_actions) >= 1  # *strong*

    def test_incomplete_pipe_table_not_converted(self, docs_tools):
        """A single pipe-table line without separator/body is not a valid table."""
        docs_tools.service.documents().get().execute.return_value = MARKDOWN_REPORT_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.format_markdown("doc_123")

        # MARKDOWN_REPORT_DOC has only one pipe line (no separator/body rows)
        # so it's not a valid markdown table — has_tables should be False
        assert result["has_tables"] is False
        assert result["tables_converted"] == 0

    def test_no_markdown_returns_clean(self, docs_tools):
        """A doc with no markdown patterns should return cleanly."""
        plain_doc = {
            "title": "Plain Doc",
            "revisionId": "rev_p",
            "body": {
                "content": [
                    {
                        "startIndex": 1,
                        "endIndex": 20,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [
                                {
                                    "startIndex": 1,
                                    "endIndex": 20,
                                    "textRun": {
                                        "content": "Just plain text.\n",
                                        "textStyle": {},
                                    },
                                }
                            ],
                        },
                    }
                ]
            },
        }
        docs_tools.service.documents().get().execute.return_value = plain_doc

        result = docs_tools.format_markdown("doc_123")

        assert result["has_tables"] is False
        assert "No markdown patterns detected" in result["actions"][0]

    def test_format_markdown_calls_batch_update(self, docs_tools):
        """Verify that batchUpdate is actually called (not skipped)."""
        docs_tools.service.documents().get().execute.return_value = MARKDOWN_REPORT_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        docs_tools.format_markdown("doc_123")

        # At least one batchUpdate call must happen for structural changes
        assert docs_tools.service.documents().batchUpdate.call_count >= 1

    def test_format_markdown_in_write_tools(self):
        """docs_format_markdown must be in DOCS_WRITE_TOOLS."""
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_format_markdown" in DOCS_WRITE_TOOLS

    def test_format_markdown_in_connection_type(self):
        """docs_format_markdown routes to productivity connection."""
        from app.services.google_cloud.credential_provider import TOOL_CONNECTION_TYPE
        assert TOOL_CONNECTION_TYPE["docs_format_markdown"] == "productivity"

    def test_format_markdown_in_mutating_tools(self):
        """docs_format_markdown is in MUTATING_TOOLS."""
        from app.services.google_cloud.runtime import MUTATING_TOOLS
        assert "docs_format_markdown" in MUTATING_TOOLS

    def test_contiguous_numbered_list_single_range(self, docs_tools):
        """Contiguous numbered list items should be merged into one range.

        This prevents each item from restarting at "1." and instead produces
        a continuous 1, 2, 3 sequence via a single createParagraphBullets
        request spanning the full range.
        """
        numbered_doc = {
            "title": "Steps Doc",
            "revisionId": "rev_n",
            "body": {
                "content": [
                    {
                        "startIndex": 1,
                        "endIndex": 20,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [{
                                "startIndex": 1, "endIndex": 20,
                                "textRun": {"content": "1. First step here\n", "textStyle": {}},
                            }],
                        },
                    },
                    {
                        "startIndex": 20,
                        "endIndex": 40,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [{
                                "startIndex": 20, "endIndex": 40,
                                "textRun": {"content": "2. Second step here\n", "textStyle": {}},
                            }],
                        },
                    },
                    {
                        "startIndex": 40,
                        "endIndex": 58,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [{
                                "startIndex": 40, "endIndex": 58,
                                "textRun": {"content": "3. Third step now\n", "textStyle": {}},
                            }],
                        },
                    },
                ]
            },
        }
        docs_tools.service.documents().get().execute.return_value = numbered_doc
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.format_markdown("doc_123")

        # Should have 3 numbered list actions
        numbered_actions = [a for a in result["actions"] if "Numbered" in a]
        assert len(numbered_actions) == 3

        # Verify: should be ONE createParagraphBullets spanning full range
        all_requests = []
        for call in docs_tools.service.documents().batchUpdate.call_args_list:
            body = call.kwargs.get("body") or {}
            if "requests" in body:
                all_requests.extend(body["requests"])

        bullet_requests = [r for r in all_requests if "createParagraphBullets" in r]
        assert len(bullet_requests) == 1  # ONE merged range, not 3 separate
        merged = bullet_requests[0]["createParagraphBullets"]
        assert merged["range"]["startIndex"] == 1
        assert merged["range"]["endIndex"] == 58
        assert merged["bulletPreset"] == "NUMBERED_DECIMAL_ALPHA_ROMAN"

    def test_contiguous_bullets_single_range(self, docs_tools):
        """Contiguous bullet items should also be merged into one range."""
        bullet_doc = {
            "title": "Bullets Doc",
            "revisionId": "rev_b",
            "body": {
                "content": [
                    {
                        "startIndex": 1,
                        "endIndex": 15,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [{
                                "startIndex": 1, "endIndex": 15,
                                "textRun": {"content": "- First item\n", "textStyle": {}},
                            }],
                        },
                    },
                    {
                        "startIndex": 15,
                        "endIndex": 30,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                            "elements": [{
                                "startIndex": 15, "endIndex": 30,
                                "textRun": {"content": "- Second item\n", "textStyle": {}},
                            }],
                        },
                    },
                ]
            },
        }
        docs_tools.service.documents().get().execute.return_value = bullet_doc
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.format_markdown("doc_123")

        all_requests = []
        for call in docs_tools.service.documents().batchUpdate.call_args_list:
            body = call.kwargs.get("body") or {}
            if "requests" in body:
                all_requests.extend(body["requests"])

        bullet_requests = [r for r in all_requests if "createParagraphBullets" in r]
        assert len(bullet_requests) == 1
        assert bullet_requests[0]["createParagraphBullets"]["range"]["startIndex"] == 1
        assert bullet_requests[0]["createParagraphBullets"]["range"]["endIndex"] == 30


# ---------------------------------------------------------------------------
# GDF-014: TestInsertTable
# ---------------------------------------------------------------------------

TABLE_DOC = {
    "title": "Table Test",
    "revisionId": "rev_t",
    "body": {
        "content": [
            {
                "startIndex": 1,
                "endIndex": 20,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_1"},
                    "elements": [{
                        "startIndex": 1, "endIndex": 20,
                        "textRun": {"content": "Data Section\n", "textStyle": {}},
                    }],
                },
            },
            {
                "startIndex": 20,
                "endIndex": 45,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{
                        "startIndex": 20, "endIndex": 45,
                        "textRun": {"content": "Here is the data below.\n", "textStyle": {}},
                    }],
                },
            },
        ]
    },
}


class TestInsertTable:
    def test_insert_table_at_end(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.insert_table(
            "doc_123", insert_at={"end": True}, rows=3, columns=4
        )

        assert result["document_id"] == "doc_123"
        assert result["table_index"] == 0
        assert result["rows"] == 3
        assert result["columns"] == 4
        docs_tools.service.documents().batchUpdate.assert_called()
        call_body = docs_tools.service.documents().batchUpdate.call_args.kwargs.get("body", {})
        insert_req = call_body["requests"][0]["insertTable"]
        assert insert_req["rows"] == 3
        assert insert_req["columns"] == 4
        assert insert_req["location"]["index"] == 45

    def test_insert_table_after_block(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.insert_table(
            "doc_123", insert_at={"after_block": 0}, rows=2, columns=3
        )

        call_body = docs_tools.service.documents().batchUpdate.call_args.kwargs.get("body", {})
        insert_req = call_body["requests"][0]["insertTable"]
        assert insert_req["location"]["index"] == 20  # end of block 0

    def test_insert_table_at_explicit_index(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.insert_table(
            "doc_123", insert_at={"index": 20}, rows=1, columns=2
        )

        call_body = docs_tools.service.documents().batchUpdate.call_args.kwargs.get("body", {})
        assert call_body["requests"][0]["insertTable"]["location"]["index"] == 20

    def test_insert_table_after_heading(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.insert_table(
            "doc_123", insert_at={"after_heading": "Data Section"}, rows=2, columns=2
        )

        # Data Section is the only H1, section extends to doc end (45)
        call_body = docs_tools.service.documents().batchUpdate.call_args.kwargs.get("body", {})
        assert call_body["requests"][0]["insertTable"]["location"]["index"] == 45

    def test_insert_table_invalid_target(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_DOC
        with pytest.raises(ValueError):
            docs_tools.insert_table("doc_123", insert_at={}, rows=2, columns=2)


# ---------------------------------------------------------------------------
# GDF-014: TestUpdateTableCells
# ---------------------------------------------------------------------------

TABLE_WITH_DATA_DOC = {
    "title": "Filled Table",
    "revisionId": "rev_td",
    "body": {
        "content": [
            {
                "startIndex": 1,
                "endIndex": 10,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_1"},
                    "elements": [{
                        "startIndex": 1, "endIndex": 10,
                        "textRun": {"content": "Results\n", "textStyle": {}},
                    }],
                },
            },
            {
                "startIndex": 10,
                "endIndex": 50,
                "table": {
                    "columns": 2,
                    "tableRows": [
                        {
                            "tableCells": [
                                {
                                    "content": [{
                                        "startIndex": 12,
                                        "endIndex": 20,
                                        "paragraph": {
                                            "elements": [{
                                                "textRun": {"content": "Metric\n", "textStyle": {}},
                                            }],
                                        },
                                    }],
                                },
                                {
                                    "content": [{
                                        "startIndex": 20,
                                        "endIndex": 28,
                                        "paragraph": {
                                            "elements": [{
                                                "textRun": {"content": "Value\n", "textStyle": {}},
                                            }],
                                        },
                                    }],
                                },
                            ],
                        },
                        {
                            "tableCells": [
                                {
                                    "content": [{
                                        "startIndex": 30,
                                        "endIndex": 38,
                                        "paragraph": {
                                            "elements": [{
                                                "textRun": {"content": "\n", "textStyle": {}},
                                            }],
                                        },
                                    }],
                                },
                                {
                                    "content": [{
                                        "startIndex": 40,
                                        "endIndex": 48,
                                        "paragraph": {
                                            "elements": [{
                                                "textRun": {"content": "\n", "textStyle": {}},
                                            }],
                                        },
                                    }],
                                },
                            ],
                        },
                    ],
                },
            },
        ]
    },
}


class TestUpdateTableCells:
    def test_update_cells_basic(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_WITH_DATA_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.update_table_cells(
            "doc_123",
            table_index=0,
            cells=[
                {"row": 1, "column": 0, "text": "Revenue"},
                {"row": 1, "column": 1, "text": "$1.2M"},
            ],
        )

        assert result["document_id"] == "doc_123"
        assert result["cells_updated"] == 2
        docs_tools.service.documents().batchUpdate.assert_called()

    def test_update_cells_invalid_table_index(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_WITH_DATA_DOC

        with pytest.raises(AnchorResolutionError) as exc_info:
            docs_tools.update_table_cells(
                "doc_123", table_index=5, cells=[{"row": 0, "column": 0, "text": "x"}]
            )
        assert exc_info.value.matches == 0

    def test_update_cells_invalid_row_col(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_WITH_DATA_DOC

        with pytest.raises(AnchorResolutionError):
            docs_tools.update_table_cells(
                "doc_123", table_index=0, cells=[{"row": 99, "column": 0, "text": "x"}]
            )


# ---------------------------------------------------------------------------
# GDF-014: TestTableStructureReadback
# ---------------------------------------------------------------------------


class TestTableStructureReadback:
    def test_table_cells_have_metadata(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_WITH_DATA_DOC

        result = docs_tools.get_document_structure("doc_123")
        table_cells = [b for b in result["blocks"] if b["type"] == "table_cell"]

        assert len(table_cells) == 4  # 2x2 table — all cells included, even empty ones
        for cell in table_cells:
            assert "table_index" in cell
            assert "row" in cell
            assert "column" in cell
            assert "row_count" in cell
            assert "column_count" in cell
            assert cell["table_index"] == 0
            assert cell["column_count"] == 2

    def test_table_cell_row_column_positions(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_WITH_DATA_DOC

        result = docs_tools.get_document_structure("doc_123")
        table_cells = [b for b in result["blocks"] if b["type"] == "table_cell"]

        # All 4 cells present (empty cells included with row/column metadata)
        assert len(table_cells) == 4
        # First cell is (0, 0)
        assert table_cells[0]["row"] == 0
        assert table_cells[0]["column"] == 0
        assert table_cells[0]["text"] == "Metric"
        # Empty cells still have correct positions
        assert table_cells[2]["row"] == 1
        assert table_cells[2]["column"] == 0
        assert table_cells[2]["text"] == ""

    def test_table_index_increments_per_table(self, docs_tools):
        """Multiple tables get different table_index values."""
        multi_table_doc = {
            "title": "Multi Table",
            "revisionId": "rev_mt",
            "body": {
                "content": [
                    {
                        "startIndex": 1,
                        "endIndex": 20,
                        "table": {
                            "columns": 1,
                            "tableRows": [{
                                "tableCells": [{
                                    "content": [{
                                        "startIndex": 3, "endIndex": 10,
                                        "paragraph": {"elements": [{
                                            "textRun": {"content": "T1C1\n", "textStyle": {}},
                                        }]},
                                    }],
                                }],
                            }],
                        },
                    },
                    {
                        "startIndex": 20,
                        "endIndex": 40,
                        "table": {
                            "columns": 1,
                            "tableRows": [{
                                "tableCells": [{
                                    "content": [{
                                        "startIndex": 22, "endIndex": 30,
                                        "paragraph": {"elements": [{
                                            "textRun": {"content": "T2C1\n", "textStyle": {}},
                                        }]},
                                    }],
                                }],
                            }],
                        },
                    },
                ]
            },
        }
        docs_tools.service.documents().get().execute.return_value = multi_table_doc
        result = docs_tools.get_document_structure("doc_123")
        table_cells = [b for b in result["blocks"] if b["type"] == "table_cell"]

        assert table_cells[0]["table_index"] == 0
        assert table_cells[0]["text"] == "T1C1"
        assert table_cells[1]["table_index"] == 1
        assert table_cells[1]["text"] == "T2C1"


# ---------------------------------------------------------------------------
# GDF-014: Plumbing tests
# ---------------------------------------------------------------------------


class TestTablePlumbing:
    def test_table_tools_in_write_tools(self):
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_insert_table" in DOCS_WRITE_TOOLS
        assert "gcloud_docs_update_table_cells" in DOCS_WRITE_TOOLS

    def test_table_tools_in_connection_type(self):
        from app.services.google_cloud.credential_provider import TOOL_CONNECTION_TYPE
        assert TOOL_CONNECTION_TYPE["docs_insert_table"] == "productivity"
        assert TOOL_CONNECTION_TYPE["docs_update_table_cells"] == "productivity"

    def test_table_tools_in_mutating_tools(self):
        from app.services.google_cloud.runtime import MUTATING_TOOLS
        assert "docs_insert_table" in MUTATING_TOOLS
        assert "docs_update_table_cells" in MUTATING_TOOLS


# ---------------------------------------------------------------------------
# GDF-015: TestMarkdownTableConversion
# ---------------------------------------------------------------------------

MARKDOWN_TABLE_DOC = {
    "title": "Table Report",
    "revisionId": "rev_tbl",
    "body": {
        "content": [
            {
                "startIndex": 1,
                "endIndex": 15,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_1"},
                    "elements": [{
                        "startIndex": 1, "endIndex": 15,
                        "textRun": {"content": "Performance\n", "textStyle": {}},
                    }],
                },
            },
            {
                "startIndex": 15,
                "endIndex": 50,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{
                        "startIndex": 15, "endIndex": 50,
                        "textRun": {"content": "| Metric | 2024 | 2025 |\n", "textStyle": {}},
                    }],
                },
            },
            {
                "startIndex": 50,
                "endIndex": 75,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{
                        "startIndex": 50, "endIndex": 75,
                        "textRun": {"content": "|---|---|---|\n", "textStyle": {}},
                    }],
                },
            },
            {
                "startIndex": 75,
                "endIndex": 105,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{
                        "startIndex": 75, "endIndex": 105,
                        "textRun": {"content": "| Revenue | $1.2M | $1.5M |\n", "textStyle": {}},
                    }],
                },
            },
            {
                "startIndex": 105,
                "endIndex": 135,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{
                        "startIndex": 105, "endIndex": 135,
                        "textRun": {"content": "| Users | 500 | 800 |\n", "textStyle": {}},
                    }],
                },
            },
        ]
    },
}


class TestMarkdownTableParsing:
    """Test the static _parse_markdown_table and _find_markdown_tables helpers."""

    def test_parse_valid_table(self):
        """A well-formed markdown table should parse correctly."""
        blocks = [
            {"block_index": 0, "type": "paragraph", "text": "| A | B |",
             "start_index": 1, "end_index": 12},
            {"block_index": 1, "type": "paragraph", "text": "|---|---|",
             "start_index": 12, "end_index": 22},
            {"block_index": 2, "type": "paragraph", "text": "| 1 | 2 |",
             "start_index": 22, "end_index": 33},
        ]
        result = DocsTools._parse_markdown_table(blocks)
        assert result is not None
        assert result["headers"] == ["A", "B"]
        assert result["rows"] == [["1", "2"]]
        assert result["columns"] == 2

    def test_parse_inconsistent_columns_returns_none(self):
        """Inconsistent column counts should return None."""
        blocks = [
            {"block_index": 0, "type": "paragraph", "text": "| A | B |",
             "start_index": 1, "end_index": 12},
            {"block_index": 1, "type": "paragraph", "text": "|---|---|",
             "start_index": 12, "end_index": 22},
            {"block_index": 2, "type": "paragraph", "text": "| 1 | 2 | 3 |",
             "start_index": 22, "end_index": 38},
        ]
        result = DocsTools._parse_markdown_table(blocks)
        assert result is None

    def test_parse_separator_with_alignment_markers(self):
        """Separator with :---: alignment markers should still parse."""
        blocks = [
            {"block_index": 0, "type": "paragraph", "text": "| A | B |",
             "start_index": 1, "end_index": 12},
            {"block_index": 1, "type": "paragraph", "text": "|:---:|:---|",
             "start_index": 12, "end_index": 24},
            {"block_index": 2, "type": "paragraph", "text": "| x | y |",
             "start_index": 24, "end_index": 35},
        ]
        result = DocsTools._parse_markdown_table(blocks)
        assert result is not None
        assert result["headers"] == ["A", "B"]

    def test_find_tables_in_mixed_content(self):
        """Tables should be found among non-table blocks."""
        blocks = [
            {"block_index": 0, "type": "heading", "text": "Title",
             "start_index": 1, "end_index": 7, "heading_level": 1},
            {"block_index": 1, "type": "paragraph", "text": "| A | B |",
             "start_index": 7, "end_index": 18},
            {"block_index": 2, "type": "paragraph", "text": "|---|---|",
             "start_index": 18, "end_index": 28},
            {"block_index": 3, "type": "paragraph", "text": "| 1 | 2 |",
             "start_index": 28, "end_index": 39},
            {"block_index": 4, "type": "paragraph", "text": "Some text after.",
             "start_index": 39, "end_index": 56},
        ]
        tables = DocsTools._find_markdown_tables(blocks)
        assert len(tables) == 1
        assert tables[0] is not None
        assert tables[0]["columns"] == 2

    def test_too_few_lines_skipped(self):
        """A pipe block with only 2 lines (no body) should be skipped."""
        blocks = [
            {"block_index": 0, "type": "paragraph", "text": "| A | B |",
             "start_index": 1, "end_index": 12},
            {"block_index": 1, "type": "paragraph", "text": "|---|---|",
             "start_index": 12, "end_index": 22},
        ]
        tables = DocsTools._find_markdown_tables(blocks)
        assert len(tables) == 0


class TestMarkdownTableConversion:
    """Test format_markdown converting pipe tables to native Docs tables."""

    def test_table_converted_in_format_markdown(self, docs_tools):
        """format_markdown should convert a valid pipe table to native table."""
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        # After table conversion, re-reads return a doc with a native table
        post_conversion_doc = {
            "title": "Table Report",
            "revisionId": "rev_tbl2",
            "body": {
                "content": [
                    {
                        "startIndex": 1, "endIndex": 15,
                        "paragraph": {
                            "paragraphStyle": {"namedStyleType": "HEADING_1"},
                            "elements": [{"startIndex": 1, "endIndex": 15,
                                "textRun": {"content": "Performance\n", "textStyle": {}}}],
                        },
                    },
                    {
                        "startIndex": 15, "endIndex": 60,
                        "table": {
                            "columns": 3,
                            "tableRows": [
                                {"tableCells": [
                                    {"content": [{"startIndex": 17, "endIndex": 25,
                                        "paragraph": {"elements": [{"textRun": {"content": "\n", "textStyle": {}}}]}}]},
                                    {"content": [{"startIndex": 25, "endIndex": 33,
                                        "paragraph": {"elements": [{"textRun": {"content": "\n", "textStyle": {}}}]}}]},
                                    {"content": [{"startIndex": 33, "endIndex": 41,
                                        "paragraph": {"elements": [{"textRun": {"content": "\n", "textStyle": {}}}]}}]},
                                ]},
                                {"tableCells": [
                                    {"content": [{"startIndex": 41, "endIndex": 49,
                                        "paragraph": {"elements": [{"textRun": {"content": "\n", "textStyle": {}}}]}}]},
                                    {"content": [{"startIndex": 49, "endIndex": 57,
                                        "paragraph": {"elements": [{"textRun": {"content": "\n", "textStyle": {}}}]}}]},
                                    {"content": [{"startIndex": 57, "endIndex": 60,
                                        "paragraph": {"elements": [{"textRun": {"content": "\n", "textStyle": {}}}]}}]},
                                ]},
                            ],
                        },
                    },
                ]
            },
        }

        # Multiple get() calls: initial check, structural, table detect, post-insert, inline, code, polish
        docs_tools.service.documents().get().execute.side_effect = [
            MARKDOWN_TABLE_DOC,    # initial markdown check
            MARKDOWN_TABLE_DOC,    # structural cleanup
            MARKDOWN_TABLE_DOC,    # table conversion: detect tables
            post_conversion_doc,   # table conversion: after insert, read cells
            post_conversion_doc,   # inline transforms
            post_conversion_doc,   # code blocks
            post_conversion_doc,   # report layout polish
        ]

        result = docs_tools.format_markdown("doc_123")

        assert result["has_tables"] is True
        assert result["tables_converted"] >= 1
        convert_actions = [a for a in result["actions"] if "Converted markdown table" in a]
        assert len(convert_actions) >= 1

        # Verify batchUpdate was called (structural + delete + insertTable + populate)
        assert docs_tools.service.documents().batchUpdate.call_count >= 2

    def test_no_table_means_zero_converted(self, docs_tools):
        """A doc with no tables should report tables_converted=0."""
        plain_doc = {
            "title": "No Tables",
            "revisionId": "rev_nt",
            "body": {
                "content": [{
                    "startIndex": 1, "endIndex": 20,
                    "paragraph": {
                        "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                        "elements": [{
                            "startIndex": 1, "endIndex": 20,
                            "textRun": {"content": "Just text here.\n", "textStyle": {}},
                        }],
                    },
                }]
            },
        }
        docs_tools.service.documents().get().execute.return_value = plain_doc

        result = docs_tools.format_markdown("doc_123")

        assert result["has_tables"] is False
        assert result["tables_converted"] == 0


# ---------------------------------------------------------------------------
# GDF-016: Extended Headings, Links, Code, Nested Lists
# ---------------------------------------------------------------------------

EXTENDED_MD_DOC = {
    "title": "Extended MD",
    "revisionId": "rev_ext",
    "body": {
        "content": [
            {
                "startIndex": 1, "endIndex": 20,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 1, "endIndex": 20,
                        "textRun": {"content": "#### Sub Heading 4\n", "textStyle": {}}}],
                },
            },
            {
                "startIndex": 20, "endIndex": 60,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 20, "endIndex": 60,
                        "textRun": {"content": "Visit [Google](https://google.com) now.\n", "textStyle": {}}}],
                },
            },
            {
                "startIndex": 60, "endIndex": 85,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 60, "endIndex": 85,
                        "textRun": {"content": "Use `console.log()` here.\n", "textStyle": {}}}],
                },
            },
            {
                "startIndex": 85, "endIndex": 105,
                "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 85, "endIndex": 105,
                        "textRun": {"content": "  - Nested bullet 1\n", "textStyle": {}}}],
                },
            },
        ]
    },
}


class TestExtendedHeadings:
    def test_h4_heading(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = EXTENDED_MD_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        result = docs_tools.format_markdown("doc_123")
        heading_actions = [a for a in result["actions"] if "Heading 4" in a]
        assert len(heading_actions) >= 1

    def test_h5_h6_headings(self, docs_tools):
        h5_doc = {
            "title": "H5", "revisionId": "r",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 20, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 1, "endIndex": 20,
                        "textRun": {"content": "##### Deep Heading\n", "textStyle": {}}}],
                }},
            ]},
        }
        docs_tools.service.documents().get().execute.return_value = h5_doc
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        result = docs_tools.format_markdown("doc_123")
        assert any("Heading 5" in a for a in result["actions"])


class TestMarkdownLinks:
    def test_link_converted(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = EXTENDED_MD_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        result = docs_tools.format_markdown("doc_123")
        link_actions = [a for a in result["actions"] if "Link applied" in a]
        assert len(link_actions) >= 1
        assert "Google" in link_actions[0]


class TestInlineCode:
    def test_inline_code_converted(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = EXTENDED_MD_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        result = docs_tools.format_markdown("doc_123")
        code_actions = [a for a in result["actions"] if "Inline code" in a]
        assert len(code_actions) >= 1
        assert "console.log()" in code_actions[0]


class TestNestedLists:
    def test_nested_bullet_detected(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = EXTENDED_MD_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        result = docs_tools.format_markdown("doc_123")
        nested_actions = [a for a in result["actions"] if "nested" in a.lower()]
        assert len(nested_actions) >= 1


class TestCodeBlocks:
    def test_fenced_code_block(self, docs_tools):
        code_doc = {
            "title": "Code", "revisionId": "r",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 15, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 1, "endIndex": 15,
                        "textRun": {"content": "```javascript\n", "textStyle": {}}}],
                }},
                {"startIndex": 15, "endIndex": 30, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 15, "endIndex": 30,
                        "textRun": {"content": "const x = 42;\n", "textStyle": {}}}],
                }},
                {"startIndex": 30, "endIndex": 34, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 30, "endIndex": 34,
                        "textRun": {"content": "```\n", "textStyle": {}}}],
                }},
            ]},
        }
        docs_tools.service.documents().get().execute.return_value = code_doc
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        result = docs_tools.format_markdown("doc_123")
        code_actions = [a for a in result["actions"] if "Code block" in a]
        assert len(code_actions) >= 1

    def test_fenced_code_protects_bold_from_inline_transform(self, docs_tools):
        """**bold** inside a fenced code block must NOT be converted to bold."""
        code_doc = {
            "title": "Code With MD", "revisionId": "r",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 15, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 1, "endIndex": 15,
                        "textRun": {"content": "```python\n", "textStyle": {}}}],
                }},
                {"startIndex": 15, "endIndex": 40, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 15, "endIndex": 40,
                        "textRun": {"content": "x = **bold_var** + 1\n", "textStyle": {}}}],
                }},
                {"startIndex": 40, "endIndex": 44, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 40, "endIndex": 44,
                        "textRun": {"content": "```\n", "textStyle": {}}}],
                }},
            ]},
        }
        docs_tools.service.documents().get().execute.return_value = code_doc
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.format_markdown("doc_123")

        # Code block should be formatted
        assert any("Code block" in a for a in result["actions"])
        # But bold should NOT be applied inside the code block
        bold_actions = [a for a in result["actions"] if "Bold applied" in a]
        assert len(bold_actions) == 0

    def test_fenced_code_protects_links_from_inline_transform(self, docs_tools):
        """[link](url) inside a fenced code block must NOT be converted to a link."""
        code_doc = {
            "title": "Code With Link", "revisionId": "r",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 10, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 1, "endIndex": 10,
                        "textRun": {"content": "```\n", "textStyle": {}}}],
                }},
                {"startIndex": 10, "endIndex": 45, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 10, "endIndex": 45,
                        "textRun": {"content": "See [docs](https://example.com)\n", "textStyle": {}}}],
                }},
                {"startIndex": 45, "endIndex": 49, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 45, "endIndex": 49,
                        "textRun": {"content": "```\n", "textStyle": {}}}],
                }},
            ]},
        }
        docs_tools.service.documents().get().execute.return_value = code_doc
        docs_tools.service.documents().batchUpdate().execute.return_value = {}

        result = docs_tools.format_markdown("doc_123")

        assert any("Code block" in a for a in result["actions"])
        link_actions = [a for a in result["actions"] if "Link applied" in a]
        assert len(link_actions) == 0


# ---------------------------------------------------------------------------
# GDF-017: Report Layout Polish
# ---------------------------------------------------------------------------


class TestReportLayoutPolish:
    """Test report layout polish (Phase 5 of format_markdown).

    These docs use markdown heading syntax (# ) so format_markdown processes
    them through all phases including the final polish pass.
    """

    def test_first_h1_becomes_title(self, docs_tools):
        report_doc = {
            "title": "Report", "revisionId": "r",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 22, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 1, "endIndex": 22,
                        "textRun": {"content": "# Annual Report 2025\n", "textStyle": {}}}],
                }},
                {"startIndex": 22, "endIndex": 37, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 22, "endIndex": 37,
                        "textRun": {"content": "March 2025\n", "textStyle": {}}}],
                }},
                {"startIndex": 37, "endIndex": 60, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 37, "endIndex": 60,
                        "textRun": {"content": "## Executive Summary\n", "textStyle": {}}}],
                }},
            ]},
        }
        # After structural cleanup, headings are native — polish sees them
        polished_doc = {
            "title": "Report", "revisionId": "r2",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 20, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_1"},
                    "elements": [{"startIndex": 1, "endIndex": 20,
                        "textRun": {"content": "Annual Report 2025\n", "textStyle": {}}}],
                }},
                {"startIndex": 20, "endIndex": 32, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 20, "endIndex": 32,
                        "textRun": {"content": "March 2025\n", "textStyle": {}}}],
                }},
                {"startIndex": 32, "endIndex": 52, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_2"},
                    "elements": [{"startIndex": 32, "endIndex": 52,
                        "textRun": {"content": "Executive Summary\n", "textStyle": {}}}],
                }},
            ]},
        }
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        docs_tools.service.documents().get().execute.side_effect = [
            report_doc,   # initial check
            report_doc,   # structural cleanup
            polished_doc, # table conversion
            polished_doc, # inline transforms
            polished_doc, # code blocks
            polished_doc, # report layout polish
        ]
        result = docs_tools.format_markdown("doc_123")
        title_actions = [a for a in result["actions"] if "Title applied" in a]
        assert len(title_actions) >= 1

    def test_short_second_block_becomes_subtitle(self, docs_tools):
        report_doc = {
            "title": "Report", "revisionId": "r",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 22, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 1, "endIndex": 22,
                        "textRun": {"content": "# Annual Report 2025\n", "textStyle": {}}}],
                }},
                {"startIndex": 22, "endIndex": 37, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 22, "endIndex": 37,
                        "textRun": {"content": "March 2025\n", "textStyle": {}}}],
                }},
            ]},
        }
        polished_doc = {
            "title": "Report", "revisionId": "r2",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 20, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_1"},
                    "elements": [{"startIndex": 1, "endIndex": 20,
                        "textRun": {"content": "Annual Report 2025\n", "textStyle": {}}}],
                }},
                {"startIndex": 20, "endIndex": 32, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 20, "endIndex": 32,
                        "textRun": {"content": "March 2025\n", "textStyle": {}}}],
                }},
            ]},
        }
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        docs_tools.service.documents().get().execute.side_effect = [
            report_doc, report_doc, polished_doc, polished_doc, polished_doc, polished_doc,
        ]
        result = docs_tools.format_markdown("doc_123")
        subtitle_actions = [a for a in result["actions"] if "Subtitle applied" in a]
        assert len(subtitle_actions) >= 1

    def test_section_spacing_applied(self, docs_tools):
        report_doc = {
            "title": "Report", "revisionId": "r",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 10, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 1, "endIndex": 10,
                        "textRun": {"content": "# Title\n", "textStyle": {}}}],
                }},
                {"startIndex": 10, "endIndex": 30, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 10, "endIndex": 30,
                        "textRun": {"content": "Body text here.\n", "textStyle": {}}}],
                }},
                {"startIndex": 30, "endIndex": 47, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 30, "endIndex": 47,
                        "textRun": {"content": "## Section Two\n", "textStyle": {}}}],
                }},
            ]},
        }
        polished_doc = {
            "title": "Report", "revisionId": "r2",
            "body": {"content": [
                {"startIndex": 1, "endIndex": 8, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_1"},
                    "elements": [{"startIndex": 1, "endIndex": 8,
                        "textRun": {"content": "Title\n", "textStyle": {}}}],
                }},
                {"startIndex": 8, "endIndex": 25, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "NORMAL_TEXT"},
                    "elements": [{"startIndex": 8, "endIndex": 25,
                        "textRun": {"content": "Body text here.\n", "textStyle": {}}}],
                }},
                {"startIndex": 25, "endIndex": 38, "paragraph": {
                    "paragraphStyle": {"namedStyleType": "HEADING_2"},
                    "elements": [{"startIndex": 25, "endIndex": 38,
                        "textRun": {"content": "Section Two\n", "textStyle": {}}}],
                }},
            ]},
        }
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        docs_tools.service.documents().get().execute.side_effect = [
            report_doc, report_doc, polished_doc, polished_doc, polished_doc, polished_doc,
        ]
        result = docs_tools.format_markdown("doc_123")
        assert any("spacing" in a.lower() for a in result["actions"])


# ---------------------------------------------------------------------------
# GDF-018: Image Insertion
# ---------------------------------------------------------------------------


class TestInsertImage:
    def test_insert_image_basic(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        result = docs_tools.insert_image(
            "doc_123", insert_at={"end": True},
            image_url="https://example.com/chart.png",
        )
        assert result["document_id"] == "doc_123"
        assert result["insert_at_resolved"] == 45
        docs_tools.service.documents().batchUpdate.assert_called()

    def test_insert_image_with_size(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_DOC
        docs_tools.service.documents().batchUpdate().execute.return_value = {}
        result = docs_tools.insert_image(
            "doc_123", insert_at={"after_block": 0},
            image_url="https://example.com/chart.png", width=400, height=300,
        )
        call_body = docs_tools.service.documents().batchUpdate.call_args.kwargs.get("body", {})
        img_req = call_body["requests"][0]["insertInlineImage"]
        assert img_req["objectSize"]["width"]["magnitude"] == 400
        assert img_req["objectSize"]["height"]["magnitude"] == 300

    def test_insert_image_rejects_non_https(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_DOC
        with pytest.raises(ValueError, match="HTTPS"):
            docs_tools.insert_image("doc_123", insert_at={"end": True},
                                    image_url="http://example.com/chart.png")

    def test_insert_image_rejects_empty_url(self, docs_tools):
        docs_tools.service.documents().get().execute.return_value = TABLE_DOC
        with pytest.raises(ValueError):
            docs_tools.insert_image("doc_123", insert_at={"end": True}, image_url="")


class TestImagePlumbing:
    def test_image_in_write_tools(self):
        from app.workers.task_executor import DOCS_WRITE_TOOLS
        assert "gcloud_docs_insert_image" in DOCS_WRITE_TOOLS

    def test_image_in_connection_type(self):
        from app.services.google_cloud.credential_provider import TOOL_CONNECTION_TYPE
        assert TOOL_CONNECTION_TYPE["docs_insert_image"] == "productivity"

    def test_image_in_mutating_tools(self):
        from app.services.google_cloud.runtime import MUTATING_TOOLS
        assert "docs_insert_image" in MUTATING_TOOLS
