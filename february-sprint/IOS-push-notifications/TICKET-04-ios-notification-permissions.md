# TICKET-04: iOS Local Notification Permissions + Display

**Priority**: High
**Effort**: 30 minutes
**Risk**: Low (standard iOS APIs, no external dependencies)
**Status**: Ready for Implementation
**Depends on**: None (iOS-side work, backend tickets 01-03 needed for end-to-end)

---

## Overview

Set up `UNUserNotificationCenter` in the Margot iOS app so it can request notification permissions on first launch and display local notifications with appropriate categories, sounds, and actions. This ticket does NOT handle receiving notifications from the backend — it just prepares the iOS notification infrastructure.

Local notifications displayed via `UNUserNotificationCenter` are visually identical to APNs push notifications (banners, lock screen, badge, sound) without requiring Apple Push Notification certificates or a relay server.

---

## iOS App Context

**App location**: `IOS-BROWSER/Margot/Margot/`

**Current structure** (relevant files):
- `MargotApp.swift` — Pure SwiftUI `@main` entry point, no AppDelegate
- `Services/` — `APIClient.swift`, `SSEClient.swift`, `ConnectionMonitor.swift`, etc.
- `ViewModels/AppSettings.swift` — `@Observable`, uses `@AppStorage` for persistence
- `ViewModels/AppState.swift` — `@Observable`, global app state
- `Views/SettingsView.swift` — Settings UI, uses `@Environment(AppSettings.self)`
- `Utilities/Constants.swift` — `Constants.API.defaultBaseURL`, etc.

**Patterns to follow**:
- All ViewModels/services use `@Observable` (not `ObservableObject`/`@Published`)
- Dependency injection via `.environment()` (not `.environmentObject()`)
- Existing `MargotApp.swift` uses `@State` for `appState`, `appSettings`, `chatViewModel`

**No AppDelegate exists.** The app is pure SwiftUI lifecycle. To receive `UNUserNotificationCenterDelegate` callbacks, we'll use `@UIApplicationDelegateAdaptor` to introduce a lightweight delegate solely for notification handling.

---

## Implementation

### 1. NotificationManager Service

**File**: `Services/NotificationManager.swift`

```swift
import Foundation
import UserNotifications
import SwiftUI

/// Manages local notification permissions, display, and category registration.
///
/// Uses @Observable to match the app's existing pattern (AppState, AppSettings, etc.).
/// Injected via .environment(notificationManager) in MargotApp.
@MainActor
@Observable
final class NotificationManager {
    static let shared = NotificationManager()

    var isAuthorized = false
    var authorizationStatus: UNAuthorizationStatus = .notDetermined
    var badgeCount = 0

    private init() {}

    // MARK: - Permission Request

    /// Request notification permissions. Call on first launch or from settings.
    func requestAuthorization() async {
        let center = UNUserNotificationCenter.current()

        do {
            let granted = try await center.requestAuthorization(
                options: [.alert, .sound, .badge]
            )
            isAuthorized = granted

            if granted {
                registerCategories()
                print("[NOTIFICATIONS] Authorization granted")
            } else {
                print("[NOTIFICATIONS] Authorization denied")
            }
        } catch {
            print("[NOTIFICATIONS] Authorization error: \(error)")
        }
    }

    /// Check current authorization status (call on app launch).
    func checkAuthorizationStatus() async {
        let settings = await UNUserNotificationCenter.current().notificationSettings()
        authorizationStatus = settings.authorizationStatus
        isAuthorized = settings.authorizationStatus == .authorized
    }

    // MARK: - Notification Categories

    /// Register notification categories with actions.
    func registerCategories() {
        let replyAction = UNTextInputNotificationAction(
            identifier: "REPLY_ACTION",
            title: "Reply",
            options: [],
            textInputButtonTitle: "Send",
            textInputPlaceholder: "Reply to Margot..."
        )

        let dismissAction = UNNotificationAction(
            identifier: "DISMISS_ACTION",
            title: "Dismiss",
            options: .destructive
        )

        let margotCategory = UNNotificationCategory(
            identifier: "MARGOT_MESSAGE",
            actions: [replyAction, dismissAction],
            intentIdentifiers: [],
            options: [.customDismissAction]
        )

        let alertCategory = UNNotificationCategory(
            identifier: "MARGOT_ALERT",
            actions: [replyAction, dismissAction],
            intentIdentifiers: [],
            options: [.customDismissAction]
        )

        UNUserNotificationCenter.current().setNotificationCategories([
            margotCategory,
            alertCategory,
        ])

        print("[NOTIFICATIONS] Categories registered: MARGOT_MESSAGE, MARGOT_ALERT")
    }

    // MARK: - Display Local Notification

    /// Display a local notification from a backend payload.
    func showNotification(
        id: String,
        title: String,
        body: String,
        priority: String = "normal",
        category: String = "MARGOT_MESSAGE",
        metadata: [String: String]? = nil
    ) {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        content.categoryIdentifier = category
        content.sound = prioritySound(for: priority)

        // Store metadata for reply handling
        var userInfo: [String: Any] = [
            "notification_id": id,
            "priority": priority,
        ]
        if let metadata = metadata {
            userInfo["metadata"] = metadata
        }
        content.userInfo = userInfo

        // Deliver immediately (nil trigger = immediate)
        let request = UNNotificationRequest(
            identifier: id,
            content: content,
            trigger: nil
        )

        UNUserNotificationCenter.current().add(request) { error in
            if let error = error {
                print("[NOTIFICATIONS] Failed to show notification: \(error)")
            } else {
                print("[NOTIFICATIONS] Displayed: \(title)")
            }
        }

        incrementBadge()
    }

    // MARK: - Badge Management

    func incrementBadge() {
        badgeCount += 1
        UNUserNotificationCenter.current().setBadgeCount(badgeCount)
    }

    func clearBadge() {
        badgeCount = 0
        UNUserNotificationCenter.current().setBadgeCount(0)
    }

    // MARK: - Priority Sound Mapping

    /// Maps notification priority to a sound.
    ///
    /// NOTE: `.defaultCritical` requires the Critical Alerts entitlement from Apple
    /// (com.apple.developer.usernotifications.critical-alerts). Without it, iOS
    /// silently downgrades to `.default`. For v1, we map "critical" to `.default`
    /// and add a note. If critical bypass of DND is needed later, apply for the
    /// entitlement through Apple Developer.
    private func prioritySound(for priority: String) -> UNNotificationSound {
        switch priority {
        case "critical", "high":
            // Both use default sound. Critical alerts require Apple entitlement.
            return .default
        case "low":
            // Silent FYI notifications.
            return .none
        default: // "normal"
            return .default
        }
    }
}
```

### 2. Notification Delegate

Since the app has no `AppDelegate.swift`, we introduce one via `@UIApplicationDelegateAdaptor` — the standard SwiftUI pattern for handling `UNUserNotificationCenterDelegate` callbacks.

**File**: `Services/NotificationDelegate.swift`

```swift
import UIKit
import UserNotifications

/// Lightweight AppDelegate introduced solely for UNUserNotificationCenterDelegate.
///
/// The Margot app uses pure SwiftUI lifecycle (@main struct MargotApp: App).
/// This delegate is bridged in via @UIApplicationDelegateAdaptor in MargotApp.swift.
class NotificationDelegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {

    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        UNUserNotificationCenter.current().delegate = self
        return true
    }

    // MARK: - Foreground Notification Display

    /// Show notifications even when app is in foreground.
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification,
        withCompletionHandler completionHandler: @escaping (UNPresentationOptions) -> Void
    ) {
        // Show banner + sound even when app is open
        completionHandler([.banner, .sound])
    }

    // MARK: - Notification Response Handling

    /// Handle user interaction with notification (tap, reply, dismiss).
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse,
        withCompletionHandler completionHandler: @escaping () -> Void
    ) {
        let actionIdentifier = response.actionIdentifier
        let userInfo = response.notification.request.content.userInfo
        let notificationId = userInfo["notification_id"] as? String ?? "unknown"
        let metadata = userInfo["metadata"] as? [String: String]

        switch actionIdentifier {
        case "REPLY_ACTION":
            if let textResponse = response as? UNTextInputNotificationResponse {
                let replyText = textResponse.userText
                print("[NOTIFICATIONS] Reply to \(notificationId): \(replyText)")
                // Reply handling implemented in TICKET-06
                NotificationCenter.default.post(
                    name: .margotNotificationReply,
                    object: nil,
                    userInfo: [
                        "notification_id": notificationId,
                        "reply_text": replyText,
                        "conversation_id": metadata?["conversation_id"] as Any,
                    ]
                )
            }

        case UNNotificationDefaultActionIdentifier:
            // User tapped the notification — open the app
            print("[NOTIFICATIONS] Tapped notification \(notificationId)")
            NotificationCenter.default.post(
                name: .margotNotificationTapped,
                object: nil,
                userInfo: [
                    "notification_id": notificationId,
                    "conversation_id": metadata?["conversation_id"] as Any,
                ]
            )

        case "DISMISS_ACTION":
            print("[NOTIFICATIONS] Dismissed notification \(notificationId)")

        default:
            break
        }

        completionHandler()
    }
}

// MARK: - Notification Names

extension Notification.Name {
    static let margotNotificationReply = Notification.Name("margotNotificationReply")
    static let margotNotificationTapped = Notification.Name("margotNotificationTapped")
    static let margotNavigateToConversation = Notification.Name("margotNavigateToConversation")
}
```

### 3. MargotApp.swift — Wire Up Delegate + Permissions

Add the delegate adaptor and notification setup. Minimal changes to existing file:

```swift
@main
struct MargotApp: App {
    // NEW: Bridge in notification delegate for UNUserNotificationCenterDelegate
    @UIApplicationDelegateAdaptor(NotificationDelegate.self) var notificationDelegate

    @Environment(\.scenePhase) private var scenePhase
    @State private var appState = AppState()
    @State private var appSettings = AppSettings()
    @State private var chatViewModel = ChatViewModel()
    // NEW:
    @State private var notificationManager = NotificationManager.shared

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environment(appState)
                .environment(appSettings)
                .environment(chatViewModel)
                // NEW:
                .environment(notificationManager)
                .preferredColorScheme(.dark)
                .task {
                    // Bind settings to chat view model for dynamic reading
                    chatViewModel.bind(settings: appSettings)

                    // Check backend connection
                    await appState.connectionMonitor.checkBackend()

                    // NEW: Notification setup
                    await notificationManager.checkAuthorizationStatus()
                    if notificationManager.isAuthorized {
                        // Ensure action categories are registered on every launch.
                        notificationManager.registerCategories()
                    } else if notificationManager.authorizationStatus == .notDetermined {
                        await notificationManager.requestAuthorization()
                    }
                }
                .onChange(of: scenePhase) { _, newPhase in
                    handleScenePhaseChange(newPhase)
                }
        }
    }

    private func handleScenePhaseChange(_ phase: ScenePhase) {
        switch phase {
        case .active:
            Task { await appState.connectionMonitor.checkBackend() }
            // NEW: Clear badge when app becomes active
            notificationManager.clearBadge()
        case .background:
            if !chatViewModel.isStreamInitializing {
                chatViewModel.cancelStream()
            }
        case .inactive:
            break
        @unknown default:
            break
        }
    }
}
```

### 4. Settings View — Permission Status

Add a notification section to `SettingsView.swift`. Match existing section style:

```swift
// Add after existing sections, before the close of `List`:
Section {
    HStack {
        Label("Notifications", systemImage: "bell.fill")
            .foregroundStyle(.primary.opacity(Constants.UI.textPrimary))
        Spacer()
        if notificationManager.isAuthorized {
            Text("Enabled")
                .foregroundStyle(.green)
                .font(.caption)
        } else {
            Text("Disabled")
                .foregroundStyle(.red)
                .font(.caption)
        }
    }
    .listRowBackground(Color.white.opacity(0.05))

    if !notificationManager.isAuthorized {
        Button {
            Haptics.light()
            Task { await notificationManager.requestAuthorization() }
        } label: {
            Label("Enable Notifications", systemImage: "bell.badge")
        }
        .listRowBackground(Color.white.opacity(0.05))
    }
} header: {
    Text("Notifications")
}
```

Also add to the SettingsView struct:

```swift
@Environment(NotificationManager.self) private var notificationManager
```

---

## Notification Categories

| Category | Use Case | Actions |
|----------|----------|---------|
| `MARGOT_MESSAGE` | Standard proactive message | Reply, Dismiss |
| `MARGOT_ALERT` | High/critical priority alert | Reply, Dismiss |

Both categories support inline text reply via `UNTextInputNotificationAction`.

---

## Priority → Sound Mapping

| Priority | Sound | Notes |
|----------|-------|-------|
| `critical` | `.default` | True critical alerts require Apple entitlement; not available in v1 |
| `high` | `.default` | Standard notification sound |
| `normal` | `.default` | Standard notification sound |
| `low` | `.none` | Silent FYI; still appears in notification center/banner |

### Supplementary Clarifications (Common Misreads)

- Do not create a new top-level `AppDelegate.swift`; use `Services/NotificationDelegate.swift` and wire it via `@UIApplicationDelegateAdaptor`.
- Keep `Notification.Name` constants in one place (`NotificationDelegate.swift`) to avoid duplicate symbol definitions across files.
- iOS will not re-show the permission prompt after denial; if denied, send users to app settings instead of repeatedly calling `requestAuthorization()`.

---

## Testing

```
1. Launch app → notification permission prompt should appear
2. Grant permission → Settings should show "Enabled"
3. Test manual notification display:
   - In debug, call NotificationManager.shared.showNotification(...)
   - Verify banner appears with correct title/body
4. Test foreground display:
   - With app open, trigger notification → should show banner overlay
5. Test notification tap:
   - Trigger notification, lock device, tap notification → should open app
   - Verify .margotNotificationTapped posts
6. Test reply action:
   - Pull down on notification → "Reply" action with text field
   - Type reply → .margotNotificationReply fires (full flow in TICKET-06)
7. Badge:
   - Receive 3 notifications → badge shows "3"
   - Open app → badge clears
```

---

## Success Criteria

- [ ] `@UIApplicationDelegateAdaptor` wired in MargotApp.swift
- [ ] Permission dialog appears on first launch
- [ ] `notificationManager.isAuthorized` reflects actual permission state
- [ ] Categories registered with Reply and Dismiss actions
- [ ] `showNotification()` displays local notification with correct title, body, sound
- [ ] Foreground notifications display as banners (not suppressed)
- [ ] Notification tap posts `.margotNotificationTapped`
- [ ] Reply action captures text and posts `.margotNotificationReply`
- [ ] Badge increments on notification, clears on foreground
- [ ] Settings view shows current notification permission status

---

## Rollback

- Delete `Services/NotificationManager.swift`
- Delete `Services/NotificationDelegate.swift`
- Revert `MargotApp.swift` (remove delegate adaptor, notificationManager state, permission task, badge clear)
- Revert `SettingsView.swift` (remove notification section + environment)
