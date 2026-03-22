"""Shared helpers for Google Workspace Docs and Slides tools.

Provides text normalization, anchor resolution, expected-text verification,
and column-letter utilities used by DocsTools and SlidesTools.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class AnchorResolutionError(Exception):
    """Raised when an anchor cannot be resolved to exactly one target.

    Attributes:
        matches: Number of targets that matched (0 or 2+).
        detail: Human-readable explanation for coordinator retry.
    """

    def __init__(self, message: str, matches: int = 0, detail: str = ""):
        super().__init__(message)
        self.matches = matches
        self.detail = detail

    def to_dict(self) -> dict:
        return {
            "error": "anchor_resolution",
            "matches": self.matches,
            "message": str(self),
            "detail": self.detail,
        }


class ExpectedTextMismatchError(Exception):
    """Raised when expected_text does not match the resolved content.

    Attributes:
        expected: The text the caller expected.
        actual: The text actually found at the anchor.
    """

    def __init__(self, message: str, expected: str = "", actual: str = ""):
        super().__init__(message)
        self.expected = expected
        self.actual = actual

    def to_dict(self) -> dict:
        return {
            "error": "expected_text_mismatch",
            "expected": self.expected,
            "actual": self.actual,
            "message": str(self),
        }


# ---------------------------------------------------------------------------
# Text normalization
# ---------------------------------------------------------------------------

def normalize_text(text: str) -> str:
    """Normalize text from Docs/Slides API responses for comparison.

    Rules:
    1. Concatenation of text runs is the caller's responsibility (done
       during structure extraction).
    2. Strip trailing newline artifacts that Docs/Slides APIs append
       inconsistently as paragraph terminators.
    3. Preserve all internal whitespace (spaces, tabs between words).
    4. No case folding — matching is case-sensitive.
    """
    if not text:
        return ""
    return text.rstrip("\n")


# ---------------------------------------------------------------------------
# Docs anchor resolution
# ---------------------------------------------------------------------------

def resolve_docs_anchor(
    blocks: List[Dict[str, Any]],
    anchor: Dict[str, Any],
) -> Tuple[int, int, int, str]:
    """Resolve a Docs anchor to a specific block.

    Args:
        blocks: Block inventory from get_document_structure (each block has
                block_index, text, start_index, end_index).
        anchor: One of:
            - {"block_index": 0}        — direct ordinal lookup
            - {"contains_text": "..."}  — text-content search

    Returns:
        (block_index, start_index, end_index, matched_text)

    Raises:
        AnchorResolutionError: If zero or multiple blocks match.
    """
    if "block_index" in anchor:
        idx = anchor["block_index"]
        for block in blocks:
            if block["block_index"] == idx:
                return (
                    block["block_index"],
                    block["start_index"],
                    block["end_index"],
                    normalize_text(block["text"]),
                )
        raise AnchorResolutionError(
            f"No block found at block_index={idx}",
            matches=0,
            detail=f"Document has {len(blocks)} blocks (0–{len(blocks) - 1}).",
        )

    if "contains_text" in anchor:
        needle = normalize_text(anchor["contains_text"])
        matched = [
            b for b in blocks
            if needle in normalize_text(b["text"])
        ]
        if len(matched) == 0:
            raise AnchorResolutionError(
                f"No block contains text: {needle!r}",
                matches=0,
                detail="Try a more specific contains_text value or use block_index.",
            )
        if len(matched) > 1:
            indices = [m["block_index"] for m in matched]
            raise AnchorResolutionError(
                f"Ambiguous anchor: {len(matched)} blocks contain {needle!r}",
                matches=len(matched),
                detail=f"Matching block_index values: {indices}. Use block_index for precision.",
            )
        block = matched[0]
        return (
            block["block_index"],
            block["start_index"],
            block["end_index"],
            normalize_text(block["text"]),
        )

    raise AnchorResolutionError(
        "Anchor must contain 'block_index' or 'contains_text'",
        matches=0,
        detail="Provide one of: {block_index: N} or {contains_text: '...'}",
    )


# ---------------------------------------------------------------------------
# Slides anchor resolution
# ---------------------------------------------------------------------------

def resolve_slides_anchor(
    slides: List[Dict[str, Any]],
    anchor: Dict[str, Any],
) -> Tuple[str, str, str]:
    """Resolve a Slides anchor to a specific shape.

    Args:
        slides: Slide inventory from get_presentation_structure (each slide
                has slide_id and shapes with object_id, placeholder_type, text).
        anchor: One of:
            - {"slide_id": "...", "object_id": "..."}          — direct ID lookup
            - {"slide_id": "...", "placeholder_type": "TITLE"}  — placeholder match

    Returns:
        (slide_id, object_id, matched_text)

    Raises:
        AnchorResolutionError: If zero or multiple shapes match.
    """
    slide_id = anchor.get("slide_id")
    if not slide_id:
        raise AnchorResolutionError(
            "Anchor must include 'slide_id'",
            matches=0,
            detail="Provide slide_id from get_presentation_structure.",
        )

    # Find the target slide
    target_slide = None
    for slide in slides:
        if slide["slide_id"] == slide_id:
            target_slide = slide
            break

    if target_slide is None:
        available = [s["slide_id"] for s in slides]
        raise AnchorResolutionError(
            f"No slide found with slide_id={slide_id!r}",
            matches=0,
            detail=f"Available slide_ids: {available}",
        )

    shapes = target_slide.get("shapes", [])

    # Direct object_id lookup
    if "object_id" in anchor:
        obj_id = anchor["object_id"]
        for shape in shapes:
            if shape["object_id"] == obj_id:
                return (slide_id, obj_id, normalize_text(shape["text"]))
        available = [s["object_id"] for s in shapes]
        raise AnchorResolutionError(
            f"No shape found with object_id={obj_id!r} on slide {slide_id!r}",
            matches=0,
            detail=f"Available object_ids on this slide: {available}",
        )

    # Placeholder type lookup
    if "placeholder_type" in anchor:
        ptype = anchor["placeholder_type"]
        matched = [
            s for s in shapes
            if s.get("placeholder_type") == ptype
        ]
        if len(matched) == 0:
            available = [
                s.get("placeholder_type") for s in shapes
                if s.get("placeholder_type")
            ]
            raise AnchorResolutionError(
                f"No shape with placeholder_type={ptype!r} on slide {slide_id!r}",
                matches=0,
                detail=f"Available placeholder_types on this slide: {available}",
            )
        if len(matched) > 1:
            ids = [m["object_id"] for m in matched]
            raise AnchorResolutionError(
                f"Ambiguous: {len(matched)} shapes with placeholder_type={ptype!r}",
                matches=len(matched),
                detail=f"Matching object_ids: {ids}. Use object_id for precision.",
            )
        shape = matched[0]
        return (slide_id, shape["object_id"], normalize_text(shape["text"]))

    raise AnchorResolutionError(
        "Anchor must include 'object_id' or 'placeholder_type' (plus 'slide_id')",
        matches=0,
        detail="Provide {slide_id, object_id} or {slide_id, placeholder_type}.",
    )


# ---------------------------------------------------------------------------
# Expected-text verification
# ---------------------------------------------------------------------------

def verify_expected_text(actual: str, expected: str) -> bool:
    """Check that actual content matches expected text after normalization.

    Uses exact normalized-string equality — no substring matching, no fuzzy.
    """
    return normalize_text(actual) == normalize_text(expected)


# ---------------------------------------------------------------------------
# Sheets column helpers
# ---------------------------------------------------------------------------

def col_letter_to_index(letter: str) -> int:
    """Convert column letter(s) to 0-based index.  A=0, B=1, ..., Z=25, AA=26."""
    result = 0
    for ch in letter.upper():
        result = result * 26 + (ord(ch) - ord("A") + 1)
    return result - 1


def col_index_to_letter(index: int) -> str:
    """Convert 0-based column index to letter(s).  0=A, 1=B, ..., 25=Z, 26=AA."""
    result = ""
    idx = index + 1  # 1-based
    while idx > 0:
        idx, remainder = divmod(idx - 1, 26)
        result = chr(ord("A") + remainder) + result
    return result
