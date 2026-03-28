"""Unit tests for workspace_helpers shared utilities."""

import pytest
from app.services.google_cloud.tools.workspace_helpers import (
    AnchorResolutionError,
    ExpectedTextMismatchError,
    normalize_text,
    resolve_docs_anchor,
    resolve_slides_anchor,
    verify_expected_text,
    col_letter_to_index,
    col_index_to_letter,
)


# ---------------------------------------------------------------------------
# normalize_text
# ---------------------------------------------------------------------------

class TestNormalizeText:

    def test_strips_trailing_newline(self):
        assert normalize_text("Hello world\n") == "Hello world"

    def test_strips_multiple_trailing_newlines(self):
        assert normalize_text("Hello\n\n\n") == "Hello"

    def test_preserves_internal_whitespace(self):
        assert normalize_text("Hello   world") == "Hello   world"

    def test_preserves_tabs(self):
        assert normalize_text("Hello\tworld") == "Hello\tworld"

    def test_preserves_internal_newlines(self):
        assert normalize_text("Line 1\nLine 2\n") == "Line 1\nLine 2"

    def test_empty_string(self):
        assert normalize_text("") == ""

    def test_only_newlines(self):
        assert normalize_text("\n\n") == ""

    def test_no_trailing_newline(self):
        assert normalize_text("Hello world") == "Hello world"

    def test_preserves_case(self):
        assert normalize_text("Hello World\n") == "Hello World"


# ---------------------------------------------------------------------------
# verify_expected_text
# ---------------------------------------------------------------------------

class TestVerifyExpectedText:

    def test_exact_match(self):
        assert verify_expected_text("Hello world", "Hello world") is True

    def test_mismatch(self):
        assert verify_expected_text("Hello world", "Hello World") is False

    def test_trailing_newline_ignored(self):
        assert verify_expected_text("Hello\n", "Hello") is True

    def test_both_have_trailing_newlines(self):
        assert verify_expected_text("Hello\n", "Hello\n") is True

    def test_empty_strings(self):
        assert verify_expected_text("", "") is True

    def test_case_sensitive(self):
        assert verify_expected_text("abc", "ABC") is False


# ---------------------------------------------------------------------------
# resolve_docs_anchor — by block_index
# ---------------------------------------------------------------------------

SAMPLE_BLOCKS = [
    {"block_index": 0, "type": "heading", "text": "Title\n", "start_index": 1, "end_index": 7},
    {"block_index": 1, "type": "paragraph", "text": "First paragraph\n", "start_index": 7, "end_index": 23},
    {"block_index": 2, "type": "paragraph", "text": "Second paragraph\n", "start_index": 23, "end_index": 40},
]


class TestResolveDocsAnchorByIndex:

    def test_valid_block_index(self):
        idx, start, end, text = resolve_docs_anchor(SAMPLE_BLOCKS, {"block_index": 1})
        assert idx == 1
        assert start == 7
        assert end == 23
        assert text == "First paragraph"

    def test_block_index_zero(self):
        idx, start, end, text = resolve_docs_anchor(SAMPLE_BLOCKS, {"block_index": 0})
        assert idx == 0
        assert text == "Title"

    def test_block_index_out_of_range(self):
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_docs_anchor(SAMPLE_BLOCKS, {"block_index": 99})
        assert exc_info.value.matches == 0


class TestResolveDocsAnchorByContainsText:

    def test_unique_match(self):
        idx, start, end, text = resolve_docs_anchor(
            SAMPLE_BLOCKS, {"contains_text": "First"}
        )
        assert idx == 1
        assert text == "First paragraph"

    def test_no_match(self):
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_docs_anchor(SAMPLE_BLOCKS, {"contains_text": "MISSING"})
        assert exc_info.value.matches == 0

    def test_ambiguous_match(self):
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_docs_anchor(SAMPLE_BLOCKS, {"contains_text": "paragraph"})
        assert exc_info.value.matches == 2

    def test_invalid_anchor_keys(self):
        with pytest.raises(AnchorResolutionError):
            resolve_docs_anchor(SAMPLE_BLOCKS, {"bad_key": "value"})


# ---------------------------------------------------------------------------
# resolve_slides_anchor
# ---------------------------------------------------------------------------

SAMPLE_SLIDES = [
    {
        "slide_id": "slide_1",
        "index": 0,
        "shapes": [
            {"object_id": "obj_title", "placeholder_type": "TITLE", "text": "Slide Title"},
            {"object_id": "obj_body", "placeholder_type": "BODY", "text": "Body content"},
        ],
    },
    {
        "slide_id": "slide_2",
        "index": 1,
        "shapes": [
            {"object_id": "obj_title2", "placeholder_type": "TITLE", "text": "Second Title"},
        ],
    },
]


class TestResolveSlidesAnchorByObjectId:

    def test_valid_object_id(self):
        sid, oid, text = resolve_slides_anchor(
            SAMPLE_SLIDES, {"slide_id": "slide_1", "object_id": "obj_body"}
        )
        assert sid == "slide_1"
        assert oid == "obj_body"
        assert text == "Body content"

    def test_object_id_not_found(self):
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_slides_anchor(
                SAMPLE_SLIDES, {"slide_id": "slide_1", "object_id": "missing"}
            )
        assert exc_info.value.matches == 0

    def test_slide_id_not_found(self):
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_slides_anchor(
                SAMPLE_SLIDES, {"slide_id": "bad_slide", "object_id": "obj_title"}
            )
        assert exc_info.value.matches == 0


class TestResolveSlidesAnchorByPlaceholderType:

    def test_unique_placeholder(self):
        sid, oid, text = resolve_slides_anchor(
            SAMPLE_SLIDES, {"slide_id": "slide_1", "placeholder_type": "BODY"}
        )
        assert oid == "obj_body"
        assert text == "Body content"

    def test_placeholder_not_found(self):
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_slides_anchor(
                SAMPLE_SLIDES, {"slide_id": "slide_1", "placeholder_type": "SUBTITLE"}
            )
        assert exc_info.value.matches == 0

    def test_missing_slide_id(self):
        with pytest.raises(AnchorResolutionError):
            resolve_slides_anchor(SAMPLE_SLIDES, {"placeholder_type": "TITLE"})

    def test_missing_anchor_type(self):
        with pytest.raises(AnchorResolutionError):
            resolve_slides_anchor(SAMPLE_SLIDES, {"slide_id": "slide_1"})


class TestResolveSlidesAnchorAmbiguous:

    def test_duplicate_placeholder_type(self):
        """Two shapes with same placeholder_type on one slide."""
        slides = [
            {
                "slide_id": "s1",
                "index": 0,
                "shapes": [
                    {"object_id": "a", "placeholder_type": "BODY", "text": "A"},
                    {"object_id": "b", "placeholder_type": "BODY", "text": "B"},
                ],
            }
        ]
        with pytest.raises(AnchorResolutionError) as exc_info:
            resolve_slides_anchor(slides, {"slide_id": "s1", "placeholder_type": "BODY"})
        assert exc_info.value.matches == 2


# ---------------------------------------------------------------------------
# Column letter helpers
# ---------------------------------------------------------------------------

class TestColHelpers:

    def test_single_letter(self):
        assert col_letter_to_index("A") == 0
        assert col_letter_to_index("B") == 1
        assert col_letter_to_index("Z") == 25

    def test_double_letter(self):
        assert col_letter_to_index("AA") == 26
        assert col_letter_to_index("AB") == 27
        assert col_letter_to_index("AZ") == 51

    def test_lowercase(self):
        assert col_letter_to_index("a") == 0
        assert col_letter_to_index("aa") == 26

    def test_index_to_letter(self):
        assert col_index_to_letter(0) == "A"
        assert col_index_to_letter(1) == "B"
        assert col_index_to_letter(25) == "Z"
        assert col_index_to_letter(26) == "AA"
        assert col_index_to_letter(27) == "AB"

    def test_roundtrip(self):
        for i in range(100):
            letter = col_index_to_letter(i)
            assert col_letter_to_index(letter) == i


# ---------------------------------------------------------------------------
# Error serialization
# ---------------------------------------------------------------------------

class TestErrorSerialization:

    def test_anchor_resolution_error_to_dict(self):
        err = AnchorResolutionError("test msg", matches=2, detail="use block_index")
        d = err.to_dict()
        assert d["error"] == "anchor_resolution"
        assert d["matches"] == 2
        assert d["message"] == "test msg"
        assert d["detail"] == "use block_index"

    def test_expected_text_mismatch_to_dict(self):
        err = ExpectedTextMismatchError("mismatch", expected="a", actual="b")
        d = err.to_dict()
        assert d["error"] == "expected_text_mismatch"
        assert d["expected"] == "a"
        assert d["actual"] == "b"
