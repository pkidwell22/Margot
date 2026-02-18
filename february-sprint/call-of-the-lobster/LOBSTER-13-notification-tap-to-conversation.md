# LOBSTER-13: Notification Tap → Contextual Conversation

**Feature:** Proactive Behavior — Alert UX  
**Priority:** P1 — Implements after LOBSTER-09 (coordinator watch tools + alert injection)  
**Est. Time:** 4-6 hours  
**Dependencies:** LOBSTER-09, existing APNs pipeline, existing iOS notification handling  

---

## Implementation Risk — Codex Audit Finding

This ticket requires threading `extra_payload` through a **6-file chain** across two platforms:

**Backend (3 files):**
1. `watch_registry.py` → `_send_watch_notification()` — currently sends basic title/body/dedupe only, no structured watch context
2. `notification_orchestrator.py` → `dispatch()` — currently has **no** `extra_payload` parameter
3. `apns_service.py` → `send_to_user()` / `_send_single()` — currently has **no** `extra_payload` merge or truncation logic

**iOS (3 files):**
4. `NotificationDelegate.swift` — currently extracts only `conversation_id` and `event_id` from `userInfo`, no `seed_message` handling
5. `NotificationReplyHandler.swift` — currently passes `conversationId` to `handleTap()`, no seed-message conversation bootstrap
6. `ConversationSidebar.swift` — has basic navigation retry but no explicit wait-for-seed-conversation flow

None of these files currently support the proposed behavior. Each layer needs a new parameter added, passed through, and handled. Claude Code should implement this bottom-up: start with `apns_service.py` (accepts and merges extra_payload), then `notification_orchestrator.py` (passes it through), then `watch_registry.py` (constructs it), then move to iOS. Testing should verify the full chain end-to-end, not just individual layers.

Also note the dependency declaration references LOBSTER-10 and LOBSTER-11 (old ticket numbers). The actual dependencies are **LOBSTER-09** (coordinator watch tools + alert injection) since that's the consolidated replacement.

---

## Problem

When the heartbeat/watch system sends a push notification to iOS, tapping it is a dead end. Watch notifications have no `conversation_id` because they originate from the background scheduler, not from a user conversation. The current `NotificationReplyHandler.handleTap()` tries to navigate to an existing conversation, finds nothing, and either does nothing (nil `conversationId`) or shows "Could not find conversation for this notification."

This makes proactive alerts feel like dumb push notifications rather than an AI assistant reaching out to start a discussion.

## Goal

When Patrick taps a heartbeat/watch notification on iOS, the app should:

1. Create a new conversation
2. Seed it with a contextual first message that gives the coordinator full awareness of what triggered the alert
3. Navigate to that conversation so Patrick lands in a live chat already focused on the issue
4. The coordinator should immediately take useful action (pull fresh data, offer analysis, suggest next steps)

The experience should feel like Margot proactively saying "Hey, I noticed something — here's what's going on" rather than a notification that dumps you into an empty chat.

---

## Current State

### Backend (APNs payload)

`watch_registry.py` → `_send_watch_notification()` dispatches via `NotificationOrchestrator.dispatch()` with:
- `title`: "Watch: {watch_name}"
- `body`: The watch reason string (e.g., "GA4 sessions dropped 38% (>20% threshold)")
- `dedupe_key`: "watch-{watch_id}-{date}-{slot}"
- `event_type`: "immediate"
- `priority`: "normal"

No structured metadata about the watch itself. The APNs payload (`apns_service.py`) includes `event_id`, `notification_id`, and optionally `conversation_id` and `reminder_id` — but watch notifications don't set `conversation_id` or any watch-specific fields.

### iOS (tap handling)

`NotificationDelegate.swift` → `didReceive response` extracts `conversation_id` from `userInfo` and posts `.margotNotificationTapped`.

`NotificationReplyHandler.swift` → `handleTap()`:
- If `conversationId` is non-nil and non-empty: sets `pendingNavigationConversationId` → `ConversationSidebar` navigates to it
- If `conversationId` is nil: clears badge only. Nothing else happens.

`NotificationReplyHandler.swift` → `handleReply()` (inline text reply):
- If no `conversationId`: generates a new UUID and sends the reply text as a chat message to that new conversation
- This path already creates conversations on the fly, so the pattern exists — it just isn't used for tap actions.

### Backend (conversation creation)

The chat endpoint (`/api/chat`) already handles new conversation creation when given a `conversationId` that doesn't exist yet — it creates the conversation on first message. No special endpoint needed.

---

## Implementation

### Step 1: Enrich APNs Payload with Watch Context

**File:** `margot-backend/app/services/watch_registry.py`

Update `_send_watch_notification()` to pass structured metadata through the notification orchestrator:

```python
async def _send_watch_notification(
    *,
    user_id: str,
    watch_id: str,
    watch_name: str,
    watch_type: str,          # NEW — pass through from caller
    skill_name: Optional[str] = None,
    reason: str,
    observed_text: Optional[str] = None,  # NEW — the observed value
    date_et,
    scheduled_time: str,
) -> bool:
    try:
        from app.services.notification_orchestrator import NotificationOrchestrator

        body = reason
        if skill_name:
            body = f"{reason}\n\nSuggested skill: {skill_name}"

        # Build seed message for tap-to-conversation
        seed_message = (
            f"[PROACTIVE ALERT] Your watch \"{watch_name}\" just triggered.\n\n"
            f"Condition: {reason}\n"
            f"Watch type: {watch_type}\n"
            f"Watch ID: {watch_id}\n\n"
            f"Please investigate this and give me a summary of what's happening "
            f"and what actions I should consider."
        )

        orchestrator = NotificationOrchestrator.get_instance()
        await orchestrator.dispatch(
            user_id=user_id,
            title=f"Watch: {watch_name}",
            body=body,
            event_type="immediate",
            priority="normal",
            dedupe_key=f"watch-{watch_id}-{date_et}-{scheduled_time}",
            # NEW — extra metadata passed through to APNs payload
            extra_payload={
                "notification_type": "watch_alert",
                "watch_id": watch_id,
                "watch_name": watch_name,
                "watch_type": watch_type,
                "seed_message": seed_message,
            },
        )
        return True
    except Exception:
        logger.exception("[WATCHES] Notification dispatch failed for watch %s", watch_id)
        return False
```

Update the caller `_evaluate_single_watch()` to pass `watch_type` and `observed_text` through:

```python
notified = await _send_watch_notification(
    user_id=user_id,
    watch_id=watch_id,
    watch_name=watch_name,
    watch_type=watch_type,         # ADD
    skill_name=skill_name,
    reason=eval_result.reason,
    observed_text=eval_result.observed_text,  # ADD
    date_et=date_et,
    scheduled_time=scheduled_time,
)
```

### Step 2: Thread `extra_payload` Through NotificationOrchestrator → APNs

**File:** `margot-backend/app/services/notification_orchestrator.py`

Add `extra_payload: Optional[Dict[str, Any]] = None` parameter to `dispatch()`. Pass it through to `apns_service.send_to_user()`.

**File:** `margot-backend/app/services/apns_service.py`

Add `extra_payload: Optional[Dict[str, Any]] = None` parameter to `send_to_user()` and `_send_single()`. Merge it into the APNs JSON payload alongside the existing fields:

```python
payload: Dict[str, Any] = {
    "aps": {
        "alert": {"title": title, "body": body},
        "sound": "default",
        "badge": 1,
        "category": category,
    },
    "event_id": event_id,
}
if notification_id:
    payload["notification_id"] = notification_id
if conversation_id:
    payload["conversation_id"] = conversation_id
if reminder_id:
    payload["reminder_id"] = reminder_id

# NEW — merge extra fields into top-level payload
if extra_payload:
    for key, value in extra_payload.items():
        if key not in payload and key != "aps":  # Never overwrite aps
            payload[key] = value
```

**Important:** APNs payload size limit is 4KB. The `seed_message` should be kept under ~500 chars to stay safe. Add a truncation guard:

```python
if extra_payload:
    seed = extra_payload.get("seed_message", "")
    if len(seed) > 500:
        extra_payload["seed_message"] = seed[:497] + "..."
```

### Step 3: Also Enrich Heartbeat Coordinator Findings

**File:** `margot-backend/app/services/heartbeat_service.py`

The heartbeat coordinator sends notifications via the `send_notification` tool during its ReAct loop. These notifications also lack context for tap-to-conversation.

The `send_notification` tool definition needs an optional `seed_message` field. When the heartbeat coordinator decides something needs attention and calls `send_notification`, it should also provide a seed message summarizing the finding.

Update the `send_notification` tool's implementation (wherever it's defined — likely in `app/mcp/tool_definitions.py` or a tools file) to accept and forward `extra_payload`:

```python
# In the send_notification tool handler:
extra_payload = {}
if arguments.get("seed_message"):
    extra_payload["seed_message"] = arguments["seed_message"]
    extra_payload["notification_type"] = "heartbeat_finding"

await orchestrator.dispatch(
    user_id=user_id,
    title=title,
    body=body,
    event_type="immediate",
    priority=priority,
    extra_payload=extra_payload if extra_payload else None,
)
```

Then update the heartbeat system prompt (`prompts/HEARTBEAT.md`) to instruct the coordinator to include seed messages:

```markdown
## Notification Rules

- When calling send_notification, ALWAYS include a `seed_message` parameter.
- The seed_message should be a natural-language prompt that gives full context:
  "Your Gmail has an urgent email from [client] about [subject]. 
   The email was received at [time]. Here's what I found: [brief summary]. 
   What would you like to do?"
- Keep seed_message under 400 characters.
```

### Step 4: iOS — Handle Tap with Conversation Creation

**File:** `IOS-APP/Margot/Services/NotificationReplyHandler.swift`

Update `handleTap()` to create a new conversation when there's a seed message but no existing conversation:

```swift
private func handleTap(
    conversationId: String?,
    notificationId: String?,
    eventId: String?
) {
    // Clear badge
    NotificationManager.shared.clearBadge()

    // Mark as read via WebSocket
    if (notificationId?.isEmpty == false) || eventId != nil {
        WebSocketManager.shared.sendRead(
            notificationId: notificationId ?? "", 
            eventId: eventId
        )
    }

    // Navigate to existing conversation if we have one
    if let conversationId, !conversationId.isEmpty {
        pendingNavigationConversationId = conversationId
        return
    }

    // NEW: If we have a seed message, create a new conversation
    if let seedMessage = pendingSeedMessage, !seedMessage.isEmpty {
        let newConversationId = UUID().uuidString
        Task {
            let success = await sendSeedToBackend(
                text: seedMessage,
                conversationId: newConversationId
            )
            if success {
                pendingNavigationConversationId = newConversationId
            }
        }
        pendingSeedMessage = nil
    }
}
```

**But wait** — the seed message needs to get from the APNs payload into `handleTap()`. Update the flow:

**File:** `IOS-APP/Margot/Services/NotificationDelegate.swift`

In `userNotificationCenter(_:didReceive:withCompletionHandler:)`, extract the new fields:

```swift
case UNNotificationDefaultActionIdentifier:
    var info: [String: Any] = [
        "notification_id": notificationId ?? "",
        "conversation_id": conversationId ?? "",
    ]
    if let eventId { info["event_id"] = eventId }
    
    // NEW — extract watch/heartbeat context
    if let seedMessage = userInfo["seed_message"] as? String {
        info["seed_message"] = seedMessage
    }
    if let notificationType = userInfo["notification_type"] as? String {
        info["notification_type"] = notificationType
    }
    if let watchId = userInfo["watch_id"] as? String {
        info["watch_id"] = watchId
    }
    
    DispatchQueue.main.async {
        NotificationCenter.default.post(
            name: .margotNotificationTapped,
            object: nil,
            userInfo: info
        )
    }
```

**File:** `IOS-APP/Margot/Services/NotificationReplyHandler.swift`

Add a property to hold the seed message and update the tap observer:

```swift
/// Pending seed message from a proactive notification tap
private var pendingSeedMessage: String?

// In the tapObserver closure:
tapObserver = NotificationCenter.default.addObserver(
    forName: .margotNotificationTapped,
    object: nil,
    queue: .main
) { [weak self] notification in
    let userInfo = notification.userInfo
    let conversationId = userInfo?["conversation_id"] as? String
    let notificationId = userInfo?["notification_id"] as? String
    let eventId = userInfo?["event_id"] as? String
    let seedMessage = userInfo?["seed_message"] as? String  // NEW
    Task { @MainActor in
        self?.pendingSeedMessage = seedMessage  // NEW
        self?.handleTap(
            conversationId: conversationId,
            notificationId: notificationId,
            eventId: eventId
        )
    }
}
```

Add the backend send method (reuse the pattern from `sendReplyToBackend`):

```swift
private func sendSeedToBackend(text: String, conversationId: String) async -> Bool {
    // Identical to sendReplyToBackend — same endpoint, same payload structure.
    // The chat endpoint creates a new conversation when the conversationId is new.
    // Consider extracting a shared method to avoid duplication.
    let baseURLString = UserDefaults.standard.string(forKey: "serverBaseURL")
        ?? Constants.API.defaultBaseURL
    let userId = UserDefaults.standard.string(forKey: "userId")
        ?? AppSettings.primaryUserId

    guard let url = URL(string: baseURLString + Constants.API.chatEndpoint) else {
        return false
    }

    let chatRequest = ChatRequest(
        messages: [ChatMessage(role: "user", content: text)],
        stream: false,
        userId: userId,
        conversationId: conversationId
    )

    var request = URLRequest(url: url)
    request.httpMethod = "POST"
    request.setValue("application/json", forHTTPHeaderField: "Content-Type")
    request.timeoutInterval = 30

    do {
        request.httpBody = try JSONEncoder().encode(chatRequest)
        let (_, response) = try await URLSession.shared.data(for: request)
        if let httpResponse = response as? HTTPURLResponse {
            return (200...299).contains(httpResponse.statusCode)
        }
        return false
    } catch {
        print("[SEED] Failed to send seed message: \(error)")
        return false
    }
}
```

### Step 5: Handle Loading State in Chat UI

When the user taps a notification and a seed message is sent, there's a moment where the conversation is being created and the coordinator is processing. The UI should show this gracefully.

**File:** `IOS-APP/Margot/Views/ConversationSidebar.swift`

The existing `navigateToConversationFromNotification()` method refreshes the conversation list and navigates. For seed-message conversations, the conversation won't exist in the list until the backend creates it. Update to handle this:

```swift
@MainActor
private func navigateToConversationFromNotification(_ conversationId: String) async {
    defer { replyHandler.pendingNavigationConversationId = nil }

    // Try immediate navigation
    if let conversation = listViewModel.conversations.first(where: { $0.id == conversationId }) {
        selectConversation(conversation)
        return
    }

    // Refresh and retry
    await listViewModel.refresh()
    if let conversation = listViewModel.conversations.first(where: { $0.id == conversationId }) {
        selectConversation(conversation)
        return
    }

    // NEW: For seed-message conversations, the backend may still be processing.
    // Wait briefly and retry once more before giving up.
    try? await Task.sleep(for: .seconds(2))
    await listViewModel.refresh()
    if let conversation = listViewModel.conversations.first(where: { $0.id == conversationId }) {
        selectConversation(conversation)
        return
    }

    sidebarAlertMessage = "Could not find conversation for this notification."
}
```

**Alternative (better UX):** Instead of waiting, navigate immediately to a new empty chat with that `conversationId` and let the streaming response populate it. This requires `ChatViewModel` to support being initialized with a conversation ID that doesn't exist yet — which it may already handle if it creates conversations lazily.

---

## Files Modified

| File | Change |
|------|--------|
| `margot-backend/app/services/watch_registry.py` | Add `watch_type`, `observed_text`, `seed_message` to `_send_watch_notification()`. Update caller. |
| `margot-backend/app/services/notification_orchestrator.py` | Add `extra_payload` parameter to `dispatch()`, thread through to APNs. |
| `margot-backend/app/services/apns_service.py` | Add `extra_payload` parameter to `send_to_user()` and `_send_single()`. Merge into APNs JSON. Add truncation guard. |
| `margot-backend/prompts/HEARTBEAT.md` | Add seed_message instruction to notification rules. |
| `margot-backend/app/mcp/tool_definitions.py` (or wherever `send_notification` is defined) | Add `seed_message` parameter to tool schema and handler. |
| `IOS-APP/Margot/Services/NotificationDelegate.swift` | Extract `seed_message`, `notification_type`, `watch_id` from APNs userInfo on tap. |
| `IOS-APP/Margot/Services/NotificationReplyHandler.swift` | Add `pendingSeedMessage` property. Update `handleTap()` to create conversation from seed. Add `sendSeedToBackend()`. Refactor shared send logic. |
| `IOS-APP/Margot/Views/ConversationSidebar.swift` | Add retry with delay for seed-message conversations in `navigateToConversationFromNotification()`. |

---

## Testing

| Scenario | Expected Behavior |
|----------|-------------------|
| Watch triggers → notification arrives → tap notification | App creates new conversation with seed message, navigates to it, coordinator responds with analysis |
| Heartbeat finds urgent email → notification → tap | Same flow — new conversation seeded with heartbeat finding context |
| Notification with existing `conversation_id` → tap | Existing behavior preserved — navigates to that conversation |
| Notification tap while app is killed | App launches, seed message sent, conversation created, navigated to |
| Notification inline reply (text input) | Existing behavior preserved — reply sent to conversation |
| APNs payload > 4KB (very long seed message) | Seed message truncated to 500 chars, still functional |
| Watch triggers but notification tap has no seed_message (backwards compat) | Falls through to existing "clear badge only" behavior — no crash |

### Manual Test Sequence

1. Create a watch via admin API with a condition that will trigger (e.g., `price_below` with a threshold above current price)
2. Wait for next heartbeat slot (or trigger via `POST /admin/heartbeat/trigger`)
3. Verify APNs payload includes `seed_message`, `notification_type`, `watch_id`
4. Tap the notification on iOS device
5. Verify: new conversation appears in sidebar, seed message is the first user message, coordinator responds with relevant analysis
6. Verify: conversation title is auto-generated from the context (not "New Chat")

---

## Rollback

**Backend:** Remove `extra_payload` parameter from dispatch chain. Watch notifications revert to title/body only. No schema changes involved — purely additive code.

**iOS:** Revert `NotificationReplyHandler.swift` and `NotificationDelegate.swift` to previous versions. Tap behavior reverts to navigate-only (no conversation creation).

Both sides are backward-compatible: if the iOS app receives a notification without `seed_message`, it falls through to existing behavior. If the backend sends `extra_payload` but the iOS app hasn't been updated, the extra fields are silently ignored in `userInfo`.

---

## Success Criteria

- [ ] Tapping a watch notification creates a new conversation seeded with alert context
- [ ] Tapping a heartbeat notification creates a new conversation seeded with finding context  
- [ ] Coordinator immediately investigates and responds with useful analysis (not a generic greeting)
- [ ] Existing notification behaviors (navigate to conversation, inline reply) are unaffected
- [ ] APNs payload stays under 4KB
- [ ] Works when app is in foreground, background, and terminated
- [ ] Conversation title is contextually generated (e.g., "Gate Depot Traffic Alert" not "New Chat")

---

## Architecture Review Addendum (February 16, 2026)

### APNs Payload Budget Fix

The 4KB APNs payload limit is tighter than the ticket accounts for. The overhead breakdown:
- `aps` dictionary (alert, sound, badge, category): ~200 bytes
- `event_id` (~50 bytes)
- `notification_id` (~50 bytes)
- `notification_type` (~30 bytes)
- `watch_id` (~50 bytes)
- `watch_name` (variable — could be 50+ bytes)
- `watch_type` (~20 bytes)
- JSON structural overhead (braces, quotes, commas): ~100 bytes

That's **~550+ bytes** of overhead before the seed message. If `watch_name` is long (e.g., "Mountain Meadow Systems SSL Certificate Expiry Watch"), the budget shrinks further.

**Fix:** Calculate available space dynamically instead of hardcoding 500 chars:

```python
# In apns_service.py, after building the base payload:
import json
base_size = len(json.dumps(payload).encode('utf-8'))
max_seed_chars = max(100, (4096 - base_size - 100) // 1)  # 100 byte safety margin
if extra_payload and "seed_message" in extra_payload:
    seed = extra_payload["seed_message"]
    if len(seed.encode('utf-8')) > max_seed_chars:
        extra_payload["seed_message"] = seed[:max_seed_chars - 3] + "..."
```

### Edge Cases to Handle

**Ghost watch:** User taps notification for a watch that was deleted between trigger and tap. The `watch_id` in the payload references a nonexistent watch. The seed message will still contain the trigger context, so the coordinator can still investigate — but it won't be able to list/acknowledge the watch. Add to coordinator prompt: "If a watch referenced in a proactive alert no longer exists, inform the user it was deleted and offer to recreate it."

**Multiple notifications from same watch:** User doesn't tap for an hour, then taps the most recent. All notifications carry the same `watch_id` but different `event_id`s. Each tap should create a **separate** conversation (different UUID). The coordinator in each conversation has the same context, which is fine — the user may only interact with one.

**Stale notification:** Watch triggered 3 hours ago, user taps now. The seed message says "just triggered" but the condition may have resolved. The coordinator should re-check the condition as its first action. Add to seed message template: "This alert was generated at {timestamp}. Please check the current status."

```python
# Updated seed message template:
seed_message = (
    f"[PROACTIVE ALERT] Your watch \"{watch_name}\" triggered at {now_et.strftime('%I:%M %p ET')}.\n\n"
    f"Condition: {reason}\n"
    f"Watch type: {watch_type}\n"
    f"Watch ID: {watch_id}\n\n"
    f"Please check the current status of this condition and give me a summary "
    f"of what's happening and what actions I should consider."
)
```

### App State Handling

The three iOS app states on notification tap need different handling:

| State | Behavior | Risk |
|-------|----------|------|
| Foreground | Easiest — extract seed, create conversation, navigate | Low |
| Background | App wakes, processes notification, navigates | Medium — ensure async task completes before app suspends |
| Terminated | App launches fresh, processes notification | High — UI not ready, conversation list not loaded |

For the terminated state, the retry-with-delay approach (wait 2s, refresh, retry) is fragile. A better pattern: navigate to a loading state immediately, then populate when data arrives. But this is a UX refinement — the retry approach works as an MVP.
