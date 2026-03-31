---
name: google-drive-sheets
description: Run PageSpeed and update Google Sheets deterministically via Google APIs
agent_types:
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
  - gcloud_pagespeed_compare_mobile_desktop
  - gcloud_pagespeed_run_analysis
  - gcloud_drive_search_files
  - gcloud_sheets_update_values
  - gcloud_sheets_get_values
  - write_file
  - read_file
max_context_tokens: 1400
tags:
  - google-drive
  - sheets
  - spreadsheets
success_criteria: Target sheet range updated and verified via Sheets API readback
slash_commands:
  - google-drive-sheets

---

# Skill: Google Drive + Sheets Update

## Overview
Use Google APIs end-to-end (no browser dependency) to run PageSpeed analysis, normalize results, write to Google Sheets, and verify via Sheets API readback.

For PageSpeed workflows, run a hybrid sequence:
1. Use Firecrawl MCP to discover the best candidate URLs for analysis.
2. Run PageSpeed MCP analysis on those URLs.
3. Update the target spreadsheet via Drive + Sheets APIs.

For the Gate Depot Reports layout, write one optimization task per row using columns:
`Approval`, `Status`, `Priority`, `Est. Hours`, `Task name`, `Owner`, `Comment`.

## Workflow

### 0. Preflight (Connection + Target Sanity)
- Confirm Google Cloud connection is active before any write path.
- Resolve exact spreadsheet ID first, then enumerate tabs and confirm target tab exists.
- Fail early with a precise reason if auth/scope/access is missing.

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

### 3. Resolve Target Sheet (API)
- Use `gcloud_drive_search_files` to find the spreadsheet by exact name and spreadsheet mime type.
- Select the first exact spreadsheet match and capture `spreadsheet_id`.
- Build tab-scoped A1 range with proper quoting: `'{{sheet_tab}}'!A2:G6`.
- Use bounded A1 ranges for reads/writes (avoid unbounded patterns like `A:Z` when large sheets are possible).

### 4. Update Sheet Rows (API)
- Use `gcloud_sheets_update_values` with range `'{{sheet_tab}}'!A2:G6` and 5x7 rows.
- Use `RAW` input mode to preserve numeric values from normalized payload.
- Immediately call `gcloud_sheets_get_values` on the same range and confirm returned rows match expected values.
- Ensure all write payloads are 2D arrays (list of rows), including single-row updates.
- For append-style updates, verify the returned updated range (placement), not just row count.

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
- Verify all 5 rows round-trip from `gcloud_sheets_get_values` exactly match written payload.
- Report completion with explicit sheet name, tab, range, row count, and output JSON path.

## Guardrails
- If a sharing/access prompt appears, stop and report it.
- Do not change multiple sheets unless explicitly requested.
- Do not invent URLs or metrics; only write values returned from Firecrawl/PageSpeed runs.
- Do not overwrite formula columns unless the user explicitly asks.
- Keep writes scoped to the selected tab (for this workflow, typically `{{sheet_tab}}`).
- Sheet/tab names containing spaces must be single-quoted in A1 notation.
- Prefer batch read/write operations when handling multiple ranges in the same run.
- Use `RAW` for deterministic numeric ingestion unless prompt explicitly requires `USER_ENTERED` parsing.

## Rate Limits and Retry Policy
- Assume strict Sheets API quotas and avoid unnecessary read/write loops.
- Batch operations where possible to reduce request count.
- On transient quota or timeout failures, retry with short backoff and continue from the persisted temp artifact.
- Never mark run successful if retry path did not complete full readback verification.

## Common Failures
- **No spreadsheet match:** Drive search returned no spreadsheet with the requested name.
- **Write/read mismatch:** Sheets readback values differ from expected payload.
- **API permission issue:** Connection lacks required Drive/Sheets scopes.

## Completion Contract
- Final response must include: spreadsheet name/id, tab, target range(s), analyzed URL count, rows written, verification result, and artifact JSON path.
- If any required URL is missing analysis or writeback verification, return failure with exact mismatch details.

## Deterministic Flows (Deprecated)
Browser-recorded deterministic flows are no longer required for this skill. Use API-only writeback and readback verification.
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
