# iOS-031: Chat Library Title Truncation Consistency

**Priority:** Low  
**Effort:** Low (30 minutes)  
**Component:** `SidebarOverlay.swift`  
**Created:** 2026-01-28

---

## Problem

Chat titles in the sidebar are truncated at inconsistent lengths. Some titles show more text than others despite appearing to have the same available space. This creates visual inconsistency.

## Current Behavior

Examples from screenshot:
- "Hey Margot, how much has gate depot earned so far ..."
- "Hey Margot, what's the latest on Gate Depot's perf..."
- "Hey Margo, pull up some pictures of Van Gogh's bes..."
- "Hey Margot, who's playing in the Super Bowl this y..."

Truncation points vary despite similar content structure.

## Expected Behavior

- All titles truncate at consistent point (either character count or visual width)
- Two-line titles if space permits for better context
- Ellipsis (...) applied uniformly at end
- Clean, consistent visual rhythm in the list

## Technical Approach

### Consistent Line Limit

```swift
// SidebarOverlay.swift - Conversation row
struct ConversationRow: View {
    let conversation: Conversation
    let isSelected: Bool
    
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(conversation.title)
                .font(.system(size: 15, weight: .medium))
                .foregroundColor(.white)
                .lineLimit(2)  // Allow two lines
                .truncationMode(.tail)
                .frame(maxWidth: .infinity, alignment: .leading)
            
            HStack {
                Text(conversation.relativeTime)
                    .font(.caption)
                    .foregroundColor(.gray)
                
                Text("•")
                    .foregroundColor(.gray)
                
                Text("\(conversation.messageCount) messages")
                    .font(.caption)
                    .foregroundColor(.gray)
            }
        }
        .padding(.vertical, 12)
        .padding(.horizontal, 16)
        .background(isSelected ? Color.white.opacity(0.1) : Color.clear)
    }
}
```

### Fixed Height Approach

If consistent visual height is more important:

```swift
Text(conversation.title)
    .font(.system(size: 15, weight: .medium))
    .lineLimit(1)  // Single line only
    .truncationMode(.tail)
    .frame(height: 20, alignment: .leading)
```

### Smart Truncation (Remove Common Prefix)

Since all titles start with "Hey Margot, ":

```swift
var displayTitle: String {
    let prefix = "Hey Margot, "
    if conversation.title.hasPrefix(prefix) {
        return String(conversation.title.dropFirst(prefix.count)).capitalized
    }
    return conversation.title
}

// Results in cleaner titles:
// "How much has gate depot earned..." instead of "Hey Margot, how much has gate depot earned..."
```

## Acceptance Criteria

- [ ] All chat titles truncate at consistent visual width
- [ ] Two lines available for longer titles (preferred)
- [ ] Ellipsis appears at end of truncated text
- [ ] No orphaned single words on second line
- [ ] Selected state styling still works correctly

## Files to Modify

- `Margot/Views/SidebarOverlay.swift` - Conversation row styling

## Testing

1. Open sidebar with 10+ conversations
2. Verify all titles have consistent truncation
3. Verify metadata (time, message count) aligns properly
4. Test with very short titles
5. Test with very long titles
6. Verify selected state highlights correctly

## Notes

Minor polish but contributes to overall professional feel. Consider the smart truncation approach to remove redundant "Hey Margot, " prefix from sidebar display.
