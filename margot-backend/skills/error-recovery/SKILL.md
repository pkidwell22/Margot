---
name: error-recovery
description: Strategies for recovering from browser automation errors, page load failures, stale elements, and unexpected states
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
  - page not loading
  - error on page
  - something went wrong
  - stuck on page
  - browser error
  - page crashed
  - element not found
domains: []
url_patterns: []
tags:
  - error
  - recovery
  - debugging
  - failure
  - retry
max_context_tokens: 1200
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_press_key
  - browser_snapshot
  - browser_take_screenshot
  - browser_wait_for
  - browser_tab_list
force_inject: false
available_only: false
slash_commands:
  - error-recovery

---

# Error Recovery Strategies

## Common Error Scenarios

### 1. Page Load Failure
**Symptoms**: Blank page, "This site can't be reached", timeout errors, DNS errors

**Recovery**:
1. Wait 3-5 seconds and try navigating again
2. If the URL has a typo, correct it
3. Try with `www.` prefix or without it
4. Check if the site is down (it may be a server issue, not automation)
5. Try HTTPS vs HTTP if one fails

### 2. Element Not Found / Not Clickable
**Symptoms**: Action fails because the target element doesn't exist or isn't interactable

**Recovery**:
1. Take a fresh snapshot — the page may have changed since the last snapshot
2. The element may be off-screen — scroll down or up to reveal it
3. A modal, popup, or overlay may be covering the element — dismiss it first (see modal-dialog skill)
4. The element may be loading — wait a moment and try again
5. The element may have a different label or ref than expected — look for alternatives in the snapshot
6. Try a different interaction method: if click doesn't work, try pressing Enter with the element focused

### 3. Unexpected Navigation
**Symptoms**: Clicking something navigates to an unexpected page, or a redirect occurs

**Recovery**:
1. Check the current URL — determine where you ended up
2. If redirected to login: authentication may have expired — re-authenticate
3. If redirected to an error page: note the error, navigate back, try a different approach
4. Use browser back (Alt+Left) to return to the previous page
5. If in a new tab: use `browser_tab_list` to find your original tab

### 4. Stale/Changed Page State
**Symptoms**: Elements that were visible are now gone, content has changed, or actions don't have the expected effect

**Recovery**:
1. Take a fresh snapshot to see the current state
2. The page may have auto-refreshed or content loaded dynamically
3. Re-identify the target elements in the new snapshot
4. If a form was being filled, check which fields retained their values

### 5. Rate Limiting / Throttling
**Symptoms**: "Too many requests", "Slow down", pages loading slowly, or CAPTCHA challenges

**Recovery**:
1. Pause for 30-60 seconds before retrying
2. Reduce the pace of actions
3. If CAPTCHA appears, defer to user (see captcha-detection skill)
4. Consider whether the task can be split across multiple sessions

### 6. Session Expiration
**Symptoms**: Redirected to login page mid-task, "Session expired" messages, logged out unexpectedly

**Recovery**:
1. Re-authenticate using saved credentials
2. Navigate back to the page where work was interrupted
3. Check if any progress was saved (e.g., draft emails, partially submitted forms)

### 7. JavaScript Errors / Broken UI
**Symptoms**: Page layout broken, buttons don't respond, infinite loading spinners

**Recovery**:
1. Refresh the page (F5 or Ctrl+R via `browser_press_key`)
2. If refresh doesn't help, try a hard refresh (Ctrl+Shift+R)
3. Clear the page state by navigating away and back
4. Try the same action on a different page or section of the site

## General Recovery Workflow

```
1. DETECT: Something went wrong (action failed, unexpected state)
2. DIAGNOSE: Take snapshot + screenshot to understand current state
3. IDENTIFY: Determine the error type (from the categories above)
4. RECOVER: Apply the appropriate recovery strategy
5. VERIFY: Take another snapshot to confirm recovery worked
6. RESUME: Continue with the original task from the last known good state
```

## Prevention Tips

- Take snapshots frequently to maintain awareness of page state
- Wait for loading indicators to disappear before interacting
- Verify actions succeeded before proceeding to the next step
- Don't navigate away from pages with unsaved work
- Keep track of progress so you can resume if interrupted

## When to Escalate to User

Escalate and ask the user for help when:
- CAPTCHA or human verification is required
- Login credentials are needed
- Payment information is required
- The same error occurs 3+ times despite recovery attempts
- The page content is unexpected and you can't determine the correct course of action
- A confirmation dialog asks about an irreversible action you're unsure about
