---
name: google-search
description: Google Search navigation, query execution, and result extraction
homepage: https://www.google.com
primary_env:
requires:
  env: []
  bins: []
  any_bins: []
  os: []
  connections: []
install: []
agent_types: [browser]
triggers:
  - search google
  - google search
  - search for
  - look up on google
  - find on google
domains:
  - google.com
  - www.google.com
url_patterns:
  - /search**
tags:
  - search
  - google
  - web-search
max_context_tokens: 1200
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_press_key
  - browser_snapshot
force_inject: false
available_only: false
slash_commands:
  - google-search

---

# Google Search Automation

## Page Structure

Google's search page uses a clean input field on the homepage and a results layout with distinct sections.

**Homepage (`google.com`)**:
- Search input: `textarea[name="q"]` or the textbox with aria-label "Search"
- "Google Search" button: `input[name="btnK"]` — but pressing Enter after typing is more reliable
- "I'm Feeling Lucky": `input[name="btnI"]`

**Search Results (`/search?q=...`)**:
- Organic results are inside `div#search` container
- Each result is a `div.g` block containing a link (`a` tag with `h3` heading)
- Featured snippets appear above organic results in a `div.xpdopen` or similar container
- "People also ask" expandable sections use accordion-style dividers
- Pagination: "Next" link at bottom, or page number links

## Workflow

1. Navigate to `https://www.google.com`
2. Type query into the search textarea (use `browser_type` on the search box)
3. Press Enter (`browser_press_key` with "Enter") — more reliable than clicking the button
4. Wait for results page to load — look for `div#search` in the snapshot
5. Extract results by reading the snapshot — each result has a heading link and snippet text

## Common Gotchas

- **Cookie consent**: Google may show a consent dialog on first visit (especially EU). Look for "Accept all" or "Reject all" buttons in a dialog overlay.
- **CAPTCHA/verification**: Google may present a CAPTCHA if it detects automation. If you see "unusual traffic" messaging, pause and report to user.
- **"Before you continue" overlay**: A privacy/terms overlay may block interaction. Click "Accept" or dismiss it before proceeding.
- **Auto-complete dropdown**: When typing, Google shows suggestions. These can intercept clicks. Press Enter or Escape to dismiss before interacting with other elements.
- **Country redirects**: Google may redirect to a country-specific domain (google.co.uk, etc.). Use `google.com/ncr` (no country redirect) if needed.
- **Search refinement tabs**: Tabs like "Images", "News", "Videos" appear below the search bar. Click the appropriate tab text if a specific content type is needed.

## Tips

- For multi-word searches, type the full query in one `browser_type` action
- Use `site:example.com query` syntax for site-specific searches
- Use quotes around phrases for exact match: `"exact phrase"`
- Add `-term` to exclude words from results
- To get more results, scroll down or click "Next" at the bottom
