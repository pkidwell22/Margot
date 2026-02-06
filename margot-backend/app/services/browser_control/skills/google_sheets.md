# Skill: Google Sheets Navigation

## Overview

Deterministic recorded flows for navigating Google Sheets: selecting a Google account, opening a spreadsheet by name, and switching to a specific tab. Each flow uses page-level anchors and placeholder tokens resolved at runtime.

---

## Site Knowledge

### URLs
- Account chooser: `https://accounts.google.com/AccountChooser`
- Sheets home: `https://docs.google.com/spreadsheets/`
- Direct sheet: `https://docs.google.com/spreadsheets/d/{id}/edit`

### Authentication
- Requires an active Google session
- If "Choose an account" appears, run `google_choose_account` flow first
- If "Sign in" appears without account list, the user must authenticate manually

### Key UI Elements
| Element | How to Find |
|---------|-------------|
| Account list | `list` of account entries on accounts.google.com |
| Sheets search box | `textbox` with "Search" placeholder on Sheets home |
| Sheet tab bar | Row of `tab` elements at bottom of spreadsheet |
| Active tab | Tab with `aria-selected="true"` |

---

## Flows

### `google_choose_account`
Select a Google account from the account chooser page.

- **Anchors**: "Choose an account", `{{google_account_email}}`
- **Placeholder**: `{{google_account_email}}` — the email address to select
- **Trigger**: Account chooser page detected

### `sheets_open_file`
Open a spreadsheet from the Google Sheets landing page.

- **Anchors**: "Google Sheets", "Recent spreadsheets", `{{sheet_name}}`
- **Placeholder**: `{{sheet_name}}` — the spreadsheet name to search for and open
- **Trigger**: Sheets home/landing page detected

### `sheets_select_tab`
Switch to a named tab within an open spreadsheet.

- **Anchors**: `{{sheet_tab}}`
- **Placeholder**: `{{sheet_tab}}` — the tab name to click
- **Trigger**: Spreadsheet is open and tab bar is visible

---

## Placeholder Defaults

| Placeholder | Default Value | Notes |
|-------------|---------------|-------|
| `{{google_account_email}}` | `[REDACTED_EMAIL]` | Primary Google account |
| `{{sheet_name}}` | `Gate Depot Reports` | Target spreadsheet |
| `{{sheet_tab}}` | `February 2026` | Current month tab |

---

## Dependencies

Runtime execution of these flows requires tickets not yet implemented:

- **BROWSER-018**: Generalize recorded-flow gating in `ralph_loop.py` for page-level, non-LinkedIn flows
- **BROWSER-019**: Implement placeholder resolution for `{{google_account_email}}`, `{{sheet_name}}`, `{{sheet_tab}}`
- **BROWSER-020**: Implement flow chaining to run account → sheet → tab in sequence

Until those are complete, the flows below serve as structural stubs whose `steps` arrays will be populated via Teach Margot recording sessions.

---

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
