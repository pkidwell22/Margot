# BROWSER-012: API-first Audits and Spreadsheet Updates

## Overview
Define an API-first workflow that pulls PageSpeed and GA4 metrics via APIs and then uses browser control to update a Google Sheet when needed.

## Priority
P1 - High

## Effort
3-4 hours

## Dependencies
- BROWSER-010
- BROWSER-011

---

## Requirements
1. Define a data contract for audit outputs:
   - PageSpeed: performance, LCP, CLS, TBT, FCP
   - GA4: sessions, users, conversions, revenue (as available)
2. Standardize a JSON payload used by the browser agent to write data into Sheets.
3. Provide a spreadsheet update flow that:
   - opens a known sheet
   - finds target cells or tables
   - inserts the audit data
4. Prefer API-first data extraction and use browser only for data entry or validation.
5. Define a stable verification method for sheet updates:
   - formula bar / name box readback
   - optional Sheets API read for confirmation when available

## Implementation Notes
1. Make the sheet update flow idempotent when possible.
2. Include a “dry-run” mode that outputs the cell mapping without changes.
3. Browser updates are a fallback path when Sheets API cannot be used.

## Success Criteria
1. Audit data can be collected via API and mapped to a sheet layout.
2. Browser agent can write the mapped data to Google Sheets reliably.
