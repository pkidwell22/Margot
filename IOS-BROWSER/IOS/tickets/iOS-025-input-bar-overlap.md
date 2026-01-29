# iOS-025: Message Scroll Area - Input Bar Overlap Fix

**Priority:** High  
**Effort:** Low (1 hour)  
**Component:** `ChatView.swift`  
**Created:** 2026-01-28

---

## Problem

Message content scrolls behind the floating input bar without sufficient padding, causing the last message text to be cut off or obscured. Users cannot read the end of the most recent message without scrolling up.

## Current Behavior

- Messages have `.padding(.bottom, 100)` per architecture docs
- Input bar floats over content with glass material
- When scrolled to bottom, message text partially hidden behind input
- Status indicator adds additional height not accounted for
- Safe area insets may vary by device

## Expected Behavior

- All message content fully visible above the input bar at all times
- When scrolled to bottom, clear visual separation between last message and input
- Works correctly whether status indicator is visible or hidden
- Consistent experience across all iPhone sizes

## Technical Approach

### Increase Bottom Padding

```swift
// In ChatView.swift
ScrollView {
    LazyVStack(alignment: .leading, spacing: 12) {
        ForEach(messages) { message in
            MessageBubble(message: message)
        }
    }
    .padding(.horizontal, 16)
    .padding(.top, 70)      // Header buttons clearance
    .padding(.bottom, 130)  // Increased: input (60) + status (24) + padding (16) + safe area buffer (30)
}
```

### Dynamic Calculation (Better)

Calculate based on actual component heights:

```swift
@State private var inputBarHeight: CGFloat = 60
@State private var statusIndicatorHeight: CGFloat = 24

var bottomPadding: CGFloat {
    inputBarHeight + statusIndicatorHeight + 20 // 20pt visual buffer
}

ScrollView {
    LazyVStack {
        // messages
    }
    .padding(.bottom, bottomPadding)
}
```

### Use GeometryReader for Safe Area

```swift
GeometryReader { geometry in
    ScrollView {
        LazyVStack {
            // messages
        }
        .padding(.bottom, 130 + geometry.safeAreaInsets.bottom)
    }
}
```

## Acceptance Criteria

- [ ] Last message fully visible when scrolled to bottom
- [ ] Minimum 16-20pt visual gap between last message and input bar
- [ ] Works correctly with status indicator visible
- [ ] Works correctly with status indicator hidden
- [ ] Consistent on iPhone SE, iPhone 15, iPhone 15 Pro Max
- [ ] No excessive empty space when only a few messages

## Files to Modify

- `Margot/Views/ChatView.swift` - Scroll content padding

## Testing

1. Open conversation with 10+ messages
2. Scroll to bottom
3. Verify last message fully readable (not clipped by input)
4. Trigger tool use to show status indicator
5. Verify padding still adequate with status visible
6. Test on multiple device sizes via simulator

## Notes

Simple fix but high visibility. Users will notice immediately when their messages aren't cut off.
