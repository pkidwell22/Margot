---
name: google-docs-formatting
description: >
  Professional Google Docs formatting, polish, and template workflows.
  Native API tools for heading normalization, text styling, paragraph formatting,
  list application, and markdown cleanup. Escalates to browser only for visual-only tasks.
agent_types:
  - coordinator
triggers:
  - format google doc
  - format this google doc
  - make google doc professional
  - polish this document
  - make this doc look professional
  - apply headings and spacing
  - normalize document structure
  - clean up this report
  - use a template for this report
  - publish markdown to google docs
  - format this report
  - professional document formatting
  - create google doc report
  - write report to google docs
  - make a presentable google doc
domains:
  - docs.google.com
  - drive.google.com
url_patterns:
  - /document/d/**
tags:
  - google
  - docs
  - formatting
  - template
  - polish
  - professional
  - report
  - markdown
max_context_tokens: 2000
allowed_tools:
  - gcloud_docs_create_document
  - gcloud_docs_get_document_structure
  - gcloud_docs_replace_text
  - gcloud_docs_edit_block
  - gcloud_docs_insert_section_after_heading
  - gcloud_docs_replace_section_by_heading
  - gcloud_docs_format_text
  - gcloud_docs_format_paragraph
  - gcloud_docs_apply_list
  - gcloud_docs_format_markdown
  - gcloud_docs_insert_table
  - gcloud_docs_update_table_cells
  - gcloud_docs_insert_image
  - gcloud_drive_search_files
  - gcloud_drive_read_file_content
force_inject: false
available_only: false
slash_commands:
  - gdf
  - google-docs-formatting
  - doc-format
---

# Google Docs Formatting & Polish Workflows

API-first professional formatting for Google Docs. Use native formatting tools for heading normalization, emphasis, paragraph styling, lists, and markdown cleanup. Escalate to browser only for operations the API cannot handle (margins, headers/footers, complex tables).

## When to Use This Skill

- User asks to create a Google Doc report or presentable document
- User asks to format, polish, or professionalize a Google Doc
- User wants heading normalization, emphasis cleanup, or list formatting
- User wants to publish markdown/structured text as a polished Google Doc
- User wants to apply a template to a document

## When NOT to Use This Skill

- **Sheets, Slides, Gmail operations** → use `google-workspace-api`
- **Margins, headers/footers, complex tables** → escalate to `google-workspace` browser skill

## CRITICAL: Report Creation = Create + Format

When the user asks to create a Google Doc report, the expected outcome is a **presentable, formatted document** — NOT raw markdown text dumped into a Doc. Always follow `docs_create_document` with `docs_format_markdown` when the content contains markdown syntax.

**Do not stop after creating the document. Do not offer formatting as an optional follow-up.**

### REQUIRED Report Creation Flow:
```
1. docs_create_document(title, content)           # Creates doc with raw text
2. docs_format_markdown(document_id)               # Converts markdown to native formatting
3. docs_get_document_structure(document_id)         # Verify formatting applied
4. Optional: additional docs_format_text/paragraph/list for extra polish
```

## Native Formatting Tools

### `docs_format_markdown` — Markdown Cleanup Pass (5 phases)
Deterministic post-create cleanup. Call immediately after `docs_create_document` when source is markdown/report text:
- Converts `#` through `######` headings to native heading styles (H1–H6), removes markers
- Removes standalone `---` horizontal rule lines
- Converts markdown bullets (`-` / `*`) and numbered lists (`1.` `2.`) to native lists, including nested lists
- Converts markdown pipe tables (`| A | B |`) to native Docs tables
- Converts fenced code blocks (```) to monospace formatting
- Converts `**bold**`, `*italic*`, `` `inline code` ``, and `[links](url)` to native formatting
- Applies report layout polish: first H1 → Title, short second line → Subtitle, section spacing

### `docs_format_text` — Text Style
Apply bold, italic, underline, strikethrough, font size, color, or links to targeted text.

### `docs_format_paragraph` — Paragraph/Heading Style
Set heading level, alignment, spacing, and indentation.

### `docs_apply_list` — Bullet/Numbered Lists
Convert paragraphs into bullet or numbered lists, or remove list formatting.

### `docs_insert_table` — Native Tables
Insert N×M table at a target position. Use `insert_at`: `{after_block: N}`, `{after_heading: "..."}`, `{end: true}`, or `{index: N}`.

### `docs_update_table_cells` — Populate Table Cells
Set cell text by `table_index` + `row` + `column` position.

### `docs_insert_image` — Image Insertion
Insert image from HTTPS URL at a target position. Optional width/height sizing.

### `docs_insert_section_after_heading` — Add New Report Section
Insert a new section after an existing heading section without manually resolving a block anchor.

### `docs_replace_section_by_heading` — Rewrite Existing Section
Replace an existing section by heading text. Prefer this over low-level `docs_edit_block` when updating report sections.

## Target Specification

Formatting tools accept a `target` parameter:
- `{"block_index": N}` — target a specific block from structure read
- `{"text": "exact phrase", "occurrence": 1}` — target exact substring
- `{"heading_section": "Section Name"}` — heading + content until next peer heading
- `{"start_index": N, "end_index": M}` — explicit character range

Table and image tools use `insert_at` (insertion point, not range):
- `{"after_block": N}`, `{"after_heading": "..."}`, `{"end": true}`, `{"index": N}`

## Browser Escalation (Last Resort)

Escalate to `google-workspace` browser skill only when:
- Margin or page layout changes
- Header/footer with page numbers
- Advanced table styling (cell backgrounds, merged cells, column widths)
- Custom fonts not available via API
- Pixel-level visual matching

Do NOT escalate for headings, bold/italic, lists, tables, images, spacing, or alignment — use native tools.
