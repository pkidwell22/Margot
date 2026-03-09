---
name: pagination-scroll
description: Handling paginated content, infinite scroll, "Load More" buttons, and multi-page navigation
homepage:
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
  - next page
  - load more
  - scroll down
  - paginated results
  - see more results
  - infinite scroll
domains: []
url_patterns: []
tags:
  - pagination
  - scroll
  - navigation
  - load-more
  - pages
max_context_tokens: 1200
allowed_tools:
  - browser_click
  - browser_press_key
  - browser_snapshot
  - browser_navigate
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - pagination-scroll

---

# Pagination & Infinite Scroll Handling

## Pagination Types

### 1. Numbered Page Links
- Classic pagination: « 1 2 3 ... 10 »
- Click the next page number or "Next" / ">" / "»" button
- URL typically changes: `?page=2`, `&p=3`, `/page/2/`
- Detect current page by looking for active/highlighted page number
- Stop when "Next" button is disabled/hidden or you've reached the last numbered page

### 2. "Next" / "Previous" Buttons
- Simple forward/backward navigation
- The "Next" button may be disabled (grayed out) on the last page — check for `disabled` attribute or aria-disabled
- Some sites use arrow icons (→, ▶) instead of text

### 3. "Load More" Button
- A single button that appends new content to the current page without navigation
- Click the button, wait for new content to load (watch for loading spinner), then continue
- The button may disappear when all content is loaded
- Content accumulates on the same page — no URL change

### 4. Infinite Scroll
- Content loads automatically as you scroll to the bottom
- To trigger loading: press `End` key, or use `Page Down` repeatedly, or press `Space`
- Wait 1-2 seconds after scrolling for new content to appear
- Detect end: page height stops increasing, or a "No more results" message appears
- Some sites show a loading indicator (spinner, skeleton) while fetching more content

### 5. Cursor-Based / API Pagination
- No visible page numbers — content loads via API calls with cursor tokens
- Usually implemented as either infinite scroll or "Load More" on the frontend
- Handle the same way as type 3 or 4

## Workflow for Paginated Extraction

1. Extract data from current page/view
2. Check if more data exists:
   - Look for "Next" button that isn't disabled
   - Look for "Load More" button
   - Check if scrolling reveals a loading indicator
   - Check URL for page parameter to determine current position
3. Navigate to next page:
   - Click "Next" or page number for traditional pagination
   - Click "Load More" for button-based loading
   - Scroll down and wait for infinite scroll
4. Wait for new content to load (watch for loading indicators to disappear)
5. Extract data from the new content
6. Repeat until no more pages/content

## Gotchas

- **Loading state detection**: After clicking "Next" or "Load More", always wait for the loading indicator to disappear and new content to appear before extracting
- **Duplicate detection**: Infinite scroll and "Load More" can sometimes reload duplicate items — track what you've already extracted
- **Rate limiting**: Rapid pagination may trigger anti-bot measures — add small delays between page loads if issues arise
- **Page count vs. item count**: Some sites show "Page 1 of 50" (pages) while others show "Showing 1-20 of 1000" (items)
- **URL stability**: Some pagination doesn't update the URL — if you need to return to a specific page, note the page number
- **Filter/sort reset**: Changing pages sometimes resets filters or sort order — verify filters are preserved after navigation
- **Scroll position**: After navigating to a new page, the scroll position may be at the bottom or middle — scroll to top first if needed

## Tips

- If the site offers a "Show all" or "100 per page" option, use it to minimize pagination
- For numbered pagination, check the last page number to estimate total data volume before starting
- When extracting from infinite scroll, set a reasonable limit (e.g., 100 items) to avoid endless scrolling
- Press `Home` key to scroll back to the top of the page after reaching the bottom
