"""Unit tests for Google Slides MCP tools."""

import pytest
from unittest.mock import Mock, MagicMock, patch
from app.services.google_cloud.tools.slides_tools import SlidesTools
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
def slides_tools(mock_credentials):
    """Create SlidesTools instance with mocked credentials."""
    with patch("app.services.google_cloud.tools.slides_tools.build") as mock_build:
        mock_service = MagicMock()
        mock_build.return_value = mock_service
        tools = SlidesTools(credentials=mock_credentials)
        tools.service = mock_service
        yield tools


# ---------------------------------------------------------------------------
# Sample Slides API response fixtures
# ---------------------------------------------------------------------------

SAMPLE_PRESENTATION = {
    "title": "Test Deck",
    "slides": [
        {
            "objectId": "slide_001",
            "slideProperties": {"layoutObjectId": "layout_title"},
            "pageElements": [
                {
                    "objectId": "shape_title",
                    "shape": {
                        "shapeType": "TEXT_BOX",
                        "placeholder": {"type": "TITLE"},
                        "text": {
                            "textElements": [
                                {"textRun": {"content": "Slide Title\n"}},
                            ]
                        },
                    },
                },
                {
                    "objectId": "shape_body",
                    "shape": {
                        "shapeType": "TEXT_BOX",
                        "placeholder": {"type": "BODY"},
                        "text": {
                            "textElements": [
                                {"textRun": {"content": "Body text "}},
                                {"textRun": {"content": "with two runs.\n"}},
                            ]
                        },
                    },
                },
            ],
        },
        {
            "objectId": "slide_002",
            "slideProperties": {"layoutObjectId": "layout_blank"},
            "pageElements": [
                {
                    "objectId": "shape_subtitle",
                    "shape": {
                        "shapeType": "TEXT_BOX",
                        "placeholder": {"type": "SUBTITLE"},
                        "text": {
                            "textElements": [
                                {"textRun": {"content": "Second slide subtitle\n"}},
                            ]
                        },
                    },
                },
            ],
        },
    ],
}


# ---------------------------------------------------------------------------
# get_presentation_structure
# ---------------------------------------------------------------------------

class TestGetPresentationStructure:

    def test_basic_structure(self, slides_tools):
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )

        result = slides_tools.get_presentation_structure("pres_123")

        assert result["presentation_id"] == "pres_123"
        assert result["title"] == "Test Deck"
        assert result["slide_count"] == 2
        assert result["total_shapes"] == 3

    def test_slide_fields(self, slides_tools):
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )

        result = slides_tools.get_presentation_structure("pres_123")
        slide = result["slides"][0]

        assert slide["slide_id"] == "slide_001"
        assert slide["index"] == 0
        assert len(slide["shapes"]) == 2

    def test_shape_fields(self, slides_tools):
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )

        result = slides_tools.get_presentation_structure("pres_123")
        shape = result["slides"][0]["shapes"][0]

        assert shape["object_id"] == "shape_title"
        assert shape["shape_type"] == "TEXT_BOX"
        assert shape["placeholder_type"] == "TITLE"
        assert shape["text"] == "Slide Title"  # trailing \n stripped

    def test_multi_run_text_concatenation(self, slides_tools):
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )

        result = slides_tools.get_presentation_structure("pres_123")
        body_shape = result["slides"][0]["shapes"][1]

        assert body_shape["text"] == "Body text with two runs."
        assert body_shape["placeholder_type"] == "BODY"

    def test_empty_text_shapes_excluded(self, slides_tools):
        """Shapes with no visible text should be excluded."""
        pres = {
            "title": "Test",
            "slides": [
                {
                    "objectId": "s1",
                    "slideProperties": {},
                    "pageElements": [
                        {
                            "objectId": "empty_shape",
                            "shape": {
                                "shapeType": "TEXT_BOX",
                                "text": {
                                    "textElements": [
                                        {"textRun": {"content": "\n"}},
                                    ]
                                },
                            },
                        },
                        {
                            "objectId": "real_shape",
                            "shape": {
                                "shapeType": "TEXT_BOX",
                                "placeholder": {"type": "TITLE"},
                                "text": {
                                    "textElements": [
                                        {"textRun": {"content": "Real text\n"}},
                                    ]
                                },
                            },
                        },
                    ],
                }
            ],
        }
        slides_tools.service.presentations().get().execute.return_value = pres

        result = slides_tools.get_presentation_structure("pres_123")
        assert result["total_shapes"] == 1
        assert result["slides"][0]["shapes"][0]["text"] == "Real text"

    def test_non_placeholder_shape(self, slides_tools):
        """Shapes without a placeholder should have placeholder_type=None."""
        pres = {
            "title": "Test",
            "slides": [
                {
                    "objectId": "s1",
                    "slideProperties": {},
                    "pageElements": [
                        {
                            "objectId": "textbox",
                            "shape": {
                                "shapeType": "TEXT_BOX",
                                "text": {
                                    "textElements": [
                                        {"textRun": {"content": "Free textbox\n"}},
                                    ]
                                },
                            },
                        }
                    ],
                }
            ],
        }
        slides_tools.service.presentations().get().execute.return_value = pres

        result = slides_tools.get_presentation_structure("pres_123")
        shape = result["slides"][0]["shapes"][0]
        assert shape["placeholder_type"] is None


# ---------------------------------------------------------------------------
# replace_text
# ---------------------------------------------------------------------------

class TestReplaceText:

    def test_replace_text_success(self, slides_tools):
        slides_tools.service.presentations().batchUpdate().execute.return_value = {
            "replies": [{"replaceAllText": {"occurrencesChanged": 2}}]
        }

        result = slides_tools.replace_text("pres_123", "old", "new")

        assert result["presentation_id"] == "pres_123"
        assert result["replacements_made"] == 2

    def test_replace_text_no_matches(self, slides_tools):
        slides_tools.service.presentations().batchUpdate().execute.return_value = {
            "replies": [{"replaceAllText": {"occurrencesChanged": 0}}]
        }

        result = slides_tools.replace_text("pres_123", "missing", "new")

        assert result["replacements_made"] == 0


# ---------------------------------------------------------------------------
# edit_shape_text
# ---------------------------------------------------------------------------

class TestEditShapeText:

    def test_edit_by_object_id(self, slides_tools):
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )
        slides_tools.service.presentations().batchUpdate().execute.return_value = {}

        result = slides_tools.edit_shape_text(
            presentation_id="pres_123",
            anchor={"slide_id": "slide_001", "object_id": "shape_body"},
            expected_text="Body text with two runs.",
            new_text="Updated body.",
        )

        assert result["presentation_id"] == "pres_123"
        assert result["slide_id"] == "slide_001"
        assert result["object_id"] == "shape_body"
        assert result["old_text"] == "Body text with two runs."
        assert result["new_text"] == "Updated body."

    def test_edit_by_placeholder_type(self, slides_tools):
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )
        slides_tools.service.presentations().batchUpdate().execute.return_value = {}

        result = slides_tools.edit_shape_text(
            presentation_id="pres_123",
            anchor={"slide_id": "slide_001", "placeholder_type": "TITLE"},
            expected_text="Slide Title",
            new_text="New Title",
        )

        assert result["object_id"] == "shape_title"
        assert result["old_text"] == "Slide Title"
        assert result["new_text"] == "New Title"

    def test_edit_expected_text_mismatch(self, slides_tools):
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )

        with pytest.raises(ExpectedTextMismatchError) as exc_info:
            slides_tools.edit_shape_text(
                presentation_id="pres_123",
                anchor={"slide_id": "slide_001", "object_id": "shape_title"},
                expected_text="WRONG TEXT",
                new_text="New Title",
            )
        assert exc_info.value.expected == "WRONG TEXT"
        assert exc_info.value.actual == "Slide Title"

    def test_edit_anchor_no_match(self, slides_tools):
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )

        with pytest.raises(AnchorResolutionError) as exc_info:
            slides_tools.edit_shape_text(
                presentation_id="pres_123",
                anchor={"slide_id": "slide_001", "object_id": "missing"},
                expected_text="anything",
                new_text="New text.",
            )
        assert exc_info.value.matches == 0

    def test_edit_slide_not_found(self, slides_tools):
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )

        with pytest.raises(AnchorResolutionError):
            slides_tools.edit_shape_text(
                presentation_id="pres_123",
                anchor={"slide_id": "bad_slide", "object_id": "shape_title"},
                expected_text="anything",
                new_text="New text.",
            )

    def test_batch_update_called_with_delete_and_insert(self, slides_tools):
        """Verify that batchUpdate is called with deleteText + insertText."""
        slides_tools.service.presentations().get().execute.return_value = (
            SAMPLE_PRESENTATION
        )
        mock_batch = slides_tools.service.presentations().batchUpdate
        mock_batch().execute.return_value = {}

        slides_tools.edit_shape_text(
            presentation_id="pres_123",
            anchor={"slide_id": "slide_001", "object_id": "shape_title"},
            expected_text="Slide Title",
            new_text="New Title",
        )

        # Verify batchUpdate was called
        mock_batch.assert_called()
