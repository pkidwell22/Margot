# IOS-043: Configure ATS with Debug/Release Separation

## Priority: MEDIUM
## Effort: 30 minutes
## Type: Security Enhancement

---

## Problem

The current `Info.plist` uses `NSAllowsArbitraryLoads = true`, which:
1. Disables App Transport Security globally
2. Would be rejected by App Store review
3. Is overly permissive for production use

While Tailscale provides WireGuard encryption at the network layer (making HTTP actually secure), the configuration should reflect proper iOS security practices.

## Current Configuration

```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSAllowsArbitraryLoads</key>
    <true/>  <!-- ❌ Too permissive -->
    <key>NSAllowsLocalNetworking</key>
    <true/>
    <key>NSExceptionDomains</key>
    <dict>
        <key>100.109.119.79</key>
        <dict>
            <key>NSExceptionAllowsInsecureHTTPLoads</key>
            <true/>
            <key>NSIncludesSubdomains</key>
            <true/>
        </dict>
        <key>localhost</key>
        <dict>
            <key>NSExceptionAllowsInsecureHTTPLoads</key>
            <true/>
            <key>NSIncludesSubdomains</key>
            <true/>
        </dict>
    </dict>
</dict>
```

## Solution

1. Remove `NSAllowsArbitraryLoads`
2. Keep specific exception domains for Tailscale and localhost
3. Add Xcode build configuration to optionally re-enable for Debug builds
4. Document the security rationale

## Implementation

### Step 1: Update Info.plist

Remove `NSAllowsArbitraryLoads` and rely on exception domains:

```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
    <key>NSExceptionDomains</key>
    <dict>
        <!-- Tailscale IP for backend -->
        <key>100.109.119.79</key>
        <dict>
            <key>NSExceptionAllowsInsecureHTTPLoads</key>
            <true/>
            <key>NSIncludesSubdomains</key>
            <true/>
        </dict>
        <!-- Localhost for simulator testing -->
        <key>localhost</key>
        <dict>
            <key>NSExceptionAllowsInsecureHTTPLoads</key>
            <true/>
            <key>NSIncludesSubdomains</key>
            <true/>
        </dict>
        <!-- CDN for Vega-Lite charts -->
        <key>cdn.jsdelivr.net</key>
        <dict>
            <key>NSExceptionAllowsInsecureHTTPLoads</key>
            <false/>
            <key>NSExceptionRequiresForwardSecrecy</key>
            <true/>
        </dict>
    </dict>
</dict>
```

### Step 2: Add Build Configuration (Optional)

If you need arbitrary loads for development/testing with different backends:

1. In Xcode, go to Project > Build Settings
2. Add User-Defined Setting: `ALLOW_ARBITRARY_LOADS`
   - Debug: `YES`
   - Release: `NO`

3. Create `Info-Debug.plist` with `NSAllowsArbitraryLoads = $(ALLOW_ARBITRARY_LOADS)`

**Note**: This step is optional. The exception domains approach is sufficient for your Tailscale setup.

### Step 3: Update Constants.swift Documentation

Add comment explaining the networking setup:

```swift
enum API {
    /// Default Tailscale IP for backend connection
    /// 
    /// Security Note: While this uses HTTP, Tailscale provides WireGuard
    /// encryption at the network layer. The connection is end-to-end encrypted
    /// between devices on the Tailscale network.
    /// 
    /// ATS exception is configured in Info.plist for this specific IP.
    static let defaultBaseURL = "http://100.109.119.79:8000"
}
```

## Testing

1. **Tailscale connection**: App should connect to backend normally
2. **Localhost (simulator)**: Should work for local development
3. **Vega-Lite charts**: Should load from CDN (HTTPS)
4. **Random HTTP sites**: Should be blocked (test by trying to load http://example.com in a WKWebView)

## Security Rationale

| Connection | Protocol | Encryption | Notes |
|------------|----------|------------|-------|
| Backend (Tailscale) | HTTP | WireGuard | Encrypted at network layer |
| Localhost | HTTP | N/A | Local only, no network exposure |
| CDN (jsdelivr) | HTTPS | TLS | Standard web security |
| Other sites | HTTPS required | TLS | ATS enforced |

## Acceptance Criteria

- [ ] `NSAllowsArbitraryLoads` removed from Info.plist
- [ ] Backend connection works via Tailscale IP exception
- [ ] Localhost works for simulator testing
- [ ] Vega-Lite charts load from CDN
- [ ] App would pass basic App Store ATS review (exception domains are allowed with justification)
- [ ] Security rationale documented in code comments
