---
name: captcha-detection
description: Detecting CAPTCHAs, bot detection challenges, and anti-automation measures, and appropriate response strategies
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
  - captcha
  - bot detection
  - verify human
  - security challenge
  - blocked by site
  - access denied
domains: []
url_patterns: []
tags:
  - captcha
  - security
  - bot-detection
  - verification
max_context_tokens: 1000
allowed_tools:
  - browser_snapshot
  - browser_take_screenshot
  - browser_wait_for
force_inject: false
available_only: false
slash_commands:
  - captcha-detection

---

# CAPTCHA & Bot Detection Handling

## Detection Indicators

Look for these signs in the page snapshot or screenshot:

**CAPTCHA types**:
- **reCAPTCHA v2** ("I'm not a robot" checkbox): An iframe with `recaptcha` in the source, a checkbox widget, and potentially image challenge grids
- **reCAPTCHA v3**: Invisible — runs silently in the background. You won't see a widget, but may get blocked if the score is too low
- **hCaptcha**: Similar to reCAPTCHA v2 but with the hCaptcha branding. Shows image selection challenges
- **Cloudflare Turnstile**: A small interactive widget, usually says "Verify you are human"
- **Image challenges**: "Select all images with traffic lights/crosswalks/buses" grids
- **Text CAPTCHAs**: Distorted text that must be read and typed
- **Math CAPTCHAs**: Simple arithmetic problems to solve
- **Audio CAPTCHAs**: An audio button that plays distorted spoken characters

**Bot detection pages**:
- Cloudflare "Checking your browser" interstitial (usually resolves automatically — wait 3-5 seconds)
- "Access Denied" / "403 Forbidden" pages
- "Please verify you are a human" full-page challenges
- "Unusual traffic from your computer" warnings (Google)
- Blank pages or redirects to error pages after what should be normal navigation

## Response Strategy

**Rule: NEVER attempt to solve or bypass CAPTCHAs. Always defer to the user.**

When a CAPTCHA or bot detection challenge is detected:

1. **Identify** the specific type of challenge
2. **Report to the user**: "A CAPTCHA/verification challenge has appeared on the page. I cannot solve this automatically."
3. **Wait for user action**: The user must solve the CAPTCHA manually
4. **Resume after resolution**: Once the user confirms the CAPTCHA is solved, take a fresh snapshot and continue with the task

For **Cloudflare "Checking your browser"** interstitials:
- These often resolve automatically within 3-5 seconds
- Wait and take a new snapshot — if the page loads normally, continue
- If it doesn't resolve, report to the user

## Prevention Tips

- **Slow down**: Rapid, sequential page loads are a primary trigger for bot detection
- **Consistent behavior**: Erratic navigation patterns (jumping between unrelated pages) can trigger detection
- **Session continuity**: Maintaining cookies and a consistent session reduces challenges
- **Avoid parallel requests**: Don't open many tabs simultaneously to the same domain

## Gotchas

- **Invisible CAPTCHAs**: reCAPTCHA v3 and some Turnstile implementations are invisible — you may get blocked without seeing any challenge
- **CAPTCHA on submit**: Some sites only show CAPTCHA when a form submit button is clicked, not on page load
- **CAPTCHA in iframes**: CAPTCHAs are typically embedded in iframes — they may not appear clearly in the accessibility tree
- **False positives**: Some sites show CAPTCHA-like verification that isn't actually CAPTCHA (e.g., "click here to continue" buttons) — these can be safely clicked
- **Rate limit vs. CAPTCHA**: Distinguish between temporary rate limiting (try again in X minutes) and CAPTCHA challenges (requires human verification)
