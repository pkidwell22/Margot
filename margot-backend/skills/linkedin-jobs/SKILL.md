---
name: linkedin-jobs
description: Navigate and search LinkedIn job listings with filters
agent_types: [browser]
triggers:
  - search for jobs
  - find jobs
  - linkedin jobs
  - job search
  - look for jobs
  - search linkedin
domains:
  - linkedin.com
  - www.linkedin.com
url_patterns:
  - /jobs/*
  - /jobs/search/*
allowed_tools:
  - browser_click
  - browser_type
  - browser_scroll
  - browser_navigate
  - browser_snapshot
  - visual_click
max_context_tokens: 1200
tags:
  - job-search
  - navigation
  - linkedin
success_criteria: Search results visible with job listings
browser:
  start_url: https://www.linkedin.com/jobs/
  selectors:
    search_box:
      role: textbox
      name_hint: "Search by title"
      variants:
        - "Search by title, skill, or company"
        - "Describe the job you want"
    location_box:
      role: textbox
      name_hint: "Location"
    search_button:
      role: button
      variants:
        - "Search"
        - "Search jobs"
    results_list:
      role: list
      name_hint: "jobs"
  success_markers:
    - "jobs"
    - "results"
  failure_markers:
    - "No results"
  guardrails:
    - "Stop if login wall appears"
    - "Avoid applying filters unless explicitly requested"
  churn_strategy:
    - "Press Enter in search box before clicking Search"
    - "If button not found, try Tab then Enter"
  login_handling:
    required: true
    action: "Stop and request user login"
slash_commands:
  - linkedin-jobs

---

# Skill: LinkedIn Job Search

## Overview
This skill provides detailed knowledge for searching jobs on LinkedIn and navigating job listings.

---

## Site Knowledge

### URLs
- Jobs home: https://www.linkedin.com/jobs/
- Direct search: https://www.linkedin.com/jobs/search/?keywords={query}

### Authentication
- Must be logged into LinkedIn
- If you see "Sign in" or login form, the user needs to authenticate first

---

## Search Flow

### Step 1: Navigate
Go directly to `https://www.linkedin.com/jobs/` - this skips the homepage.

### Step 2: Enter Search Query
- Look for textbox with placeholder like "Search by title, skill, or company"
- May also say "Describe the job you want"
- Type the job keywords

### Step 3: Submit Search
**CRITICAL**: Try these methods IN ORDER:
1. **First**: Press Enter key after typing (usually works)
2. **If Enter fails**: Click the Search button (magnifying glass icon)
3. **If click fails**: Tab to button, then press Enter

The search is successful when:
- URL changes to include "keywords=" parameter
- Job results appear in the list

### Step 4: Verify Results
- Wait for results to load
- Look for job cards or "X jobs" count
- Results appear in a scrollable list

---

## Applying Filters (SKIP BY DEFAULT)

**IMPORTANT**: Filters are OPTIONAL and often cause issues. SKIP filter steps unless explicitly requested.

```
DO NOT plan filter steps unless user specifically asks for:
- "only remote jobs"
- "filter by Easy Apply"
- "jobs posted this week"

If search returns results, proceed directly to job selection.
Filtering can be done manually by user if needed.
```

If filters ARE explicitly requested:

| Filter | How to Apply |
|--------|--------------|
| Easy Apply | Look for toggle/checkbox labeled "Easy Apply", click to enable |
| Location | Enter location in location input field, select from dropdown |
| Date Posted | Click "Date posted" button, select timeframe |
| Experience Level | Click "Experience level", check appropriate boxes |
| Remote | Click "Remote" filter toggle if available |

**If filter step fails**: Skip it and continue to job selection. Filters are not required.

---

## Common Issues & Solutions

### Search Button Not Working
- Don't rely on Enter key
- Find and click the actual Search button
- May be icon-only (magnifying glass)

### Login Wall
- If redirected to login, the user isn't authenticated
- Cannot proceed without login
- Report that login is required

### No Results
- Try broadening the search query
- Remove location filters
- Check for typos in keywords

---

## Element Reference Hints

Common element patterns on LinkedIn Jobs:

- Search input: `textbox` with "Search" or "Describe" in name
- Search button: `button` with "Search" text or near search input
- Job cards: `listitem` elements in results
- Filter buttons: `button` elements with filter names

---

## Reliability Notes (BROWSER-007)

### Verification Checkpoints

After each major action, verify it worked:

| Action | How to Verify |
|--------|---------------|
| Navigate to /jobs/ | URL contains "linkedin.com/jobs" |
| Type search query | Query text appears in search input |
| Submit search | URL changes to include "keywords=" OR results appear |
| Click job listing | Job details panel appears on right |

### Common Failure Patterns

1. **Navigation loop**: Agent keeps navigating to /jobs/ even when already there
   - FIX: Check URL before navigating, if already on /jobs/ mark step complete

2. **Click has no effect**: Search button click succeeds but nothing happens
   - FIX: Try Enter key in search field instead

3. **Wrong element ref**: Element refs change between page loads
   - FIX: Use semantic selectors like "textbox with placeholder 'Search'" not just ref numbers

### Loop Prevention

If you find yourself doing the same action 3+ times:
- STOP and reassess
- Check if the step goal is already achieved
- Try an alternative approach
- Mark step complete if goal is met, even if action didn't "feel" successful
