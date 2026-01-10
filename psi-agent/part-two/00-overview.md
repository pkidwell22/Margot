# Scout Part Two — Production Hardening & Quality Improvements

## Overview

Part One established the core Scout workflow: GA4 → PSI → Sheets → Doc → Email. Part Two focuses on making this production-grade with reliable execution, actionable output, and historical context.

## Key Improvements

### Reliability
- **Checkpoint-based execution** — Resume from failure points instead of restarting
- **Pre-flight validation** — Verify all services before running
- **Retry logic** — Exponential backoff for API rate limits
- **Partial results handling** — Continue if some pages fail

### Quality
- **Rich task details** — Specific files, savings estimates, implementation hints
- **Spreadsheet enhancements** — Conditional formatting, hyperlinks, filters
- **Report improvements** — Visual scores, prioritized action lists
- **Historical tracking** — Month-over-month comparisons, trend detection

### Observability
- **Structured logging** — Consistent format with timing and context
- **Run history** — Track each execution with metadata
- **Failure alerts** — Separate notification when audits fail

## Architecture Changes

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           NEW: Pre-flight Validation                        │
│  Verify GA4 access → Test spreadsheet write → Verify folder access → URLs  │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  1. GA4 Query (checkpoint: ga4_complete)                                    │
│     Query last 30 days → Top pages by sessions (exclude cart/checkout)     │
│     NEW: Load historical data for comparison                                │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  2. PageSpeed Analysis (checkpoint: psi_complete)                           │
│     Run PSI on each page → Mobile + Desktop, all 4 categories              │
│     NEW: Retry with backoff, partial results on failure                    │
│     NEW: Extract rich details (files, savings, URLs)                       │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  3. Task Generation (checkpoint: tasks_complete)                            │
│     Map audits → Tasks → Dedupe across pages → Prioritize by score         │
│     NEW: Rich descriptions with files and savings                          │
│     NEW: Flag recurring vs new issues                                      │
│     NEW: Implementation hints for common issues                            │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  4. Google Sheets Update (checkpoint: sheets_complete)                      │
│     Create monthly tab → Populate tasks → Apply dropdowns/formatting       │
│     NEW: Conditional formatting (red/yellow/green by priority)             │
│     NEW: Hyperlinks to PSI audit sections                                  │
│     NEW: Summary row with totals                                           │
│     NEW: Auto-filter enabled                                               │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  5. Google Doc Report (checkpoint: doc_complete)                            │
│     Create professional report → Save to client folder                     │
│     NEW: Visual score indicators (color-coded)                             │
│     NEW: Month-over-month comparison table                                 │
│     NEW: Prioritized action list ("Focus on these 3 first")                │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  6. Email Summary (checkpoint: email_complete)                              │
│     Send email with report link + PDF attachment                           │
│     NEW: Trend indicators (↑↓ arrows for score changes)                    │
└────────────────────────────────────┬────────────────────────────────────────┘
                                     ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│  NEW: History Storage                                                       │
│     Store run metadata → Scores → Issues → For next month comparison       │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Ticket Breakdown

| Ticket | Title | Effort | Priority | Dependencies |
|--------|-------|--------|----------|--------------|
| 01 | Rich Task Details | 4h | Must Have | Part One complete |
| 02 | Checkpoint-Based Execution | 4h | Must Have | Part One complete |
| 03 | Pre-flight Validation | 2h | Must Have | None |
| 04 | Retry Logic & Partial Results | 2h | Must Have | 02 |
| 05 | Historical Data Tracking | 4h | Nice to Have | 01, 02 |
| 06 | Spreadsheet Enhancements | 3h | Nice to Have | Part One 04 |
| 07 | Report Quality Improvements | 3h | Nice to Have | 05 |
| 08 | Observability & Logging | 2h | Must Have | 02 |
| 09 | Dry-Run Mode & Testing | 2h | Must Have | All |

**Total Estimated Effort:** 26 hours

## Priority Tiers

### Must Have (14h)
These make Scout reliable and production-ready:
- 01: Rich Task Details — Core value proposition
- 02: Checkpoint-Based Execution — Resume from failures
- 03: Pre-flight Validation — Fail fast with clear errors
- 04: Retry Logic — Handle rate limits gracefully
- 08: Observability — Debug and monitor runs
- 09: Dry-Run Mode — Safe testing

### Nice to Have (12h)
These add significant value but can ship later:
- 05: Historical Tracking — Month-over-month trends
- 06: Spreadsheet Enhancements — Visual polish
- 07: Report Improvements — Professional presentation

## File Structure Changes

```
margot-backend/
├── app/
│   ├── services/
│   │   ├── scout_service.py         # UPDATE: Add checkpoints, rich details
│   │   ├── scout_history.py         # NEW: Historical data storage
│   │   ├── scout_validator.py       # NEW: Pre-flight validation
│   │   └── sheets_formatter.py      # UPDATE: Conditional formatting
│   └── routers/
│       └── scout.py                 # UPDATE: Add dry-run param
├── data/
│   └── scout/
│       └── history/
│           └── gate-depot.json      # Historical audit data
└── tests/
    └── test_scout_v2.py             # NEW: Part Two tests
```

## Success Criteria

### Reliability
- [ ] Failed runs can resume from last checkpoint
- [ ] Pre-flight catches auth/access issues before burning API calls
- [ ] PSI rate limits handled with automatic retry
- [ ] 9/10 page failures don't abort entire run

### Quality
- [ ] Tasks include specific files/resources causing issues
- [ ] Savings estimates shown in KB/MB or seconds
- [ ] Spreadsheet has visual priority indicators
- [ ] Reports show month-over-month trends (when history exists)

### Observability
- [ ] Each stage logs timing and results
- [ ] Run history stored for debugging
- [ ] Failed runs send alert email (not success email)

## Implementation Order

```
Week 1: Reliability Foundation
├── 02: Checkpoint-Based Execution
├── 03: Pre-flight Validation  
├── 04: Retry Logic & Partial Results
└── 08: Observability & Logging

Week 2: Quality & Polish
├── 01: Rich Task Details
├── 06: Spreadsheet Enhancements
└── 09: Dry-Run Mode & Testing

Week 3 (Optional): Historical Context
├── 05: Historical Data Tracking
└── 07: Report Quality Improvements
```
