"""Google Slides API tools for presentation structure reading and anchored editing."""

import logging
from typing import Any, Dict, List, Optional

from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.oauth2.credentials import Credentials

from app.services.google_cloud.tools.workspace_helpers import (
    AnchorResolutionError,
    ExpectedTextMismatchError,
    normalize_text,
    resolve_slides_anchor,
    verify_expected_text,
)

logger = logging.getLogger(__name__)


class SlidesTools:
    """Google Slides API tools for MCP server."""

    def __init__(self, credentials: Credentials):
        """Initialize Slides service with credentials.

        Args:
            credentials: Google OAuth2 credentials with 'presentations' scope.
        """
        self.service = build("slides", "v1", credentials=credentials)

    # ========================================
    # Structure / Read
    # ========================================

    def get_presentation_structure(
        self, presentation_id: str
    ) -> Dict[str, Any]:
        """Get the slide-and-shape-level structure of a Google Slides deck.

        Returns a list of slides, each containing its text-bearing shapes
        with object_id, placeholder_type, and concatenated visible text.

        Args:
            presentation_id: The Google Slides presentation ID.

        Returns:
            Dict with presentation_id, title, slides[], slide_count, total_shapes.
        """
        try:
            pres = (
                self.service.presentations()
                .get(presentationId=presentation_id)
                .execute()
            )

            title = pres.get("title", "")
            raw_slides = pres.get("slides", [])

            slides = []
            total_shapes = 0

            for idx, raw_slide in enumerate(raw_slides):
                slide_id = raw_slide.get("objectId", "")
                layout = raw_slide.get("slideProperties", {}).get(
                    "layoutObjectId", ""
                )

                shapes = self._extract_text_shapes(raw_slide)
                total_shapes += len(shapes)

                slides.append({
                    "slide_id": slide_id,
                    "index": idx,
                    "layout": layout,
                    "shapes": shapes,
                })

            return {
                "presentation_id": presentation_id,
                "title": title,
                "slides": slides,
                "slide_count": len(slides),
                "total_shapes": total_shapes,
            }
        except HttpError as e:
            logger.error("Slides get_presentation_structure failed: %s", e)
            raise

    def _extract_text_shapes(
        self, slide: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """Extract text-bearing shapes from a single slide."""
        shapes: List[Dict[str, Any]] = []

        for element in slide.get("pageElements", []):
            shape = element.get("shape")
            if not shape:
                continue

            # Only include shapes that have text content
            # Slides API: shape.text is the TextContent object (not "textContent")
            text_content = shape.get("text")
            if not text_content:
                continue

            object_id = element.get("objectId", "")
            shape_type = shape.get("shapeType", "")

            # Get placeholder type if this is a placeholder shape
            placeholder = shape.get("placeholder", {})
            placeholder_type = placeholder.get("type") if placeholder else None

            # Concatenate text runs
            text = self._concatenate_shape_text(text_content)

            # Skip shapes with no visible text
            if not normalize_text(text):
                continue

            shapes.append({
                "object_id": object_id,
                "shape_type": shape_type,
                "placeholder_type": placeholder_type,
                "text": normalize_text(text),
            })

        return shapes

    @staticmethod
    def _concatenate_shape_text(text_content: Dict[str, Any]) -> str:
        """Concatenate text from shape textContent elements."""
        parts = []
        for text_elem in text_content.get("textElements", []):
            if "textRun" in text_elem:
                parts.append(text_elem["textRun"].get("content", ""))
            elif "autoText" in text_elem:
                parts.append(text_elem["autoText"].get("content", ""))
        return "".join(parts)

    # ========================================
    # Global Replace
    # ========================================

    def replace_text(
        self,
        presentation_id: str,
        old_text: str,
        new_text: str,
        match_case: bool = True,
    ) -> Dict[str, Any]:
        """Global find-and-replace across the entire presentation.

        Uses the Slides API replaceAllText batchUpdate request.

        Args:
            presentation_id: The Google Slides presentation ID.
            old_text: Text to find.
            new_text: Replacement text.
            match_case: Whether the search is case-sensitive.

        Returns:
            Dict with presentation_id, replacements_made.
        """
        try:
            request = {
                "requests": [
                    {
                        "replaceAllText": {
                            "containsText": {
                                "text": old_text,
                                "matchCase": match_case,
                            },
                            "replaceText": new_text,
                        }
                    }
                ]
            }

            result = (
                self.service.presentations()
                .batchUpdate(presentationId=presentation_id, body=request)
                .execute()
            )

            # Count replacements from reply
            replies = result.get("replies", [])
            replacements = 0
            if replies:
                replacements = (
                    replies[0]
                    .get("replaceAllText", {})
                    .get("occurrencesChanged", 0)
                )

            return {
                "presentation_id": presentation_id,
                "replacements_made": replacements,
            }
        except HttpError as e:
            logger.error("Slides replace_text failed: %s", e)
            raise

    # ========================================
    # Anchored Shape Edit
    # ========================================

    def edit_shape_text(
        self,
        presentation_id: str,
        anchor: Dict[str, Any],
        expected_text: str,
        new_text: str,
    ) -> Dict[str, Any]:
        """Edit text in a single shape identified by anchor with expected_text safety.

        Flow:
        1. Fetch fresh presentation structure
        2. Resolve anchor to (slide_id, object_id)
        3. Verify expected_text matches current content
        4. Delete all text in the shape, then insert new text via batchUpdate
        5. Return result with resolved anchor info

        Args:
            presentation_id: The Google Slides presentation ID.
            anchor: Shape selector — {slide_id, object_id} or
                    {slide_id, placeholder_type}.
            expected_text: Text expected in the shape (safety check).
            new_text: Replacement text.

        Returns:
            Dict with presentation_id, slide_id, object_id, old_text, new_text.

        Raises:
            AnchorResolutionError: If anchor matches 0 or 2+ shapes.
            ExpectedTextMismatchError: If current text doesn't match expected.
        """
        try:
            # Step 1: Fetch fresh structure right before mutation
            pres = (
                self.service.presentations()
                .get(presentationId=presentation_id)
                .execute()
            )

            # Build slides inventory for anchor resolution
            slides_inventory = []
            for idx, raw_slide in enumerate(pres.get("slides", [])):
                slide_id = raw_slide.get("objectId", "")
                shapes = self._extract_text_shapes(raw_slide)
                slides_inventory.append({
                    "slide_id": slide_id,
                    "index": idx,
                    "shapes": shapes,
                })

            # Step 2: Resolve anchor
            resolved_slide_id, object_id, matched_text = resolve_slides_anchor(
                slides_inventory, anchor
            )

            # Step 3: Verify expected_text
            if not verify_expected_text(matched_text, expected_text):
                raise ExpectedTextMismatchError(
                    f"Content in shape {object_id!r} does not match expected_text",
                    expected=expected_text,
                    actual=matched_text,
                )

            # Step 4: Find the raw shape to get text length for deletion
            text_length = self._get_shape_text_length(
                pres, resolved_slide_id, object_id
            )

            requests = []

            # Delete existing text (if any)
            if text_length > 0:
                requests.append({
                    "deleteText": {
                        "objectId": object_id,
                        "textRange": {
                            "type": "ALL",
                        },
                    }
                })

            # Insert new text
            if new_text:
                requests.append({
                    "insertText": {
                        "objectId": object_id,
                        "insertionIndex": 0,
                        "text": new_text,
                    }
                })

            if requests:
                self.service.presentations().batchUpdate(
                    presentationId=presentation_id,
                    body={"requests": requests},
                ).execute()

            return {
                "presentation_id": presentation_id,
                "slide_id": resolved_slide_id,
                "object_id": object_id,
                "old_text": matched_text,
                "new_text": new_text,
            }
        except (AnchorResolutionError, ExpectedTextMismatchError):
            raise
        except HttpError as e:
            logger.error("Slides edit_shape_text failed: %s", e)
            raise

    @staticmethod
    def _get_shape_text_length(
        presentation: Dict[str, Any],
        slide_id: str,
        object_id: str,
    ) -> int:
        """Get the total text length of a shape for deletion range."""
        for slide in presentation.get("slides", []):
            if slide.get("objectId") != slide_id:
                continue
            for element in slide.get("pageElements", []):
                if element.get("objectId") != object_id:
                    continue
                shape = element.get("shape", {})
                text_content = shape.get("text", {})
                text = ""
                for text_elem in text_content.get("textElements", []):
                    if "textRun" in text_elem:
                        text += text_elem["textRun"].get("content", "")
                return len(text)
        return 0
