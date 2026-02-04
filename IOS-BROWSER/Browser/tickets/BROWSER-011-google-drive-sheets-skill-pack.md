# BROWSER-011: Google Drive and Sheets Skill Pack

## Overview
Create a skill pack for navigating Google Drive, opening a spreadsheet, and writing data to cells.

## Priority
P1 - High

## Effort
3-4 hours

## Dependencies
- BROWSER-009

---

## Requirements
1. Drive navigation flow:
   - Open Drive home
   - Use search to locate a spreadsheet
   - Open the file
2. Sheets editing flow:
   - Select sheet tab
   - Select target cell or range
   - Paste data and verify changes
3. Provide selectors and success rules for:
   - File opened
   - Sheet grid loaded
   - Cell update confirmed
4. Define a reliable verification method:
   - Use the name box or formula bar to confirm the active cell value
   - Avoid relying on grid cell visibility due to virtualization
5. Prefer Sheets API when available; browser updates are a fallback path.

## Implementation Notes
1. Prefer keyboard shortcuts for cell edits and paste to reduce UI flakiness.
2. Include guardrails for Drive login prompts.
3. Document a safe “copy and verify” loop using the formula bar or name box.

## Success Criteria
1. Skill can open a spreadsheet and update a cell deterministically.
2. Skill can confirm the data landed in the target cell.
