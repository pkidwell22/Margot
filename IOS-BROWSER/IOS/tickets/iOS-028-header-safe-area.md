# iOS-028: Header Safe Area - Content Clipping Fix

**Priority:** Medium  
**Effort:** Low (30 minutes)  
**Component:** `ChatView.swift`  
**Created:** 2026-01-28

---

## Problem

When scrolling up quickly, message content appears to overlap with or clip into the status bar/notch area. The top of the scroll content doesn't have a clean visual boundary, making it look unpolished when content scrolls behind the floating header buttons.

## Current Behavior

- Content scrolls freely behind header buttons
- No visual masking or fade at top edge
- Text visible in dynamic island/notch area when scrolling
- Header buttons can be hard to distinguish from content behind them

## Expected Behavior

- Content masked or faded at top edge
- Clean visual boundary between system UI and chat content
- Header buttons have clear visual separation from scrolling content
- Professional appearance matching native iOS apps

## Technical Approach

### Add Gradient Overlay Behind Header

```swift
// ChatView.swift
ZStack {
    // Layer 1: Background
    Color.black.edgesIgnoringSafeArea(.all)
    
    // Layer 2: Scrollable content
    ScrollView {
        LazyVStack { /* messages */ }
            .padding(.top, 70)
            .padding(.bottom, 130)
    }
    
    // Layer 3: Header with gradient background
    VStack {
        HStack {
            // Sidebar button
            Button(action: { showSidebar.toggle() }) {
                Image(systemName: "line.3.horizontal")
                    .font(.title2)
                    .foregroundColor(.white)
                    .frame(width: 40, height: 40)
                    .background(.ultraThinMaterial, in: Circle())
            }
            
            Spacer()
            
            // Settings & New Chat buttons
            HStack(spacing: 12) {
                Button(action: { /* settings */ }) {
                    Image(systemName: "gearshape")
                        .font(.title2)
                        .foregroundColor(.white)
                        .frame(width: 40, height: 40)
                        .background(.ultraThinMaterial, in: Circle())
                }
                
                Button(action: { /* new chat */ }) {
                    Image(systemName: "square.and.pencil")
                        .font(.title2)
                        .foregroundColor(.white)
                        .frame(width: 40, height: 40)
                        .background(.ultraThinMaterial, in: Circle())
                }
            }
        }
        .padding(.horizontal, 16)
        .padding(.top, 8)
        .background(
            // Gradient fade from solid black to transparent
            LinearGradient(
                colors: [
                    Color.black,
                    Color.black.opacity(0.8),
                    Color.black.opacity(0)
                ],
                startPoint: .top,
                endPoint: .bottom
            )
            .frame(height: 100)
            .edgesIgnoringSafeArea(.top)
        )
        
        Spacer()
    }
    
    // Layer 4: Input bar (existing)
}
```

### Alternative: Content Mask

Apply mask to ScrollView so content fades at top:

```swift
ScrollView {
    // content
}
.mask(
    VStack(spacing: 0) {
        LinearGradient(
            colors: [.clear, .white],
            startPoint: .top,
            endPoint: .bottom
        )
        .frame(height: 30)
        
        Color.white
    }
)
```

## Acceptance Criteria

- [ ] Content doesn't visually overlap with status bar/dynamic island
- [ ] Header buttons have clear background separation
- [ ] Gradient fade is subtle and professional (not jarring)
- [ ] Fade doesn't interfere with reading top messages
- [ ] Works correctly on devices with notch and dynamic island

## Files to Modify

- `Margot/Views/ChatView.swift` - Header overlay styling

## Testing

1. Open conversation with many messages
2. Scroll up quickly
3. Verify content fades smoothly at top
4. Verify header buttons remain clearly visible
5. Test on iPhone SE (no notch) and iPhone 15 Pro (dynamic island)

## Notes

Subtle polish that makes the app feel more native and professional. Similar to how iOS Messages handles the navigation bar area.
