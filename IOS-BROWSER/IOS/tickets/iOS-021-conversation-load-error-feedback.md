# iOS-021: Show Error When Conversation Load Fails

## Priority: Medium
## Estimate: 15 minutes
## Status: Open

## Problem

When selecting a conversation from the sidebar, if the load fails (network error, 404, etc.), the user sees:
- Sidebar closes
- Empty chat view
- No error message

The failure is completely silent.

## Current Code

```swift
// ConversationSidebar.swift
private func selectConversation(_ conversation: Conversation) {
    appState.currentConversationId = conversation.id
    appState.closeSidebar()
    Task {
        await chatViewModel.loadConversation(conversation)  // Silent failure
    }
}
```

`ChatViewModel.loadConversation` does set `errorMessage` on failure, but the sidebar is already closed so user doesn't see context.

## Solution

Check for errors after load and show appropriate feedback.

### Option A: Check result and reopen sidebar on failure

```swift
private func selectConversation(_ conversation: Conversation) {
    appState.currentConversationId = conversation.id
    appState.closeSidebar()
    
    Task {
        await chatViewModel.loadConversation(conversation)
        
        // If load failed, the error will show via ChatView's error toast
        // But also provide haptic feedback
        if chatViewModel.errorMessage != nil {
            Haptics.error()
        }
    }
}
```

### Option B: Don't close sidebar until load succeeds

```swift
private func selectConversation(_ conversation: Conversation) {
    Task {
        await chatViewModel.loadConversation(conversation)
        
        if chatViewModel.errorMessage == nil {
            appState.currentConversationId = conversation.id
            appState.closeSidebar()
        } else {
            Haptics.error()
            // Error shows in ChatView behind sidebar
        }
    }
}
```

Option A is better UX - closing sidebar immediately feels more responsive, and error toast will appear in chat view.

## Files to Modify

- `Margot/Views/ConversationSidebar.swift`

## Acceptance Criteria

- [ ] Error haptic plays when conversation load fails
- [ ] Error toast visible in chat view
- [ ] User can retry or select different conversation

## Testing

1. Disconnect from Tailscale
2. Open sidebar, tap a conversation
3. Verify error haptic and toast appear
4. Reconnect, verify retry works
