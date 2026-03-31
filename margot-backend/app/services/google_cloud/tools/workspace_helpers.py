"""Shared helpers for Google Workspace Docs, Slides, and Sheets tools.

Provides text normalization, anchor resolution, expected-text verification,
and column-letter utilities. Runtime-agnostic: used by both direct and
subprocess runtimes. Located in app/mcp/tools/ for historical reasons.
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
# Docs formatting target resolution
# ---------------------------------------------------------------------------

def resolve_formatting_target(
    blocks: List[Dict[str, Any]],
    target: Dict[str, Any],
    doc_content: List[Dict[str, Any]],
    doc_end_index: int,
) -> Tuple[int, int]:
    """Resolve a formatting target to a (start_index, end_index) character range.

    Supports four target modes:
      - {"start_index": N, "end_index": M}  — explicit verified range
      - {"block_index": N}                   — block from get_document_structure
      - {"text": "...", "occurrence": 1, "section_heading": "..."}
            — exact substring match at character-level precision
      - {"heading_section": "..."}           — heading + content until next peer heading

    Args:
        blocks: Block inventory from _extract_blocks().
        target: Target specification dict.
        doc_content: Raw document body["content"] list for text-run scanning.
        doc_end_index: End index of the document body (for range validation).

    Returns:
        (start_index, end_index) tuple.

    Raises:
        AnchorResolutionError: If target cannot be resolved unambiguously.
        ValueError: If target dict is empty or missing required keys.
    """
    if not target:
        raise ValueError("target must be a non-empty dict")

    # Mode 1: Explicit range
    if "start_index" in target and "end_index" in target:
        start = target["start_index"]
        end = target["end_index"]
        if start < 0 or end < start:
            raise AnchorResolutionError(
                f"Invalid range: start_index={start}, end_index={end}",
                matches=0,
                detail="start_index must be >= 0 and end_index must be >= start_index.",
            )
        if end > doc_end_index:
            raise AnchorResolutionError(
                f"Range exceeds document: end_index={end}, document ends at {doc_end_index}",
                matches=0,
                detail=f"Document body ends at index {doc_end_index}.",
            )
        return (start, end)

    # Mode 2: Block reference
    if "block_index" in target:
        idx = target["block_index"]
        for block in blocks:
            if block["block_index"] == idx:
                return (block["start_index"], block["end_index"])
        raise AnchorResolutionError(
            f"No block found at block_index={idx}",
            matches=0,
            detail=f"Document has {len(blocks)} blocks (0–{len(blocks) - 1}).",
        )

    # Mode 3: Exact text span (substring-level precision)
    if "text" in target:
        return _resolve_text_span(
            blocks, target, doc_content, doc_end_index
        )

    # Mode 4: Heading section
    if "heading_section" in target:
        return _resolve_heading_section(blocks, target, doc_end_index)

    raise ValueError(
        "target must contain one of: start_index+end_index, block_index, text, heading_section"
    )


def _resolve_text_span(
    blocks: List[Dict[str, Any]],
    target: Dict[str, Any],
    doc_content: List[Dict[str, Any]],
    doc_end_index: int,
) -> Tuple[int, int]:
    """Resolve a text target to exact substring character offsets.

    Concatenates all text runs per paragraph into a single string so matches
    that span adjacent runs (common with mixed styling or links) are found.
    Returns the exact character span of the matched substring.

    Safety: If multiple matches exist and the caller did NOT supply an explicit
    ``occurrence``, resolution fails with AnchorResolutionError to prevent
    silently picking the first match.

    Args:
        blocks: Block inventory (used for section_heading scoping).
        target: Must contain "text"; optional "occurrence" (int, required when
                multiple matches exist), optional "section_heading" to scope.
        doc_content: Raw body["content"] for text-run scanning.
        doc_end_index: End of document body.

    Returns:
        (start_index, end_index) of the exact matched substring.
    """
    needle = target["text"]
    explicit_occurrence = "occurrence" in target
    occurrence = target.get("occurrence", 1)
    section_heading = target.get("section_heading")

    if not needle:
        raise AnchorResolutionError(
            "text target must be non-empty",
            matches=0,
            detail="Provide a non-empty text string to match.",
        )
    if occurrence < 1:
        raise AnchorResolutionError(
            f"occurrence must be >= 1, got {occurrence}",
            matches=0,
        )

    # Determine search scope
    scope_start = 0
    scope_end = doc_end_index
    if section_heading:
        scope_start, scope_end = _resolve_heading_section(
            blocks,
            {"heading_section": section_heading},
            doc_end_index,
        )

    # Collect all paragraph text spans (concatenated across runs) so
    # matches that straddle run boundaries are found.
    matches: List[Tuple[int, int]] = []

    def _search_paragraph(para: Dict[str, Any]) -> None:
        """Concatenate runs in a paragraph and find all needle matches."""
        elements = para.get("elements", [])
        if not elements:
            return

        # Build concatenated text and track the absolute start index
        # of the first character in the concatenated string.
        concat_text = ""
        para_abs_start: Optional[int] = None
        for text_elem in elements:
            if "textRun" in text_elem:
                run_start = text_elem.get("startIndex", 0)
                if para_abs_start is None:
                    para_abs_start = run_start
                concat_text += text_elem["textRun"].get("content", "")

        if para_abs_start is None or not concat_text:
            return

        search_from = 0
        while True:
            pos = concat_text.find(needle, search_from)
            if pos == -1:
                break
            abs_start = para_abs_start + pos
            abs_end = abs_start + len(needle)
            if abs_start >= scope_start and abs_end <= scope_end:
                matches.append((abs_start, abs_end))
            search_from = pos + 1

    for element in doc_content:
        if "paragraph" in element:
            _search_paragraph(element["paragraph"])
        elif "table" in element:
            for row in element["table"].get("tableRows", []):
                for cell in row.get("tableCells", []):
                    for cell_elem in cell.get("content", []):
                        if "paragraph" in cell_elem:
                            _search_paragraph(cell_elem["paragraph"])

    if len(matches) == 0:
        scope_msg = ""
        if section_heading:
            scope_msg = f" within section '{section_heading}'"
        raise AnchorResolutionError(
            f"No match for text {needle!r}{scope_msg}",
            matches=0,
            detail="Check spelling and case — matching is exact and case-sensitive.",
        )

    # Safety: if multiple matches and caller did not specify occurrence, fail.
    if len(matches) > 1 and not explicit_occurrence:
        positions = [f"({s}, {e})" for s, e in matches]
        raise AnchorResolutionError(
            f"Ambiguous: {len(matches)} matches for text {needle!r}",
            matches=len(matches),
            detail=f"Matching positions: {positions}. Supply occurrence=N to select one.",
        )

    if occurrence > len(matches):
        raise AnchorResolutionError(
            f"Requested occurrence={occurrence} but only {len(matches)} match(es) found for {needle!r}",
            matches=len(matches),
            detail=f"Found {len(matches)} occurrence(s). Use occurrence=1..{len(matches)}.",
        )

    return matches[occurrence - 1]


def _resolve_heading_section(
    blocks: List[Dict[str, Any]],
    target: Dict[str, Any],
    doc_end_index: int,
) -> Tuple[int, int]:
    """Resolve a heading_section target to the heading + all content until next peer heading.

    Finds the heading block matching the text, then extends the range forward
    until a heading of the same or higher level is found (or end of document).
    """
    heading_text = normalize_text(target["heading_section"])

    # Find matching heading blocks
    heading_blocks = [
        b for b in blocks
        if b["type"] == "heading" and heading_text in normalize_text(b["text"])
    ]

    if len(heading_blocks) == 0:
        raise AnchorResolutionError(
            f"No heading contains text: {heading_text!r}",
            matches=0,
            detail="Check spelling. Only heading blocks (H1–H6, Title, Subtitle) are searched.",
        )
    if len(heading_blocks) > 1:
        indices = [h["block_index"] for h in heading_blocks]
        raise AnchorResolutionError(
            f"Ambiguous: {len(heading_blocks)} headings contain {heading_text!r}",
            matches=len(heading_blocks),
            detail=f"Matching block_index values: {indices}. Use a more specific heading text.",
        )

    heading = heading_blocks[0]
    heading_level = heading["heading_level"] or 1
    section_start = heading["start_index"]

    # Scan forward for next heading of same or higher level
    found_heading = False
    for block in blocks:
        if block["block_index"] <= heading["block_index"]:
            continue
        if block["type"] == "heading" and block["heading_level"] is not None:
            if block["heading_level"] <= heading_level:
                found_heading = True
                return (section_start, block["start_index"])

    # No subsequent peer heading — extend to end of document
    return (section_start, doc_end_index)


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
