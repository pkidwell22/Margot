---
name: accessibility-tree-navigation
description: Using accessibility tree refs and ARIA roles for resilient element targeting instead of brittle CSS selectors or XPath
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
  - find element
  - can't find button
  - element selector
  - click the right element
  - which element
  - accessibility tree
  - aria
domains: []
url_patterns: []
tags:
  - accessibility
  - aria
  - selectors
  - element-targeting
  - refs
max_context_tokens: 1400
allowed_tools:
  - browser_snapshot
  - browser_click
  - browser_type
  - browser_press_key
  - browser_wait_for
  - browser_take_screenshot
force_inject: false
available_only: false
slash_commands:
  - accessibility-tree-navigation

---

# Accessibility Tree Navigation

## Why Accessibility Refs Over CSS Selectors

CSS selectors and XPath are brittle — a single class name change, DOM restructuring, or framework update breaks them. The accessibility tree represents the page by semantic meaning: buttons, links, text inputs, headings, and their labels. This is how screen readers see the page, and it's far more stable than DOM structure.

When a button's class changes from `btn-primary` to `button-main`, a CSS selector breaks. But the accessibility tree still identifies it as a button labeled "Submit" — the automation keeps working.

**Default approach**: Always use accessibility tree snapshots and element refs for targeting. Fall back to CSS selectors or coordinates only when the accessibility tree doesn't expose the element.

## Understanding the Snapshot Output

A snapshot returns a tree of elements with roles, names, and ref identifiers:

```
[ref=1] heading "Dashboard"
[ref=2] navigation "Main menu"
  [ref=3] link "Home"
  [ref=4] link "Settings"
  [ref=5] link "Profile"
[ref=6] main
  [ref=7] textbox "Search..."
  [ref=8] button "Search"
  [ref=9] table "Recent Activity"
    [ref=10] row "Meeting with team - 2:00 PM"
    [ref=11] row "Deploy v2.1 - Completed"
```

Key components:
- **ref**: The identifier used to target the element for actions (click, type, etc.)
- **role**: The semantic type (button, link, textbox, heading, navigation, etc.)
- **name/label**: The human-readable text associated with the element

## Targeting Strategies

### By Role + Label (Most Reliable)
Find elements by what they are and what they say:
- "Click the button labeled 'Submit'" → find `[button "Submit"]` in the snapshot
- "Type in the search field" → find `[textbox "Search..."]` or `[searchbox]`
- "Click the Settings link" → find `[link "Settings"]`

### By Hierarchy/Context
When multiple elements share the same label, use their position in the tree:
- "The Save button inside the modal" → look for the button ref nested under a `[dialog]` node
- "The email field in the login form" → look for the textbox under a `[form]` containing login-related elements

### By Proximity
When labels are ambiguous, use nearby landmarks:
- "The Edit button next to 'Project Alpha'" → find the row/group containing "Project Alpha" text, then find the button ref within it

### By Role Alone (When Unique)
If there's only one element of a given role, it's safe to target by role:
- Only one `[searchbox]` on the page → use its ref directly
- Only one `[dialog]` open → interact with elements inside it

## Common ARIA Roles and What They Mean

| Role | What it is | Typical interaction |
|------|-----------|-------------------|
| button | Clickable button | Click |
| link | Navigation link | Click |
| textbox | Text input field | Type into |
| searchbox | Search input | Type into |
| checkbox | Toggle on/off | Click to toggle |
| radio | One-of-many selection | Click to select |
| combobox | Dropdown/autocomplete | Click to open, then select |
| menuitem | Item in a menu | Click |
| tab | Tab in a tablist | Click to switch |
| dialog | Modal/popup | Interact with contents, dismiss |
| heading | Section heading | Navigate by |
| navigation | Nav region | Contains links |
| main | Main content area | Primary content |
| form | Form container | Contains inputs |
| table / row / cell | Tabular data | Read or interact |
| alert | Notification message | Read (usually informational) |
| progressbar | Loading/progress | Wait for completion |

## Interactive vs Non-Interactive Elements

**Interactive** (can click/type): button, link, textbox, searchbox, checkbox, radio, combobox, menuitem, tab, switch, slider

**Non-interactive** (read-only, structural): heading, paragraph, navigation, main, form (container), table, row, cell, alert, img, separator

If you need to interact with something that appears non-interactive in the tree:
1. It might be a custom element — try clicking it anyway
2. Look for a hidden interactive child element
3. Fall back to screenshot + coordinate-based clicking as a last resort

## Handling Ambiguous or Missing Refs

### Element Not in Snapshot
- The element may be off-screen — scroll and re-snapshot
- It may be inside a collapsed section — expand it first
- It may be inside an iframe — some snapshots don't traverse iframe boundaries
- It may be a canvas or image element — these don't appear in the accessibility tree; use screenshot + coordinates

### Multiple Matching Elements
- Use the tree hierarchy to disambiguate (which parent container?)
- Use the full label text (not just a substring)
- If still ambiguous, take a screenshot to visually identify the correct element, then map it back to its ref

### Stale Refs
- After any page change (navigation, AJAX load, modal open/close), refs may become invalid
- **Always re-snapshot after any action that changes the page** before targeting new elements
- Never cache refs across page transitions

## Self-Healing Pattern

The accessibility tree enables natural self-healing:

1. Target element by semantic meaning: "the Submit button"
2. After page update (redesign, A/B test, framework change), re-snapshot
3. The Submit button still appears as `[button "Submit"]` even if its CSS class, position, or DOM path changed
4. Automation continues to work without any selector updates

This is why accessibility-first targeting is the default strategy — it's inherently resilient to UI changes.

## Gotchas

- **ARIA labels vs visible text**: Some elements have `aria-label` that differs from their visible text — the snapshot shows the ARIA label, not the visible text
- **Dynamic refs**: Refs are only valid for the current snapshot — always re-snapshot before acting if the page may have changed
- **Custom widgets**: Complex JavaScript widgets (rich text editors, drag-and-drop interfaces, canvas elements) may not expose their internal structure in the accessibility tree
- **Shadow DOM**: Web components with shadow DOM may not fully appear in the accessibility tree depending on the browser
- **Duplicate labels**: Common on pages with repeated patterns (e.g., multiple "Edit" buttons in a list) — use context/hierarchy to disambiguate

## Tips

- Take a fresh snapshot before every interaction sequence — stale snapshots are the #1 cause of targeting failures
- When the snapshot is large, filter for interactive elements only if available (reduces noise)
- If an element is truly not in the accessibility tree, use a screenshot to identify it visually and note this as a potential fragility point
- Combine accessibility targeting with the screenshot-verification skill: snapshot → identify ref → act → verify with new snapshot
