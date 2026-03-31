---
name: wait-strategies
description: Strategies for waiting on page loads, element visibility, network activity, URL changes, and JavaScript conditions before interacting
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
  - page still loading
  - waiting for element
  - not loaded yet
  - spinner still showing
  - page not ready
  - slow loading
  - wait for
domains: []
url_patterns: []
tags:
  - waiting
  - loading
  - timing
  - synchronization
  - page-load
max_context_tokens: 1300
allowed_tools:
  - browser_wait_for
  - browser_snapshot
  - browser_take_screenshot
  - browser_navigate
force_inject: false
available_only: false
slash_commands:
  - wait-strategies

---

# Wait Strategies

## Why Waiting Matters

The #1 cause of browser automation failures is acting before the page is ready. Clicking a button that hasn't rendered, typing into a field that's still loading, or reading content that hasn't arrived yet all produce silent failures or errors. Proper wait strategies eliminate these timing issues.

**Golden rule**: Never use fixed time delays as your primary wait strategy. Always wait for a specific condition. Use brief pauses (1-2 seconds) only as a supplement when no other indicator is available.

## Wait Types (From Most to Least Preferred)

### 1. Wait for Element Presence
Wait until a specific element appears in the DOM / accessibility tree.

**When to use**: You know which element should appear next (a heading, a button, a form field).

**Examples**:
- After navigation: wait for the target page's main heading
- After login: wait for a dashboard element or user avatar
- After form submit: wait for a success message or the next form step

### 2. Wait for Element Visibility
Wait until an element is not only in the DOM but also visible (not hidden by CSS, not behind an overlay).

**When to use**: The element exists in the DOM but may be hidden behind a loading overlay, collapsed section, or animation.

### 3. Wait for URL Change
Wait until the browser URL matches an expected pattern.

**When to use**: After clicking a link, submitting a form that redirects, or completing an auth flow.

**Examples**:
- After login: wait for URL to contain `/dashboard` or no longer contain `/login`
- After checkout: wait for URL to contain `/confirmation` or `/thank-you`
- After OAuth redirect: wait for URL to return to the original domain

### 4. Wait for Network Idle
Wait until no network requests have been made for a period (typically 500ms).

**When to use**: After actions that trigger background API calls, AJAX loads, or SPA route transitions.

**Caution**: Some pages have persistent connections (WebSockets, polling, analytics beacons) that prevent true network idle. Use this with a reasonable timeout.

### 5. Wait for Text Content
Wait until specific text appears on the page.

**When to use**: When you're looking for a confirmation message, error text, or specific content to load.

**Examples**:
- After order submission: wait for "Order confirmed" or "Thank you"
- After search: wait for "results" or a result count to appear
- After file upload: wait for "Upload complete" or the filename to appear

### 6. Wait for JavaScript Condition
Wait until a JavaScript expression evaluates to true.

**When to use**: When the page has internal state not reflected in the DOM — custom loading flags, data-ready attributes, or framework-specific readiness signals.

**Examples**:
- `window.__APP_READY === true`
- `document.querySelector('.spinner') === null`
- `window.dataLoaded`

### 7. Fixed Time Delay (Last Resort)
Pause for a specified duration.

**When to use**: Only when no other condition is detectable. Keep it short (1-3 seconds). Always prefer a condition-based wait.

**Acceptable uses**:
- Brief pause after action for animations to complete (0.5-1 second)
- Brief pause between rapid sequential actions to avoid rate limiting
- Brief pause after dismissing a toast notification

## Common Scenarios

### Page Navigation
```
Navigate → Wait for URL change → Wait for key element → Snapshot
```
Wait for both the URL to change AND a page-specific element to appear. URL change alone doesn't mean content is loaded.

### SPA Route Change
```
Click link → Wait for content container to update → Snapshot
```
In single-page apps, the URL may change instantly but content loads asynchronously. Wait for the new content element, not the URL.

### Form Submission
```
Click submit → Wait for either:
  - Success element (confirmation message, next page) OR
  - Error element (validation message, error banner)
→ Snapshot → Determine outcome
```
Always wait for an outcome indicator — don't just wait for the page to "settle."

### Modal/Dialog Opening
```
Click trigger → Wait for dialog element to appear → Snapshot dialog contents
```
Modals often animate in — wait for the dialog to be fully present before interacting.

### Modal/Dialog Closing
```
Click close/dismiss → Wait for dialog element to disappear → Snapshot main page
```
After closing a modal, wait for it to fully disappear. Some modals have exit animations.

### Infinite Scroll / Lazy Load
```
Scroll down → Wait for new content to appear (new list items, new rows) → Snapshot
```
After scrolling, wait for new elements to render. The loading indicator disappearing is a good signal.

### File Upload
```
Select file → Wait for upload progress to complete → Wait for success indicator → Snapshot
```
File uploads can take significant time. Wait for the progress bar to finish or the filename/preview to appear.

## Timeout Management

- Set reasonable maximum timeouts for each wait (5-15 seconds for most operations, 30+ seconds for file uploads or heavy page loads)
- If a wait times out, don't just retry blindly — snapshot to understand the current state first
- Shorter timeouts for expected-fast operations (element click response: 3-5 seconds)
- Longer timeouts for known-slow operations (file upload, third-party redirects: 15-30 seconds)

## Gotchas

- **Network idle false positives**: Analytics, WebSockets, and polling can prevent network idle from ever triggering — combine with element-based waits
- **Animation interference**: CSS transitions can make elements temporarily unclickable — wait for animation completion, not just element presence
- **Loading skeletons**: Many modern sites show skeleton UIs immediately, then swap in real content — don't mistake the skeleton for the actual content
- **Multiple loading states**: A page may have its own loading state plus a global loading overlay — wait for both to resolve
- **Optimistic UI**: Some apps update the UI before the server confirms — a success indicator may appear before the action actually completes on the backend
- **Stale spinners**: Occasionally a spinner gets stuck — if you've waited a reasonable time and the spinner persists, snapshot to check if the content is actually loaded behind it

## Tips

- Chain waits when possible: wait for URL change, THEN wait for content element — this covers both navigation and rendering
- If you're unsure what to wait for, take a snapshot and look for loading indicators (spinners, skeleton screens, "Loading..." text) — wait for those to disappear
- For pages you've visited before, note what the reliable loading indicators are and reuse that knowledge
- When in doubt, wait for element presence over network idle — element-based waits are more reliable
- After any wait completes, always take a fresh snapshot before acting — the page state is now confirmed current
