---
name: cookie-consent
description: Handling cookie consent banners, GDPR popups, and privacy dialogs across websites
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
  - cookie popup
  - accept cookies
  - dismiss cookie
  - consent banner
  - gdpr popup
  - privacy dialog
domains: []
url_patterns: []
tags:
  - cookies
  - consent
  - privacy
  - gdpr
  - popup
max_context_tokens: 1000
allowed_tools:
  - browser_click
  - browser_snapshot
  - browser_press_key
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - cookie-consent

---

# Cookie Consent & Privacy Dialog Handling

## Overview

Cookie consent banners appear on most websites, especially those complying with GDPR, CCPA, or ePrivacy regulations. They block interaction with the page until dismissed and must be handled before proceeding with any other task.

## Detection

Look for these indicators in the page snapshot:
- Dialog or banner elements with text containing: "cookie", "consent", "privacy", "accept", "agree", "preferences"
- Overlay/backdrop elements that dim the background
- Elements with roles: `dialog`, `alertdialog`, `banner`
- Common CMP (Consent Management Platform) identifiers: OneTrust, CookieBot, Quantcast, TrustArc, Didomi, Osano

## Common Button Patterns

**Always prefer the most privacy-preserving option** when dismissing consent dialogs:

1. **"Reject All" / "Decline" / "Deny"** — best option, click this if available
2. **"Accept Necessary Only" / "Essential Only"** — good fallback
3. **"Manage Preferences"** then uncheck all optional categories, then "Save" — if no reject button
4. **"Accept All"** — last resort if no other option dismisses the dialog

**Button text variations by language**:
- English: Accept, Accept All, Reject All, Decline, Agree, I Agree, Got it, OK, Continue
- German: Alle akzeptieren, Alle ablehnen, Einverstanden
- French: Tout accepter, Tout refuser, J'accepte
- Spanish: Aceptar todo, Rechazar todo

## Common CMP Frameworks

**OneTrust**: Banner at bottom with "Accept All Cookies" and a settings gear icon. The reject option is often behind "Cookie Settings" or "Manage Preferences".

**CookieBot**: Dialog with category checkboxes (Necessary, Preferences, Statistics, Marketing). "Allow selection" saves checked choices, "Allow all" accepts everything.

**Quantcast (GDPR)**: Full-screen overlay with "AGREE" prominent and "Manage choices" as smaller text.

**Google Consent**: "Before you continue" dialog on Google properties with "Accept all" and "Reject all" buttons.

## Workflow

1. Take a snapshot after page load
2. Look for consent-related dialog elements in the accessibility tree
3. If found, click the most privacy-preserving dismiss button
4. Take another snapshot to verify the dialog is gone
5. If the dialog persists, try pressing Escape or looking for a close (X) button
6. Proceed with the main task only after the consent dialog is dismissed

## Gotchas

- Some consent dialogs have multiple steps (first a summary, then detailed preferences)
- The "X" close button may not actually dismiss the consent — it may just minimize it
- Some sites re-show the consent banner on every page if "Reject" was chosen (they use session-only cookies)
- Consent dialogs can appear inside iframes — check for iframe-based overlays
- Some banners slide in after a delay (1-3 seconds) — take a fresh snapshot if one wasn't visible initially
