# Scout — PageSpeed Insights Monthly Audit Agent

## Project Overview

**Scout** is a dedicated background subagent that automatically audits client websites monthly using PageSpeed Insights and GA4 data. It generates prioritized task lists, professional reports, and summary emails to identify development opportunities.

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│  1. GA4 Query                                                           │
│     Query last 30 days → Top pages by sessions (exclude cart/checkout) │
└────────────────────────────────┬────────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  2. PageSpeed Analysis                                                  │
│     Run PSI on each page → Mobile + Desktop, all 4 categories          │
└────────────────────────────────┬────────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  3. Task Generation                                                     │
│     Map audits → Tasks → Dedupe across pages → Prioritize by score     │
└────────────────────────────────┬────────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  4. Google Sheets Update                                                │
│     Create monthly tab → Populate tasks → Apply dropdowns/formatting   │
└────────────────────────────────┬────────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  5. Google Doc Report                                                   │
│     Create professional report → Save to client folder                 │
└────────────────────────────────┬────────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│  6. Email Summary                                                       │
│     Send email with report link + PDF attachment                       │
└─────────────────────────────────────────────────────────────────────────┘
```

## Target Resources (Gate Depot Test)

| Resource | ID | Notes |
|----------|-----|-------|
| Spreadsheet | `1QY1jpRyD0UypdjgHLM4ubwVVIk7s8OD0tmC9p89hrXk` | Task list output |
| Drive Folder | `12ucvIGXipEjExRzaUUjwtySRQBKoKFF0` | Report storage |
| Email Recipient | [REDACTED_EMAIL] | Summary email |
| OAuth Connection | Productivity (Mountain Meadow Systems) | All operations |
| GA4 Property | TBD | Need to look up Gate Depot property ID |

## Ticket Breakdown

| Ticket | Title | Effort | Dependencies |
|--------|-------|--------|--------------|
| 01 | Sheets Batch Update Tool | 3h | None |
| 02 | Gmail Attachments Support | 2h | None |
| 03 | Scout Service Core | 6h | None |
| 04 | Sheets Formatter Service | 4h | 01 |
| 05 | Google Doc Report Generation | 3h | None |
| 06 | Email with PDF Attachment | 2h | 02, 05 |
| 07 | API Endpoints & Router | 3h | 03, 04, 05, 06 |
| 08 | Testing & Gate Depot Dry Run | 3h | All |

**Total Estimated Effort:** 26 hours

## File Structure

```
margot-backend/
├── app/
│   ├── mcp/
│   │   └── tools/
│   │       ├── sheets_tools.py      # Add sheets_batch_update method
│   │       └── gmail_tools.py       # Add attachments support
│   ├── services/
│   │   ├── scout_service.py         # NEW: Main Scout service
│   │   └── sheets_formatter.py      # NEW: Formatting helper
│   └── routers/
│       └── scout.py                 # NEW: API endpoints
└── tests/
    ├── test_scout_service.py        # NEW: Unit tests
    └── integration/
        └── test_scout_integration.py # NEW: E2E tests
```

## Existing Infrastructure (No Changes Needed)

- ✅ `pagespeed_tools.py` — PageSpeed Insights API
- ✅ `drive_tools.py` — Upload file, export doc as PDF
- ✅ `email_formatter.py` — Markdown → HTML conversion
- ✅ Google Cloud MCP — GA4 `run_report` tool
- ✅ Multi-connection OAuth architecture

## Success Criteria

1. Scout runs monthly audit on Gate Depot
2. Creates properly formatted spreadsheet tab with dropdowns
3. Generates professional Google Doc report in client folder
4. Sends email with PDF attachment
5. All operations use existing OAuth connections
6. Graceful error handling for API failures
