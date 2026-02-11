# TICKET-06: iOS Notification Reply Flow

**Priority**: High
**Effort**: 30 minutes
**Risk**: Low (builds on TICKET-04 and TICKET-05 infrastructure)
**Status**: Ready for Implementation
**Depends on**: TICKET-04 (Notification Permissions), TICKET-05 (WebSocket Client)

---

## Overview

Wire up the notification reply and tap actions from TICKET-04 so that:
1. **Inline reply** — User types a reply in the notification's text field → message sent to Margot via `/api/chat/completions` (same endpoint the app uses for regular chat)
2. **Notification tap** — Opens the app and navigates to the relevant conversation (if `conversation_id` is in metadata)

This ticket connects `NotificationDelegate`'s posted `Notification.Name` events (from TICKET-04) to actual backend calls and navigation.

---

## iOS App Context

**App location**: `IOS-BROWSER/Margot/Margot/`

**Current chat flow** (what we're reusing):
- Endpoint: `POST /api/chat/completions` (`Constants.API.chatEndpoint`)
- Request body: `ChatRequest` with `messages: [ChatMessage]` array, `userId`, `conversationId`, etc.
- Response: SSE stream (but for notification replies we only need fire-and-forget)
- `APIClient.shared` handles all HTTP communication
- Base URL: `UserDefaults.standard.string(forKey: "serverBaseURL") ?? Constants.API.defaultBaseURL`
- User ID: `UserDefaults.standard.string(forKey: "userId") ?? AppSettings.primaryUserId`

**From TICKET-04** (already implemented):
- `NotificationDelegate` posts `.margotNotificationReply` with `reply_text`, `notification_id`, `conversation_id`
- `NotificationDelegate` posts `.margotNotificationTapped` with `notification_id`, `conversation_id`
- `NotificationManager.shared` handles badge management

**From TICKET-05** (already implemented):
- `WebSocketManager.shared` manages backend connection

**Patterns to follow**:
- `@Observable` (not `ObservableObject`)
- `.environment()` injection (not `.environmentObject()`)
- `ChatRequest` / `ChatMessage` models from `Models/ChatRequest.swift`

---

## Implementation

### 1. NotificationReplyHandler Service

**File**: `Services/NotificationReplyHandler.swift`

```swift
import Foundation
import SwiftUI

/// Handles notification reply actions and tap navigation.
///
/// Listens for NotificationCenter events posted by NotificationDelegate (TICKET-04)
/// and routes replies to the backend chat endpoint.
@MainActor
@Observable
final class NotificationReplyHandler {
    static let shared = NotificationReplyHandler()

    /// Set when a notification tap should navigate to a conversation
    var pendingNavigationConversationId: String?

    private var replyObserver: NSObjectProtocol?
    private var tapObserver: NSObjectProtocol?

    private init() {}

    // MARK: - Setup

    /// Start listening for notification reply and tap events.
    /// Call once from MargotApp.swift .task block.
    func startListening() {
        // .task can rerun when scene/lifecycle changes; avoid duplicate observers.
        guard replyObserver == nil, tapObserver == nil else { return }

        // Listen for inline replies
        replyObserver = NotificationCenter.default.addObserver(
            forName: .margotNotificationReply,
            object: nil,
            queue: .main
        ) { [weak self] notification in
            Task { @MainActor in
                self?.handleReply(notification)
            }
        }

        // Listen for notification taps
        tapObserver = NotificationCenter.default.addObserver(
            forName: .margotNotificationTapped,
            object: nil,
            queue: .main
        ) { [weak self] notification in
            Task { @MainActor in
                self?.handleTap(notification)
            }
        }

        print("[REPLY] Listening for notification actions")
    }

    func stopListening() {
        if let observer = replyObserver {
            NotificationCenter.default.removeObserver(observer)
        }
        if let observer = tapObserver {
            NotificationCenter.default.removeObserver(observer)
        }
    }

    // MARK: - Reply Handling

    /// Handle inline reply from notification action.
    ///
    /// Sends the reply text to the same endpoint the app uses for chat:
    /// POST /api/chat/completions with a ChatRequest containing the reply as a user message.
    /// If the notification included a conversation_id in metadata, we continue that conversation.
    private func handleReply(_ notification: Notification) {
        guard let userInfo = notification.userInfo,
              let replyText = userInfo["reply_text"] as? String,
              !replyText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
            print("[REPLY] Empty or missing reply text")
            return
        }

        let notificationId = userInfo["notification_id"] as? String ?? "unknown"
        let conversationId = userInfo["conversation_id"] as? String

        print("[REPLY] Sending reply to notification \(notificationId): \(replyText.prefix(50))...")

        // Show confirmation notification immediately
        NotificationManager.shared.showNotification(
            id: UUID().uuidString,
            title: "Reply Sent",
            body: "Margot is processing your reply...",
            priority: "low",
            category: "MARGOT_MESSAGE",
            metadata: nil
        )

        // Send to backend
        Task {
            await sendReplyToBackend(
                text: replyText,
                conversationId: conversationId,
                notificationId: notificationId
            )
        }
    }

    /// Send reply to the backend via the same chat endpoint the app uses.
    ///
    /// Uses the existing ChatRequest/ChatMessage models and Constants.API.chatEndpoint
    /// to match the exact same contract as ChatViewModel.sendMessage().
    private func sendReplyToBackend(
        text: String,
        conversationId: String?,
        notificationId: String
    ) async {
        let baseURL = UserDefaults.standard.string(forKey: "serverBaseURL")
            ?? Constants.API.defaultBaseURL
        let userId = UserDefaults.standard.string(forKey: "userId")
            ?? AppSettings.primaryUserId

        // Use existing conversation or create new one
        let convId = conversationId ?? UUID().uuidString

        // Build ChatRequest matching the exact model from Models/ChatRequest.swift
        let request = ChatRequest(
            messages: [
                ChatMessage(role: "user", content: text)
            ],
            stream: false,  // Notification replies should use non-streaming mode
            userId: userId,
            conversationId: convId,
            enableMemory: true
        )

        guard let url = URL(string: "\(baseURL)\(Constants.API.chatEndpoint)") else {
            print("[REPLY] Invalid URL")
            showErrorNotification()
            return
        }

        var httpRequest = URLRequest(url: url)
        httpRequest.httpMethod = "POST"
        httpRequest.setValue("application/json", forHTTPHeaderField: "Content-Type")

        do {
            let encoder = JSONEncoder()
            httpRequest.httpBody = try encoder.encode(request)

            // Fire-and-forget: we don't need to parse the SSE stream here.
            // The backend will process the message and any response will be
            // visible when Patrick opens the app to that conversation.
            let (_, response) = try await URLSession.shared.data(for: httpRequest)

            if let httpResponse = response as? HTTPURLResponse,
               httpResponse.statusCode >= 200 && httpResponse.statusCode < 300 {
                print("[REPLY] Reply sent successfully to conversation \(convId)")
            } else {
                let code = (response as? HTTPURLResponse)?.statusCode ?? -1
                print("[REPLY] Backend returned \(code)")
                showErrorNotification()
            }
        } catch {
            print("[REPLY] Failed to send reply: \(error)")
            showErrorNotification()
        }
    }

    /// Show error notification when reply fails to send.
    private func showErrorNotification() {
        NotificationManager.shared.showNotification(
            id: UUID().uuidString,
            title: "Reply Failed",
            body: "Open the app to try again.",
            priority: "normal",
            category: "MARGOT_ALERT",
            metadata: nil
        )
    }

    // MARK: - Tap Handling / Navigation

    /// Handle notification tap — navigate to conversation if conversation_id is available.
    private func handleTap(_ notification: Notification) {
        guard let userInfo = notification.userInfo else { return }

        let notificationId = userInfo["notification_id"] as? String ?? "unknown"
        let conversationId = userInfo["conversation_id"] as? String

        print("[REPLY] Notification tapped: \(notificationId)")

        if let conversationId = conversationId {
            // Set pending navigation — ConversationSidebar observes this
            pendingNavigationConversationId = conversationId
            print("[REPLY] Navigating to conversation \(conversationId)")
        }

        // Clear badge since user is opening the app
        NotificationManager.shared.clearBadge()
    }
}
```

### 2. ConversationSidebar Navigation Hook

Use `ConversationSidebar.swift` for tap navigation handling, because it already has both `ConversationListViewModel` and `ChatViewModel` available. This lets us load the real `Conversation` object and call the existing `chatViewModel.loadConversation(...)` path.

```swift
// ConversationSidebar.swift
// Add environment accessor:
@Environment(NotificationReplyHandler.self) private var replyHandler

// Add .onChange modifier to the outer container (same level as other .onChange handlers):
.onChange(of: replyHandler.pendingNavigationConversationId) { _, conversationId in
    guard let conversationId = conversationId else { return }
    Task { await navigateToConversationFromNotification(conversationId) }
}

private func navigateToConversationFromNotification(_ conversationId: String) async {
    // Try existing in-memory list first
    var target = listViewModel.conversations.first(where: { $0.id == conversationId })

    // Refresh once if not present (handles stale sidebar state)
    if target == nil {
        await listViewModel.refresh()
        target = listViewModel.conversations.first(where: { $0.id == conversationId })
    }

    guard let conversation = target else {
        print("[REPLY] Conversation not found for navigation: \(conversationId)")
        replyHandler.pendingNavigationConversationId = nil
        return
    }

    appState.currentConversationId = conversation.id
    appState.closeSidebar()
    await chatViewModel.loadConversation(conversation)
    replyHandler.pendingNavigationConversationId = nil
}
```

### 3. MargotApp.swift — Wire Up Reply Handler

Add to the existing `MargotApp.swift` (which already has TICKET-04 and TICKET-05 changes):

```swift
// Add state:
@State private var replyHandler = NotificationReplyHandler.shared

// Add environment injection (in WindowGroup body):
.environment(replyHandler)

// Add to .task block (after webSocketManager.connect()):
replyHandler.startListening()
```

### 4. ChatRequest Encoding Note

For notification replies, make two explicit choices:

1. Set `stream: false` on `ChatRequest` so the endpoint uses non-streaming behavior for notification-action background sends.
2. Keep default `JSONEncoder()` strategy (do not set `.convertToSnakeCase`) because `ChatRequest` already has explicit `CodingKeys`.

```swift
let request = ChatRequest(
    messages: [ChatMessage(role: "user", content: text)],
    stream: false,
    userId: userId,
    conversationId: convId,
    enableMemory: true
)

// CORRECT: default encoder + ChatRequest.CodingKeys
let encoder = JSONEncoder()
httpRequest.httpBody = try encoder.encode(request)
```

Do not set `encoder.keyEncodingStrategy = .convertToSnakeCase`.

### Supplementary Clarifications (Common Misreads)

- Keep reply delivery as plain HTTP non-streaming (`stream: false`). Do not try to parse SSE in notification-action handling.
- `ChatRequest` currently has no generic metadata field; do not invent one for this ticket unless backend contract is explicitly extended.
- `startListening()` must be idempotent (guard duplicate observers), because SwiftUI `.task` can run more than once.
- For navigation, loading the conversation requires a real `Conversation` object + `chatViewModel.loadConversation(...)`; setting only `appState.currentConversationId` is not enough.

---

## End-to-End Flow

```
1. Heartbeat fires → Coordinator checks Gmail → Finds urgent email
2. send_notification tool called → Backend persists + pushes via WebSocket (TICKET-01/02/03)
3. WebSocketManager receives {"type":"notification",...} (TICKET-05)
4. NotificationManager displays local notification with Reply action (TICKET-04)
5. Patrick pulls down notification → types reply in inline text field
6. NotificationDelegate captures text → posts .margotNotificationReply (TICKET-04)
7. NotificationReplyHandler sends POST /api/chat/completions with ChatRequest (THIS TICKET)
8. Backend processes via coordinator with full tool access
9. Confirmation notification: "Reply Sent — Margot is processing..."
10. Response available in-app when Patrick opens the conversation
```

---

## Edge Cases

| Scenario | Behavior |
|----------|----------|
| Reply while offline / backend down | HTTP request fails → "Reply Failed" notification |
| App force-killed during reply | Reply lost (iOS limitation — no background execution) |
| Very long reply text | iOS limits inline reply to ~200 characters; accepted as-is |
| Reply with no conversation_id | Creates new conversation (UUID generated) |
| Multiple rapid replies | Each sends independently; no deduplication needed |
| Notification tapped but no conversation_id | App opens to current view (no navigation) |

---

## Testing

```
1. Inline reply:
   - Trigger notification from backend with conversation_id in metadata
   - Pull down notification → type "Got it, thanks"
   - Verify "[REPLY] Reply sent successfully" in logs
   - Verify "Reply Sent" confirmation notification appears
   - Open app → navigate to conversation → verify reply appears in history

2. Reply without conversation_id:
   - Trigger notification WITHOUT conversation_id in metadata
   - Reply → verify new conversation created
   - Open app → verify new conversation appears in sidebar

3. Reply failure:
   - Stop backend → trigger reply
   - Verify "Reply Failed" notification appears

4. Notification tap with conversation_id:
    - Trigger notification with conversation_id
    - Tap notification → app should open
    - Verify pendingNavigationConversationId is set
    - Verify ConversationSidebar resolves the conversation and calls chatViewModel.loadConversation(...)
    - Verify conversation actually opens (messages loaded), not just highlighted

5. Notification tap without conversation_id:
   - Trigger notification without conversation_id
   - Tap → app opens to current view (no crash, no navigation)

6. Badge behavior:
   - Receive 3 notifications → badge shows "3"
   - Tap any notification → badge clears
   - Open app directly → badge clears
```

---

## Success Criteria

- [ ] `NotificationReplyHandler` listens for `.margotNotificationReply` and `.margotNotificationTapped`
- [ ] Inline reply sends `POST /api/chat/completions` with `ChatRequest` model
- [ ] Uses `Constants.API.chatEndpoint` (not hardcoded path)
- [ ] Uses same base URL and user ID sources as `APIClient` (UserDefaults)
- [ ] Conversation continuity via `conversationId` from notification metadata
- [ ] Reply requests set `stream: false` on `ChatRequest`
- [ ] Reply requests use default `JSONEncoder()` (no `.convertToSnakeCase`)
- [ ] "Reply Sent" confirmation notification on success
- [ ] "Reply Failed" error notification on failure
- [ ] Notification tap sets `pendingNavigationConversationId` and ConversationSidebar loads the target conversation
- [ ] Badge clears on notification tap
- [ ] `NotificationReplyHandler` uses `@Observable` pattern
- [ ] Injected via `.environment()` in MargotApp
- [ ] No crashes on edge cases (nil conversation_id, empty reply, offline)

---

## Rollback

- Delete `Services/NotificationReplyHandler.swift`
- Revert `MargotApp.swift` (remove replyHandler state, environment, startListening call)
- Revert `Views/ConversationSidebar.swift` (remove pendingNavigationConversationId onChange + navigation helper)
