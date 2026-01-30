# IOS-042: Remove Dead Code - AttachmentButton.swift

## Priority: LOW
## Effort: 5 minutes
## Type: Code Cleanup

---

## Problem

`Views/AttachmentButton.swift` is dead code that's no longer used anywhere in the application. The attachment functionality has been replaced by `AttachmentOptionsSheet` (defined in `ChatView.swift`), which is used by `ChatInputBar`.

## Evidence

1. **No imports or usage** - grep shows `AttachmentButton` only appears in:
   - Its own file definition
   - SwiftUI Preview at bottom of file

2. **Superseded by AttachmentOptionsSheet** - `ChatInputBar.swift` uses:
   ```swift
   .sheet(isPresented: $showAttachmentOptions) {
       AttachmentOptionsSheet(pendingAttachments: $pendingAttachments)
   }
   ```

3. **Risk of UI drift** - Keeping unused UI components means they can fall out of sync with the actual implementation, causing confusion for future maintenance.

## Implementation

### Delete File

```bash
rm IOS-BROWSER/Margot/Margot/Views/AttachmentButton.swift
```

### Verify No References

After deletion, build the project to confirm no compilation errors:

```bash
cd IOS-BROWSER/Margot
xcodebuild -scheme Margot -destination 'platform=iOS Simulator,name=iPhone 16 Pro' build
```

## Testing

1. Delete the file
2. Build project - should compile without errors
3. Run app - attachment functionality should work unchanged via `AttachmentOptionsSheet`
4. Verify photo picker and document picker work from chat input bar

## Acceptance Criteria

- [ ] `AttachmentButton.swift` deleted
- [ ] Project compiles without errors
- [ ] Attachment functionality works unchanged
- [ ] No orphaned references in codebase
