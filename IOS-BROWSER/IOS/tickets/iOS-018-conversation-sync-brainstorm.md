# iOS-018: Conversation Sync Between Desktop & iOS (Brainstorm)

## Overview
Users want to start a conversation on desktop and continue it on iOS (or vice versa). This requires real-time or near-real-time sync of conversation state.

## Priority
🔵 **FUTURE** - Major feature, requires architectural decisions

## Estimated Effort
2-4 weeks depending on approach

---

## Current State

### What Already Works
- ✅ Both clients use the same backend API
- ✅ Both use the same `user_id` (configurable)
- ✅ Conversations stored in PostgreSQL
- ✅ iOS can load conversation history on demand
- ✅ Desktop and iOS see same conversation list (if same user_id)

### What's Missing
- ❌ Real-time updates when other device sends message
- ❌ Typing indicators across devices
- ❌ New conversation notifications
- ❌ Streaming response visible on non-active device
- ❌ Conflict handling if both devices message simultaneously

---

## Architecture Options

### Option A: Polling (Simplest)
**How it works:**
- iOS periodically polls `/api/conversations` for updates
- Polls `/api/conversations/{id}/messages` when viewing a conversation
- Compare `updated_at` timestamps to detect changes

**Pros:**
- No backend changes needed
- Works with existing REST API
- Simple to implement

**Cons:**
- Delay between send and sync (polling interval)
- Battery impact from frequent polling
- Doesn't scale well with many users

**Implementation:**
```swift
// ConversationListViewModel.swift
func startPolling() {
    pollTimer = Timer.scheduledTimer(withTimeInterval: 10.0, repeats: true) { _ in
        Task { await self.checkForUpdates() }
    }
}

func checkForUpdates() async {
    let latest = try? await apiClient.listConversations(...)
    // Compare with local list, update if changed
}
```

---

### Option B: WebSocket Push (Recommended)
**How it works:**
- Backend maintains WebSocket connections per user
- When any device sends a message, backend broadcasts to all user's connections
- Real-time updates without polling

**Backend Changes Required:**
```python
# websocket_manager.py
from fastapi import WebSocket
from typing import Dict, List

class ConnectionManager:
    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}  # user_id -> connections
    
    async def connect(self, websocket: WebSocket, user_id: str):
        await websocket.accept()
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)
    
    async def broadcast_to_user(self, user_id: str, message: dict, exclude: WebSocket = None):
        for connection in self.active_connections.get(user_id, []):
            if connection != exclude:
                await connection.send_json(message)

# In chat router
@router.websocket("/ws/{user_id}")
async def websocket_endpoint(websocket: WebSocket, user_id: str):
    await manager.connect(websocket, user_id)
    try:
        while True:
            # Keep connection alive, handle pings
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, user_id)
```

**iOS Changes:**
```swift
// Services/WebSocketClient.swift
@MainActor
final class WebSocketClient: ObservableObject {
    private var webSocket: URLSessionWebSocketTask?
    
    func connect(userId: String) {
        let url = URL(string: "\(baseURL.replacing("http", with: "ws"))/ws/\(userId)")!
        webSocket = URLSession.shared.webSocketTask(with: url)
        webSocket?.resume()
        receiveMessage()
    }
    
    private func receiveMessage() {
        webSocket?.receive { [weak self] result in
            switch result {
            case .success(.string(let text)):
                self?.handleMessage(text)
            // ...
            }
            self?.receiveMessage()  // Continue listening
        }
    }
    
    func handleMessage(_ json: String) {
        // Parse and notify appropriate ViewModel
        // Types: new_message, typing, conversation_updated, etc.
    }
}
```

**Pros:**
- Real-time updates (sub-second)
- Battery efficient (single long-lived connection)
- Scales well
- Foundation for typing indicators, presence

**Cons:**
- Backend changes required
- Need to handle reconnection logic
- More complex than polling

---

### Option C: Server-Sent Events (SSE) for Sync
**How it works:**
- Similar to existing chat streaming
- Dedicated SSE endpoint for user notifications
- Backend pushes events when conversations change

**Pros:**
- Already using SSE for chat - familiar pattern
- Simpler than WebSocket (HTTP/1.1 compatible)
- Auto-reconnect built into EventSource

**Cons:**
- One-way only (server → client)
- May need separate connection per conversation for full sync
- Less efficient than WebSocket for bidirectional

---

### Option D: Push Notifications + Lazy Load
**How it works:**
- Backend sends APNs push when conversation updated
- iOS receives silent push, triggers background fetch
- Loads updated conversation data

**Pros:**
- Works even when app is backgrounded/closed
- Uses existing device registration infrastructure
- Lower power than persistent connection

**Cons:**
- Delay (push delivery not guaranteed instant)
- Requires APNs certificate setup
- Rate limited by Apple
- Silent pushes can be throttled

**Best Used:** As supplement to Option B, not replacement

---

## Recommended Approach

### Phase 1: Quick Win (1-2 days)
Implement **Option A (Polling)** with smart refresh:
- Poll conversation list every 30 seconds when app is active
- Poll current conversation every 5 seconds when viewing
- Stop polling when app backgrounded
- Manual pull-to-refresh always available

### Phase 2: Real-Time (1-2 weeks)
Implement **Option B (WebSocket)** for live sync:
- Add WebSocket endpoint to backend
- Broadcast message events to user's other devices
- Add typing indicators
- Add "new message" banner when viewing different conversation

### Phase 3: Background Sync (Optional)
Add **Option D (Push)** for background awareness:
- Silent push for new messages
- Badge updates
- Background fetch to keep list current

---

## Data Sync Considerations

### Message Ordering
- Use server timestamps, not client timestamps
- Backend should assign `created_at` on receipt
- Clients display in `created_at` order

### Conflict Resolution
If both devices send simultaneously:
- Backend processes in order received
- Both messages appear in conversation
- No need for complex merge logic (append-only)

### Streaming in Progress
When one device is receiving a streaming response:
- Other devices see "Margot is responding..." status
- Full message appears when streaming completes
- Could stream to both, but adds complexity

### Optimistic UI
- Sending device shows message immediately
- Other devices wait for server confirmation
- This is current behavior and works well

---

## Database Considerations

### Current Schema Works
```sql
-- Already have:
conversations (id, user_id, title, updated_at, ...)
messages (id, conversation_id, role, content, created_at, ...)
```

### Potential Additions
```sql
-- For efficient sync
ALTER TABLE conversations ADD COLUMN message_count INT DEFAULT 0;
ALTER TABLE conversations ADD COLUMN last_message_preview TEXT;

-- For tracking sync state per device
CREATE TABLE device_sync_state (
    device_id UUID,
    user_id TEXT,
    last_sync_at TIMESTAMP,
    last_message_id UUID
);
```

---

## iOS Implementation Sketch

### SyncManager Service
```swift
@MainActor
@Observable
final class SyncManager {
    static let shared = SyncManager()
    
    private(set) var isConnected = false
    private var webSocket: URLSessionWebSocketTask?
    
    // Callbacks for ViewModels to subscribe
    var onNewMessage: ((String, Message) -> Void)?  // (conversationId, message)
    var onConversationUpdated: ((Conversation) -> Void)?
    var onTypingIndicator: ((String, Bool) -> Void)?  // (conversationId, isTyping)
    
    func connect(userId: String, baseURL: String) {
        // ... WebSocket setup
    }
    
    func disconnect() {
        webSocket?.cancel(with: .goingAway, reason: nil)
        isConnected = false
    }
}
```

### Integration Points
```swift
// ChatViewModel
init() {
    SyncManager.shared.onNewMessage = { [weak self] convId, message in
        if convId == self?.conversationId {
            self?.messages.append(message)
        }
    }
}

// ConversationListViewModel
init() {
    SyncManager.shared.onConversationUpdated = { [weak self] conv in
        self?.updateConversation(conv)
    }
}
```

---

## Next Steps

1. **Decide on approach** - Polling for MVP? WebSocket for full sync?
2. **Create implementation tickets** for chosen approach
3. **Backend changes first** if WebSocket/SSE
4. **iOS implementation** with graceful degradation
5. **Desktop parity** - ensure desktop also uses sync

---

## Questions to Answer

- [ ] How important is real-time sync? (Polling may be "good enough")
- [ ] Do we need typing indicators?
- [ ] Should streaming responses be visible on other devices?
- [ ] Background sync priority? (Affects push notification work)
- [ ] Should sync work across different `user_id`s? (Shared conversations)
