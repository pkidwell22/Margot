# iOS-029: Message Bubble Visual Distinction

**Priority:** Medium  
**Effort:** Medium (1-2 hours)  
**Component:** `MessageBubble.swift`  
**Created:** 2026-01-28

---

## Problem

User and assistant messages lack clear visual distinction beyond text alignment. Both appear as plain white text on black background with no visible bubble or container styling. This makes it harder to quickly scan conversations and identify who said what.

## Current Behavior

- User messages: right-aligned, white text, no background
- Assistant messages: left-aligned, white text, no background
- Only differentiation is horizontal position
- No bubble backgrounds visible in screenshots

## Expected Behavior (Per Design Spec)

- User messages: subtle glass/frosted bubble background
- Assistant messages: plain text or very subtle background
- Clear visual hierarchy distinguishing sender at a glance
- Consistent with Margot green accent theme

## Technical Approach

### Implement Glass Bubble for User Messages

```swift
// MessageBubble.swift
struct MessageBubble: View {
    let message: Message
    @Environment(\.colorScheme) var colorScheme
    
    var body: some View {
        HStack {
            if message.role == .user {
                Spacer(minLength: 60)
            }
            
            VStack(alignment: message.role == .user ? .trailing : .leading, spacing: 4) {
                // Images first (per iOS-027)
                if let images = message.images, !images.isEmpty {
                    ImageGalleryView(images: images)
                }
                
                // Message content
                messageContent
                    .padding(.horizontal, 16)
                    .padding(.vertical, 12)
                    .background(backgroundForRole)
                    .clipShape(messageBubbleShape)
            }
            
            if message.role == .assistant {
                Spacer(minLength: 60)
            }
        }
        .padding(.horizontal, 16)
    }
    
    @ViewBuilder
    var backgroundForRole: some View {
        switch message.role {
        case .user:
            // Glass effect for user messages
            RoundedRectangle(cornerRadius: 18)
                .fill(.ultraThinMaterial)
                .overlay(
                    RoundedRectangle(cornerRadius: 18)
                        .stroke(Color.white.opacity(0.1), lineWidth: 1)
                )
        case .assistant:
            // Clean/minimal for assistant - just subtle background
            Color.clear
        }
    }
    
    var messageBubbleShape: some Shape {
        RoundedRectangle(cornerRadius: 18)
    }
    
    @ViewBuilder
    var messageContent: some View {
        // MarkdownUI content
        Markdown(message.content)
            .markdownTheme(.margot)
    }
}
```

### Alternative: Subtle Background for Both

If glass material feels too heavy, use subtle opacity backgrounds:

```swift
var backgroundForRole: some View {
    switch message.role {
    case .user:
        RoundedRectangle(cornerRadius: 18)
            .fill(Color.white.opacity(0.1))
    case .assistant:
        Color.clear // Or very subtle: Color.white.opacity(0.03)
    }
}
```

### Bubble Shape with Tail (iOS Messages Style)

For more distinct message appearance:

```swift
struct MessageBubbleShape: Shape {
    let isUser: Bool
    
    func path(in rect: CGRect) -> Path {
        let radius: CGFloat = 18
        var path = Path()
        
        // Standard rounded rect with optional tail
        // ... path construction
        
        return path
    }
}
```

## Acceptance Criteria

- [ ] User messages have visible glass/frosted bubble background
- [ ] Assistant messages remain clean and minimal
- [ ] Bubble corners are properly rounded (18pt)
- [ ] Bubbles don't feel heavy or obtrusive
- [ ] Text remains highly readable on both bubble types
- [ ] Works with both short and long messages
- [ ] Code blocks render correctly inside bubbles

## Files to Modify

- `Margot/Views/MessageBubble.swift` - Bubble styling
- `Margot/Utilities/Colors.swift` - If adding new colors

## Testing

1. Open conversation with multiple back-and-forth messages
2. Verify user messages have visible bubble background
3. Verify assistant messages remain clean
4. Test with short messages (1 line)
5. Test with long messages (multiple paragraphs)
6. Test with messages containing code blocks
7. Verify readability in both light conditions

## Notes

This is about creating visual rhythm in the conversation. Users should be able to quickly scan and identify their own messages without reading content. Similar visual language to iMessage but with Margot's dark theme.
