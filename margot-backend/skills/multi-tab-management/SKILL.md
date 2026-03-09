---
name: multi-tab-management
description: Managing multiple browser tabs including switching between tabs, handling popups and new windows, and coordinating workflows across tabs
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
  - new tab opened
  - switch tab
  - popup window
  - multiple tabs
  - tab management
  - oauth popup
  - window opened
domains: []
url_patterns: []
tags:
  - tabs
  - windows
  - popups
  - multi-tab
  - tab-switching
max_context_tokens: 1200
allowed_tools:
  - browser_tab_list
  - browser_tab_select
  - browser_tab_create
  - browser_tab_close
  - browser_navigate
  - browser_snapshot
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - multi-tab-management

---

# Multi-Tab Management

## When Multiple Tabs Arise

Tabs open unexpectedly or by design in many common flows:

- **OAuth/SSO login**: "Sign in with Google" opens a provider popup
- **External links**: Links with `target="_blank"` open in new tabs
- **Payment flows**: Checkout may redirect to a payment processor in a new tab
- **File previews**: Clicking a document link may open a preview tab
- **Popup windows**: Confirmation dialogs, chat widgets, or notification permission dialogs
- **Intentional multi-tab**: Comparing two pages side by side, copying data between tabs

## Core Tab Operations

### Listing Open Tabs
Use `browser_tab_list` to see all open tabs with their:
- Tab ID (used for switching)
- URL
- Title
- Active status

Always list tabs after any action that might open a new one. Don't assume you know how many tabs are open.

### Switching Tabs
Use `browser_tab_select` with the tab ID to switch focus. After switching:
1. Take a snapshot to orient yourself in the new tab's context
2. Refs from the previous tab are invalid — never reuse them
3. Confirm you're on the expected page (check URL/title)

### Creating Tabs
Use `browser_tab_create` to open a new tab intentionally. Useful for:
- Opening a reference page while working in another
- Starting a parallel workflow without leaving the current page

### Closing Tabs
Use `browser_tab_close` to close the current or a specific tab. After closing:
- Switch to the appropriate remaining tab
- Take a snapshot to confirm the expected tab is now active

## OAuth/SSO Popup Flow

This is the most common multi-tab scenario:

1. Click the OAuth button ("Sign in with Google", "Continue with GitHub", etc.)
2. A new tab or popup opens with the provider's auth page
3. **List tabs** to find the new popup tab
4. **Switch to the popup tab**
5. Complete authentication (select account, enter credentials, grant permissions)
6. The popup either closes automatically or redirects — be ready for either
7. **List tabs again** after auth completes
8. **Switch back to the original tab** — the original site should now show authenticated state
9. Snapshot the original tab to verify login succeeded

### If the Popup Closes Automatically
- After the popup flow completes, use `browser_tab_list` — the popup tab will be gone
- Switch to the original tab by ID
- The original tab may have already updated (redirected to dashboard, etc.)

### If the Popup Does NOT Close
- Sometimes the popup stays open on a "You can close this window" message
- Close the popup tab manually
- Switch back to the original tab
- The original tab may need a manual refresh to detect the completed auth

## Payment/Checkout Redirects

Some payment processors (Stripe, PayPal) open in new tabs:

1. Click "Pay" / "Checkout" on the merchant site
2. New tab opens with the payment processor
3. Switch to the payment tab, complete payment
4. After payment, the processor redirects back or shows a confirmation
5. If redirected back to the merchant, verify the original tab also shows success
6. If the payment tab shows "Return to merchant", click it
7. Clean up by closing any leftover payment tabs

## Comparing Content Across Tabs

When you need to read from one tab and act in another:

1. Switch to the source tab
2. Take a snapshot and extract the needed information
3. Switch to the destination tab
4. Take a fresh snapshot (refs will be different)
5. Perform actions using the destination tab's refs
6. Do NOT try to use refs from one tab in another — they are tab-specific

## Tab Tracking Strategy

For complex multi-tab workflows, maintain a mental model:
- **Primary tab**: Where the main task is happening
- **Secondary tabs**: Opened for reference, auth, or sub-tasks
- Always know which tab is your primary — return to it after completing work in secondary tabs
- Close secondary tabs when done to avoid confusion

## Gotchas

- **Refs are tab-scoped**: A ref from Tab A means nothing in Tab B — always re-snapshot after switching
- **Race conditions**: A new tab may take a moment to load — after switching, wait for content to appear before interacting
- **Popup blockers**: Some browsers block popups — if an expected new tab doesn't appear, the popup may have been blocked
- **Background tab updates**: Tabs you're not focused on may continue loading or changing state — re-snapshot when switching back
- **Tab ordering**: Tabs may not be in the order you expect — always use `browser_tab_list` and match by URL/title, not position
- **Multiple popups**: Some flows open more than one popup (auth + consent screens) — list tabs frequently to track them
- **Window vs tab**: Some sites open new windows rather than tabs — these typically appear in the tab list but may behave differently

## Tips

- After any click that might open a new tab, immediately list tabs to check
- Before switching to a different tab, note the current tab's ID so you can switch back
- When OAuth popups close automatically, give it a second before listing tabs — the close may not be instant
- If you lose track of which tab you're on, `browser_tab_list` is your compass — use it liberally
- Close tabs you no longer need to keep the workspace clean and avoid confusion
