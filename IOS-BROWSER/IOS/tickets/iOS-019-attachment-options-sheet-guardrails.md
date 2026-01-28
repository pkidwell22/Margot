# iOS-019: Add Guardrails to AttachmentOptionsSheet

## Priority: High
## Estimate: 30 minutes
## Status: Open

## Problem

`AttachmentOptionsSheet` (accessed via slash command `/`) duplicates photo/file processing logic from `AttachmentButton` but **doesn't apply the same size checking or compression**. Files selected through this path bypass the 10MB limit and image compression.

## Current Behavior

```swift
// AttachmentOptionsSheet.swift - processSelectedPhotos
let attachment = PendingAttachment(
    data: data,  // Raw data - no size check, no compression
    filename: filename,
    mimeType: mimeType,
    thumbnail: thumbnail
)
pendingAttachments.append(attachment)
```

vs `AttachmentButton.swift` which has:
- File size validation against `Constants.Attachments.maxFileSizeBytes`
- Image compression via `compressImage()`
- Skip alerts for oversized files

## Solution

Extract shared attachment processing into a reusable service.

### Option A: Shared Service (Recommended)

Create `AttachmentProcessor.swift`:

```swift
import Foundation
import UIKit
import PhotosUI

@MainActor
final class AttachmentProcessor {
    static let shared = AttachmentProcessor()
    
    struct ProcessingResult {
        var attachments: [PendingAttachment]
        var skippedFiles: [String]
    }
    
    func processPhotos(_ items: [PhotosPickerItem], remainingSlots: Int) async -> ProcessingResult {
        var attachments: [PendingAttachment] = []
        var skippedFiles: [String] = []
        
        let itemsToProcess = Array(items.prefix(remainingSlots))
        
        for item in itemsToProcess {
            guard let data = try? await item.loadTransferable(type: Data.self) else { continue }
            
            let (mimeType, filename) = inferTypeAndFilename(from: item)
            var finalData = data
            var thumbnail: UIImage?
            
            // Size check and compression
            if finalData.count > Constants.Attachments.maxFileSizeBytes {
                if mimeType.hasPrefix("image/"), let image = UIImage(data: data) {
                    if let compressed = compressImage(image) {
                        finalData = compressed
                        thumbnail = UIImage(data: compressed)
                    } else {
                        skippedFiles.append(filename)
                        continue
                    }
                } else {
                    skippedFiles.append(filename)
                    continue
                }
            }
            
            // Final size check
            if finalData.count > Constants.Attachments.maxFileSizeBytes {
                skippedFiles.append(filename)
                continue
            }
            
            if thumbnail == nil, let img = UIImage(data: finalData) {
                thumbnail = img
            }
            
            attachments.append(PendingAttachment(
                data: finalData,
                filename: filename,
                mimeType: mimeType.hasPrefix("image/") ? "image/jpeg" : mimeType,
                thumbnail: thumbnail
            ))
        }
        
        return ProcessingResult(attachments: attachments, skippedFiles: skippedFiles)
    }
    
    func processFiles(_ urls: [URL], remainingSlots: Int) -> ProcessingResult {
        // Similar implementation for file imports
    }
    
    private func compressImage(_ image: UIImage) -> Data? {
        // Existing compression logic from AttachmentButton
    }
    
    private func inferTypeAndFilename(from item: PhotosPickerItem) -> (String, String) {
        // Existing logic
    }
}
```

### Option B: Quick Fix

Copy the validation/compression code from `AttachmentButton` into `AttachmentOptionsSheet`. Less elegant but faster.

## Files to Modify

- Create: `Margot/Services/AttachmentProcessor.swift`
- Modify: `Margot/Views/AttachmentButton.swift` - use shared processor
- Modify: `Margot/Views/ChatView.swift` (`AttachmentOptionsSheet`) - use shared processor

## Acceptance Criteria

- [ ] Files selected via slash command respect 10MB limit
- [ ] Images are compressed when oversized
- [ ] User sees alert when files are skipped
- [ ] No duplicate code between AttachmentButton and AttachmentOptionsSheet

## Testing

1. Open slash command menu, select "Add Files"
2. Choose a 15MB image
3. Verify image is compressed and added (not raw 15MB)
4. Choose a 15MB PDF
5. Verify alert shows "file too large" and file is skipped
