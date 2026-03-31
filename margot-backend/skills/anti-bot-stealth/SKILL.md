---
name: anti-bot-stealth
description: Avoiding bot detection including browser fingerprinting, rate limiting, behavioral patterns, and stealth configuration best practices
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
  - bot detected
  - blocked by site
  - access denied
  - rate limited
  - captcha keeps appearing
  - detected as bot
  - fingerprint
domains: []
url_patterns: []
tags:
  - stealth
  - anti-bot
  - detection
  - fingerprint
  - rate-limit
max_context_tokens: 1200
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_snapshot
  - browser_wait_for
  - browser_take_screenshot
force_inject: false
available_only: false
slash_commands:
  - anti-bot-stealth

---

# Anti-Bot & Stealth

## Bot Detection Signals

Websites detect automated browsers through several categories of signals. Understanding them helps avoid triggering detection.

### Browser Fingerprinting
- **WebDriver flag**: Automated browsers set `navigator.webdriver = true` — this is the single most common detection vector
- **Missing plugins**: Real browsers have plugins (PDF viewer, etc.); headless browsers often have an empty plugin list
- **User agent anomalies**: Headless Chrome user agents can include "HeadlessChrome" or lack expected browser tokens
- **Canvas/WebGL fingerprinting**: Headless browsers produce different rendering outputs than real browsers
- **Screen/window dimensions**: Zero-sized screens or windows with unusual aspect ratios signal automation

### Behavioral Signals
- **Inhuman speed**: Clicking, typing, or navigating faster than a human can is a strong signal — real users take time between actions
- **Perfect timing**: Actions at exactly regular intervals (every 500ms) look robotic — real user timing has natural variance
- **No mouse movement**: Jumping directly to click targets without any cursor movement path
- **No scroll patterns**: Humans scroll naturally while reading; bots often jump directly to elements
- **No idle time**: Real users pause to read, think, and decide — constant rapid action is suspicious
- **Linear navigation**: Always following the same path through a site without any deviation

### Network Signals
- **Request patterns**: Making many requests in rapid succession without pausing
- **Missing headers**: Automated requests may lack headers that real browsers send (Accept-Language, Referer, etc.)
- **Cookie handling**: Not accepting or returning cookies properly

## Behavioral Mitigation

These are the techniques within the browser agent's control:

### Pace Actions Like a Human
- Add brief random delays between actions (0.5-2 seconds between clicks)
- Type text at a realistic speed rather than pasting instantly — if the tool supports character-by-character typing, prefer it
- After navigating to a new page, pause briefly before interacting (as if reading the page)
- Vary the timing — don't use the exact same delay every time

### Simulate Natural Browsing
- If visiting a site for the first time, spend a moment on the homepage before navigating deeper
- Scroll through content rather than jumping directly to elements far down the page
- When filling forms, move through fields in the natural order (top to bottom, left to right)
- Occasionally pause between form fields as a real user would

### Respect Rate Limits
- If you receive a 429 (Too Many Requests) response or see a rate limit message, stop and wait before retrying — typically 30-60 seconds minimum
- Space out repeated requests to the same domain
- Avoid refreshing pages rapidly
- If a site shows "Slow down" or similar messaging, increase delays between all subsequent actions

### Handle Soft Blocks
- If a CAPTCHA appears, stop and defer to the user (see captcha-detection skill)
- If redirected to a "verify you're human" page, report it to the user
- If content loads but is partial or different than expected, the site may be serving a bot-specific version — try again with more natural behavior

## Session and Cookie Hygiene

- Accept cookie consent prompts when they appear — refusing cookies or ignoring the prompt can flag the session
- Maintain cookies across the session — don't clear them between page loads
- If the site sets a session cookie, preserve it — losing the session mid-flow looks suspicious
- If re-visiting a site in a later session, loading saved cookies/auth state reduces detection risk

## What to Do When Detected

### Signs of Detection
- Unexpected CAPTCHA challenges
- "Access Denied" or 403 Forbidden pages
- Redirect to a "Please verify you're human" interstitial
- Content loads but looks different than expected (empty results, restricted content)
- Sudden logout or session invalidation
- Rate limit error messages

### Recovery Steps
1. Stop all actions immediately — continuing after detection makes it worse
2. Wait 30-60 seconds before any further interaction
3. Report to the user that the site appears to have detected automation
4. If CAPTCHA appeared, defer to user to solve it
5. After recovery, slow down the pace of all subsequent actions
6. If detection persists, the task may need to be completed manually by the user

## Gotchas

- **Progressive detection**: Some sites don't block immediately — they accumulate signals and trigger detection after several suspicious actions. Behaving well at the start but rushing later can still get caught
- **Site-specific thresholds**: What triggers detection on one site may be fine on another — LinkedIn is very aggressive, Wikipedia is very permissive
- **IP reputation**: If many automated requests have come from the same IP, even well-behaved automation may be flagged — this is outside the browser agent's control
- **CAPTCHA fatigue**: Repeatedly failing or deferring CAPTCHAs on the same site may escalate to harder CAPTCHAs or full blocks
- **JavaScript challenges**: Some sites run JavaScript challenges in the background — headless browsers that don't execute JavaScript properly will fail these silently

## Tips

- When in doubt, go slower — it's better to take 30 seconds extra than to get blocked
- Treat every site interaction as if a human is watching — would this sequence of actions look normal?
- If a task requires visiting many pages on the same site, spread the work over time rather than doing it all at once
- For sites known to be aggressive about bot detection (LinkedIn, Amazon, Google), use extra caution with timing and behavior
- If the user asks you to do something that would require bypassing bot detection (solving CAPTCHAs, spoofing fingerprints), explain that this isn't supported and suggest alternatives
