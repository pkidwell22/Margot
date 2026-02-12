# TICKET-07: iOS APNs Registration + Token Sync

**Priority**: High  
**Effort**: 60 minutes  
**Risk**: Medium (app lifecycle + token updates)  
**Status**: Ready for Implementation  
**Depends on**: TICKET-06

---

## Overview

Implement iOS APNs registration and synchronize the device token to backend.

---

## Files

Update:
- `IOS-BROWSER/Margot/Margot/Services/NotificationManager.swift`
- `IOS-BROWSER/Margot/Margot/Services/NotificationDelegate.swift`
- app entry/delegate bridge (`MargotApp.swift` or equivalent app lifecycle file)

---

## iOS Flow

1. Request notification authorization (existing flow).
2. Call `UIApplication.shared.registerForRemoteNotifications()`.
3. On success callback:
   - convert device token `Data` to hex string
   - upload token to backend endpoint from TICKET-06.
4. On failure callback:
   - log non-sensitive error
   - keep WS path functional.

Token refresh triggers:
- app launch
- app foreground
- auth session change (login/logout)

Callback contract (UIApplicationDelegate):
- `application(_:didRegisterForRemoteNotificationsWithDeviceToken:)`
- `application(_:didFailToRegisterForRemoteNotificationsWithError:)`

Token conversion:

```swift
let token = deviceToken.map { String(format: "%02.2hhx", $0) }.joined()
```

---

## Client Payload Metadata

Send with token:
- user id
- app version/build
- iOS version
- device model
- bundle id
- APNs environment

Suggested environment detection:
- Debug/TestFlight internal: `sandbox`
- App Store production build: `production`

---

## Networking Example

Upload request body from iOS:

```json
{
  "user_id": "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e",
  "token": "ab12cd34...",
  "apns_environment": "sandbox",
  "bundle_id": "com.mountainmeadowsystems.margot",
  "app_version": "1.2.0 (45)",
  "device_model": "iPhone16,2",
  "os_version": "iOS 18.2"
}
```

---

## Manual Verification Steps

1. Launch app on real device.
2. Accept notification prompt.
3. Verify token upload endpoint returns 200.
4. Force-close app and relaunch; verify upsert path still returns 200.
5. Logout/login; verify refresh/deactivate flow.

Build command:

```bash
cd /Users/user/Projects/Margot/margot/IOS-BROWSER/Margot
xcodebuild -scheme Margot -sdk iphonesimulator -destination 'platform=iOS Simulator,name=iPhone 17 Pro' build
```

---

## Claude Code Pitfalls / Clarifications

- APNs token callbacks do not fire on simulator for real push delivery behavior; use a physical device for final validation.
- Keep APNs registration independent from WS connection lifecycle; WS reconnect failures must not block token sync.
- Token string can change across reinstalls or OS restores; always upsert, never assume stable token per user forever.

---

## Success Criteria

- [ ] APNs registration callback is wired and firing.
- [ ] Token upload to backend succeeds.
- [ ] Token refresh logic handles repeat launches cleanly.
- [ ] If APNs registration fails, WS notifications still work.
