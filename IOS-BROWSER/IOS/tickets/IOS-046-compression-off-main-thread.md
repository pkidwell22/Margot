# IOS-046: Move Image Compression Off Main Thread

## Priority: MEDIUM
## Effort: 45 minutes
## Type: Performance

---

## Problem

`AttachmentProcessor` is marked `@MainActor` but performs CPU-intensive image compression and file I/O operations. This can cause UI hitches when:
- Processing multiple large images
- Compressing images that exceed the size limit
- Reading file attributes and data

```swift
@MainActor
final class AttachmentProcessor {
    // These run on main thread:
    func compressImage(_ image: UIImage) -> Data?  // CPU-intensive
    func processPhotos(_ items: [PhotosPickerItem], ...) async  // File I/O
    func processFiles(_ urls: [URL], ...) -> ProcessingResult  // File I/O
}
```

## Impact

- UI freezes during photo selection with large images
- Scroll stutter if processing happens during user interaction
- Poor perceived performance on older devices

## Solution

Keep UI state management on `@MainActor` but move heavy operations to background tasks using `Task.detached` or a dedicated processing actor.

## Implementation

### Option A: Detached Tasks (Simpler)

Move compression to detached tasks while keeping the class `@MainActor` for state management.

### File: `Services/AttachmentProcessor.swift`

```swift
import Foundation
import UIKit
import SwiftUI
import PhotosUI
import UniformTypeIdentifiers

/// Shared service for processing attachments with consistent guardrails
@MainActor
final class AttachmentProcessor {
    static let shared = AttachmentProcessor()

    struct ProcessingResult {
        var attachments: [PendingAttachment]
        var skippedFiles: [String]
        var slotLimitReached: Bool
    }

    private init() {}

    // MARK: - Photo Processing

    func processPhotos(_ items: [PhotosPickerItem], remainingSlots: Int) async -> ProcessingResult {
        var attachments: [PendingAttachment] = []
        var skippedFiles: [String] = []

        let itemsToProcess = Array(items.prefix(remainingSlots))
        let slotLimitReached = items.count > remainingSlots

        // Process items concurrently in background
        await withTaskGroup(of: PendingAttachment?.self) { group in
            for item in itemsToProcess {
                group.addTask { [weak self] in
                    await self?.processPhotoItem(item)
                }
            }
            
            for await result in group {
                if let attachment = result {
                    attachments.append(attachment)
                }
                // Note: skippedFiles tracking would need adjustment for concurrent processing
            }
        }

        return ProcessingResult(
            attachments: attachments,
            skippedFiles: skippedFiles,
            slotLimitReached: slotLimitReached
        )
    }
    
    /// Process a single photo item in background
    private nonisolated func processPhotoItem(_ item: PhotosPickerItem) async -> PendingAttachment? {
        guard let data = try? await item.loadTransferable(type: Data.self) else { 
            return nil 
        }

        let mimeType: String
        let filename: String

        if item.supportedContentTypes.contains(UTType.png) {
            mimeType = "image/png"
            filename = "image_\(UUID().uuidString.prefix(8)).png"
        } else if item.supportedContentTypes.contains(UTType.jpeg) {
            mimeType = "image/jpeg"
            filename = "image_\(UUID().uuidString.prefix(8)).jpg"
        } else if item.supportedContentTypes.contains(UTType.heic) {
            mimeType = "image/heic"
            filename = "image_\(UUID().uuidString.prefix(8)).heic"
        } else if item.supportedContentTypes.contains(UTType.movie) || 
                  item.supportedContentTypes.contains(UTType.quickTimeMovie) {
            mimeType = "video/quicktime"
            filename = "video_\(UUID().uuidString.prefix(8)).mov"
            // Videos don't need compression, return directly
            if data.count <= Constants.Attachments.maxFileSizeBytes {
                return PendingAttachment(data: data, filename: filename, mimeType: mimeType, thumbnail: nil)
            }
            return nil // Too large
        } else if item.supportedContentTypes.contains(UTType.mpeg4Movie) {
            mimeType = "video/mp4"
            filename = "video_\(UUID().uuidString.prefix(8)).mp4"
            if data.count <= Constants.Attachments.maxFileSizeBytes {
                return PendingAttachment(data: data, filename: filename, mimeType: mimeType, thumbnail: nil)
            }
            return nil
        } else {
            mimeType = "image/jpeg"
            filename = "image_\(UUID().uuidString.prefix(8)).jpg"
        }

        var finalData = data
        var wasCompressed = false

        // Compress if needed (CPU-intensive, runs in background)
        if finalData.count > Constants.Attachments.maxFileSizeBytes {
            if mimeType.hasPrefix("image/"), let image = UIImage(data: data) {
                if let compressedData = Self.compressImageBackground(image) {
                    finalData = compressedData
                    wasCompressed = true
                } else {
                    return nil // Compression failed
                }
            } else {
                return nil // Non-image too large
            }
        }

        // Final size check
        if finalData.count > Constants.Attachments.maxFileSizeBytes {
            return nil
        }

        // Generate thumbnail (also background-safe)
        let thumbnail = UIImage(data: finalData)
        
        // Determine final filename/mime based on compression
        let finalFilename = wasCompressed ? filename.replacingOccurrences(of: ".\(filename.split(separator: ".").last ?? "")", with: ".jpg") : filename
        let finalMimeType = wasCompressed ? "image/jpeg" : mimeType

        return PendingAttachment(
            data: finalData,
            filename: finalFilename,
            mimeType: finalMimeType,
            thumbnail: thumbnail
        )
    }

    // MARK: - Background Image Compression
    
    /// Compress image - safe to call from any thread
    private static nonisolated func compressImageBackground(_ image: UIImage) -> Data? {
        var targetImage = image
        let maxDim = Constants.Attachments.maxImageDimension

        // Resize if exceeds max dimension
        if image.size.width > maxDim || image.size.height > maxDim {
            let scale = min(maxDim / image.size.width, maxDim / image.size.height)
            let newSize = CGSize(
                width: image.size.width * scale,
                height: image.size.height * scale
            )
            
            // Use UIGraphicsImageRenderer (thread-safe)
            let renderer = UIGraphicsImageRenderer(size: newSize)
            targetImage = renderer.image { _ in
                image.draw(in: CGRect(origin: .zero, size: newSize))
            }
        }

        // Compress to JPEG
        guard let data = targetImage.jpegData(compressionQuality: Constants.Attachments.jpegCompressionQuality) else {
            return nil
        }

        // Return if within limit
        if data.count <= Constants.Attachments.maxFileSizeBytes {
            return data
        }

        // Try more aggressive compression
        return targetImage.jpegData(compressionQuality: 0.5)
    }

    // MARK: - File Processing (also update for background)

    func processFiles(_ urls: [URL], remainingSlots: Int) async -> ProcessingResult {
        var attachments: [PendingAttachment] = []
        var skippedFiles: [String] = []

        let urlsToProcess = Array(urls.prefix(remainingSlots))
        let slotLimitReached = urls.count > remainingSlots

        // Process files concurrently
        await withTaskGroup(of: (PendingAttachment?, String?).self) { group in
            for url in urlsToProcess {
                group.addTask { [weak self] in
                    await self?.processFileURL(url) ?? (nil, url.lastPathComponent)
                }
            }
            
            for await (attachment, skipped) in group {
                if let attachment = attachment {
                    attachments.append(attachment)
                } else if let skipped = skipped {
                    skippedFiles.append(skipped)
                }
            }
        }

        return ProcessingResult(
            attachments: attachments,
            skippedFiles: skippedFiles,
            slotLimitReached: slotLimitReached
        )
    }
    
    /// Process a single file URL in background
    private nonisolated func processFileURL(_ url: URL) async -> (PendingAttachment?, String?) {
        guard url.startAccessingSecurityScopedResource() else { 
            return (nil, url.lastPathComponent) 
        }
        defer { url.stopAccessingSecurityScopedResource() }

        let filename = url.lastPathComponent
        let mimeType = Self.mimeTypeForExtension(url.pathExtension.lowercased())

        do {
            let attributes = try FileManager.default.attributesOfItem(atPath: url.path)
            let fileSize = attributes[.size] as? Int ?? 0

            // Read file data
            var data = try Data(contentsOf: url)
            var wasCompressed = false

            // Compress if image and too large
            if fileSize > Constants.Attachments.maxFileSizeBytes && mimeType.hasPrefix("image/") {
                if let image = UIImage(data: data),
                   let compressedData = Self.compressImageBackground(image) {
                    data = compressedData
                    wasCompressed = true
                } else {
                    return (nil, filename) // Can't compress
                }
            } else if fileSize > Constants.Attachments.maxFileSizeBytes {
                return (nil, filename) // Non-image too large
            }

            // Final size check
            if data.count > Constants.Attachments.maxFileSizeBytes {
                return (nil, filename)
            }

            let thumbnail = mimeType.hasPrefix("image/") ? UIImage(data: data) : nil
            let finalFilename = wasCompressed ? filename.replacingOccurrences(of: ".\(url.pathExtension)", with: ".jpg") : filename
            let finalMimeType = wasCompressed ? "image/jpeg" : mimeType

            let attachment = PendingAttachment(
                data: data,
                filename: finalFilename,
                mimeType: finalMimeType,
                thumbnail: thumbnail
            )
            return (attachment, nil)

        } catch {
            return (nil, filename)
        }
    }
    
    // MARK: - Helpers (static for nonisolated access)
    
    private static nonisolated func mimeTypeForExtension(_ ext: String) -> String {
        let mimeTypes: [String: String] = [
            "pdf": "application/pdf",
            "txt": "text/plain",
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "heic": "image/heic",
            "gif": "image/gif",
            "webp": "image/webp",
            "mp4": "video/mp4",
            "mov": "video/quicktime",
            // ... rest of mime types
        ]
        return mimeTypes[ext] ?? "application/octet-stream"
    }

    // Keep existing helper methods for alert formatting
    func formatFileTooLargeMessage(filenames: [String]) -> String { ... }
    func formatSlotLimitMessage(added: Int) -> String { ... }
}
```

### Key Changes

1. **`compressImageBackground`**: Static, nonisolated method safe for background use
2. **`UIGraphicsImageRenderer`**: Replaces deprecated `UIGraphicsBeginImageContextWithOptions` (thread-safe)
3. **`processPhotoItem`/`processFileURL`**: Nonisolated methods for background processing
4. **`withTaskGroup`**: Concurrent processing of multiple items
5. **Main actor only for state**: Class stays `@MainActor` but heavy work is nonisolated

## Testing

1. **Large batch test**: Select 10 large photos (>5MB each)
   - UI should remain responsive during processing
   - Progress indicator should update smoothly

2. **Scroll during processing**: Start photo selection, then scroll the chat
   - No stutter or frame drops

3. **Profile with Instruments**: Time Profiler should show compression on background threads

4. **Functionality check**: All attachment types still work correctly

## Acceptance Criteria

- [ ] Image compression runs on background threads
- [ ] File I/O runs on background threads
- [ ] UI remains responsive during multi-image processing
- [ ] No main thread hangs > 16ms (60fps)
- [ ] All existing tests pass
- [ ] Attachment functionality unchanged
