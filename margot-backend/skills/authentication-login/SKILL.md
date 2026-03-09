---
name: authentication-login
description: Handling login forms, OAuth flows, SSO, two-factor authentication, and session management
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
  - log in
  - sign in
  - authenticate
  - login page
  - enter credentials
  - oauth
domains: []
url_patterns:
  - /login**
  - /signin**
  - /auth**
  - /sso**
  - /oauth**
tags:
  - login
  - authentication
  - oauth
  - sso
  - credentials
max_context_tokens: 1300
allowed_tools:
  - browser_navigate
  - browser_click
  - browser_type
  - browser_press_key
  - browser_snapshot
  - browser_wait_for
  - browser_tab_list
  - browser_tab_select
force_inject: false
available_only: false
slash_commands:
  - authentication-login

---

# Authentication & Login Handling

## Login Form Patterns

### Standard Username/Password
1. Navigate to the login page
2. Find the username/email field (usually first text input, or labeled "Email", "Username")
3. Click and type the username
4. Find the password field (input with type="password")
5. Click and type the password
6. Click "Sign In" / "Log In" / "Submit" button, or press Enter
7. Wait for redirect to dashboard/home page

### Two-Step Login (Email First, Then Password)
- Some sites (Google, Microsoft) ask for email first, then show the password field on a second screen
- Enter email, click "Next", wait for password field to appear, then enter password

### Social/OAuth Login ("Sign in with Google/GitHub/etc.")
- Click the OAuth provider button (e.g., "Sign in with Google")
- A popup window or redirect occurs to the provider's auth page
- User may need to select their account, grant permissions
- After auth, the popup closes or redirects back to the original site
- **Tab management**: Use `browser_tab_list` and `browser_tab_select` to switch between the main page and the OAuth popup

### SSO (Single Sign-On)
- Enterprise SSO often redirects through an identity provider (Okta, Azure AD, Auth0)
- The flow is: click login → redirect to IdP → enter credentials at IdP → redirect back
- May involve multiple redirects — wait for each page to load fully

## Two-Factor Authentication (2FA)

If 2FA is triggered:
1. Detect the 2FA prompt (look for text like "verification code", "two-factor", "authenticator")
2. **Stop and ask the user** — automated 2FA bypass is not supported
3. Common 2FA types: SMS code, authenticator app code, email code, push notification, security key
4. Wait for the user to provide the code or complete the 2FA step manually
5. After 2FA is completed, continue with the post-login workflow

## CAPTCHA at Login

If CAPTCHA appears during login:
1. Detect CAPTCHA presence (reCAPTCHA widget, hCaptcha, image challenge)
2. **Stop and report to user** — do not attempt to solve CAPTCHAs
3. Wait for user to complete the CAPTCHA manually
4. After CAPTCHA is solved, continue with form submission

## Session Management

- After successful login, the session is maintained via cookies
- If redirected to a login page unexpectedly, the session may have expired
- Some sites have "Remember me" / "Stay signed in" checkboxes — check these to extend session duration
- Multi-tab login: logging into a site in one tab should propagate to other tabs on the same domain

## Gotchas

- **Pre-filled fields**: Some login forms auto-fill saved credentials — check if fields already have values before typing
- **Password managers**: Browser password manager overlays can interfere with automation — dismiss any suggestions
- **Login rate limiting**: Multiple failed login attempts may trigger lockout or CAPTCHA
- **Redirect chains**: Login flows can involve 3-5 redirects — wait for the final destination page
- **OAuth popups**: These open in new windows/tabs — ensure you switch to the correct tab after auth completes
- **Cookie consent before login**: Some sites show a cookie consent dialog on the login page — dismiss it first
- **Hidden password toggle**: "Show password" icon may accidentally be clicked during automation

## Tips

- Never type credentials without confirming the correct page/domain is loaded (security)
- After login, verify success by checking for user-specific elements (avatar, username display, dashboard content)
- If login fails, look for error messages near the form to identify the issue
- Use the `browser_tab_list` tool to track open tabs during OAuth flows
