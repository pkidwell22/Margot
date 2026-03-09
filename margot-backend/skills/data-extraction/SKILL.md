---
name: data-extraction
description: Extracting structured data from web pages including tables, lists, cards, and product grids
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
  - extract data
  - scrape page
  - get table data
  - pull information
  - collect data from
  - read table
  - grab content
domains: []
url_patterns: []
tags:
  - data
  - extraction
  - scraping
  - table
  - list
max_context_tokens: 1300
allowed_tools:
  - browser_snapshot
  - browser_click
  - browser_press_key
  - browser_navigate
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - data-extraction

---

# Data Extraction from Web Pages

## Data Patterns

### HTML Tables (`<table>`)
- Tables are the most structured format — headers in `<thead>` or first `<tr>`, data in `<tbody>`
- Read the snapshot to identify column headers and row data
- Tables may use `colspan` or `rowspan` for merged cells — these will show as single entries in the accessibility tree
- Sortable tables: click column headers to sort. The sorted column often has an arrow indicator

### Card/Grid Layouts
- Product cards, listing cards, search results — each card is typically a `<div>` or `<article>` with a consistent internal structure
- Look for repeating patterns: image, title, price/description, action button
- Cards may be in a CSS grid or flex container — they appear sequentially in the accessibility tree

### Definition Lists / Key-Value Pairs
- `<dl>` / `<dt>` / `<dd>` structure, or labeled spans/divs
- Look for patterns like "Label: Value" or "Label\nValue" in the snapshot

### Nested/Hierarchical Data
- Tree views, accordions, expandable sections
- Click expand icons/arrows to reveal hidden data before extracting
- Some sections load data lazily on expand — wait after clicking

## Extraction Workflow

1. **Navigate** to the target page
2. **Snapshot** to see the current page structure
3. **Identify** the data pattern (table, card grid, list, key-value)
4. **Read** the data from the snapshot — the accessibility tree contains text content in reading order
5. **Handle pagination** if data spans multiple pages (see pagination-scroll skill)
6. **Report** the extracted data to the user in a structured format

## Handling Large Datasets

- If the snapshot is truncated (40K char limit), the data may be cut off
- Strategy: extract data from the visible portion, paginate/scroll to get more, combine results
- For very large tables, look for export/download buttons (CSV, Excel, PDF) — these are more efficient than scraping
- Check if the page has an API endpoint (visible in network requests) that returns JSON — direct API calls are cleaner

## Common Gotchas

- **Lazy-loaded images**: Image URLs may be in `data-src` instead of `src` until scrolled into view
- **Dynamic content**: Some data loads via JavaScript after initial page load — wait a moment before snapshotting
- **Virtual scrolling**: Large lists may only render visible items in the DOM — scroll to load more
- **Obfuscated text**: Some sites use CSS tricks or web fonts to display text differently than the underlying HTML
- **Rate limiting**: Rapidly navigating through pages may trigger anti-bot measures
- **Login walls**: Some data is only visible to authenticated users — ensure login is completed first
- **Sticky headers**: Fixed navigation bars can overlap content — they're harmless for data extraction but may interfere with clicks

## Tips

- Use `browser_snapshot` rather than `browser_take_screenshot` for data extraction — the accessibility tree has structured text, not pixels
- If a "Show all" or "View all" option exists, use it to avoid pagination
- Look for "Export" or "Download" buttons — downloading a CSV/Excel file is always more reliable than scraping the UI
- For comparing data across pages, extract each page's data separately and combine
