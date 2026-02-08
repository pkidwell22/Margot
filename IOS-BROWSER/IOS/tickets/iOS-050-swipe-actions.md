# iOS-050: Swipe Actions for Conversation List

## Priority: MEDIUM
## Effort: 45 minutes
## Type: UX Enhancement

---

## Problem

Pin, delete, and other conversation actions require navigating to a context menu or action sheet. iOS users expect swipe gestures on list items as the primary interaction pattern for these actions.

## Solution

Add swipe actions to conversation rows using SwiftUI's `.swipeActions()` modifier.

---

## Implementation

```swift
ForEach(conversations) { conversation in
    ConversationRow(conversation: conversation)
        .swipeActions(edge: .trailing, allowsFullSwipe: true) {
            Button(role: .destructive) {
                viewModel.deleteConversation(conversation.id)
            } label: {
                Label("Delete", systemImage: "trash")
            }
        }
        .swipeActions(edge: .leading, allowsFullSwipe: true) {
            Button {
                viewModel.togglePin(conversation.id)
            } label: {
                Label(
                    conversation.isPinned ? "Unpin" : "Pin",
                    systemImage: conversation.isPinned ? "pin.slash" : "pin"
                )
            }
            .tint(conversation.isPinned ? .gray : .orange)
        }
}
```

### Actions

| Direction | Action | Color | Full Swipe |
|-----------|--------|-------|:---:|
| Trailing (←) | Delete | Red (destructive) | ✅ |
| Leading (→) | Pin/Unpin | Orange/Gray | ✅ |

### Delete Confirmation

Full swipe delete should trigger a confirmation alert:
```swift
.alert("Delete Conversation?", isPresented: $showDeleteConfirmation) {
    Button("Delete", role: .destructive) { confirmDelete() }
    Button("Cancel", role: .cancel) { }
} message: {
    Text("This cannot be undone.")
}
```

---

## Testing Checklist

- [ ] Swipe left shows delete button
- [ ] Swipe right shows pin/unpin button
- [ ] Full swipe left triggers delete confirmation
- [ ] Full swipe right toggles pin immediately
- [ ] Pin button label changes based on current pin state
- [ ] Delete confirmation prevents accidental deletion
- [ ] Swipe actions work within accordion sections (iOS-049)
- [ ] Haptic feedback on full swipe (UIImpactFeedbackGenerator)

## Related Tickets

- `iOS-049-conversation-accordion.md` — Swipe actions within grouped sections
