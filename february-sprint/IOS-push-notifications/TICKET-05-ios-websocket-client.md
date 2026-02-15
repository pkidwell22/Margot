# TICKET-05: iOS WebSocket Client + Background Handling

**Priority**: High
**Effort**: 45 minutes
**Risk**: Medium (background execution on iOS is nuanced)
**Status**: Ready for Implementation
**Depends on**: TICKET-02 (Backend WebSocket Endpoint), TICKET-04 (iOS Notification Permissions)

---

## Overview

Create a persistent WebSocket connection from the Margot iOS app to the backend's `/api/ws/notifications` endpoint (TICKET-02) over the Tailscale network. When the backend pushes a notification payload, the WebSocket client hands it to `NotificationManager` (TICKET-04) to display a local notification.

The connection must survive app backgrounding and automatically reconnect on network changes or disconnections.

---

## iOS App Context

**App location**: `IOS-BROWSER/Margot/Margot/`

**Current structure** (relevant files):
- `MargotApp.swift` — Pure SwiftUI `@main` entry point, uses `@State` + `.environment()` injection
- `Services/NotificationDelegate.swift` — `@UIApplicationDelegateAdaptor` from TICKET-04
- `Services/NotificationManager.swift` — `@Observable`, notification display from TICKET-04
- `Services/ConnectionMonitor.swift` — Existing backend health check (pattern reference)
- `ViewModels/AppSettings.swift` — `@Observable`, `serverBaseURL` via `@AppStorage`, `userId` via `@AppStorage`
- `ViewModels/AppState.swift` — `@Observable`, global state with `connectionMonitor`
- `Views/SettingsView.swift` — Uses `@Environment(AppSettings.self)`, `@Environment(AppState.self)`
- `Utilities/Constants.swift` — `Constants.API.defaultBaseURL` (`http://100.109.119.79:8000`)
- `Info.plist` — ATS exceptions for Tailscale IP and localhost

**Patterns to follow**:
- All ViewModels/services use `@Observable` (NOT `ObservableObject`/`@Published`)
- Dependency injection via `.environment()` (NOT `.environmentObject()`)
- Base URL read from `UserDefaults.standard.string(forKey: "serverBaseURL")` at call time (see `APIClient.baseURL`)
- User ID from `AppSettings.userId` (defaults to `AppSettings.primaryUserId`)

**Backend WebSocket protocol** (from TICKET-02):
- All messages are JSON with a `"type"` field
- Server sends: `{"type":"notification", ...}`, `{"type":"heartbeat", "timestamp":"..."}`, `{"type":"flush_complete", ...}`, `{"type":"ack", ...}`
- Client sends: `{"type":"ack", "notification_id":"..."}`, `{"type":"pong"}`
- Heartbeat is JSON `{"type":"heartbeat"}`, NOT a plain string
- Pong response is JSON `{"type":"pong"}`, NOT a plain string

---

## Implementation

### 1. WebSocketManager Service

**File**: `Services/WebSocketManager.swift`

```swift
import Foundation
import SwiftUI

/// Manages persistent WebSocket connection for receiving notifications from Margot backend.
///
/// Uses @Observable to match the app's existing pattern (AppState, AppSettings, etc.).
/// Injected via .environment(webSocketManager) in MargotApp.
@MainActor
@Observable
final class WebSocketManager {
    static let shared = WebSocketManager()

    var isConnected = false
    var connectionState: ConnectionState = .disconnected

    enum ConnectionState: String {
        case disconnected = "Disconnected"
        case connecting = "Connecting..."
        case connected = "Connected"
        case reconnecting = "Reconnecting..."
    }

    private var webSocketTask: URLSessionWebSocketTask?
    private var urlSession: URLSession?
    private var reconnectTask: Task<Void, Never>?
    private var pingTask: Task<Void, Never>?

    // Reconnection config
    private var reconnectAttempt = 0
    private let maxReconnectDelay: TimeInterval = 120  // 2 minutes max
    private let baseReconnectDelay: TimeInterval = 2   // Start at 2 seconds

    private init() {}

    // MARK: - Connection Lifecycle

    /// Connect to the backend WebSocket notification endpoint.
    ///
    /// Reads base URL and user ID from the same sources as APIClient:
    /// - Base URL: UserDefaults "serverBaseURL" (falls back to Constants.API.defaultBaseURL)
    /// - User ID: UserDefaults "userId" (falls back to AppSettings.primaryUserId)
    func connect() {
        guard connectionState != .connected && connectionState != .connecting else { return }

        connectionState = .connecting

        // Build WebSocket URL from same source as APIClient
        let httpBase = UserDefaults.standard.string(forKey: "serverBaseURL")
            ?? Constants.API.defaultBaseURL
        let wsBase = httpBase
            .replacingOccurrences(of: "https://", with: "wss://")
            .replacingOccurrences(of: "http://", with: "ws://")

        let userId = UserDefaults.standard.string(forKey: "userId")
            ?? AppSettings.primaryUserId

        guard let url = URL(string: "\(wsBase)/api/ws/notifications?user_id=\(userId)") else {
            print("[WS] Invalid WebSocket URL")
            connectionState = .disconnected
            return
        }

        print("[WS] Connecting to \(url)")

        // URLSession with extended background idle mode to keep connection alive
        let config = URLSessionConfiguration.default
        config.shouldUseExtendedBackgroundIdleMode = true
        urlSession = URLSession(configuration: config)

        webSocketTask = urlSession?.webSocketTask(with: url)
        webSocketTask?.resume()

        // Start listening for messages
        receiveMessage()

        // Start client-side ping to keep connection alive
        startPingLoop()

        isConnected = true
        connectionState = .connected
        reconnectAttempt = 0

        print("[WS] Connected")
    }

    /// Disconnect from the WebSocket.
    func disconnect() {
        reconnectTask?.cancel()
        reconnectTask = nil
        pingTask?.cancel()
        pingTask = nil

        webSocketTask?.cancel(with: .normalClosure, reason: nil)
        webSocketTask = nil

        isConnected = false
        connectionState = .disconnected

        print("[WS] Disconnected")
    }

    // MARK: - Message Receiving

    private func receiveMessage() {
        webSocketTask?.receive { [weak self] result in
            Task { @MainActor in
                guard let self = self else { return }

                switch result {
                case .success(let message):
                    switch message {
                    case .string(let text):
                        self.handleMessage(text)
                    case .data(let data):
                        if let text = String(data: data, encoding: .utf8) {
                            self.handleMessage(text)
                        }
                    @unknown default:
                        break
                    }

                    // Continue listening
                    self.receiveMessage()

                case .failure(let error):
                    print("[WS] Receive error: \(error)")
                    self.handleDisconnect()
                }
            }
        }
    }

    /// Handle incoming JSON message from backend.
    ///
    /// All messages are JSON with a "type" field (TICKET-02 protocol):
    /// - "heartbeat" → respond with {"type":"pong"}
    /// - "notification" → display via NotificationManager, send ack
    /// - "flush_complete" → log only
    /// - "ack" → log only (server confirming our ack)
    private func handleMessage(_ text: String) {
        guard let data = text.data(using: .utf8),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let type = json["type"] as? String else {
            print("[WS] Unparseable message: \(text.prefix(100))")
            return
        }

        switch type {
        case "heartbeat":
            // Server keepalive — respond with JSON pong
            sendJSON(["type": "pong"])

        case "notification":
            // Parse and display notification
            handleNotificationMessage(json)

        case "flush_complete":
            let count = json["count"] as? Int ?? 0
            print("[WS] Flush complete: \(count) pending notifications delivered")

        case "ack":
            // Server acknowledging our ack — no action needed
            break

        default:
            print("[WS] Unknown message type: \(type)")
        }
    }

    /// Parse a notification message and hand to NotificationManager for display.
    private func handleNotificationMessage(_ json: [String: Any]) {
        guard let id = json["id"] as? String,
              let title = json["title"] as? String,
              let body = json["body"] as? String else {
            print("[WS] Notification missing required fields")
            return
        }

        let priority = json["priority"] as? String ?? "normal"
        let metadata = json["metadata"] as? [String: String]

        print("[WS] Received notification: \(title)")

        // Display via NotificationManager (from TICKET-04)
        NotificationManager.shared.showNotification(
            id: id,
            title: title,
            body: body,
            priority: priority,
            category: mapPriorityToCategory(priority),
            metadata: metadata
        )

        // Send delivery acknowledgment back to server
        sendJSON([
            "type": "ack",
            "notification_id": id,
        ])
    }

    // MARK: - Outbound Messages

    /// Send a JSON dictionary over the WebSocket.
    private func sendJSON(_ dict: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: dict),
              let text = String(data: data, encoding: .utf8) else { return }

        let message = URLSessionWebSocketTask.Message.string(text)
        webSocketTask?.send(message) { error in
            if let error = error {
                print("[WS] Send error: \(error)")
            }
        }
    }

    // MARK: - Keepalive Ping

    /// Send WebSocket-level ping every 30 seconds to detect dead connections.
    private func startPingLoop() {
        pingTask?.cancel()
        pingTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(nanoseconds: 30 * 1_000_000_000) // 30 seconds
                guard !Task.isCancelled else { break }

                self?.webSocketTask?.sendPing { error in
                    if let error = error {
                        print("[WS] Ping failed: \(error)")
                        Task { @MainActor in
                            self?.handleDisconnect()
                        }
                    }
                }
            }
        }
    }

    // MARK: - Reconnection

    private func handleDisconnect() {
        guard isConnected || connectionState == .reconnecting else { return }

        isConnected = false
        connectionState = .reconnecting
        pingTask?.cancel()

        webSocketTask?.cancel(with: .abnormalClosure, reason: nil)
        webSocketTask = nil

        scheduleReconnect()
    }

    private func scheduleReconnect() {
        reconnectTask?.cancel()

        reconnectTask = Task { @MainActor [weak self] in
            guard let self = self else { return }

            // Exponential backoff: 2, 4, 8, 16, 32, 64, 120 seconds
            let delay = min(
                self.baseReconnectDelay * pow(2, Double(self.reconnectAttempt)),
                self.maxReconnectDelay
            )
            self.reconnectAttempt += 1

            print("[WS] Reconnecting in \(Int(delay))s (attempt \(self.reconnectAttempt))")

            try? await Task.sleep(nanoseconds: UInt64(delay * 1_000_000_000))

            guard !Task.isCancelled else { return }

            self.connect()
        }
    }

    // MARK: - Priority Mapping

    private func mapPriorityToCategory(_ priority: String) -> String {
        switch priority {
        case "critical", "high":
            return "MARGOT_ALERT"
        default:
            return "MARGOT_MESSAGE"
        }
    }
}
```

### 2. Background Execution Strategy

iOS aggressively manages background processes. Our approach uses layered strategies:

**Strategy A — Extended Background Execution (Primary)**

The `shouldUseExtendedBackgroundIdleMode` on the URLSession config tells iOS to keep the network connection alive when the app is backgrounded. This works reliably for WebSocket connections when:
- The device is on Wi-Fi or has good cellular signal
- The app hasn't been force-killed by the user

**Strategy B — Background App Refresh (Fallback)**

When the WebSocket connection drops in the background, we use Background App Refresh to periodically reconnect and poll for queued notifications.

**Add to `Services/NotificationDelegate.swift`** (the `@UIApplicationDelegateAdaptor` from TICKET-04):

```swift
import BackgroundTasks

// Add to didFinishLaunchingWithOptions, after setting UNUserNotificationCenter.current().delegate:
BGTaskScheduler.shared.register(
    forTaskWithIdentifier: "com.margot.notificationRefresh",
    using: nil
) { task in
    self.handleBackgroundRefresh(task as! BGAppRefreshTask)
}

// Add these methods to NotificationDelegate:

func applicationDidEnterBackground(_ application: UIApplication) {
    scheduleBackgroundRefresh()
}

func scheduleBackgroundRefresh() {
    let request = BGAppRefreshTaskRequest(identifier: "com.margot.notificationRefresh")
    request.earliestBeginDate = Date(timeIntervalSinceNow: 15 * 60) // 15 minutes

    do {
        try BGTaskScheduler.shared.submit(request)
        print("[BG] Scheduled background refresh")
    } catch {
        print("[BG] Failed to schedule: \(error)")
    }
}

func handleBackgroundRefresh(_ task: BGAppRefreshTask) {
    // Schedule the next refresh
    scheduleBackgroundRefresh()

    task.expirationHandler = {
        task.setTaskCompleted(success: false)
    }

    // Reconnect WebSocket if disconnected
    Task { @MainActor in
        let ws = WebSocketManager.shared
        if !ws.isConnected {
            ws.connect()
        }
        // Give it a few seconds to receive queued notifications
        try? await Task.sleep(nanoseconds: 5_000_000_000)
        task.setTaskCompleted(success: true)
    }
}
```

**Info.plist** — Add background modes (merge with existing keys):

```xml
<key>UIBackgroundModes</key>
<array>
    <string>fetch</string>
</array>

<key>BGTaskSchedulerPermittedIdentifiers</key>
<array>
    <string>com.margot.notificationRefresh</string>
</array>
```

### 3. MargotApp.swift — Wire Up WebSocket

Minimal additions to the existing `MargotApp.swift` (which already has TICKET-04's changes):

```swift
@main
struct MargotApp: App {
    @UIApplicationDelegateAdaptor(NotificationDelegate.self) var notificationDelegate

    @Environment(\.scenePhase) private var scenePhase
    @State private var appState = AppState()
    @State private var appSettings = AppSettings()
    @State private var chatViewModel = ChatViewModel()
    @State private var notificationManager = NotificationManager.shared  // from TICKET-04
    // NEW:
    @State private var webSocketManager = WebSocketManager.shared

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environment(appState)
                .environment(appSettings)
                .environment(chatViewModel)
                .environment(notificationManager)      // from TICKET-04
                .environment(webSocketManager)          // NEW
                .preferredColorScheme(.dark)
                .task {
                    chatViewModel.bind(settings: appSettings)
                    await appState.connectionMonitor.checkBackend()

                    // Notification setup (from TICKET-04)
                    await notificationManager.checkAuthorizationStatus()
                    if notificationManager.authorizationStatus == .notDetermined {
                        await notificationManager.requestAuthorization()
                    }

                    // NEW: Connect WebSocket for notifications
                    webSocketManager.connect()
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
            notificationManager.clearBadge()  // from TICKET-04

            // NEW: Reconnect WebSocket if it dropped while backgrounded
            if !webSocketManager.isConnected {
                webSocketManager.connect()
            }

        case .background:
            if !chatViewModel.isStreamInitializing {
                chatViewModel.cancelStream()
            }
            // WebSocket stays alive via shouldUseExtendedBackgroundIdleMode
            // BGAppRefreshTask handles reconnection if it drops

        case .inactive:
            break
        @unknown default:
            break
        }
    }
}
```

### 4. Connection Status in Settings

**Update `Views/SettingsView.swift`** — Add WebSocket status indicator. Add environment accessor:

```swift
@Environment(WebSocketManager.self) private var webSocketManager
```

Add section (after the Notifications section from TICKET-04):

```swift
Section {
    HStack {
        Label("Notification Stream", systemImage: "antenna.radiowaves.left.and.right")
            .foregroundStyle(.primary.opacity(Constants.UI.textPrimary))
        Spacer()
        HStack(spacing: 4) {
            Circle()
                .fill(webSocketManager.isConnected ? .green : .red)
                .frame(width: 8, height: 8)
            Text(webSocketManager.connectionState.rawValue)
                .foregroundStyle(.secondary)
                .font(.caption)
        }
    }
    .listRowBackground(Color.white.opacity(0.05))

    if !webSocketManager.isConnected {
        Button {
            Haptics.light()
            webSocketManager.connect()
        } label: {
            Label("Reconnect", systemImage: "arrow.clockwise")
        }
        .listRowBackground(Color.white.opacity(0.05))
    }
} header: {
    Text("Notification Stream")
}
```

---

## Notification Payload Schema

The backend (TICKET-02) wraps notifications in a typed JSON envelope:

```json
{
    "type": "notification",
    "id": "uuid-string",
    "title": "New email from Gate Depot",
    "body": "Order #4521 — Customer requesting gate color change",
    "priority": "normal",
    "metadata": {
        "source": "heartbeat",
        "conversation_id": "optional-uuid"
    }
}
```

The `metadata.conversation_id` field, if present, allows the reply flow (TICKET-06) to continue an existing conversation rather than creating a new one.

### Supplementary Clarifications (Common Misreads)

- Do not create a separate `AppDelegate.swift`; add background-task hooks to `Services/NotificationDelegate.swift` introduced in TICKET-04.
- WebSocket manager handles transport only. Notification sound/priority behavior is owned by `NotificationManager.prioritySound(...)` from TICKET-04.
- `BGAppRefreshTask` is best-effort and non-deterministic. Build core reliability around reconnect-on-foreground + server-side queue flush.
- If user changes server URL or user ID in settings, reconnect the WebSocket so it binds to the new endpoint/identity.

---

## Reconnection Behavior

| Scenario | Behavior |
|----------|----------|
| App launch | Connect immediately in `.task` |
| App backgrounded | Maintain connection (extended idle mode) |
| App foregrounded | Check connection, reconnect if needed |
| Network change (WiFi→cellular) | URLSession handles automatically |
| Server restart | Exponential backoff reconnect (2s, 4s, 8s... up to 120s) |
| Force-killed by user | Reconnect only on next manual launch (iOS suppresses BG refresh while force-killed) |
| Tailscale disconnected | Reconnect fails, retries when network available |

---

## Testing

```
1. Basic connection:
   - Start backend with WebSocket endpoint running
   - Launch iOS app → verify "[WS] Connected" in console
   - Check Settings → green dot, "Connected"

2. Notification delivery:
   - Backend sends test notification via WebSocket
   - iOS should display local notification banner
   - Check notification center for the notification

3. Protocol verification:
   - Backend sends {"type":"heartbeat",...} → client responds {"type":"pong"}
   - Verify in backend logs that pong is received as JSON
   - Send notification → verify client sends {"type":"ack","notification_id":"..."}

4. Reconnection:
   - Stop backend → "[WS] Reconnecting..." in logs, red dot in Settings
   - Restart backend → auto-reconnects, green dot returns
   - Verify pending notifications flush on reconnect

5. Background behavior:
   - Connect, then press Home → app backgrounds
   - Wait 60 seconds, send notification from backend
   - Notification should appear on lock screen / banner

6. Queued notifications:
   - Force-kill iOS app
   - Send 3 notifications from backend (they queue in DB per TICKET-01)
   - Reopen app → all 3 should deliver on connect (flush_complete)

7. Settings integration:
   - Verify connection status updates in real-time
   - Tap "Reconnect" while disconnected → reconnects
```

---

## Success Criteria

- [ ] WebSocket connects on app launch to `ws://{base}/api/ws/notifications?user_id={id}`
- [ ] Base URL and user ID read from same sources as `APIClient` (UserDefaults)
- [ ] All messages handled as JSON with `"type"` field (not plain strings)
- [ ] `{"type":"heartbeat"}` → responds with `{"type":"pong"}`
- [ ] `{"type":"notification",...}` → displays via `NotificationManager.showNotification()`
- [ ] Delivery ack sent as `{"type":"ack","notification_id":"..."}`
- [ ] Connection survives app backgrounding (extended idle mode)
- [ ] Automatic reconnection with exponential backoff on disconnect
- [ ] Reconnection on app foregrounding if connection was lost
- [ ] Queued notifications deliver on reconnect (flush_complete)
- [ ] Connection status visible in Settings with green/red dot
- [ ] Manual reconnect button works
- [ ] `BGAppRefreshTask` registered for fallback reconnection
- [ ] `WebSocketManager` uses `@Observable` (not `ObservableObject`)
- [ ] Injected via `.environment()` (not `.environmentObject()`)

---

## Rollback

- Delete `Services/WebSocketManager.swift`
- Revert `MargotApp.swift` (remove webSocketManager state, environment, connect call, reconnect in scenePhase)
- Revert `Services/NotificationDelegate.swift` (remove BGTaskScheduler registration and handlers)
- Revert `Views/SettingsView.swift` (remove connection status section + environment)
- Remove `UIBackgroundModes` and `BGTaskSchedulerPermittedIdentifiers` from `Info.plist`
