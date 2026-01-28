# iOS-017: Broaden ATS Exceptions for Dynamic Server URLs

## Overview
Info.plist only allows HTTP for `100.109.119.79`. If users change `serverBaseURL` to a different Tailscale IP, ATS blocks the connection.

## Priority
🟢 **P3 - LOW** - Only affects users who change default URL

## Estimated Effort
15 minutes

## Dependencies
None - standalone configuration

---

## Problem

**Current Info.plist:**
```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSExceptionDomains</key>
    <dict>
        <key>100.109.119.79</key>  <!-- Only this IP allowed! -->
        <dict>
            <key>NSExceptionAllowsInsecureHTTPLoads</key>
            <true/>
        </dict>
    </dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
</dict>
```

If user sets `serverBaseURL` to `http://100.100.50.25:8000` (different Tailscale node), ATS blocks it.

---

## Solutions

### Option A: Allow All Local Network (Recommended for Dev)
```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
    <key>NSAllowsArbitraryLoadsInWebContent</key>
    <false/>
</dict>
```
This allows HTTP to:
- All `192.168.*.*` addresses
- All `10.*.*.*` addresses  
- All `172.16-31.*.*` addresses
- All `100.64-127.*.*` addresses (Tailscale CGNAT range!)
- localhost/127.0.0.1

**Limitation:** Tailscale uses `100.64.0.0/10` which is in CGNAT range. `NSAllowsLocalNetworking` *should* cover this, but behavior can vary.

### Option B: Add Tailscale Range Exception
```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSExceptionDomains</key>
    <dict>
        <!-- Tailscale IPs typically start with 100. -->
        <key>100</key>
        <dict>
            <key>NSExceptionAllowsInsecureHTTPLoads</key>
            <true/>
            <key>NSIncludesSubdomains</key>
            <true/>
        </dict>
    </dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
</dict>
```

**Note:** ATS domain exceptions don't work with IP wildcards - only exact domains/IPs.

### Option C: Allow Arbitrary Loads (Development Only!)
```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSAllowsArbitraryLoads</key>
    <true/>
</dict>
```

⚠️ **Warning:** This allows HTTP to *any* server. Apple may reject App Store submissions with this setting unless justified.

### Option D: Use HTTPS (Best for Production)
Long-term, the backend should serve HTTPS via:
- Self-signed cert (requires trust on iOS)
- Let's Encrypt with a real domain
- Tailscale HTTPS (MagicDNS provides `*.ts.net` certs)

Then iOS app uses `https://` URLs and no ATS exceptions needed.

---

## Recommended Approach

For development/personal use:
1. Use **Option A** (`NSAllowsLocalNetworking`) as primary
2. Keep the specific IP exception as fallback
3. Document that users may need to add exceptions

```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
    <key>NSExceptionDomains</key>
    <dict>
        <!-- Default Tailscale IP -->
        <key>100.109.119.79</key>
        <dict>
            <key>NSExceptionAllowsInsecureHTTPLoads</key>
            <true/>
        </dict>
    </dict>
</dict>
```

For production:
- Migrate backend to HTTPS
- Use Tailscale MagicDNS (`margot.tail12345.ts.net`)
- Remove ATS exceptions entirely

---

## Files to Modify
1. `Info.plist` - Update NSAppTransportSecurity

---

## Testing
1. Set `serverBaseURL` to a different Tailscale IP
2. Check connection - should succeed with broader ATS
3. Verify original IP still works
4. Test with localhost if running backend locally

---

## Acceptance Criteria
- [ ] Can connect to any Tailscale IP (100.x.x.x range)
- [ ] Original default IP still works
- [ ] Clear documentation of ATS configuration
