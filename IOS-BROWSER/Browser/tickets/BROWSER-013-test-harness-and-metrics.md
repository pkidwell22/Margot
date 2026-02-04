# BROWSER-013: Test Harness and Reliability Metrics

## Overview
Build a lightweight test harness to replay tasks, capture traces, and compute reliability metrics across skills and models.

## Priority
P2 - Medium

## Effort
~3 hours

## Dependencies
- BROWSER-006
- BROWSER-012

---

## Requirements
1. Create a small suite of deterministic test tasks:
   - LinkedIn job search
   - Google Drive spreadsheet update
   - PageSpeed to Sheets workflow
2. Capture success rate, average steps, and common failure reasons.
3. Output a single report file per test run.
4. Define test realism constraints:
   - LinkedIn/Drive require dedicated test accounts
   - Headless mode is best-effort and may fail due to anti-bot
   - Provide a fixture mode with mock pages when live tests are blocked

## Implementation Notes
1. Tests should be runnable in headless mode when possible.
2. Ensure no destructive or irreversible actions are performed during tests.
3. Include a non-headless “manual approval” mode for gated actions.

## Success Criteria
1. A test run produces a report with at least three metrics.
2. Failures are traceable to specific steps and reasons.
