# iOS-026: Lock Portrait Orientation - Disable Landscape Mode

**Priority:** High  
**Effort:** Low (15 minutes)  
**Component:** Project settings / `MargotApp.swift`  
**Created:** 2026-01-28

---

## Problem

When the user rotates their phone to landscape orientation, the app attempts to adjust but the layout becomes "out of whack" - UI elements are misaligned, spacing is wrong, and the experience is broken. Rather than spending time fixing landscape layout, we should lock the app to portrait mode only.

## Current Behavior

- App supports both portrait and landscape orientations
- Rotating to landscape causes layout issues:
  - Input bar positioning problems
  - Message bubbles stretch incorrectly
  - Header buttons may overlap or misposition
  - Overall UI becomes unusable

## Expected Behavior

- App locked to portrait orientation only
- Rotating phone to landscape has no effect on the app
- Clean, consistent portrait-only experience

## Technical Approach

### Option A: Info.plist (Recommended)

Set supported orientations in Xcode project settings or Info.plist:

```xml
<!-- Info.plist -->
<key>UISupportedInterfaceOrientations</key>
<array>
    <string>UIInterfaceOrientationPortrait</string>
</array>
<key>UISupportedInterfaceOrientations~ipad</key>
<array>
    <string>UIInterfaceOrientationPortrait</string>
    <string>UIInterfaceOrientationPortraitUpsideDown</string>
</array>
```

### Option B: AppDelegate

If using AppDelegate:

```swift
// AppDelegate.swift
func application(_ application: UIApplication, 
                 supportedInterfaceOrientationsFor window: UIWindow?) -> UIInterfaceOrientationMask {
    return .portrait
}
```

### Option C: SceneDelegate (if using scenes)

```swift
// In scene configuration
func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options connectionOptions: UIScene.ConnectionOptions) {
    guard let windowScene = (scene as? UIWindowScene) else { return }
    windowScene.requestGeometryUpdate(.iOS(interfaceOrientations: .portrait))
}
```

## Implementation Steps

1. Open Xcode project
2. Select the Margot target
3. Go to General tab → Deployment Info
4. Under "Device Orientation", uncheck:
   - Landscape Left
   - Landscape Right
5. Keep checked:
   - Portrait
   - (Optionally Portrait Upside Down for accessibility)
6. Build and test

## Acceptance Criteria

- [ ] App stays in portrait when phone rotated to landscape
- [ ] No orientation change animation when rotating
- [ ] Works on all supported iPhone models
- [ ] No Xcode warnings about orientation settings
- [ ] App still works correctly in portrait after attempting rotation

## Files to Modify

- `Margot.xcodeproj` - Project settings (Device Orientation)
- OR `Info.plist` - UISupportedInterfaceOrientations

## Testing

1. Launch app in portrait
2. Rotate phone to landscape left
3. Verify app remains in portrait
4. Rotate phone to landscape right
5. Verify app remains in portrait
6. Verify no visual glitches or layout jumps

## Notes

This is the pragmatic solution. Landscape mode would require significant additional development for a chat interface that works well in portrait. Users expect messaging apps to be portrait-only (Messages, WhatsApp, etc.).

Future consideration: If iPad support is added, may want landscape there. Can use `~ipad` suffix in Info.plist to differentiate.
