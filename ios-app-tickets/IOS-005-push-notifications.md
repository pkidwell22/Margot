# IOS-005: Push Notifications (APNs)

**Status**: 🔲 Not Started  
**Effort**: 3-4 hours  
**Priority**: P1 (Mobile-Specific Feature)  
**Dependencies**: IOS-001, IOS-006 (Backend endpoints)

---

## Objective

Implement Apple Push Notification service (APNs) integration so Margot can send notifications to the iOS app when async tasks complete (Deep Research finished, email sent, etc.).

---

## Overview

### Flow

```
1. App launches → Requests notification permission
2. iOS returns device token → App sends to backend
3. Backend stores device token in database
4. User requests async task (e.g., "Research X and email me")
5. Task completes → Backend sends push via APNs
6. iPhone receives notification → User taps → Opens app
```

### Requirements

- Apple Developer Program ✅
- APNs key or certificate
- Backend APNs integration (IOS-006)

---

## Tasks

### 1. Enable Push Notifications Capability

In Xcode:

1. Select project → Signing & Capabilities
2. Click "+ Capability"
3. Add "Push Notifications"
4. Add "Background Modes" → Check "Remote notifications"

This adds entitlements to your app.

### 2. Create APNs Key (Apple Developer Portal)

1. Go to https://developer.apple.com/account/resources/authkeys/list
2. Click "+" to create a new key
3. Name it "Margot APNs Key"
4. Check "Apple Push Notifications service (APNs)"
5. Click Continue → Register → Download
6. Save the `.p8` file securely
7. Note the **Key ID** and your **Team ID**

Store these for the backend (IOS-006):
- Key file: `AuthKey_XXXXXXXXXX.p8`
- Key ID: `XXXXXXXXXX`
- Team ID: Found in Membership details

### 3. Push Notification Models

Create `Models/PushNotification.swift`:

```swift
import Foundation

struct DeviceRegistration: Codable {
    let deviceToken: String
    let userId: String
    let platform: String
    let appVersion: String
    
    enum CodingKeys: String, CodingKey {
        case deviceToken = "device_token"
        case userId = "user_id"
        case platform
        case appVersion = "app_version"
    }
}

struct PushPayload: Codable {
    let aps: APSPayload
    let conversationId: String?
    let actionType: String?
    
    enum CodingKeys: String, CodingKey {
        case aps
        case conversationId = "conversation_id"
        case actionType = "action_type"
    }
}

struct APSPayload: Codable {
    let alert: APSAlert
    let badge: Int?
    let sound: String?
    let category: String?
}

struct APSAlert: Codable {
    let title: String
    let body: String
    let subtitle: String?
}
```

### 4. Push Manager Service

Create `Services/PushManager.swift`:

```swift
import Foundation
import UserNotifications
import UIKit

class PushManager: NSObject, ObservableObject {
    static let shared = PushManager()
    
    @Published var isRegistered = false
    @Published var deviceToken: String?
    @Published var permissionStatus: UNAuthorizationStatus = .notDetermined
    
    private override init() {
        super.init()
    }
    
    // MARK: - Permission Request
    
    func requestPermission() async -> Bool {
        let center = UNUserNotificationCenter.current()
        
        do {
            let granted = try await center.requestAuthorization(options: [.alert, .badge, .sound])
            
            if granted {
                await MainActor.run {
                    UIApplication.shared.registerForRemoteNotifications()
                }
            }
            
            await updatePermissionStatus()
            return granted
        } catch {
            print("[PUSH] Permission request failed: \(error)")
            return false
        }
    }
    
    func updatePermissionStatus() async {
        let center = UNUserNotificationCenter.current()
        let settings = await center.notificationSettings()
        
        await MainActor.run {
            permissionStatus = settings.authorizationStatus
        }
    }
    
    // MARK: - Device Token Handling
    
    func handleDeviceToken(_ deviceToken: Data) {
        let token = deviceToken.map { String(format: "%02.2hhx", $0) }.joined()
        
        self.deviceToken = token
        print("[PUSH] Device token: \(token)")
        
        // Register with backend
        Task {
            await registerWithBackend(token: token)
        }
    }
    
    func handleRegistrationError(_ error: Error) {
        print("[PUSH] Registration failed: \(error)")
        isRegistered = false
    }
    
    // MARK: - Backend Registration
    
    private func registerWithBackend(token: String) async {
        guard let url = URL(string: "\(Constants.baseURL)/api/mobile/register-device") else {
            print("[PUSH] Invalid registration URL")
            return
        }
        
        let registration = DeviceRegistration(
            deviceToken: token,
            userId: Constants.defaultUserId,
            platform: "ios",
            appVersion: Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
        )
        
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        
        do {
            request.httpBody = try JSONEncoder().encode(registration)
            
            let (_, response) = try await URLSession.shared.data(for: request)
            
            if let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 {
                await MainActor.run {
                    isRegistered = true
                }
                print("[PUSH] Successfully registered with backend")
            } else {
                print("[PUSH] Backend registration failed")
            }
        } catch {
            print("[PUSH] Registration error: \(error)")
        }
    }
    
    // MARK: - Notification Handling
    
    func handleNotification(_ userInfo: [AnyHashable: Any], completion: @escaping () -> Void) {
        print("[PUSH] Received notification: \(userInfo)")
        
        // Parse conversation ID if present
        if let conversationId = userInfo["conversation_id"] as? String {
            // Navigate to conversation
            NotificationCenter.default.post(
                name: .openConversation,
                object: nil,
                userInfo: ["conversationId": conversationId]
            )
        }
        
        completion()
    }
}

// MARK: - UNUserNotificationCenterDelegate

extension PushManager: UNUserNotificationCenterDelegate {
    // Handle notification when app is in foreground
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification,
        withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
    ) {
        // Show banner even when app is open
        completionHandler([.banner, .sound, .badge])
    }
    
    // Handle notification tap
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse,
        withCompletionHandler completionHandler: @escaping () -> Void
    ) {
        let userInfo = response.notification.request.content.userInfo
        handleNotification(userInfo, completion: completionHandler)
    }
}

// MARK: - Notification Names

extension Notification.Name {
    static let openConversation = Notification.Name("openConversation")
}
```

### 5. Update App Delegate

Create `AppDelegate.swift`:

```swift
import UIKit
import UserNotifications

class AppDelegate: NSObject, UIApplicationDelegate {
    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        // Set notification delegate
        UNUserNotificationCenter.current().delegate = PushManager.shared
        
        return true
    }
    
    // Handle device token
    func application(
        _ application: UIApplication,
        didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data
    ) {
        PushManager.shared.handleDeviceToken(deviceToken)
    }
    
    // Handle registration error
    func application(
        _ application: UIApplication,
        didFailToRegisterForRemoteNotificationsWithError error: Error
    ) {
        PushManager.shared.handleRegistrationError(error)
    }
}
```

### 6. Update MargotApp

Update `MargotApp.swift`:

```swift
import SwiftUI

@main
struct MargotApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) var appDelegate
    @StateObject private var apiClient = APIClient.shared
    @StateObject private var pushManager = PushManager.shared
    
    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(apiClient)
                .environmentObject(pushManager)
                .preferredColorScheme(.dark)
                .task {
                    // Check backend connection
                    await apiClient.checkHealth()
                    
                    // Request push notification permission
                    await pushManager.requestPermission()
                }
        }
    }
}
```

### 7. Notification Permission UI

Create `Views/Components/NotificationBanner.swift`:

```swift
import SwiftUI

struct NotificationPermissionBanner: View {
    @EnvironmentObject var pushManager: PushManager
    @State private var isVisible = true
    
    var body: some View {
        if isVisible && pushManager.permissionStatus == .notDetermined {
            HStack(spacing: 12) {
                Image(systemName: "bell.badge")
                    .font(.title2)
                    .foregroundColor(.margotGreen)
                
                VStack(alignment: .leading, spacing: 2) {
                    Text("Enable Notifications")
                        .font(.subheadline)
                        .fontWeight(.semibold)
                        .foregroundColor(.margotText)
                    
                    Text("Get notified when tasks complete")
                        .font(.caption)
                        .foregroundColor(.margotTextMuted)
                }
                
                Spacer()
                
                Button("Enable") {
                    Task {
                        await pushManager.requestPermission()
                        withAnimation {
                            isVisible = false
                        }
                    }
                }
                .buttonStyle(.bordered)
                .tint(.margotGreen)
                .controlSize(.small)
                
                Button(action: { withAnimation { isVisible = false } }) {
                    Image(systemName: "xmark")
                        .foregroundColor(.margotTextMuted)
                }
            }
            .padding()
            .background(Color.margotInputBackground)
            .clipShape(RoundedRectangle(cornerRadius: 12))
            .padding(.horizontal)
            .transition(.move(edge: .top).combined(with: .opacity))
        }
    }
}
```

### 8. Add Banner to ChatView

In `Views/ChatView.swift`, add the banner above messages:

```swift
VStack(spacing: 0) {
    // Header
    header
    
    // Notification permission banner
    NotificationPermissionBanner()
        .environmentObject(pushManager)
    
    // Messages
    ScrollViewReader { proxy in
        // ...
    }
    
    // Input
    // ...
}
```

### 9. Handle Deep Link from Notification

Update `ContentView.swift`:

```swift
import SwiftUI

struct ContentView: View {
    @EnvironmentObject var apiClient: APIClient
    @State private var targetConversationId: String?
    
    var body: some View {
        Group {
            if apiClient.isConnected {
                ChatView(initialConversationId: targetConversationId)
            } else {
                ConnectionView()
            }
        }
        .preferredColorScheme(.dark)
        .onReceive(NotificationCenter.default.publisher(for: .openConversation)) { notification in
            if let conversationId = notification.userInfo?["conversationId"] as? String {
                targetConversationId = conversationId
            }
        }
    }
}
```

---

## APNs Payload Examples

### Task Complete Notification

```json
{
    "aps": {
        "alert": {
            "title": "Research Complete",
            "body": "Your deep research on 'AI trends 2025' is ready",
            "subtitle": "Margot"
        },
        "sound": "default",
        "badge": 1
    },
    "conversation_id": "abc123",
    "action_type": "deep_research_complete"
}
```

### Email Sent Notification

```json
{
    "aps": {
        "alert": {
            "title": "Email Sent",
            "body": "Gate Depot November report sent to your email",
            "subtitle": "Margot"
        },
        "sound": "default"
    },
    "conversation_id": "def456",
    "action_type": "email_sent"
}
```

---

## Verification

### Success Criteria

- [ ] Permission prompt appears on first launch
- [ ] Device token is successfully generated
- [ ] Token is registered with backend
- [ ] Test notification received (use backend test endpoint)
- [ ] Tapping notification opens correct conversation
- [ ] Notifications appear when app is in foreground

### Test Cases

1. **First Launch**: Permission dialog appears
2. **Allow Notifications**: Token is logged and sent to backend
3. **Deny Notifications**: App works without push (graceful degradation)
4. **Background Notification**: Appears in notification center
5. **Foreground Notification**: Banner appears in-app

### Debug Commands

```swift
// Print current device token
print(PushManager.shared.deviceToken ?? "No token")

// Check permission status
print(PushManager.shared.permissionStatus)
```

---

## Notes

- Device tokens can change - app re-registers on each launch
- APNs requires real device - simulators don't support push
- Backend needs APNs key configured (see IOS-006)
- Badge count should be cleared when app opens

---

## Next Ticket

→ **IOS-006**: Backend Mobile Endpoints
