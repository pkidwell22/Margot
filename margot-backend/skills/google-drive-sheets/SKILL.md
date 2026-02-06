---
name: google-drive-sheets
description: Navigate Google Drive and update Google Sheets cells reliably
agent_types: [browser]
triggers:
  - google drive
  - drive spreadsheet
  - update sheet
  - update spreadsheet
  - write to sheet
  - update google sheets
  - edit sheet
  - edit spreadsheet
  - open spreadsheet
  - select sheet tab
  - google sheets
domains:
  - drive.google.com
  - docs.google.com
  - accounts.google.com
url_patterns:
  - /drive/*
  - /spreadsheets/*
  - /spreadsheets/d/*
allowed_tools:
  - browser_click
  - browser_type
  - browser_scroll
  - browser_navigate
  - browser_snapshot
  - browser_press_key
  - browser_select_option
max_context_tokens: 1400
tags:
  - google-drive
  - sheets
  - spreadsheets
success_criteria: Sheet cell updated and verified via formula bar
browser:
  start_url: https://drive.google.com/drive/my-drive
  selectors:
    drive_search_box:
      role: textbox
      name_hint: "Search in Drive"
    drive_file_result:
      role: link
      name_hint: "Sheets"
    sheets_grid:
      role: grid
    name_box:
      role: textbox
      name_hint: "Name box"
    formula_bar:
      role: textbox
      name_hint: "Formula bar"
    sheet_tab:
      role: tab
  success_markers:
    - "Saved to Drive"
  failure_markers:
    - "Sign in"
    - "Request access"
  guardrails:
    - "Stop if login wall appears"
    - "Avoid destructive changes unless explicitly requested"
  churn_strategy:
    - "Use name box to target cells instead of clicking grid if virtualization hides rows"
    - "Verify updates by reading formula bar"
  login_handling:
    required: true
    action: "Stop and request user login"
---

# Skill: Google Drive + Sheets Update

## Overview
Navigate Google Drive to open a spreadsheet, then update one or more cells with verification via name box and formula bar.

## Workflow

### 1. Open Drive
- Navigate to `https://drive.google.com/drive/my-drive`
- If login is required, stop and request user login.

### 2. Find Spreadsheet
- Use the Drive search box (`Search in Drive`).
- Type the spreadsheet name and press Enter.
- Open the result (prefer items labeled "Google Sheets").

### 3. Update a Cell
**Preferred approach (reliable):**
1. Focus the **Name box** (top left above grid).
2. Type the cell reference (e.g., `B2`) and press Enter.
3. Paste or type the new value.
4. Verify by reading the **Formula bar** (must reflect the value).

### 4. Verify
- Look for "Saved to Drive" toast or verify value in formula bar.

## Guardrails
- If a sharing/access prompt appears, stop and report it.
- Do not change multiple sheets unless explicitly requested.

## Common Failures
- **Login required:** stop and request user login.
- **Virtualized grid:** use name box + formula bar instead of clicking grid cells.

## Deterministic Flows (Recorded)
```json
{
  "google_choose_account": {
    "scope": "page",
    "order": 1,
    "anchors": ["Choose an account", "{{google_account_email}}"],
    "steps": []
  },
  "sheets_open_file": {
    "scope": "page",
    "order": 2,
    "anchors": ["Google Sheets", "Recent spreadsheets", "{{sheet_name}}"],
    "steps": []
  },
  "sheets_select_tab": {
    "scope": "page",
    "order": 3,
    "anchors": ["{{sheet_tab}}"],
    "steps": []
  }
}
```
