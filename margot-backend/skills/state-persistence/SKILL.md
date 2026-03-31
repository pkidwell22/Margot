---
name: state-persistence
description: Saving and restoring browser session state including cookies, auth tokens, localStorage, and session context across automation runs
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
  - save session
  - keep me logged in
  - restore session
  - session expired
  - stay signed in
  - remember login
  - cookies
domains: []
url_patterns: []
tags:
  - session
  - cookies
  - persistence
  - state
  - authentication
max_context_tokens: 1200
allowed_tools:
  - browser_navigate
  - browser_snapshot
  - browser_click
  - browser_wait_for
  - browser_take_screenshot
force_inject: false
available_only: false
slash_commands:
  - state-persistence

---

# State Persistence

## Why State Persistence Matters

Re-authenticating to websites on every automation run wastes time, triggers rate limits, and increases the chance of bot detection. Preserving session state (cookies, auth tokens, localStorage) allows the browser to resume as if no interruption occurred.

## Types of Browser State

### Cookies
- Most authentication relies on session cookies (e.g., `session_id`, `auth_token`, `_ga`)
- Cookies have expiration dates — session cookies expire when the browser closes; persistent cookies survive across sessions
- Some cookies are HttpOnly (not accessible via JavaScript) and Secure (HTTPS only)
- Preserving cookies is the most important aspect of state persistence

### localStorage / sessionStorage
- localStorage persists until explicitly cleared — survives browser restarts
- sessionStorage is tab-scoped and clears when the tab closes
- Some apps store auth tokens, user preferences, or feature flags in localStorage
- Preserving localStorage is important for apps that rely on it for authentication

### IndexedDB
- Used by heavier web apps (Gmail, Google Docs, Slack) for offline data and caching
- Larger storage capacity than localStorage
- Less commonly critical for authentication, but can affect app initialization speed

### Service Workers / Cache
- Service workers handle offline functionality and push notifications
- Cache storage holds cached responses for faster page loads
- Typically not critical for session persistence but can affect app behavior

## Session Lifecycle

### Fresh Session (First Visit)
1. Navigate to the site — no stored state
2. Complete authentication (login, OAuth, etc.)
3. The site sets session cookies and possibly localStorage tokens
4. Browser automation profile now has valid session state
5. This state persists as long as the browser profile is maintained

### Resuming a Session
1. Launch browser with the existing profile/cookies
2. Navigate to the site — cookies are sent automatically
3. Check if the session is still valid (look for logged-in indicators)
4. If valid: proceed with the task
5. If expired: re-authenticate and the new session state will persist

### Session Expiration
- Sessions expire based on server-side timeouts, cookie expiry, or token lifetimes
- Common lifetimes: 30 minutes (short session), 7 days (remember me), 30 days (persistent login)
- Signs of expiration: redirect to login, "Session expired" message, 401/403 responses

## Browser Profile Strategy

The managed browser (isolated Chrome profile) maintains its own state directory:

- Cookies, localStorage, IndexedDB, and cache are all tied to the browser profile
- As long as the same profile directory is used, state persists across automation runs
- Using an isolated profile means automation state never leaks into the user's personal browser

### Profile Best Practices
- Use a dedicated profile for automation — never share with personal browsing
- The profile directory accumulates state over time — cookies, cache, history
- If state becomes corrupted or problematic, the profile can be reset (but all sessions will need re-authentication)

## Maintaining Sessions

### "Remember Me" / "Stay Signed In"
- Always check the "Remember me" or "Keep me signed in" checkbox during login when available
- This typically sets a longer-lived persistent cookie (days or weeks instead of minutes)
- Significantly reduces the frequency of re-authentication

### Session Refresh Patterns
- Some sites refresh sessions automatically on activity — just visiting the site extends the session
- Others require explicit refresh (re-clicking "Stay signed in" or re-entering credentials periodically)
- For critical workflows, check session validity at the start of each run before beginning the task

### Multi-Site Sessions
- Each site's cookies are domain-scoped — they don't interfere with each other
- A single browser profile can maintain active sessions on many sites simultaneously
- OAuth/SSO providers (Google, GitHub) often maintain their own session, making re-auth across linked sites faster

## Detecting Session State

### Quick Session Check
1. Navigate to a page that requires authentication (e.g., the site's dashboard or settings page)
2. Take a snapshot
3. Check for one of:
   - Logged-in indicators (username, avatar, dashboard content) → session is valid
   - Login page or redirect → session has expired
   - Partial content with auth prompts → session may be degraded

### Graceful Re-Authentication
If a session has expired mid-task:
1. Detect the expired state (redirect to login, error message)
2. Complete the login flow
3. After successful login, navigate back to where the task was interrupted
4. Resume the task — don't restart from the beginning if progress was made

## Gotchas

- **Cookie consent interactions**: Dismissing or accepting cookie banners can affect which cookies are set — always accept cookies to maintain a full session
- **Incognito/private mode**: These modes discard all state on close — never use incognito for persistent sessions
- **Cross-domain cookies**: Third-party cookie restrictions (increasingly common in modern browsers) can break SSO flows — the managed browser may need specific settings
- **Token rotation**: Some sites rotate session tokens on each request — stale tokens from a previous run may not work; navigate fresh to trigger rotation
- **Multi-factor re-verification**: Even with a valid session, some sensitive actions trigger MFA re-verification — be prepared to defer to the user
- **Profile disk space**: Over time, cache and IndexedDB can grow significantly — periodic cleanup may be needed, but be careful not to clear cookies

## Tips

- Always check "Remember me" when logging in for automation accounts
- Test session validity at the start of every automation run — it takes 5 seconds and saves frustration
- If a site consistently expires sessions quickly, check if there's a "Stay signed in" option you missed
- Keep track of which sites are authenticated in the current profile — maintain a mental inventory
- When a session expires, don't panic — re-authenticate, navigate back, and resume rather than restarting the entire task
