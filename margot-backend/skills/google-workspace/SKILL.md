---
name: google-workspace
description: Google Docs, Sheets, Drive, and Slides web UI automation
homepage: https://docs.google.com
primary_env:
requires:
  env: []
  bins: []
  any_bins: []
  os: []
  connections: []
install: []
agent_types: [browser]
triggers:
  - open google doc
  - edit google sheet
  - google drive
  - create spreadsheet
  - google slides
  - open document
  - edit spreadsheet
domains:
  - docs.google.com
  - sheets.google.com
  - drive.google.com
  - slides.google.com
url_patterns:
  - /document/d/**
  - /spreadsheets/d/**
  - /presentation/d/**
  - /drive/**
tags:
  - google
  - docs
  - sheets
  - drive
  - productivity
max_context_tokens: 1500
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_press_key
  - browser_snapshot
  - browser_select_option
force_inject: false
available_only: false
slash_commands:
  - google-workspace

---

# Google Workspace Web Automation

> **For API-native text editing** (Docs, Slides, Sheets content changes, Drive attachments), prefer the `google-workspace-api` skill or `/gdocs` / `/gslides` / `/gsheets-semantic` commands. **For professional formatting workflows** (structure normalization, templates, markdown publishing), prefer the `google-docs-formatting` skill (`/gdf`). This browser skill is for **visual formatting, layout, and UI-only tasks** that neither the API tools nor the formatting skill can handle — use it only after `google-docs-formatting` determines browser escalation is needed.

## Google Docs

For creating a new Google Doc from generated text or a chat summary, do not use this browser skill as the default path. Prefer the API-native `google-workspace-api` skill and `docs_create_document`, then return here only if visual formatting or layout changes are needed.

**Navigation**: Direct URL format is `https://docs.google.com/document/d/{DOC_ID}/edit`

**Editing**:
- The document body is a contenteditable area. Click into it to place the cursor.
- Type with `browser_type` — text inserts at cursor position.
- Use keyboard shortcuts for formatting: Ctrl+B (bold), Ctrl+I (italic), Ctrl+U (underline).
- Select text with Shift+Arrow keys or Ctrl+Shift+End for select-to-end.

**Menu interaction**:
- Top menu bar: File, Edit, View, Insert, Format, Tools, Extensions, Help
- Click menu name, then click submenu item
- Some items have keyboard shortcuts shown in the menu

**Common gotchas**:
- Google Docs uses a custom rendering layer — standard DOM selectors may not target text directly
- The toolbar buttons use aria-labels: look for `aria-label="Bold"`, `aria-label="Italic"`, etc.
- "Suggesting" vs "Editing" mode: check the mode selector in the toolbar (pencil icon dropdown)

## Google Sheets

**Navigation**: `https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit`

**Cell interaction**:
- Click a cell to select it, then type to enter data
- Press Tab to move right, Enter to move down
- Use the Name Box (top-left, shows "A1") to jump to a specific cell — click it and type the cell reference
- Formula bar is above the grid — click it to edit the active cell's formula

**Common patterns**:
- To enter data in sequence: click first cell, type value, press Tab or Enter, type next value
- For formulas: type `=` followed by the formula (e.g., `=SUM(A1:A10)`)
- Sheet tabs at bottom: click to switch sheets, right-click for rename/delete options

**Gotchas**:
- Sheets has heavy keyboard shortcut handling — some keys trigger unexpected navigation
- Loading large sheets can be slow; wait for the grid to render before interacting
- Filter views and frozen rows/columns may affect cell selection
- Conditional formatting and data validation rules won't be visible in the accessibility tree

## Google Drive

**Navigation**: `https://drive.google.com/drive/my-drive`

**File operations**:
- Files/folders appear as list items or grid items depending on view mode
- Right-click (or use the three-dot menu) on items for context menu: Open, Share, Download, Rename, etc.
- "New" button (top-left, blue) creates new documents, folders, or uploads files
- Search bar at top for finding files by name

**Gotchas**:
- Drive uses virtual scrolling for large file lists — not all items are in the DOM at once
- Drag-and-drop operations are unreliable in automation — use menu actions instead
- Share dialogs have complex permission selectors
- File previews open in a modal overlay

## Tips

- Always wait for the loading spinner to disappear before interacting
- Google Workspace pages often show a "Reconnecting" banner during network issues — wait for it to clear
- Use keyboard shortcuts wherever possible — they're more reliable than clicking toolbar buttons
- If the page seems unresponsive, try clicking on the document area first to ensure focus
