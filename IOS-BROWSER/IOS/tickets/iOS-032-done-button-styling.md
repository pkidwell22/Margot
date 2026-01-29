# iOS-032: Add Files Modal - Done Button Styling

**Priority:** Low  
**Effort:** Low (15 minutes)  
**Component:** Attachment sheet  
**Created:** 2026-01-28

---

## Problem

The "Done" button in the Add Files modal has a dark gray pill background that doesn't quite match the Margot green accent theme used elsewhere in the app. While functional, it's a minor visual inconsistency.

## Current Behavior

- "Done" button: green text (#00D26A) on dark gray pill background
- Rest of modal uses green accents consistently (icons, chevrons)
- Slight visual mismatch between button and other green elements

## Expected Behavior

Options:
1. **Minimal**: Green text only, no pill background (matches iOS standard)
2. **Accent**: Green text with subtle green-tinted pill background
3. **Primary**: Solid green background with white text (full CTA style)

Recommendation: Option 1 (minimal) for consistency with iOS conventions.

## Technical Approach

### Option 1: Minimal (Recommended)

```swift
// In attachment sheet
Button("Done") {
    dismiss()
}
.foregroundColor(Color("MargotGreen"))
// Remove any background modifier
```

### Option 2: Green-Tinted Background

```swift
Button("Done") {
    dismiss()
}
.foregroundColor(Color("MargotGreen"))
.padding(.horizontal, 16)
.padding(.vertical, 8)
.background(
    Capsule()
        .fill(Color("MargotGreen").opacity(0.15))
)
```

### Option 3: Full CTA

```swift
Button("Done") {
    dismiss()
}
.foregroundColor(.white)
.padding(.horizontal, 16)
.padding(.vertical, 8)
.background(
    Capsule()
        .fill(Color("MargotGreen"))
)
```

## Acceptance Criteria

- [ ] Done button styling consistent with app theme
- [ ] Button remains easily tappable (44pt minimum touch target)
- [ ] Matches visual weight of other buttons in app
- [ ] Looks intentional, not like an oversight

## Files to Modify

- Component containing attachment sheet (likely in `ChatView.swift` or separate attachment view)

## Testing

1. Tap + button to open Add Files modal
2. Verify Done button styling matches design
3. Verify tap target is adequate
4. Dismiss modal and reopen to verify consistent appearance

## Notes

Very minor polish item. The current styling isn't broken, just slightly inconsistent. Low priority but quick win for visual cohesion.
