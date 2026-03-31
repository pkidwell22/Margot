---
name: navigation-tabs
description: Browser tab management, multi-page navigation, back/forward, URL manipulation, and window handling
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
  - open new tab
  - switch tab
  - go back
  - navigate to
  - open link
  - multiple pages
  - browser tabs
domains: []
url_patterns: []
tags:
  - navigation
  - tabs
  - browser
  - url
  - windows
max_context_tokens: 1100
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_press_key
  - browser_snapshot
  - browser_tab_list
  - browser_tab_select
  - browser_tab_new
  - browser_tab_close
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - navigation-tabs

---

# Navigation & Tab Management

## URL Navigation

### Direct Navigation
- Use `browser_navigate` with a full URL to go to any page
- Always include protocol: `https://example.com` (not just `example.com`)
- URL with parameters: `https://example.com/search?q=query&page=2`

### Back/Forward
- Use `browser_press_key` with `Alt+ArrowLeft` for back
- Use `browser_press_key` with `Alt+ArrowRight` for forward
- Or look for browser back/forward buttons in the toolbar

### Relative Navigation
- Click links on the current page to navigate within the site
- Breadcrumb navigation (Home > Category > Subcategory) for hierarchical sites
- Sidebar menus for section navigation

## Tab Management

### Opening New Tabs
- Use `browser_tab_new` to open a blank new tab
- Navigate to the desired URL in the new tab
- Links with `target="_blank"` automatically open in new tabs when clicked

### Listing and Switching Tabs
- Use `browser_tab_list` to see all open tabs with their titles and URLs
- Use `browser_tab_select` with the tab index to switch to a specific tab
- **Critical**: Always verify you're on the correct tab before taking actions — check the URL in the tab list

### Closing Tabs
- Use `browser_tab_close` to close the current tab
- After closing, the browser switches to the most recently active tab
- Verify which tab is active after closing

### Tab Pinning
- When working on a specific site across multiple loops, re-select the target tab at the start of each iteration
- This prevents actions on wrong tabs (especially after OAuth popups or new tab opens)

## Multi-Page Workflows

### Comparing Content Across Pages
1. Open page A in the current tab
2. Extract relevant data
3. Open page B in a new tab (or navigate to it)
4. Extract relevant data
5. Compare the extracted data

### Cross-Site Workflows
1. Start on Site A, complete the task there
2. Navigate to Site B (use `browser_navigate`)
3. Complete the task on Site B
4. If needed, return to Site A

## Page Load Handling

### Wait Strategies
- After navigation, wait for key content to appear before interacting
- Use `browser_wait_for` to wait for specific text or elements
- Check for loading indicators (spinners, skeleton screens, "Loading..." text)
- For AJAX-heavy pages, wait a moment after the initial load for dynamic content

### Slow Page Handling
- If a page seems stuck, try taking a snapshot — the page may have loaded but with an overlay
- Large pages with many resources may take longer — be patient
- If the page fails to load, try refreshing with `browser_press_key` using "F5" or navigate again

## Gotchas

- **Popup windows**: Some actions (login, OAuth, payment) open in new windows/tabs — use `browser_tab_list` to find them
- **Redirect chains**: Navigation may pass through multiple URLs before reaching the final destination — wait for the final page
- **Same-page anchors**: Links like `#section-name` scroll within the page rather than navigating away
- **Single-page applications (SPAs)**: React/Vue/Angular apps may not change the URL when navigating between views — rely on content changes rather than URL changes
- **Navigation blocked by unsaved changes**: Some pages show "Leave site?" confirmation when navigating away with unsaved form data
- **Tab limit**: Having too many tabs open can slow down the browser — close tabs that are no longer needed

## Tips

- Before any action, verify you're on the correct tab with `browser_tab_list`
- Use `browser_navigate` for precise URL navigation — it's more reliable than trying to find and click links
- After OAuth flows or popups, always re-select your original working tab
- For long workflows, periodically check the tab list to avoid accumulating unused tabs
- Use keyboard shortcuts: Ctrl+T (new tab), Ctrl+W (close tab), Ctrl+Tab (next tab)
