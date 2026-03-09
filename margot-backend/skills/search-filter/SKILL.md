---
name: search-filter
description: Using search bars, filters, faceted navigation, and sort controls on websites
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
  - search for
  - filter results
  - sort by
  - narrow results
  - find specific
  - apply filter
domains: []
url_patterns: []
tags:
  - search
  - filter
  - sort
  - facet
  - refinement
max_context_tokens: 1100
allowed_tools:
  - browser_click
  - browser_type
  - browser_press_key
  - browser_select_option
  - browser_snapshot
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - search-filter

---

# Search & Filter Patterns

## Search Bars

### Finding the Search Input
- Usually at the top of the page, often with a magnifying glass icon
- Common selectors: `input[type="search"]`, `input[name="q"]`, `input[placeholder*="Search"]`
- Some search bars are hidden behind an icon — click the magnifying glass to expand the input

### Executing a Search
1. Click the search input to focus it
2. Clear any existing text (Ctrl+A then type, or triple-click to select all)
3. Type the search query
4. Press Enter or click the search button
5. Wait for results to load

### Autocomplete/Suggestions
- Typing in the search bar may trigger a dropdown with suggestions
- Click a suggestion to search for that term
- Press Escape to dismiss suggestions and search for exactly what you typed
- Press Enter to search for the current input value (ignoring suggestions)

## Filter Controls

### Sidebar Filters (Faceted Navigation)
- Typically on the left side of results pages
- Categories include: price range, brand, rating, color, size, availability, date
- Click checkboxes to toggle filter values
- Some filters use expandable sections — click "Show more" to reveal additional options
- Applied filters usually appear as removable "chips" or "tags" near the top of results

### Dropdown Filters
- Select elements or custom dropdown menus for filtering
- Click to open, select option, and the page updates
- Some dropdowns support multi-select (checkboxes inside the dropdown)

### Price/Range Sliders
- Drag handles to set min/max values
- Some have text inputs for precise values — type the value directly
- Sliders are tricky to automate with clicks — prefer text input fields when available

### Date/Time Filters
- Date picker calendars for "from" and "to" dates
- Click the date input, navigate the calendar, click the target date
- Some accept typed dates in specific formats (MM/DD/YYYY, YYYY-MM-DD)

## Sort Controls

Common sort options (usually a dropdown near the top of results):
- Relevance / Best Match (default)
- Price: Low to High / High to Low
- Newest / Most Recent
- Rating / Most Popular
- Name A-Z / Z-A

To change sort: click the sort dropdown, then click the desired option. The page will reload or update dynamically.

## Dynamic Updates vs. Page Reloads

**Dynamic (AJAX) updates**: Results update in-place without full page reload.
- Watch for: loading spinners, skeleton content, fading animations
- Wait for the loading indicator to disappear before reading results

**Full page reloads**: The URL changes and the page fully reloads.
- Watch for: URL parameter changes (?sort=price&filter=brand:nike)
- Wait for the page to fully load before interacting

## Gotchas

- **Filter order matters**: Some sites apply filters sequentially — applying filter A then B may give different results than B then A
- **Reset behavior**: Changing the sort order may reset applied filters on some sites
- **"No results" state**: After applying filters, check if results are empty — if so, remove a filter and try again
- **Lazy filter loading**: Some filter options (especially brand lists) load via AJAX — wait for them to appear
- **Sticky filters**: Some filters persist across sessions via URL parameters or cookies
- **Search within filters**: Large filter lists may have their own search input — use it instead of scrolling through hundreds of options

## Tips

- Use URL parameters to set filters directly (faster than clicking through UI): `?price_min=10&price_max=50&brand=nike`
- After applying filters, note the URL — you can navigate directly to filtered results next time
- If a search returns too many results, use specific keywords and apply filters to narrow down
- For comparison tasks, apply different filters and note the results count for each
