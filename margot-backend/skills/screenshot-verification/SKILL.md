---
name: screenshot-verification
description: Using screenshots and snapshots to verify browser actions succeeded, detect visual state changes, and confirm expected page content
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
  - verify page
  - check if it worked
  - confirm action
  - take screenshot
  - page looks wrong
  - verify state
  - did that work
domains: []
url_patterns: []
tags:
  - screenshot
  - verification
  - visual
  - confirmation
  - snapshot
max_context_tokens: 1300
allowed_tools:
  - browser_snapshot
  - browser_take_screenshot
  - browser_wait_for
  - browser_navigate
  - browser_click
force_inject: false
available_only: false
slash_commands:
  - screenshot-verification

---

# Screenshot & Verification

## Core Principle: Snapshot → Act → Verify

Every meaningful browser action should follow this cycle:

1. **Snapshot before**: Capture the current state (accessibility tree or screenshot) to understand what you're working with
2. **Act**: Perform the action (click, type, navigate, submit)
3. **Verify after**: Take a new snapshot or screenshot to confirm the action had the expected effect
4. **Decide**: If verification fails, enter error recovery; if it passes, proceed to the next step

Never assume an action succeeded just because no error was thrown. Silent failures are common in browser automation.

## Snapshot vs Screenshot

### Accessibility Tree Snapshot (`browser_snapshot`)
- Returns structured text representation of the page (element refs, labels, roles)
- Best for: verifying element presence, checking text content, confirming navigation
- Lightweight — uses fewer tokens than a screenshot
- **Use this as the default verification method**

### Visual Screenshot (`browser_take_screenshot`)
- Returns an image of the visible viewport
- Best for: verifying visual layout, checking that modals/popups appeared or dismissed, confirming content that isn't in the accessibility tree (canvas, images, charts)
- Heavier on tokens — use when snapshot alone isn't sufficient
- Useful when the page state is ambiguous from the accessibility tree alone

## Verification Patterns

### After Navigation
- Verify the URL changed to the expected destination
- Check that page-specific elements are present (e.g., dashboard heading, profile name)
- If the page requires loading, wait for key content before snapshotting

### After Form Submission
- Look for success indicators: "Thank you", "Submitted", "Confirmation", green checkmarks
- Check for error indicators: red text, "Please fix the following errors", field highlighting
- Verify the URL changed (many forms redirect on success)
- If no visible feedback, check the network or look for subtle UI changes (button text changing to "Submitted", spinner disappearing)

### After Click Actions
- Verify the expected UI change occurred: menu opened, modal appeared, tab switched, accordion expanded
- If clicking a toggle, confirm the new state (checkbox checked, switch on/off, dropdown expanded)
- If clicking a link, verify navigation occurred

### After Login
- Look for user-specific elements: avatar, display name, "Welcome back", dashboard content
- Confirm you're NOT still on the login page
- Check for error messages near the login form if login may have failed

### After Data Entry
- Re-snapshot and verify the field contains the expected value
- Some fields transform input (phone number formatting, date formatting) — verify the displayed value matches intent
- For dropdowns/selects, confirm the selected option text matches what was intended

## What to Check For

### Success Indicators
- URL matches expected pattern
- Page title changed appropriately
- Expected text/headings are present in snapshot
- New elements appeared (confirmation message, next step in wizard)
- Previous elements disappeared (loading spinner, modal overlay)

### Failure Indicators
- URL didn't change, or redirected to an error/login page
- Error messages appeared anywhere on the page
- Form fields are highlighted in red
- The same page/state is showing (action had no effect)
- An unexpected modal or popup appeared (CAPTCHA, paywall, cookie consent blocking the view)
- Loading spinner persists for more than 10 seconds

## Multi-Step Verification

For complex workflows (multi-step forms, checkout flows, wizard UIs):

1. Verify each step completed before proceeding to the next
2. Track progress indicators (step numbers, progress bars, breadcrumbs)
3. If a step fails verification, do NOT proceed — diagnose and retry that step first
4. At the end of the workflow, verify the final confirmation/success state

## Gotchas

- **Dynamic content**: Some pages update via AJAX after actions — wait 1-2 seconds before the verification snapshot
- **Animations**: CSS transitions can make elements temporarily invisible or mis-positioned — wait for animations to complete
- **Toasts/notifications**: Success messages often appear briefly then auto-dismiss — capture them quickly or check for their presence immediately after the action
- **Lazy loading**: Content below the fold may not load until scrolled into view — scroll if needed before verifying
- **SPA navigation**: Single-page apps may update content without changing the URL — rely on content verification, not just URL checks
- **Cached states**: The browser may show cached content after navigation — look for fresh, action-specific indicators rather than generic page elements

## Tips

- Default to `browser_snapshot` for verification — it's faster and uses fewer tokens
- Use `browser_take_screenshot` when you need visual confirmation or the accessibility tree doesn't capture the relevant state
- After any form submission, always check for both success AND error indicators before concluding the result
- When verifying in rapid succession, add a brief wait between action and verification to let the page update
- If a verification snapshot looks identical to the pre-action snapshot, the action likely had no effect — investigate
