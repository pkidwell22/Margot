"""Unit tests for report style contract (GDU3-001)."""

import pytest
from app.services.google_cloud.tools.report_style import (
    ANALYTICS_COLORS,
    ANCHOR_PATTERN,
    HEADING_STYLES,
    MARKDOWN_REMNANT_PATTERNS,
    REPORT_STYLE,
    SECTION_TYPES,
    anchor,
    build_bold_requests,
    build_bullet_list_requests,
    build_heading_style_requests,
    build_numbered_list_requests,
    build_provenance_requests,
    build_subtitle_requests,
    build_title_requests,
    parse_change_direction,
    validate_heading_hierarchy,
    validate_section,
    validate_sections,
    _parse_hex_color,
)


# ---------------------------------------------------------------------------
# REPORT_STYLE contract structure
# ---------------------------------------------------------------------------


class TestReportStyleContract:
    """Verify the style contract has expected keys and values."""

    def test_required_style_keys(self):
        required = {
            "title", "subtitle", "heading_2", "heading_3", "heading_4",
            "body", "table_header", "metric_value", "provenance",
        }
        assert required.issubset(set(REPORT_STYLE.keys()))

    def test_heading_styles_map_levels(self):
        assert HEADING_STYLES[2] == "heading_2"
        assert HEADING_STYLES[3] == "heading_3"
        assert HEADING_STYLES[4] == "heading_4"

    def test_all_heading_styles_have_named_style(self):
        for level, key in HEADING_STYLES.items():
            spec = REPORT_STYLE[key]
            assert "named_style" in spec, f"{key} missing named_style"
            assert spec["named_style"] == f"HEADING_{level}"

    def test_all_heading_styles_have_spacing(self):
        for key in ["heading_2", "heading_3", "heading_4"]:
            spec = REPORT_STYLE[key]
            assert "space_above_pt" in spec, f"{key} missing space_above_pt"
            assert isinstance(spec["space_above_pt"], int)

    def test_section_types_complete(self):
        assert SECTION_TYPES == {"text", "table", "metrics", "action_plan", "bullets"}


# ---------------------------------------------------------------------------
# Section validation
# ---------------------------------------------------------------------------


class TestValidateSection:
    """Test section schema validation."""

    def test_valid_text_section(self):
        section = {"heading": "Summary", "type": "text", "content": "Some content."}
        assert validate_section(section) == []

    def test_valid_table_section(self):
        section = {
            "heading": "Data",
            "type": "table",
            "rows": [["A", "B"], ["1", "2"]],
        }
        assert validate_section(section) == []

    def test_valid_metrics_section(self):
        section = {
            "heading": "KPIs",
            "type": "metrics",
            "metrics": [{"label": "Revenue", "value": "$100"}],
        }
        assert validate_section(section) == []

    def test_valid_action_plan_section(self):
        section = {
            "heading": "Actions",
            "type": "action_plan",
            "actions": [{"action": "Do something"}],
        }
        assert validate_section(section) == []

    def test_valid_bullets_section(self):
        section = {"heading": "Points", "type": "bullets", "content": "Item 1\nItem 2"}
        assert validate_section(section) == []

    def test_missing_heading(self):
        errors = validate_section({"type": "text", "content": "x"})
        assert any("heading" in e for e in errors)

    def test_empty_heading(self):
        errors = validate_section({"heading": "", "type": "text", "content": "x"})
        assert any("non-empty" in e for e in errors)

    def test_missing_type(self):
        errors = validate_section({"heading": "X"})
        assert any("type" in e for e in errors)

    def test_invalid_type(self):
        errors = validate_section({"heading": "X", "type": "chart"})
        assert any("Invalid section type" in e for e in errors)

    def test_invalid_level_too_low(self):
        errors = validate_section({"heading": "X", "type": "text", "level": 1, "content": "x"})
        assert any("level must be 2, 3, or 4" in e for e in errors)

    def test_invalid_level_too_high(self):
        errors = validate_section({"heading": "X", "type": "text", "level": 5, "content": "x"})
        assert any("level must be 2, 3, or 4" in e for e in errors)

    def test_default_level_is_valid(self):
        """Level defaults to 2 when not provided."""
        errors = validate_section({"heading": "X", "type": "text", "content": "x"})
        assert errors == []

    def test_text_missing_content(self):
        errors = validate_section({"heading": "X", "type": "text"})
        assert any("content" in e for e in errors)

    def test_bullets_missing_content(self):
        errors = validate_section({"heading": "X", "type": "bullets"})
        assert any("content" in e for e in errors)

    def test_table_missing_rows(self):
        errors = validate_section({"heading": "X", "type": "table"})
        assert any("rows" in e for e in errors)

    def test_table_single_row(self):
        errors = validate_section({"heading": "X", "type": "table", "rows": [["A"]]})
        assert any("at least 2 rows" in e for e in errors)

    def test_table_inconsistent_columns(self):
        errors = validate_section({
            "heading": "X",
            "type": "table",
            "rows": [["A", "B"], ["1"]],
        })
        assert any("columns" in e for e in errors)

    def test_metrics_missing_metrics_field(self):
        errors = validate_section({"heading": "X", "type": "metrics"})
        assert any("metrics" in e for e in errors)

    def test_metrics_missing_label(self):
        errors = validate_section({
            "heading": "X",
            "type": "metrics",
            "metrics": [{"value": "100"}],
        })
        assert any("label" in e for e in errors)

    def test_metrics_missing_value(self):
        errors = validate_section({
            "heading": "X",
            "type": "metrics",
            "metrics": [{"label": "Rev"}],
        })
        assert any("value" in e for e in errors)

    def test_action_plan_missing_actions(self):
        errors = validate_section({"heading": "X", "type": "action_plan"})
        assert any("actions" in e for e in errors)

    def test_action_plan_missing_action_field(self):
        errors = validate_section({
            "heading": "X",
            "type": "action_plan",
            "actions": [{"owner": "Team"}],
        })
        assert any("action" in e for e in errors)


class TestValidateSections:
    """Test batch section validation."""

    def test_empty_list(self):
        errors = validate_sections([])
        assert any("must not be empty" in e for e in errors)

    def test_valid_list(self):
        sections = [
            {"heading": "A", "type": "text", "content": "x"},
            {"heading": "B", "type": "bullets", "content": "y"},
        ]
        assert validate_sections(sections) == []

    def test_errors_include_index(self):
        sections = [
            {"heading": "A", "type": "text", "content": "x"},
            {"heading": "", "type": "text", "content": "x"},
        ]
        errors = validate_sections(sections)
        assert any("sections[1]" in e for e in errors)


# ---------------------------------------------------------------------------
# Heading hierarchy validation
# ---------------------------------------------------------------------------


class TestValidateHeadingHierarchy:
    """Test heading level skip detection."""

    def test_valid_hierarchy(self):
        blocks = [
            {"type": "heading", "heading_level": 1, "block_index": 0},
            {"type": "heading", "heading_level": 2, "block_index": 1},
            {"type": "paragraph", "heading_level": None, "block_index": 2},
            {"type": "heading", "heading_level": 3, "block_index": 3},
            {"type": "heading", "heading_level": 2, "block_index": 4},
        ]
        assert validate_heading_hierarchy(blocks) == []

    def test_skipped_level(self):
        blocks = [
            {"type": "heading", "heading_level": 1, "block_index": 0},
            {"type": "heading", "heading_level": 3, "block_index": 1},
        ]
        findings = validate_heading_hierarchy(blocks)
        assert len(findings) == 1
        assert "H1 -> H3" in findings[0]
        assert "skipped H2" in findings[0]

    def test_multiple_skips(self):
        blocks = [
            {"type": "heading", "heading_level": 1, "block_index": 0},
            {"type": "heading", "heading_level": 4, "block_index": 1},
        ]
        findings = validate_heading_hierarchy(blocks)
        assert len(findings) == 1
        assert "H1 -> H4" in findings[0]

    def test_no_headings(self):
        blocks = [
            {"type": "paragraph", "heading_level": None, "block_index": 0},
        ]
        assert validate_heading_hierarchy(blocks) == []

    def test_descending_levels_ok(self):
        """Going from H3 back to H2 is fine (not a skip)."""
        blocks = [
            {"type": "heading", "heading_level": 2, "block_index": 0},
            {"type": "heading", "heading_level": 3, "block_index": 1},
            {"type": "heading", "heading_level": 2, "block_index": 2},
        ]
        assert validate_heading_hierarchy(blocks) == []


# ---------------------------------------------------------------------------
# batchUpdate request builders
# ---------------------------------------------------------------------------


class TestRequestBuilders:
    """Test that request builders produce valid Docs API request shapes."""

    def test_build_title_requests(self):
        reqs = build_title_requests(1, 20)
        assert len(reqs) == 1
        req = reqs[0]
        assert "updateParagraphStyle" in req
        ups = req["updateParagraphStyle"]
        assert ups["range"] == {"startIndex": 1, "endIndex": 20}
        assert ups["paragraphStyle"]["namedStyleType"] == "TITLE"
        assert "namedStyleType" in ups["fields"]

    def test_build_subtitle_requests(self):
        reqs = build_subtitle_requests(20, 40)
        assert len(reqs) == 1
        assert reqs[0]["updateParagraphStyle"]["paragraphStyle"]["namedStyleType"] == "SUBTITLE"

    def test_build_heading_style_requests_h2(self):
        reqs = build_heading_style_requests(10, 30, level=2)
        # Should have heading style + spacing
        assert len(reqs) == 2
        assert reqs[0]["updateParagraphStyle"]["paragraphStyle"]["namedStyleType"] == "HEADING_2"
        spacing = reqs[1]["updateParagraphStyle"]["paragraphStyle"]
        assert spacing["spaceAbove"]["magnitude"] == 18
        assert spacing["spaceBelow"]["magnitude"] == 6

    def test_build_heading_style_requests_h3(self):
        reqs = build_heading_style_requests(10, 30, level=3)
        assert len(reqs) == 2
        assert reqs[0]["updateParagraphStyle"]["paragraphStyle"]["namedStyleType"] == "HEADING_3"
        spacing = reqs[1]["updateParagraphStyle"]["paragraphStyle"]
        assert spacing["spaceAbove"]["magnitude"] == 12

    def test_build_heading_style_requests_h4(self):
        reqs = build_heading_style_requests(10, 30, level=4)
        assert len(reqs) == 2
        assert reqs[0]["updateParagraphStyle"]["paragraphStyle"]["namedStyleType"] == "HEADING_4"

    def test_build_heading_invalid_level(self):
        with pytest.raises(ValueError, match="Unsupported heading level"):
            build_heading_style_requests(10, 30, level=1)

    def test_build_provenance_requests(self):
        reqs = build_provenance_requests(100, 150)
        assert len(reqs) == 1
        req = reqs[0]
        assert "updateTextStyle" in req
        uts = req["updateTextStyle"]
        assert uts["range"] == {"startIndex": 100, "endIndex": 150}
        assert uts["textStyle"]["italic"] is True
        assert uts["textStyle"]["fontSize"]["magnitude"] == 9
        assert "foregroundColor" in uts["textStyle"]
        assert "italic" in uts["fields"]
        assert "fontSize" in uts["fields"]

    def test_build_bullet_list_requests(self):
        reqs = build_bullet_list_requests(50, 100)
        assert len(reqs) == 1
        assert "createParagraphBullets" in reqs[0]
        assert reqs[0]["createParagraphBullets"]["range"] == {
            "startIndex": 50,
            "endIndex": 100,
        }

    def test_build_numbered_list_requests(self):
        reqs = build_numbered_list_requests(50, 100)
        assert len(reqs) == 1
        assert "createParagraphBullets" in reqs[0]
        assert "NUMBERED" in reqs[0]["createParagraphBullets"]["bulletPreset"]

    def test_build_bold_requests(self):
        reqs = build_bold_requests(10, 25)
        assert len(reqs) == 1
        assert reqs[0]["updateTextStyle"]["textStyle"]["bold"] is True
        assert reqs[0]["updateTextStyle"]["fields"] == "bold"


# ---------------------------------------------------------------------------
# Anchor helpers
# ---------------------------------------------------------------------------


class TestAnchorHelpers:
    """Test composer anchor generation and pattern matching."""

    def test_anchor_format(self):
        assert anchor("TITLE") == "@@MARGOT_TITLE_9F3A@@"
        assert anchor("S0_HEADING") == "@@MARGOT_S0_HEADING_9F3A@@"
        assert anchor("S1_TABLE") == "@@MARGOT_S1_TABLE_9F3A@@"

    def test_anchor_deterministic(self):
        assert anchor("S0_BODY") == anchor("S0_BODY")

    def test_anchor_pattern_matches(self):
        text = "@@MARGOT_S0_HEADING_9F3A@@Executive Summary"
        matches = ANCHOR_PATTERN.findall(text)
        assert len(matches) == 1
        assert matches[0] == "@@MARGOT_S0_HEADING_9F3A@@"

    def test_anchor_pattern_no_match_on_normal_text(self):
        text = "This is normal report text with no anchors."
        assert ANCHOR_PATTERN.findall(text) == []

    def test_anchor_pattern_matches_multiple(self):
        text = "@@MARGOT_TITLE_9F3A@@Title\n@@MARGOT_S0_HEADING_9F3A@@Summary"
        matches = ANCHOR_PATTERN.findall(text)
        assert len(matches) == 2


# ---------------------------------------------------------------------------
# Markdown remnant patterns
# ---------------------------------------------------------------------------


class TestMarkdownRemnantPatterns:
    """Test markdown remnant detection patterns."""

    def test_detects_bold(self):
        assert any(p.search("This has **bold text** here") for p in MARKDOWN_REMNANT_PATTERNS)

    def test_detects_italic(self):
        assert any(p.search("This has *italic text* here") for p in MARKDOWN_REMNANT_PATTERNS)

    def test_detects_heading_markers(self):
        assert any(p.search("## Section Heading") for p in MARKDOWN_REMNANT_PATTERNS)
        assert any(p.search("### Sub Heading") for p in MARKDOWN_REMNANT_PATTERNS)

    def test_detects_table_separator(self):
        assert any(p.search("|---|---|") for p in MARKDOWN_REMNANT_PATTERNS)

    def test_detects_inline_code(self):
        assert any(p.search("Use `some_function()` here") for p in MARKDOWN_REMNANT_PATTERNS)

    def test_detects_link(self):
        assert any(p.search("Click [here](https://example.com)") for p in MARKDOWN_REMNANT_PATTERNS)

    def test_clean_text_no_match(self):
        """Normal report text should not trigger false positives."""
        text = "Revenue grew 12% in Q1. The total was $45,200."
        # Check no pattern matches
        matches = [p.search(text) for p in MARKDOWN_REMNANT_PATTERNS]
        assert all(m is None for m in matches)


# ---------------------------------------------------------------------------
# Change direction parsing
# ---------------------------------------------------------------------------


class TestParseChangeDirection:
    """Test analytics change direction parsing."""

    def test_positive(self):
        assert parse_change_direction("+12.5%") == "positive"

    def test_negative(self):
        assert parse_change_direction("-3.1%") == "negative"

    def test_neutral_zero(self):
        assert parse_change_direction("0%") == "neutral"

    def test_neutral_no_prefix(self):
        assert parse_change_direction("N/A") == "neutral"

    def test_positive_dollar(self):
        assert parse_change_direction("+$500") == "positive"

    def test_negative_dollar(self):
        assert parse_change_direction("-$200") == "negative"

    def test_negative_zero_percent(self):
        assert parse_change_direction("-0%") == "neutral"

    def test_negative_zero_dollar(self):
        assert parse_change_direction("-$0") == "neutral"

    def test_empty_string(self):
        assert parse_change_direction("") == "neutral"

    def test_none(self):
        assert parse_change_direction(None) == "neutral"

    def test_whitespace(self):
        assert parse_change_direction("  +5%  ") == "positive"


# ---------------------------------------------------------------------------
# Hex color parsing
# ---------------------------------------------------------------------------


class TestParseHexColor:
    """Test hex color parsing."""

    def test_valid_color(self):
        result = _parse_hex_color("#FF0000")
        assert result == {"red": 1.0, "green": 0.0, "blue": 0.0}

    def test_valid_color_no_hash(self):
        result = _parse_hex_color("00FF00")
        assert result == {"red": 0.0, "green": 1.0, "blue": 0.0}

    def test_gray(self):
        result = _parse_hex_color("#999999")
        assert abs(result["red"] - 0.6) < 0.01

    def test_invalid_length(self):
        with pytest.raises(ValueError, match="Invalid hex color"):
            _parse_hex_color("#FFF")


# ---------------------------------------------------------------------------
# Analytics colors
# ---------------------------------------------------------------------------


class TestAnalyticsColors:
    """Verify analytics color constants."""

    def test_all_directions_present(self):
        assert "positive" in ANALYTICS_COLORS
        assert "negative" in ANALYTICS_COLORS
        assert "neutral" in ANALYTICS_COLORS

    def test_colors_are_hex(self):
        for color in ANALYTICS_COLORS.values():
            assert color.startswith("#")
            assert len(color) == 7


# ---------------------------------------------------------------------------
# Metric table formatting
# ---------------------------------------------------------------------------


def _mock_table_rows(data_rows):
    """Build mock tableRows structure from a list of row data.

    data_rows: [["KPI", "Value", "Change"], ["Rev", "$100", "+5%"], ...]
    """
    rows = []
    idx = 10  # arbitrary start index
    for row_data in data_rows:
        cells = []
        for cell_text in row_data:
            cell_start = idx
            content_text = cell_text + "\n"
            cell_end = cell_start + len(content_text)
            cells.append({
                "content": [
                    {
                        "startIndex": cell_start,
                        "endIndex": cell_end,
                        "paragraph": {
                            "elements": [
                                {
                                    "textRun": {
                                        "content": content_text,
                                    }
                                }
                            ],
                        },
                    }
                ]
            })
            idx = cell_end
        rows.append({"tableCells": cells})
    return rows


class TestBuildMetricTableFormatting:
    """Test build_metric_table_formatting() helper."""

    def test_bold_value_column(self):
        from app.services.google_cloud.tools.report_style import build_metric_table_formatting
        table_rows = _mock_table_rows([
            ["KPI", "Value", "Change"],
            ["Revenue", "$100K", "+12%"],
        ])
        reqs = build_metric_table_formatting(table_rows)
        bold_reqs = [r for r in reqs if r.get("updateTextStyle", {}).get("textStyle", {}).get("bold")]
        assert len(bold_reqs) >= 1
        # Bold should target the value cell (column 1, row 1)
        value_cell_start = table_rows[1]["tableCells"][1]["content"][0]["startIndex"]
        bold_starts = [r["updateTextStyle"]["range"]["startIndex"] for r in bold_reqs]
        assert value_cell_start in bold_starts

    def test_change_column_colored_positive(self):
        from app.services.google_cloud.tools.report_style import build_metric_table_formatting
        table_rows = _mock_table_rows([
            ["KPI", "Value", "Change"],
            ["Revenue", "$100K", "+5%"],
        ])
        reqs = build_metric_table_formatting(table_rows)
        color_reqs = [r for r in reqs if "foregroundColor" in r.get("updateTextStyle", {}).get("fields", "")]
        assert len(color_reqs) == 1
        rgb = color_reqs[0]["updateTextStyle"]["textStyle"]["foregroundColor"]["color"]["rgbColor"]
        # Green: #137333 → red ~= 0.075
        assert rgb["red"] < 0.1
        assert rgb["green"] > 0.3

    def test_change_column_colored_negative(self):
        from app.services.google_cloud.tools.report_style import build_metric_table_formatting
        table_rows = _mock_table_rows([
            ["KPI", "Value", "Change"],
            ["Bounce", "55%", "-3%"],
        ])
        reqs = build_metric_table_formatting(table_rows)
        color_reqs = [r for r in reqs if "foregroundColor" in r.get("updateTextStyle", {}).get("fields", "")]
        assert len(color_reqs) == 1
        rgb = color_reqs[0]["updateTextStyle"]["textStyle"]["foregroundColor"]["color"]["rgbColor"]
        # Red: #C5221F → red ~= 0.77
        assert rgb["red"] > 0.7
        assert rgb["green"] < 0.2

    def test_change_column_neutral(self):
        from app.services.google_cloud.tools.report_style import build_metric_table_formatting
        table_rows = _mock_table_rows([
            ["KPI", "Value", "Change"],
            ["Rate", "3.0%", "0%"],
        ])
        reqs = build_metric_table_formatting(table_rows)
        color_reqs = [r for r in reqs if "foregroundColor" in r.get("updateTextStyle", {}).get("fields", "")]
        assert len(color_reqs) == 1
        rgb = color_reqs[0]["updateTextStyle"]["textStyle"]["foregroundColor"]["color"]["rgbColor"]
        # Gray: #666666 → all ~= 0.4
        assert 0.3 < rgb["red"] < 0.5
        assert 0.3 < rgb["green"] < 0.5

    def test_skips_header_row(self):
        from app.services.google_cloud.tools.report_style import build_metric_table_formatting
        table_rows = _mock_table_rows([
            ["KPI", "Value", "Change"],
            ["Rev", "$100", "+5%"],
        ])
        reqs = build_metric_table_formatting(table_rows)
        # No request should target row 0's cell ranges
        header_start = table_rows[0]["tableCells"][0]["content"][0]["startIndex"]
        header_end = table_rows[0]["tableCells"][-1]["content"][0]["endIndex"]
        for r in reqs:
            uts = r.get("updateTextStyle", {})
            rng = uts.get("range", {})
            req_start = rng.get("startIndex", -1)
            assert not (header_start <= req_start < header_end), (
                f"Request targets header row range [{req_start}], should skip row 0"
            )

    def test_empty_change_cell_skipped(self):
        from app.services.google_cloud.tools.report_style import build_metric_table_formatting
        table_rows = _mock_table_rows([
            ["KPI", "Value", "Change"],
            ["Rev", "$100", ""],  # empty change
        ])
        reqs = build_metric_table_formatting(table_rows)
        color_reqs = [r for r in reqs if "foregroundColor" in r.get("updateTextStyle", {}).get("fields", "")]
        assert len(color_reqs) == 0  # no color for empty cell

    def test_mixed_directions_in_same_table(self):
        from app.services.google_cloud.tools.report_style import build_metric_table_formatting
        table_rows = _mock_table_rows([
            ["KPI", "Value", "Change"],
            ["Revenue", "$100K", "+12%"],
            ["Bounce", "55%", "-5%"],
            ["Conv Rate", "3.0%", "0%"],
        ])
        reqs = build_metric_table_formatting(table_rows)
        color_reqs = [r for r in reqs if "foregroundColor" in r.get("updateTextStyle", {}).get("fields", "")]
        # Should have 3 color requests (one per data row)
        assert len(color_reqs) == 3
        # Extract RGB red values to verify direction
        red_values = [
            r["updateTextStyle"]["textStyle"]["foregroundColor"]["color"]["rgbColor"]["red"]
            for r in color_reqs
        ]
        # Row 1 (+12%): green → low red
        assert red_values[0] < 0.1
        # Row 2 (-5%): red → high red
        assert red_values[1] > 0.7
        # Row 3 (0%): gray → medium red
        assert 0.3 < red_values[2] < 0.5
