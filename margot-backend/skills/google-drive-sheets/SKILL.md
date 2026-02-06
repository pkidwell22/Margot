---
name: google-drive-sheets
description: Navigate Google Drive and update Google Sheets cells reliably
agent_types:
  - browser
  - coordinator
triggers:
  - google drive
  - drive spreadsheet
  - update sheet
  - update spreadsheet
  - google drive sheets skill
  - google-drive-sheets
  - write to sheet
  - update google sheets
  - edit sheet
  - edit spreadsheet
  - google drive spreedsheet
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

For PageSpeed workflows, run a hybrid sequence:
1. Use Firecrawl MCP to discover the best candidate URLs for analysis.
2. Run PageSpeed MCP analysis on those URLs.
3. Update the target spreadsheet via browser actions.

For the Gate Depot Reports layout, write one optimization task per row using columns:
`Approval`, `Status`, `Priority`, `Est. Hours`, `Task name`, `Owner`, `Comment`.

## Workflow

### 1. Discover Candidate URLs (Firecrawl MCP)
- Use `web_search` to find high-value URLs for the target site (homepage, key category/service pages, high-intent landing pages, and top blog/resource pages if relevant).
- Use `web_fetch` to confirm each URL is real, indexable, and worth auditing.
- Prefer canonical, public URLs. Skip login-gated, duplicate, thin, or redirect-only pages.
- Build a shortlist of the best pages to audit (typically 5-10 URLs unless user asked for a different count).

### 2. Run PageSpeed Analysis (Google API via MCP)
- Run `pagespeed_compare_mobile_desktop` for each shortlisted URL.
- If compare fails or is incomplete, run `pagespeed_run_analysis` for both `mobile` and `desktop`.
- Capture at minimum: URL, mobile score, desktop score, LCP, CLS, and top opportunities/diagnostics.
- This step is API-first. Do not use the PageSpeed web UI unless explicitly requested.

### 2.5 Persist Analysis Context (Temporary File)
- Write the normalized analysis payload to a temp file (example: `/tmp/margot_pagespeed_<run_id>.json`).
- Use this file as the source of truth while writing spreadsheet rows to avoid context loss.
- If needed mid-run, reload from the same temp file rather than recomputing or guessing values.

### 2.6 Normalize Insights Into Sheet Tasks
- Convert PageSpeed output into `tasks[]` objects with fields:
  `approval`, `status`, `priority`, `est_hours`, `task_name`, `owner`, `comment`.
- Default workflow values unless user specifies otherwise:
  - `approval`: `Not Approved`
  - `status`: `Not Started`
  - `owner`: `Web Team`
- Priority rules:
  - `High`: mobile score < 50, or LCP > 4.0s, or CLS > 0.25
  - `Medium`: mobile score 50-79, or LCP 2.5-4.0s, or CLS 0.10-0.25
  - `Low`: all better than medium thresholds
- Est. hours defaults by priority:
  - `High`: `8.00`
  - `Medium`: `4.00`
  - `Low`: `2.00`
- `task_name` should be concrete and page-specific (example: `Reduce unused JS on /products/roll-up-doors`).
- `comment` should include short evidence + action (example: `Mobile LCP 5.1s, CLS 0.29. Prioritize image compression and render-blocking JS cleanup.`).

### 3. Open Drive + Target Sheet (Browser)
- If invoked from coordinator chat context, hand off the sheet-write phase to Browser Control.
- Navigate to `https://drive.google.com/drive/my-drive`.
- If login is required, stop and request user login.
- Use the Drive search box (`Search in Drive`).
- Type the spreadsheet name and open the result (prefer items labeled "Google Sheets").
- Select the requested tab before writing values.

### 4. Update Sheet Rows (Browser)
**Preferred approach (reliable):**
1. Focus the **Name box** (top left above grid).
2. Type the target cell reference (example: `B2`) and press Enter.
3. Type/paste the value from PageSpeed results.
4. Verify by reading the **Formula bar** (must reflect the value).
5. Repeat row by row for all audited URLs.

### 4.5 Gate Depot Reports Column Mapping
- Row 1 is headers; start writing at row 2 or first row where `Task name` is empty.
- Write fields to columns:
  - `A` = `Approval`
  - `B` = `Status`
  - `C` = `Priority`
  - `D` = `Est. Hours`
  - `E` = `Task name`
  - `F` = `Owner`
  - `G` = `Comment`
- Leave column `H` (`@`) unchanged unless explicitly requested.
- Do not overwrite existing rows that already have approved/in-progress work unless explicitly requested.

### 5. Verify + Report
- Look for "Saved to Drive" toast or verify value in formula bar.
- Summarize which URLs were audited and confirm sheet updates were completed.

## Guardrails
- If a sharing/access prompt appears, stop and report it.
- Do not change multiple sheets unless explicitly requested.
- Do not invent URLs or metrics; only write values returned from Firecrawl/PageSpeed runs.
- Do not overwrite formula columns unless the user explicitly asks.
- Keep writes scoped to the selected tab (for this workflow, typically `{{sheet_tab}}`).

## Common Failures
- **Login required:** stop and request user login.
- **Virtualized grid:** use name box + formula bar instead of clicking grid cells.

## Deterministic Flows (Recorded)
```json
{
  "google_choose_account": {
    "scope": "page",
    "order": 1,
    "anchors": [
      "Choose an account",
      "{{google_account_email}}"
    ],
    "steps": [
      {
        "action": "click",
        "selector": {
          "role": "button",
          "text": "{{google_account_email}}",
          "ariaLabel": "{{google_account_email}}",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      }
    ]
  },
  "sheets_open_file": {
    "scope": "page",
    "order": 2,
    "anchors": [
      "My Drive",
      "{{sheet_name}}"
    ],
    "steps": [
      {
        "action": "click",
        "selector": {
          "role": "button",
          "text": "My Drive",
          "ariaLabel": "My Drive",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      },
      {
        "action": "click",
        "selector": {
          "role": "a",
          "text": "{{sheet_name}}",
          "ariaLabel": "{{sheet_name}}",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      }
    ]
  },
  "sheets_select_tab": {
    "scope": "page",
    "order": 3,
    "anchors": [
      "{{sheet_tab}}"
    ],
    "steps": [
      {
        "action": "click",
        "selector": {
          "role": "button",
          "text": "{{sheet_tab}}",
          "ariaLabel": "{{sheet_tab}}",
          "title": "",
          "dataControlName": "",
          "dataTest": ""
        }
      }
    ]
  }
}
```
