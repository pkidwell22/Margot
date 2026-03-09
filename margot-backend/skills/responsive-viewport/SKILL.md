---
name: responsive-viewport
description: Handling responsive layouts, viewport resizing, mobile vs desktop UI differences, device emulation, and breakpoint-aware interactions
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
  - mobile view
  - desktop view
  - responsive
  - viewport size
  - hamburger menu
  - layout different
  - screen size
domains: []
url_patterns: []
tags:
  - responsive
  - viewport
  - mobile
  - desktop
  - layout
  - breakpoints
max_context_tokens: 1100
allowed_tools:
  - browser_navigate
  - browser_snapshot
  - browser_click
  - browser_take_screenshot
  - browser_wait_for
  - browser_resize
force_inject: false
available_only: false
slash_commands:
  - responsive-viewport

---

# Responsive Viewport

## Why Viewport Matters for Automation

Websites render differently at different screen sizes. A navigation bar visible at desktop width may collapse into a hamburger menu on mobile. A sidebar filter panel may become a slide-out drawer. Form layouts may stack vertically. The same page at different viewport widths can require entirely different interaction patterns.

The browser automation viewport size determines which version of the UI you're interacting with.

## Common Breakpoints

Most CSS frameworks use these approximate breakpoints:

| Name | Width | Typical Layout |
|------|-------|---------------|
| Mobile (small) | < 640px | Single column, hamburger nav, stacked elements |
| Mobile (large) | 640-768px | Single column, may show some horizontal layout |
| Tablet | 768-1024px | Two columns possible, may still use hamburger nav |
| Desktop (small) | 1024-1280px | Full navigation, sidebar + content layout |
| Desktop (large) | 1280px+ | Full layout with maximum content density |

**Default automation viewport** is typically around 1280x720 or 1920x1080 — desktop range. Most browser automation works best at desktop width unless the task specifically requires a mobile view.

## Desktop vs Mobile UI Differences

### Navigation
- **Desktop**: Horizontal navbar with visible links across the top
- **Mobile**: Hamburger icon (☰) that opens a slide-out or dropdown menu — must click the hamburger first, then click the nav link

### Sidebars
- **Desktop**: Always-visible sidebar (filters, settings, folder trees)
- **Mobile**: Hidden behind a toggle button or accessible via swipe — must explicitly open

### Forms
- **Desktop**: Multi-column layout, labels beside inputs
- **Mobile**: Single column, labels above inputs, sometimes fewer visible fields with "Show more" toggles

### Tables
- **Desktop**: Full table with all columns visible
- **Mobile**: Horizontally scrollable table, collapsed columns, or completely different card-based layout

### Modals/Dialogs
- **Desktop**: Centered overlay with backdrop
- **Mobile**: Often full-screen or bottom sheet style

## Interaction Patterns by Viewport

### Opening Navigation on Mobile
1. Look for the hamburger icon (☰) — usually a button with three horizontal lines or labeled "Menu"
2. Click it to expand the navigation
3. The nav may slide in from the side, drop down from the top, or overlay the content
4. Click the desired nav link
5. The nav typically auto-closes after selection

### Accessing Filters on Mobile
1. Look for a "Filter" button or funnel icon
2. Click to open the filter panel (often slides in or opens as a modal)
3. Apply filters
4. Click "Apply" or "Done" to close and see results
5. On desktop, filters may be always-visible sidebar checkboxes

### Handling Horizontal Scrollable Content
- Tables, carousels, and card grids may require horizontal scrolling at mobile widths
- Scroll horizontally to reveal hidden columns or items
- On desktop, this same content is likely fully visible without scrolling

## When to Change Viewport Size

### Use Desktop (Default)
- Most general automation tasks
- Complex forms with many fields
- Data-heavy pages (dashboards, tables, admin panels)
- When the task doesn't specify a device

### Use Mobile
- When the user specifically asks to test or interact with the mobile version
- When the desktop version is unusable or broken
- When testing responsive behavior
- When the site serves a different experience to mobile user agents (some sites redirect to m.example.com)

### Use Tablet
- Testing intermediate layouts
- When the user needs a touch-friendly but wider layout than mobile

## Resizing Strategy

1. Set the viewport size before navigating (or before the relevant interaction)
2. After resizing, the page may reflow — wait for layout to settle (1-2 seconds)
3. Take a fresh snapshot — element positions and visibility will have changed
4. Some elements that were visible may now be hidden (or vice versa)
5. Refs from the pre-resize snapshot may be invalid — always re-snapshot after resize

## Gotchas

- **Hamburger menus**: The most common automation failure on mobile-width pages — if you can't find the expected navigation link, the viewport is probably too narrow and the nav is collapsed behind a hamburger
- **Viewport doesn't mean mobile**: Changing viewport width doesn't change the user agent string — some sites check both viewport width AND user agent to determine which experience to serve
- **Sticky headers**: On smaller viewports, sticky headers can cover more of the screen — elements near the top may be hidden behind them
- **Touch vs click**: Viewport resizing doesn't change to touch input mode — clicks still work, but some mobile-specific interactions (swipe, long-press) may not trigger correctly
- **Font scaling**: Some responsive designs increase font sizes or button sizes on mobile for tap targets — layouts may be unexpectedly different
- **Media queries vs JavaScript**: CSS media queries respond to viewport changes immediately; JavaScript-based responsive logic may require a page reload

## Tips

- If an expected element is missing from the snapshot, check whether the viewport is too narrow — it may be hidden behind a responsive toggle
- For most automation tasks, stick with a desktop-width viewport (1280px+) unless there's a specific reason to go smaller
- When debugging responsive issues, take screenshots at multiple widths to see how the layout changes
- If the site looks completely different than expected, check if it's serving a mobile-specific version based on user agent rather than just viewport width
- After any viewport resize, treat it like a fresh page — re-snapshot and re-identify all elements before acting
