# iOS-008: Polish & Edge Cases

## Overview
Final polish pass covering haptic feedback, accessibility, error handling, and Tailscale reconnection feedback.

## Priority
🟢 **Medium** - Enhances quality but not blocking core functionality

## Estimated Effort
~2 hours

## Dependencies
- All previous tickets (iOS-001 through iOS-007)

---

## Requirements

### 1. Haptic Feedback (Utilities/Haptics.swift)
```swift
import UIKit

enum Haptics {
    static func light() {
        UIImpactFeedbackGenerator(style: .light).impactOccurred()
    }
    
    static func medium() {
        UIImpactFeedbackGenerator(style: .medium).impactOccurred()
    }
    
    static func success() {
        UINotificationFeedbackGenerator().notificationOccurred(.success)
    }
    
    static func error() {
        UINotificationFeedbackGenerator().notificationOccurred(.error)
    }
    
    static func selection() {
        UISelectionFeedbackGenerator().selectionChanged()
    }
}
```

### 2. Add Haptics to Key Interactions

**ChatInputBar** - on send/stop:
```swift
Button(action: {
    Haptics.light()
    if isStreaming { onStop() } else if !text.isEmpty { onSend() }
})
```

**ChatViewModel** - on completion/error:
```swift
private func finalizeStreamingMessage(_ state: StreamingState) {
    // ... existing code ...
    Haptics.success()
}

case .error(let message):
    Haptics.error()
    streamingState?.fail(with: message)
```

**ConversationRow** - on selection:
```swift
.onTapGesture {
    Haptics.selection()
    onSelect(conversation)
}
```

**Settings toggles**:
```swift
Toggle(isOn: $isOn) { ... }
    .onChange(of: isOn) { _, _ in Haptics.light() }
```

### 3. Accessibility

**Message Bubbles:**
```swift
.accessibilityElement(children: .combine)
.accessibilityLabel(message.isUser ? "You said: \(message.content)" : "Margot said: \(message.content)")
```

**Status Badge:**
```swift
.accessibilityLabel("Margot is \(status.displayText)")
.accessibilityAddTraits(.updatesFrequently)
```

**Input Bar:**
```swift
TextField("Message Margot...", text: $text)
    .accessibilityLabel("Message input")
    .accessibilityHint("Type your message to Margot")

Button(action: { ... })
    .accessibilityLabel(isStreaming ? "Stop generating" : "Send message")
```

**Sidebar:**
```swift
ConversationRow(...)
    .accessibilityLabel("\(conversation.title ?? "New Conversation"), \(conversation.messageCount) messages")
    .accessibilityHint("Double tap to open this conversation")
```

### 4. Tailscale Reconnection Feedback

Update ConnectionMonitor to post notifications:
```swift
// In ConnectionMonitor.swift
func checkBackend() async {
    let wasReachable = isBackendReachable
    await APIClient.shared.checkConnection()
    isBackendReachable = APIClient.shared.connectionState == .connected
    
    // Post notification on state change
    if wasReachable != isBackendReachable {
        NotificationCenter.default.post(
            name: .connectionStateChanged,
            object: nil,
            userInfo: ["isConnected": isBackendReachable]
        )
    }
    
    if isBackendReachable {
        lastConnectedAt = Date()
        retryCount = 0
    } else if !wasReachable {
        scheduleRetry()
    }
}

extension Notification.Name {
    static let connectionStateChanged = Notification.Name("connectionStateChanged")
}
```

Show reconnection toast in ChatView:
```swift
@State private var showReconnectedToast = false

// In body, after error toast:
if showReconnectedToast {
    VStack {
        ReconnectedToast()
        Spacer()
    }
    .padding(.top, 100)
    .transition(.move(edge: .top).combined(with: .opacity))
    .onAppear {
        Task {
            try? await Task.sleep(for: .seconds(2))
            showReconnectedToast = false
        }
    }
}

// Listen for reconnection
.onReceive(NotificationCenter.default.publisher(for: .connectionStateChanged)) { notification in
    if let isConnected = notification.userInfo?["isConnected"] as? Bool, isConnected {
        showReconnectedToast = true
        Haptics.success()
    }
}

struct ReconnectedToast: View {
    var body: some View {
        HStack {
            Image(systemName: "checkmark.circle.fill")
                .foregroundStyle(.green)
            Text("Reconnected")
                .font(.subheadline)
                .foregroundStyle(.white)
        }
        .padding()
        .background(Color.green.opacity(0.2))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .padding(.horizontal)
    }
}
```

### 5. App Lifecycle Handling

Update MargotApp.swift:
```swift
@main
struct MargotApp: App {
    @Environment(\.scenePhase) private var scenePhase
    @State private var appState = AppState()
    @State private var appSettings = AppSettings()
    @State private var chatViewModel = ChatViewModel()
    
    var body: some Scene {
        WindowGroup {
            ContentView()
                .environment(appState)
                .environment(appSettings)
                .environment(chatViewModel)
                .preferredColorScheme(.dark)
                .task {
                    chatViewModel.bind(settings: appSettings)
                    await appState.connectionMonitor.checkBackend()
                }
                .onChange(of: scenePhase) { _, newPhase in
                    handleScenePhaseChange(newPhase)
                }
        }
    }
    
    private func handleScenePhaseChange(_ phase: ScenePhase) {
        switch phase {
        case .active:
            // Recheck connection when app becomes active
            Task { await appState.connectionMonitor.checkBackend() }
        case .background:
            // Cancel any active streams
            chatViewModel.cancelStream()
        case .inactive:
            break
        @unknown default:
            break
        }
    }
}
```

### 6. Rate Limiting

In ChatViewModel:
```swift
private var lastSendTime: Date?
private let minSendInterval: TimeInterval = 0.5

func sendMessage(_ content: String) {
    let trimmed = content.trimmingCharacters(in: .whitespacesAndNewlines)
    guard !trimmed.isEmpty else { return }
    guard !isStreaming else { return }
    
    // Rate limiting
    if let lastSend = lastSendTime,
       Date().timeIntervalSince(lastSend) < minSendInterval {
        return
    }
    lastSendTime = Date()
    
    // ... rest of sendMessage
}
```

### 7. No Connection View

```swift
struct NoConnectionView: View {
    let onRetry: () -> Void
    
    var body: some View {
        VStack(spacing: 20) {
            Image(systemName: "wifi.slash")
                .font(.system(size: 56))
                .foregroundStyle(.secondary)
            
            Text("Can't Connect to Margot")
                .font(.title2)
                .fontWeight(.semibold)
            
            Text("Make sure Tailscale is connected and your backend is running.")
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 40)
            
            Button(action: onRetry) {
                Label("Retry", systemImage: "arrow.clockwise")
                    .font(.headline)
                    .foregroundStyle(.white)
                    .padding(.horizontal, 24)
                    .padding(.vertical, 12)
                    .background(Color.brandGreen)
                    .clipShape(Capsule())
            }
        }
    }
}
```

Use in ChatView when disconnected and no messages:
```swift
if viewModel.messages.isEmpty && !appState.connectionMonitor.isBackendReachable {
    NoConnectionView(onRetry: {
        Task { await appState.connectionMonitor.checkBackend() }
    })
} else if viewModel.messages.isEmpty && viewModel.streamingState == nil {
    EmptyStateView()
}
```

---

## Edge Cases Checklist

### Network
- [ ] Backend unreachable on app launch → Show NoConnectionView
- [ ] Backend goes down mid-stream → Keep partial content, show error
- [ ] Tailscale reconnects → Show "Reconnected" toast
- [ ] App returns from background → Recheck connection

### Input
- [ ] Empty message → Reject silently
- [ ] Rapid send taps → Rate limit to 500ms
- [ ] App backgrounded during stream → Cancel stream

### Accessibility
- [ ] VoiceOver reads all messages
- [ ] VoiceOver announces status changes
- [ ] Dynamic Type scales text appropriately

---

## Acceptance Criteria
- [ ] Haptic feedback on send, stop, selection, success, error
- [ ] VoiceOver reads all content meaningfully
- [ ] Reconnection toast shows after Tailscale reconnects
- [ ] App handles backgrounding gracefully (cancels streams)
- [ ] Rate limiting prevents rapid message spam
- [ ] NoConnectionView shows when offline with no messages
- [ ] No crashes on edge cases

---

## ATS Reminder
Ensure Info.plist has the ATS exception from iOS-001:
```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
</dict>
```

This is required for HTTP connections to Tailscale IPs.
