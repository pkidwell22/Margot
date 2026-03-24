---
name: google-workspace-api
description: Google Docs, Sheets, Slides, and Drive editing via native APIs — read structure, anchored edits, semantic lookups, Drive-native attachments
agent_types:
  - coordinator
triggers:
  - edit google doc
  - update google doc
  - change text in doc
  - edit google slides
  - update slides presentation
  - change slide text
  - find row in sheet
  - update cell by name
  - update row by lookup
  - attach drive file
  - attach from drive
  - email drive file
  - google workspace api
domains:
  - docs.google.com
  - sheets.google.com
  - slides.google.com
  - drive.google.com
url_patterns:
  - /document/d/**
  - /spreadsheets/d/**
  - /presentation/d/**
tags:
  - google
  - docs
  - sheets
  - slides
  - drive
  - gmail
  - api
  - workspace
max_context_tokens: 2000
allowed_tools:
  - gcloud_docs_compose_report
  - gcloud_docs_create_document
  - gcloud_docs_get_document_structure
  - gcloud_docs_qa_check
  - gcloud_docs_replace_text
  - gcloud_docs_edit_block
  - gcloud_docs_append_to_section
  - gcloud_docs_insert_section_after_heading
  - gcloud_docs_replace_section_by_heading
  - gcloud_slides_get_presentation_structure
  - gcloud_slides_replace_text
  - gcloud_slides_edit_shape_text
  - gcloud_sheets_find_rows
  - gcloud_sheets_update_cell_by_lookup
  - gcloud_sheets_update_row_by_lookup
  - gcloud_drive_search_files
  - gcloud_drive_read_file_content
  - gcloud_gmail_send_message
  - gcloud_gmail_create_draft
force_inject: false
available_only: false
slash_commands:
  - google-workspace-api
  - gdocs
  - gslides
  - gsheets-semantic
---

# Google Workspace API-Native Operations

Use these API tools instead of browser automation for text content editing in Google Docs, Slides, and Sheets. Browser automation remains the correct choice for visual formatting, layout, or UI-only tasks.

All Workspace tools (Docs, Slides, Sheets, Drive, Gmail, Calendar) automatically route to the **productivity account**. Connection selection is automatic — do not specify connection_id for standard calls.

## Google Docs — Create, Read, Update, Verify

### Workflow: Compose a structured report (preferred)
1. **Compose**: `docs_compose_report(title, sections, subtitle?)` — creates a polished report with native headings, tables, metrics, bullets, action plans. QA runs automatically.
2. **Check result**: `qa_passed` in the response indicates document quality.
3. **Optional read-back**: `docs_get_document_structure(document_id)` if needed.

`docs_compose_report` is preferred for structured reports. Use it when you can organize content into typed sections (text, table, metrics, bullets, action_plan).

### Workflow: Create a Google Doc from markdown/raw text (fallback)
1. **Create**: `docs_create_document(title, content, parent_folder_id)`
2. **Format**: `docs_format_markdown(document_id)` — converts markdown to native formatting
3. **Verify**: `docs_qa_check(document_id)` — quality verification
4. **Read-back**: `docs_get_document_structure(document_id)`

Use this path only when content is pre-formatted markdown that cannot be restructured into typed sections. For formatting, polish, or template workflows, prefer the `google-docs-formatting` skill (`/gdf`).

### Workflow: Update an existing report section
1. **Read structure**: `docs_get_document_structure(document_id)` — returns blocks + `sections` summary
2. **Prefer section-level tools**:
   - `docs_append_to_section` for additive updates (preserves existing content)
   - `docs_replace_section_by_heading` to rewrite an existing section
   - `docs_insert_section_after_heading` to add a new section
3. **Verify**: `docs_qa_check(document_id)` — quality verification
4. **Read-back**: `docs_get_document_structure(document_id)` if needed

Prefer section-level tools over low-level `docs_edit_block` for report updates.

### Workflow: Edit a single paragraph
1. **Read structure**: `docs_get_document_structure(document_id)`
2. **Edit**: `docs_edit_block(document_id, anchor, expected_text, new_text)`
3. **Verify**: `docs_get_document_structure(document_id)`

Use `docs_edit_block` only for single-block precision edits, not for report-level updates.

### Anchor types
- `{"block_index": 0}` — direct ordinal from step 1
- `{"contains_text": "Executive Summary"}` — text search (must match exactly one block)

### Constraints
- `expected_text` must match current block content exactly (prevents stale edits)
- Table cells are read-only in `edit_block` — use `docs_replace_text` for table changes
- For simple global substitutions, use `docs_replace_text(document_id, old_text, new_text)`

### Workflow: Insert a table into a Google Doc
1. **Read structure**: `docs_get_document_structure(document_id)`
2. **Insert table**: `docs_insert_table(document_id, insert_at={after_block: N}, rows=3, columns=4)`
3. **Populate cells**: `docs_update_table_cells(document_id, table_index=0, cells=[{row:0, column:0, text:"Header"}, ...])`
4. **Verify**: `docs_get_document_structure(document_id)` — confirm table_cell blocks with correct data

### Workflow: Insert an image into a Google Doc
1. **Read structure**: `docs_get_document_structure(document_id)`
2. **Insert image**: `docs_insert_image(document_id, insert_at={after_heading: "Results"}, image_url="https://...", width=400)`
3. **Verify**: `docs_get_document_structure(document_id)`

## Google Slides — Read, Replace, Anchored Shape Edit

### Workflow: Change text on a slide
1. **Read structure**: `slides_get_presentation_structure(presentation_id)` — returns slides with shapes (`object_id`, `placeholder_type`, `text`)
2. **Identify target**: Use `object_id` (preferred) or `placeholder_type` (TITLE, SUBTITLE, BODY)
3. **Edit with safety**: `slides_edit_shape_text(presentation_id, anchor, expected_text, new_text)`
4. **Verify**: `slides_get_presentation_structure(presentation_id)`

### Anchor types
- `{"slide_id": "g123", "object_id": "g456"}` — direct ID lookup (preferred)
- `{"slide_id": "g123", "placeholder_type": "TITLE"}` — placeholder match (fallback)

## Google Sheets — Semantic Row Lookup and Update

### Workflow: Update a cell by column name
1. **Find the row**: `sheets_find_rows(spreadsheet_id, sheet_name, filters={"Task": "Fix LCP"})` — returns matching rows with row numbers
2. **Update the cell**: `sheets_update_cell_by_lookup(spreadsheet_id, sheet_name, row_match={"Task": "Fix LCP"}, column_name="Status", new_value="Done")`
3. **Verify**: `sheets_get_values(spreadsheet_id, range)` — read back the updated cell

### Key behaviors
- Header matching is case-insensitive ("status" matches "Status")
- Updates fail if 0 or 2+ rows match — narrow your filter
- Use `sheets_update_row_by_lookup` to update multiple columns at once
- Raw A1-range tools (`sheets_update_values`, etc.) remain available for direct cell access

## Gmail — Drive-Native Attachments

### Attach a Drive file to an email
```
gmail_send_message(
  to=["user@example.com"],
  subject="Q1 Report",
  body="Report attached.",
  attachments=[{"drive_file_id": "1abc...", "export_format": "pdf"}]
)
```

### Export defaults
- Google Docs → PDF
- Google Sheets → XLSX
- Google Slides → PDF
- Regular files → downloaded directly

Override with `export_format`: pdf, docx, xlsx, csv, pptx, txt, html.

Both `gmail_send_message` and `gmail_create_draft` support Drive attachments.

## When to use other skills instead

**For formatting, polish, or template workflows**, prefer the `google-docs-formatting` skill (`/gdf`). It guides professional document formatting, template population, markdown-to-doc publishing, and escalation decisions.

**For visual/UI-only tasks**, use the `/google-workspace` browser skill:
- Visual formatting (bold, italic, font size, colors)
- Layout changes (margins, indentation, spacing)
- Slide transitions, animations, or visual design
- Chart creation or editing
- Any operation that requires interacting with the Google Workspace UI directly
