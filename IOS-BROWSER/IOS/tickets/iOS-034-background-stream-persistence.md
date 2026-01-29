# iOS-034: Background Stream Persistence

## Priority: HIGH (Data Loss Bug)

## Problem

When a user sends a message and immediately backgrounds the app, the conversation is never persisted to the backend. This causes:

1. User sees their message locally (optimistic UI)
2. App goes to background → `cancelStream()` is called
3. If the SSE request hasn't completed, backend never receives it
4. Conversation is never created server-side
5. On next app launch, the message is gone

### Root Cause

**MargotApp.swift** (lines 33-35):
```swift
case .background:
    chatViewModel.cancelStream()
```

**ChatViewModel.swift** (line 113):
```swift
// Conversation ID assigned client-side BEFORE request
if conversationId == nil {
    conversationId = UUID().uuidString
}
```

The issue is that `cancelStream()` aborts the `URLSession` task before the backend receives and processes the initial request.

## Solution

Use iOS Background Task API to ensure the initial request completes even when backgrounded.

### Option A: Background Task Wrapper (Recommended)

Wrap the stream initiation in a `BGTaskScheduler` or `UIApplication.beginBackgroundTask` to get extra execution time.

### Option B: Local Queue with Retry

Persist pending messages to disk (UserDefaults or CoreData), retry on foreground.

## Implementation

### Files to Modify

1. **`MargotApp.swift`** - Don't cancel streams immediately on background
2. **`ChatViewModel.swift`** - Add background task protection
3. **`Services/APIClient.swift`** - Optional: Add request completion callback

### Code Changes

#### 1. MargotApp.swift - Graceful Background Handling

```swift
private func handleScenePhaseChange(_ phase: ScenePhase) {
    switch phase {
    case .active:
        Task { await appState.connectionMonitor.checkBackend() }
    case .background:
        // Only cancel if stream has been running for a while (not mid-request)
        // Let initial request complete via background task
        if chatViewModel.streamingState?.isInitializing == false {
            chatViewModel.cancelStream()
        }
    case .inactive:
        break
    @unknown default:
        break
    }
}
```

#### 2. ChatViewModel.swift - Background Task Protection

```swift
// Add property
private var backgroundTaskID: UIBackgroundTaskIdentifier = .invalid

private func performSendMessage(_ content: String, attachments: [PendingAttachment]) async {
    // Start background task to ensure request completes
    backgroundTaskID = await UIApplication.shared.beginBackgroundTask(withName: "SendMessage") {
        // Expiration handler - cancel if we run out of time
        self.cancelStream()
        UIApplication.shared.endBackgroundTask(self.backgroundTaskID)
        self.backgroundTaskID = .invalid
    }
    
    defer {
        // End background task when done
        if backgroundTaskID != .invalid {
            UIApplication.shared.endBackgroundTask(backgroundTaskID)
            backgroundTaskID = .invalid
        }
    }
    
    // ... existing upload and send logic ...
}
```

#### 3. StreamingState.swift - Add Initialization Flag

```swift
struct StreamingState {
    // ... existing properties ...
    
    /// True during initial request setup, before first content received
    var isInitializing: Bool = true
    
    mutating func appendContent(_ text: String) {
        isInitializing = false  // We've received content, safe to cancel
        content += text
    }
    
    mutating func setStatus(_ status: StreamingStatus, detail: String?) {
        isInitializing = false  // Status received, request completed
        // ... existing logic ...
    }
}
```

## Testing

### Test Cases

1. **Background during upload**
   - Start message with attachment
   - Background immediately
   - Expected: Upload completes, message persists

2. **Background during streaming**
   - Send message, wait for response to start
   - Background mid-response
   - Expected: Partial response saved, can resume or complete

3. **Background before any response**
   - Send message
   - Background within 500ms
   - Expected: Initial request completes, conversation created

4. **Force-quit scenario**
   - Send message
   - Force-quit app immediately
   - Expected: (Future) Local queue shows "pending" on relaunch

### Verification Steps

1. Send a message
2. Immediately press home button
3. Wait 5 seconds
4. Reopen app
5. Check if message persisted in conversation list
6. Verify conversation exists on backend (check logs or API)

## Acceptance Criteria

- [ ] Messages sent just before backgrounding are persisted
- [ ] Background task ends gracefully (no crashes)
- [ ] Stream cancellation still works for long-running responses
- [ ] No battery drain from stuck background tasks (30s max)

## Effort Estimate

- **Complexity**: Medium
- **Time**: 2-3 hours
- **Risk**: Low (iOS background task API is well-documented)

## Dependencies

- None (uses standard iOS APIs)

## Future Enhancements (Optional)

- Local message queue with retry for offline support
- "Sending..." indicator that persists across app restarts
- Sync status badge in conversation list
