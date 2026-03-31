"""Unit tests for EmailFormatter service."""

import pytest
from app.services.email_formatter import EmailFormatter, format_email_html


class TestEmailFormatter:
    """Tests for EmailFormatter class."""

    @pytest.fixture
    def formatter(self):
        return EmailFormatter()

    def test_basic_markdown_conversion(self, formatter):
        """Test basic markdown elements convert to HTML."""
        md = "## Header\n\nThis is **bold** text."
        html = formatter.markdown_to_html(md)

        assert "<h2>Header</h2>" in html
        assert "<strong>bold</strong>" in html

    def test_table_conversion(self, formatter):
        """Test markdown tables convert to HTML tables."""
        md = """
| Metric | Value |
|--------|-------|
| Revenue | $100 |
| Orders | 50 |
"""
        html = formatter.markdown_to_html(md)

        assert "<table>" in html
        assert "<th>Metric</th>" in html
        assert "<th>Value</th>" in html
        assert "<td>Revenue</td>" in html
        assert "<td>$100</td>" in html

    def test_table_without_separator(self, formatter):
        """Test tables without separator row still convert."""
        md = """
| Col1 | Col2 |
| A | B |
| C | D |
"""
        html = formatter.markdown_to_html(md)

        # Should auto-add separator and render as table
        assert "<table>" in html

    def test_list_conversion(self, formatter):
        """Test bullet and numbered lists convert."""
        md = """
- Item 1
- Item 2

1. First
2. Second
"""
        html = formatter.markdown_to_html(md)

        assert "<ul>" in html
        assert "<li>Item 1</li>" in html
        assert "<ol>" in html
        assert "<li>First</li>" in html

    def test_positive_percentage_styling(self, formatter):
        """Test positive percentages get green styling."""
        md = "Revenue increased +15% this month."
        html = formatter.markdown_to_html(md)

        assert 'class="positive"' in html
        assert "+15%" in html

    def test_negative_percentage_styling(self, formatter):
        """Test negative percentages get red styling."""
        md = "Revenue decreased -10% this month."
        html = formatter.markdown_to_html(md)

        assert 'class="negative"' in html
        assert "-10%" in html

    def test_html_template_structure(self, formatter):
        """Test output has proper HTML structure."""
        md = "Hello world"
        html = formatter.markdown_to_html(md)

        assert "<!DOCTYPE html>" in html
        assert "<html>" in html
        assert "<head>" in html
        assert "<body>" in html
        assert "<style>" in html
        assert "Mountain Meadow Systems" in html  # Footer

    def test_plain_text_conversion(self, formatter):
        """Test markdown to plain text fallback."""
        md = "## Header\n\n**Bold** text"
        plain = formatter.to_plain_text(md)

        assert "##" not in plain
        assert "**" not in plain
        assert "Header" in plain
        assert "Bold" in plain

    def test_convenience_function(self):
        """Test format_email_html convenience function."""
        html = format_email_html("## Test")

        assert "<h2>Test</h2>" in html

    def test_code_blocks(self, formatter):
        """Test code blocks are formatted."""
        md = """
Here is some code:

```python
def hello():
    print("world")
```
"""
        html = formatter.markdown_to_html(md)

        assert "<code>" in html or "<pre>" in html

    def test_blockquotes(self, formatter):
        """Test blockquotes are formatted."""
        md = "> This is a quote"
        html = formatter.markdown_to_html(md)

        assert "<blockquote>" in html

    def test_multiple_tables(self, formatter):
        """Test multiple tables in same document."""
        md = """
## Table 1
| A | B |
|---|---|
| 1 | 2 |

## Table 2
| X | Y |
|---|---|
| 3 | 4 |
"""
        html = formatter.markdown_to_html(md)

        # Should have two tables
        assert html.count("<table>") == 2

    def test_css_included(self, formatter):
        """Test CSS styling is included."""
        md = "Test"
        html = formatter.markdown_to_html(md)

        # Check key CSS rules are present
        assert "font-family" in html
        assert "border-collapse" in html
        assert ".positive" in html
        assert ".negative" in html


class TestMarkdownDetection:
    """Tests for markdown detection in Gmail tools."""

    @pytest.fixture
    def gmail_tools_class(self):
        """Get GmailTools class without instantiating (no credentials needed)."""
        from app.services.google_cloud.tools.gmail_tools import GmailTools

        return GmailTools

    def test_detects_bold(self, gmail_tools_class):
        """Test detection of bold markdown."""
        # Create a minimal instance just to test the method
        # We need to mock credentials or test the method directly
        assert gmail_tools_class._looks_like_markdown(None, "This is **bold**") is True

    def test_detects_headers(self, gmail_tools_class):
        """Test detection of header markdown."""
        assert gmail_tools_class._looks_like_markdown(None, "## Header") is True
        assert gmail_tools_class._looks_like_markdown(None, "# Big Header") is True

    def test_detects_tables(self, gmail_tools_class):
        """Test detection of table markdown."""
        assert gmail_tools_class._looks_like_markdown(None, "| Col1 | Col2 |") is True

    def test_detects_lists(self, gmail_tools_class):
        """Test detection of list markdown."""
        assert gmail_tools_class._looks_like_markdown(None, "- Item one") is True
        assert gmail_tools_class._looks_like_markdown(None, "* Item one") is True
        assert gmail_tools_class._looks_like_markdown(None, "1. First item") is True

    def test_detects_code_blocks(self, gmail_tools_class):
        """Test detection of code block markdown."""
        assert (
            gmail_tools_class._looks_like_markdown(None, "```python\ncode\n```") is True
        )

    def test_plain_text_not_detected(self, gmail_tools_class):
        """Test plain text is not detected as markdown."""
        assert gmail_tools_class._looks_like_markdown(None, "Hello world") is False
        assert (
            gmail_tools_class._looks_like_markdown(None, "Just a normal sentence.")
            is False
        )

    def test_empty_text_not_detected(self, gmail_tools_class):
        """Test empty text is not detected as markdown."""
        assert gmail_tools_class._looks_like_markdown(None, "") is False
        assert gmail_tools_class._looks_like_markdown(None, None) is False


class TestRealWorldExamples:
    """Test with real-world email examples."""

    @pytest.fixture
    def formatter(self):
        return EmailFormatter()

    def test_revenue_report(self, formatter):
        """Test formatting a revenue report like the one in the ticket."""
        md = """## Gate Depot November 2025 Revenue Summary

**Property ID**: [CLIENT_PROPERTY_ID] | **Date Range**: November 1-30, 2025

### Key Metrics

| Metric | Value |
|----------------------|----------------|
| **Total Revenue** | **$124,829** |
| **Transactions** | **200** |
| **Avg Order Value** | **$624** |

### Month-over-Month Comparison

| Month | Revenue | Transactions | AOV |
|---------|-------------|---------------|-------|
| Aug 2025 | $137,000 | 200 | $685 |
| Oct 2025 | $143,013 | 242 | $591 |
| **Nov 2025** | **$124,829** | **200** | **$624** |

### Insights

- Revenue down -13% from October
- Transaction count stable at 200
- AOV increased +6% from October
"""
        html = formatter.markdown_to_html(md)

        # Check structure
        assert "<h2>" in html
        assert "<h3>" in html
        assert "<table>" in html
        assert "<strong>" in html

        # Check data preserved
        assert "$124,829" in html
        assert "Gate Depot" in html

        # Check percentage styling
        assert 'class="negative"' in html  # -13%
        assert 'class="positive"' in html  # +6%

    def test_simple_update_email(self, formatter):
        """Test a simple update email with minimal markdown."""
        md = """Hi Team,

Here's the update:

- Task 1 is complete
- Task 2 is in progress
- Task 3 starts tomorrow

Best,
Margot
"""
        html = formatter.markdown_to_html(md)

        assert "<ul>" in html
        assert "<li>Task 1 is complete</li>" in html


class TestEmailImageHandling:
    """Tests for markdown image handling in email HTML output."""

    @pytest.fixture
    def formatter(self):
        return EmailFormatter()

    def test_direct_image_url_kept_as_img_tag(self, formatter):
        md = "![Conflict map](https://example.com/images/conflict-map.jpg)"
        html = formatter.markdown_to_html(md)

        assert "<img" in html
        assert 'src="https://example.com/images/conflict-map.jpg"' in html

    def test_article_url_image_falls_back_to_link(self, formatter, monkeypatch):
        monkeypatch.setattr(formatter, "_resolve_image_source", lambda _src: None)

        md = "![Reuters conflict gallery](https://www.reuters.com/world/middle-east/story)"
        html = formatter.markdown_to_html(md)

        assert '<a href="https://www.reuters.com/world/middle-east/story"' in html
        assert "Reuters conflict gallery" in html
        assert 'src="https://www.reuters.com/world/middle-east/story"' not in html

    def test_article_url_image_rewritten_when_resolved(self, formatter, monkeypatch):
        monkeypatch.setattr(
            formatter,
            "_resolve_image_source",
            lambda _src: "https://cdn.example.com/conflict-hero.webp",
        )

        md = "![Conflict photo](https://example.com/news/article)"
        html = formatter.markdown_to_html(md)

        assert "<img" in html
        assert 'src="https://cdn.example.com/conflict-hero.webp"' in html
