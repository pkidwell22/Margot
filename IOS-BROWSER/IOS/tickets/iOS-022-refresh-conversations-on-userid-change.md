# iOS-022: Refresh Conversations When User ID Changes

## Priority: Low
## Estimate: 10 minutes
## Status: Open

## Problem

`ConversationListViewModel` binds to `AppSettings` once in `.task` modifier. If the user changes their `userId` in settings (e.g., reset to defaults), the conversation list continues showing the old user's conversations until app restart.

## Current Code

```swift
// ConversationSidebar.swift
.task {
    listViewModel.bind(settings: appSettings)
    await listViewModel.loadConversations()  // Only called once
}
```

## Solution

Observe settings changes and reload when `userId` changes.

```swift
// ConversationSidebar.swift
.task {
    listViewModel.bind(settings: appSettings)
    await listViewModel.loadConversations()
}
.onChange(of: appSettings.userId) { _, _ in
    Task {
        await listViewModel.loadConversations()
    }
}
```

## Alternative

Could also observe in `ConversationListViewModel` itself using Combine, but the view-level approach is simpler and matches SwiftUI patterns.

## Files to Modify

- `Margot/Views/ConversationSidebar.swift`

## Acceptance Criteria

- [ ] Changing user ID in settings immediately refreshes conversation list
- [ ] "Reset to Defaults" in settings refreshes conversation list
- [ ] No unnecessary reloads when other settings change

## Testing

1. Open sidebar, note conversations shown
2. Go to Settings > Reset to Defaults (if user ID was different)
3. Re-open sidebar
4. Verify conversation list reflects new user ID
