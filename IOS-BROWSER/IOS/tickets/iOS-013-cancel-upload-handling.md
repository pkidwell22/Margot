# iOS-013: Differentiate Cancel vs Error in Upload Flow

## Overview
When a user cancels during file upload, the app shows "Upload failed" error and plays error haptics - incorrect UX for intentional cancellation.

## Priority
🟠 **P1 - HIGH** - Poor user experience, confusing feedback

## Estimated Effort
20 minutes

## Dependencies
None - standalone fix

---

## Problem

**Current Behavior:**
```swift
// ChatViewModel.swift - performSendMessage()
do {
    for (index, attachment) in attachments.enumerated() {
        if Task.isCancelled { break }  // ✅ Checks cancellation
        
        uploadProgress = (index, attachments.count)
        let response = try await apiClient.uploadFile(attachment, userId: userId)
        attachmentIds.append(response.id)
    }
    uploadProgress = (attachments.count, attachments.count)
} catch {
    isUploading = false
    uploadProgress = nil
    errorMessage = "Upload failed: \(error.localizedDescription)"  // ❌ Shows for cancel too
    Haptics.error()  // ❌ Wrong feedback for cancel
    return
}
```

When `Task.isCancelled` is true, the loop breaks but we still fall through and continue uploading already-started requests. If the in-flight request throws `CancellationError`, we catch it and show an error.

---

## Solution

### 1. Add Explicit Cancellation Handling
```swift
private func performSendMessage(_ content: String, attachments: [PendingAttachment]) async {
    var attachmentIds: [String] = []
    let userId = settings?.userId ?? "default"

    // Upload attachments first (if any)
    if !attachments.isEmpty {
        isUploading = true
        uploadProgress = (0, attachments.count)

        do {
            for (index, attachment) in attachments.enumerated() {
                // Check cancellation BEFORE starting upload
                guard !Task.isCancelled else {
                    // Clean exit on cancel - no error
                    isUploading = false
                    uploadProgress = nil
                    return  // Silent return, no error message
                }

                uploadProgress = (index, attachments.count)
                let response = try await apiClient.uploadFile(attachment, userId: userId)
                attachmentIds.append(response.id)
            }
            uploadProgress = (attachments.count, attachments.count)
        } catch is CancellationError {
            // Intentional cancellation - silent exit
            isUploading = false
            uploadProgress = nil
            return
        } catch {
            // Actual error - show message
            isUploading = false
            uploadProgress = nil
            errorMessage = "Upload failed: \(error.localizedDescription)"
            Haptics.error()
            return
        }

        isUploading = false
        uploadProgress = nil
    }
    
    // ... rest of method
}
```

### 2. Update cancelStream() for Clarity
```swift
func cancelStream() {
    streamTask?.cancel()
    streamTask = nil
    apiClient.cancelStream()

    // If we were uploading, clear upload state silently
    if isUploading {
        isUploading = false
        uploadProgress = nil
        // No error message - intentional cancel
    }

    // If we were streaming, finalize the partial message
    if var state = streamingState, !state.isComplete {
        state.complete()
        finalizeStreamingMessage(state)
    }

    streamingState = nil
}
```

### 3. Optional: Add Cancel Haptic
```swift
// Haptics.swift
static func cancel() {
    let generator = UINotificationFeedbackGenerator()
    generator.notificationOccurred(.warning)  // Softer than error
}
```

Then call `Haptics.cancel()` when user intentionally cancels (but NOT when cancellation happens due to task cleanup).

---

## Files to Modify
1. `ViewModels/ChatViewModel.swift` - Handle CancellationError separately
2. `Utilities/Haptics.swift` (optional) - Add cancel feedback

---

## Testing
1. Attach a large file (or multiple files)
2. Start sending
3. Tap Stop button during upload
4. Verify: No error message appears
5. Verify: No error haptic plays
6. Verify: App returns to ready state cleanly

---

## Acceptance Criteria
- [ ] Cancelling during upload shows no error message
- [ ] Cancelling during upload plays no error haptic (or optional soft cancel haptic)
- [ ] Actual upload failures still show error message and haptic
- [ ] App state resets cleanly after cancel
