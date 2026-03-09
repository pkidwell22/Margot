---
name: modal-dialog
description: Handling modals, popups, tooltips, dropdowns, toasts, confirmation dialogs, and overlay elements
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
  - close popup
  - dismiss dialog
  - modal window
  - popup appeared
  - overlay blocking
  - confirmation dialog
domains: []
url_patterns: []
tags:
  - modal
  - dialog
  - popup
  - overlay
  - dropdown
max_context_tokens: 1100
allowed_tools:
  - browser_click
  - browser_press_key
  - browser_snapshot
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - modal-dialog

---

# Modal & Dialog Handling

## Modal Types

### Confirmation Dialogs
- "Are you sure?" / "Confirm delete?" / "Discard changes?" style prompts
- Usually have two buttons: "Confirm" / "OK" / "Yes" and "Cancel" / "No"
- Choose the appropriate button based on the intended action

### Alert/Information Dialogs
- Single "OK" or "Got it" button
- Click the button to dismiss and continue

### Login/Signup Prompts
- Overlays asking to sign in or create an account to continue
- Look for "Close" (X) button, "Not now" / "Skip" / "Maybe later" link
- If login is required for the task, proceed with authentication
- If login is blocking but not required, dismiss the prompt

### Newsletter/Promotion Popups
- "Subscribe to our newsletter", "Get 10% off" overlay popups
- Usually appear after a few seconds or on scroll
- Look for: close button (X), "No thanks", "Close", or click outside the overlay
- Some have a backdrop/overlay div — clicking the backdrop may dismiss it

### Notification Permission Prompts
- Browser-level "Allow notifications?" prompts
- These are native browser dialogs and may not be visible in the accessibility tree
- Look for "Block" or "Deny" button to dismiss
- Some sites show a custom pre-prompt before the native one — dismiss the custom one first

### Cookie Consent (covered in cookie-consent skill)
- See the dedicated cookie-consent skill for detailed handling

## Detection

In the page snapshot, modals typically appear as:
- Elements with `role="dialog"` or `role="alertdialog"`
- Elements with high z-index that overlay other content
- Elements with "modal" or "dialog" in their class names or IDs
- A backdrop/overlay element behind the modal (often a semi-transparent dark div)
- Focus trapped within the modal (other page elements may not be interactive)

## Dismissal Strategies (in priority order)

1. **Close button (X)**: Look for a button with "×", "Close", or an X icon, typically in the top-right corner of the modal
2. **"No thanks" / "Skip" / "Dismiss"**: Secondary action button that closes without accepting
3. **Escape key**: Press `Escape` — many modals respect this keyboard shortcut
4. **Click backdrop**: Click the semi-transparent overlay behind the modal (not always supported)
5. **Tab + Enter**: Tab to the close/cancel button and press Enter

## Handling Stacked Modals

Some sites show multiple overlays (e.g., cookie consent + newsletter popup):
1. Handle the topmost modal first (the one visually in front)
2. After dismissing, snapshot again to check for additional modals
3. Repeat until the main page content is accessible

## Gotchas

- **Non-dismissible modals**: Some modals don't have a close button and require completing an action (e.g., accepting terms). Look for any required interaction.
- **Delayed modals**: Some popups appear after 10-30 seconds or after scrolling — if a modal appears mid-task, handle it and then resume
- **Modals in iframes**: Some modals render in iframes — they may appear as separate frame content in the snapshot
- **Exit-intent popups**: Triggered when the mouse moves toward the browser tab bar (e.g., "Wait! Before you go...") — dismiss with close button or Escape
- **Behind-modal scrolling**: The main page may scroll behind the modal — this doesn't mean the modal is dismissed
- **Focus trap**: While a modal is open, Tab/Shift+Tab cycles only within the modal elements — this is normal accessibility behavior

## Tips

- Always take a fresh snapshot after dismissing a modal to confirm it's gone
- If a modal reappears after dismissal, it may be cookie-dependent — the site may keep showing it until its cookie is set
- Some modals have timers and auto-dismiss — wait a few seconds before intervening
- For complex modals with forms, treat them like mini-pages and use standard form-filling techniques
