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
  - gcloud_docs_create_document
  - gcloud_docs_get_document_structure
  - gcloud_docs_replace_text
  - gcloud_docs_edit_block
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

## Google Docs — Create, Read, Replace, Anchored Edit

### Workflow: Create a Google Doc from chat/report text
1. **Create native doc**: `docs_create_document(title, content, parent_folder_id)`
2. **Verify/read structure**: `docs_get_document_structure(document_id)`
3. **Refine if needed**: `docs_edit_block(...)` or `docs_replace_text(...)`

Use `docs_create_document` instead of Drive upload-convert when turning generated text into a Google Doc.

### Workflow: Edit a paragraph in a Google Doc
1. **Read structure**: `docs_get_document_structure(document_id)` — returns blocks with `block_index`, `text`, `start_index`, `end_index`
2. **Identify target**: Find the block by `block_index` or text content
3. **Edit with safety**: `docs_edit_block(document_id, anchor, expected_text, new_text)` — fails if content changed since read
4. **Verify**: `docs_get_document_structure(document_id)` — confirm the edit landed

### Anchor types
- `{"block_index": 0}` — direct ordinal from step 1
- `{"contains_text": "Executive Summary"}` — text search (must match exactly one block)

### Constraints
- `expected_text` must match current block content exactly (prevents stale edits)
- Table cells are read-only in `edit_block` — use `docs_replace_text` for table changes
- For simple global substitutions, use `docs_replace_text(document_id, old_text, new_text)`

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

## When to use browser automation instead

This skill covers **text content** operations. For these tasks, use the `/google-workspace` browser skill instead:
- Visual formatting (bold, italic, font size, colors)
- Layout changes (margins, indentation, spacing)
- Slide transitions, animations, or visual design
- Chart creation or editing
- Any operation that requires interacting with the Google Workspace UI directly
