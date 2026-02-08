# iOS-051: Pull-to-Refresh for Conversation List

## Priority: MEDIUM
## Effort: 15 minutes
## Type: UX Enhancement

---

## Problem

The conversation list refreshes on a 5-minute cache TTL (matching the desktop). Users have no way to force a refresh without relaunching the app or waiting. Pull-to-refresh is a universal iOS pattern that users expect.

## Solution

Add `.refreshable {}` modifier to the conversation list.

---

## Implementation

```swift
List {
    // ... conversation sections ...
}
.refreshable {
    await viewModel.loadConversations()  // force=true, resets to page 1
}
```

That's it. SwiftUI handles the pull gesture, spinner animation, and haptic feedback.

### Behavior

- Pull-to-refresh calls `loadConversations()` which:
  - Resets `currentPage` to 1
  - Fetches fresh first page
  - Replaces all conversations (not append)
  - Resets `hasMore` from fresh response
  - Clears any pagination state
- The 5-minute cache is bypassed (force refresh)

---

## Testing Checklist

- [ ] Pull down on conversation list triggers refresh
- [ ] Spinner appears during refresh
- [ ] Conversations update after refresh completes
- [ ] Pagination resets to page 1
- [ ] Previously loaded "more" conversations are replaced with fresh page 1
- [ ] Works within accordion sections (iOS-049)
- [ ] Haptic feedback on pull threshold

## Related Tickets

- `iOS-048-conversation-pagination.md` — Pull-to-refresh resets pagination state
