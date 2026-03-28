"""
Canonical Google Docs report style contract.

Defines styling constants, section schemas, validation helpers, and
batchUpdate request builders used by compose_report, qa_check, and
format_markdown.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Section types
# ---------------------------------------------------------------------------

SECTION_TYPES = {"text", "table", "metrics", "action_plan", "bullets"}

# ---------------------------------------------------------------------------
# Report style contract
# ---------------------------------------------------------------------------

REPORT_STYLE: Dict[str, Dict[str, Any]] = {
    "title": {
        "named_style": "TITLE",
    },
    "subtitle": {
        "named_style": "SUBTITLE",
        "max_length": 80,
    },
    "heading_2": {
        "named_style": "HEADING_2",
        "space_above_pt": 18,
        "space_below_pt": 6,
    },
    "heading_3": {
        "named_style": "HEADING_3",
        "space_above_pt": 12,
        "space_below_pt": 4,
    },
    "heading_4": {
        "named_style": "HEADING_4",
        "space_above_pt": 8,
        "space_below_pt": 4,
    },
    "body": {
        "named_style": "NORMAL_TEXT",
        "font_size_pt": 11,
        "line_spacing": 1.15,
    },
    "table_header": {
        "bold": True,
        # Background color is best-effort — depends on Docs API cell styling
        "background_color": "#F3F3F3",
        "best_effort": True,
    },
    "metric_value": {
        "bold": True,
    },
    "provenance": {
        "font_size_pt": 9,
        "foreground_color": "#999999",
        "italic": True,
    },
}

# Heading level → style key mapping
HEADING_STYLES: Dict[int, str] = {
    2: "heading_2",
    3: "heading_3",
    4: "heading_4",
}

# ---------------------------------------------------------------------------
# Analytics colors (best-effort — depends on cell-level text styling support)
# ---------------------------------------------------------------------------

ANALYTICS_COLORS: Dict[str, str] = {
    "positive": "#137333",
    "negative": "#C5221F",
    "neutral": "#666666",
}

# ---------------------------------------------------------------------------
# Composer anchor helpers
# ---------------------------------------------------------------------------

ANCHOR_MAGIC = "9F3A"


def anchor(tag: str) -> str:
    """Build a deterministic composer anchor marker.

    Format: @@MARGOT_{TAG}_9F3A@@
    """
    return f"@@MARGOT_{tag}_{ANCHOR_MAGIC}@@"


ANCHOR_PATTERN = re.compile(r"@@MARGOT_[A-Z0-9_]+_9F3A@@")

# ---------------------------------------------------------------------------
# Markdown remnant patterns (for QA checks)
# ---------------------------------------------------------------------------

MARKDOWN_REMNANT_PATTERNS: List[re.Pattern] = [
    re.compile(r"\*\*[^*]+\*\*"),          # **bold**
    re.compile(r"(?<!\*)(\*[^*]+\*)(?!\*)"),  # *italic* (not **)
    re.compile(r"^#{1,6}\s", re.MULTILINE),   # ## heading markers
    re.compile(r"\|[-:]+\|"),                 # |---| table separators
    re.compile(r"(?<!`)(`[^`]+`)(?!`)"),      # `inline code`
    re.compile(r"\[[^\]]+\]\([^)]+\)"),       # [text](url) links
]


# ---------------------------------------------------------------------------
# Section schema validation
# ---------------------------------------------------------------------------

def validate_section(section: Dict[str, Any]) -> List[str]:
    """Validate a report section dict against the schema.

    Returns a list of validation error strings (empty = valid).
    """
    errors: List[str] = []

    if "heading" not in section:
        errors.append("Missing required field: heading")
    elif not isinstance(section["heading"], str) or not section["heading"].strip():
        errors.append("heading must be a non-empty string")

    sec_type = section.get("type")
    if sec_type is None:
        errors.append("Missing required field: type")
    elif sec_type not in SECTION_TYPES:
        errors.append(
            f"Invalid section type '{sec_type}'. "
            f"Must be one of: {', '.join(sorted(SECTION_TYPES))}"
        )

    level = section.get("level", 2)
    if not isinstance(level, int) or level < 2 or level > 4:
        errors.append(f"level must be 2, 3, or 4 (got {level!r})")

    # Type-specific validation
    if sec_type == "text":
        if not section.get("content"):
            errors.append("text section requires non-empty 'content'")

    elif sec_type == "bullets":
        if not section.get("content"):
            errors.append("bullets section requires non-empty 'content'")

    elif sec_type == "table":
        rows = section.get("rows")
        if not rows or not isinstance(rows, list):
            errors.append("table section requires non-empty 'rows' list")
        elif len(rows) < 2:
            errors.append("table section requires at least 2 rows (header + data)")
        else:
            col_count = len(rows[0])
            for i, row in enumerate(rows):
                if len(row) != col_count:
                    errors.append(
                        f"Row {i} has {len(row)} columns, "
                        f"expected {col_count}"
                    )

    elif sec_type == "metrics":
        metrics = section.get("metrics")
        if not metrics or not isinstance(metrics, list):
            errors.append("metrics section requires non-empty 'metrics' list")
        else:
            for i, m in enumerate(metrics):
                if not isinstance(m, dict):
                    errors.append(f"metrics[{i}] must be a dict")
                    continue
                if "label" not in m:
                    errors.append(f"metrics[{i}] missing 'label'")
                if "value" not in m:
                    errors.append(f"metrics[{i}] missing 'value'")

    elif sec_type == "action_plan":
        actions = section.get("actions")
        if not actions or not isinstance(actions, list):
            errors.append("action_plan section requires non-empty 'actions' list")
        else:
            for i, a in enumerate(actions):
                if not isinstance(a, dict):
                    errors.append(f"actions[{i}] must be a dict")
                    continue
                if "action" not in a:
                    errors.append(f"actions[{i}] missing 'action'")

    return errors


def validate_sections(sections: List[Dict[str, Any]]) -> List[str]:
    """Validate a list of report sections.

    Returns a list of all validation errors across all sections.
    """
    if not sections:
        return ["sections list must not be empty"]

    errors: List[str] = []
    for i, section in enumerate(sections):
        for err in validate_section(section):
            errors.append(f"sections[{i}]: {err}")
    return errors


# ---------------------------------------------------------------------------
# Heading hierarchy validation
# ---------------------------------------------------------------------------

def validate_heading_hierarchy(
    blocks: List[Dict[str, Any]],
) -> List[str]:
    """Check heading hierarchy for skipped levels.

    Expects blocks from DocsTools._extract_blocks() with 'type' and
    'heading_level' fields.

    Returns list of findings (empty = valid hierarchy).
    """
    findings: List[str] = []
    prev_level: Optional[int] = None

    for block in blocks:
        if block.get("type") != "heading":
            continue
        level = block.get("heading_level")
        if level is None:
            continue

        if prev_level is not None and level > prev_level + 1:
            findings.append(
                f"Heading hierarchy skip at block {block.get('block_index', '?')}: "
                f"H{prev_level} -> H{level} (skipped H{prev_level + 1})"
            )
        prev_level = level

    return findings


# ---------------------------------------------------------------------------
# batchUpdate request builders
# ---------------------------------------------------------------------------

def _pt_to_magnitude(pt: int) -> Dict[str, Any]:
    """Convert points to Docs API magnitude dict."""
    return {"magnitude": pt, "unit": "PT"}


def build_title_requests(start: int, end: int) -> List[Dict[str, Any]]:
    """Build batchUpdate requests to apply TITLE style."""
    return [
        {
            "updateParagraphStyle": {
                "range": {"startIndex": start, "endIndex": end},
                "paragraphStyle": {"namedStyleType": "TITLE"},
                "fields": "namedStyleType",
            }
        }
    ]


def build_subtitle_requests(start: int, end: int) -> List[Dict[str, Any]]:
    """Build batchUpdate requests to apply SUBTITLE style."""
    return [
        {
            "updateParagraphStyle": {
                "range": {"startIndex": start, "endIndex": end},
                "paragraphStyle": {"namedStyleType": "SUBTITLE"},
                "fields": "namedStyleType",
            }
        }
    ]


def build_heading_style_requests(
    start: int,
    end: int,
    level: int,
) -> List[Dict[str, Any]]:
    """Build batchUpdate requests for heading style + spacing.

    Returns 1-2 requests: heading style + optional spacing.
    """
    style_key = HEADING_STYLES.get(level)
    if not style_key:
        raise ValueError(f"Unsupported heading level: {level}")

    style_spec = REPORT_STYLE[style_key]
    named_style = style_spec["named_style"]
    space_above = style_spec.get("space_above_pt")
    space_below = style_spec.get("space_below_pt")

    requests: List[Dict[str, Any]] = [
        {
            "updateParagraphStyle": {
                "range": {"startIndex": start, "endIndex": end},
                "paragraphStyle": {"namedStyleType": named_style},
                "fields": "namedStyleType",
            }
        }
    ]

    # Add spacing if specified
    if space_above is not None or space_below is not None:
        spacing_style: Dict[str, Any] = {}
        fields: List[str] = []
        if space_above is not None:
            spacing_style["spaceAbove"] = _pt_to_magnitude(space_above)
            fields.append("spaceAbove")
        if space_below is not None:
            spacing_style["spaceBelow"] = _pt_to_magnitude(space_below)
            fields.append("spaceBelow")

        requests.append(
            {
                "updateParagraphStyle": {
                    "range": {"startIndex": start, "endIndex": end},
                    "paragraphStyle": spacing_style,
                    "fields": ",".join(fields),
                }
            }
        )

    return requests


def build_provenance_requests(start: int, end: int) -> List[Dict[str, Any]]:
    """Build batchUpdate requests for provenance footer styling."""
    style = REPORT_STYLE["provenance"]
    return [
        {
            "updateTextStyle": {
                "range": {"startIndex": start, "endIndex": end},
                "textStyle": {
                    "italic": style["italic"],
                    "fontSize": _pt_to_magnitude(style["font_size_pt"]),
                    "foregroundColor": {
                        "color": {"rgbColor": _parse_hex_color(style["foreground_color"])}
                    },
                },
                "fields": "italic,fontSize,foregroundColor",
            }
        }
    ]


def build_bullet_list_requests(
    start: int,
    end: int,
) -> List[Dict[str, Any]]:
    """Build batchUpdate requests for bullet list formatting."""
    return [
        {
            "createParagraphBullets": {
                "range": {"startIndex": start, "endIndex": end},
                "bulletPreset": "BULLET_DISC_CIRCLE_SQUARE",
            }
        }
    ]


def build_numbered_list_requests(
    start: int,
    end: int,
) -> List[Dict[str, Any]]:
    """Build batchUpdate requests for numbered list formatting."""
    return [
        {
            "createParagraphBullets": {
                "range": {"startIndex": start, "endIndex": end},
                "bulletPreset": "NUMBERED_DECIMAL_ALPHA_ROMAN",
            }
        }
    ]


def build_bold_requests(start: int, end: int) -> List[Dict[str, Any]]:
    """Build batchUpdate requests for bold text."""
    return [
        {
            "updateTextStyle": {
                "range": {"startIndex": start, "endIndex": end},
                "textStyle": {"bold": True},
                "fields": "bold",
            }
        }
    ]


# ---------------------------------------------------------------------------
# Color parsing helper
# ---------------------------------------------------------------------------

def _parse_hex_color(hex_str: str) -> Dict[str, float]:
    """Parse #RRGGBB hex string to rgbColor dict with 0.0-1.0 values."""
    hex_str = hex_str.lstrip("#")
    if len(hex_str) != 6:
        raise ValueError(f"Invalid hex color: #{hex_str}")
    return {
        "red": int(hex_str[0:2], 16) / 255.0,
        "green": int(hex_str[2:4], 16) / 255.0,
        "blue": int(hex_str[4:6], 16) / 255.0,
    }


# ---------------------------------------------------------------------------
# Change direction parsing (for analytics/metrics)
# ---------------------------------------------------------------------------

def parse_change_direction(change_str: str) -> str:
    """Determine direction from a change string.

    Returns "positive", "negative", or "neutral".

    Examples:
        "+12.5%"  -> "positive"
        "-3.1%"   -> "negative"
        "0%"      -> "neutral"
        "+$500"   -> "positive"
        "-$200"   -> "negative"
        "N/A"     -> "neutral"
    """
    if not change_str or not isinstance(change_str, str):
        return "neutral"

    stripped = change_str.strip()
    if stripped.startswith("+"):
        return "positive"
    if stripped.startswith("-"):
        # Handle edge case: "-0%" or "-0" should be neutral
        numeric = stripped.lstrip("-").replace("$", "").replace(",", "").rstrip("%")
        try:
            if float(numeric) == 0:
                return "neutral"
        except ValueError:
            pass
        return "negative"
    return "neutral"


# ---------------------------------------------------------------------------
# Metric table formatting (analytics-aware styling)
# ---------------------------------------------------------------------------


def _extract_cell_range(
    table_rows: List[Dict[str, Any]],
    row: int,
    col: int,
) -> Optional[Dict[str, Any]]:
    """Extract start_index and end_index for a cell's text content.

    Returns {"start": int, "end": int, "text": str} or None if the cell
    is empty or has no content elements.
    """
    if row >= len(table_rows):
        return None
    cells = table_rows[row].get("tableCells", [])
    if col >= len(cells):
        return None
    content = cells[col].get("content", [])
    if not content:
        return None
    para = content[0]
    start = para.get("startIndex", 0)
    end = para.get("endIndex", 0)
    if end <= start:
        return None
    # Extract text from the paragraph elements
    text = ""
    para_body = para.get("paragraph", {})
    for elem in para_body.get("elements", []):
        run = elem.get("textRun", {})
        text += run.get("content", "")
    text = text.strip()
    return {"start": start, "end": end, "text": text}


def build_metric_table_formatting(
    table_rows: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build batchUpdate requests for metrics-table styling.

    Reads cell text and positions directly from the raw Docs API tableRows.
    Skips row 0 (header) — that is already bolded separately.

    Styling applied:
    - Column 1 (Value): bold text
    - Column 2 (Change): foreground color based on direction
      (positive → green, negative → red, neutral → gray)

    Args:
        table_rows: Raw tableRows list from the Docs API table element.

    Returns:
        List of batchUpdate requests. May be empty if no styling applies.
    """
    requests: List[Dict[str, Any]] = []

    # Process data rows only (skip header at row 0)
    for row_idx in range(1, len(table_rows)):
        # --- Bold the Value column (column 1) ---
        value_cell = _extract_cell_range(table_rows, row_idx, 1)
        if value_cell and value_cell["text"]:
            requests.append({
                "updateTextStyle": {
                    "range": {
                        "startIndex": value_cell["start"],
                        "endIndex": value_cell["end"] - 1,  # exclude trailing \n
                    },
                    "textStyle": {"bold": True},
                    "fields": "bold",
                }
            })

        # --- Color the Change column (column 2) ---
        change_cell = _extract_cell_range(table_rows, row_idx, 2)
        if change_cell and change_cell["text"]:
            direction = parse_change_direction(change_cell["text"])
            color_hex = ANALYTICS_COLORS[direction]
            requests.append({
                "updateTextStyle": {
                    "range": {
                        "startIndex": change_cell["start"],
                        "endIndex": change_cell["end"] - 1,  # exclude trailing \n
                    },
                    "textStyle": {
                        "foregroundColor": {
                            "color": {"rgbColor": _parse_hex_color(color_hex)}
                        },
                    },
                    "fields": "foregroundColor",
                }
            })

    return requests
