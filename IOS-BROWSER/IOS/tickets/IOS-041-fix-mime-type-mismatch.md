# IOS-041: Fix MIME Type Mismatch in AttachmentProcessor

## Priority: HIGH
## Effort: 15 minutes
## Type: Bug Fix

---

## Problem

`AttachmentProcessor.processPhotos()` incorrectly forces `mimeType = "image/jpeg"` for ALL images, even when the actual data is PNG or HEIC format. This creates a mismatch between:
- **Filename**: `image_abc123.png`
- **MIME type**: `image/jpeg`
- **Actual data**: PNG bytes

This can cause backend parsing issues, incorrect content-type headers, and broken image previews.

## Current Code (Problematic)

```swift
// AttachmentProcessor.swift line 83
let attachment = PendingAttachment(
    data: finalData,
    filename: filename,  // Keeps original extension (.png, .heic)
    mimeType: mimeType.hasPrefix("image/") ? "image/jpeg" : mimeType,  // ❌ Forces JPEG regardless
    thumbnail: thumbnail
)
```

## Root Cause

The code was written assuming all images would be compressed to JPEG, but compression only happens when file size exceeds `maxFileSizeBytes`. Uncompressed images retain their original format but get mislabeled.

## Solution

Only set MIME type to `image/jpeg` when compression actually occurs and converts the data to JPEG format.

## Implementation

### File: `Services/AttachmentProcessor.swift`

**Change 1: Track compression state in processPhotos()**

Replace the attachment creation block (around line 70-85):

```swift
// Track if we actually compressed to JPEG
var wasCompressedToJpeg = false

// Check file size and compress if needed
if finalData.count > Constants.Attachments.maxFileSizeBytes {
    if mimeType.hasPrefix("image/"), let image = UIImage(data: data) {
        if let compressedData = compressImage(image) {
            finalData = compressedData
            thumbnail = UIImage(data: compressedData)
            wasCompressedToJpeg = true  // Mark that we converted to JPEG
        } else {
            skippedFiles.append(filename)
            continue
        }
    } else {
        skippedFiles.append(filename)
        continue
    }
}

// Final size check after compression
if finalData.count > Constants.Attachments.maxFileSizeBytes {
    skippedFiles.append(filename)
    continue
}

if thumbnail == nil, let uiImage = UIImage(data: finalData) {
    thumbnail = uiImage
}

// Determine correct filename and MIME type based on whether compression occurred
let finalFilename: String
let finalMimeType: String

if wasCompressedToJpeg {
    // Replace extension with .jpg since we compressed to JPEG
    let baseName = filename.components(separatedBy: ".").dropLast().joined(separator: ".")
    finalFilename = baseName.isEmpty ? "image_\(UUID().uuidString.prefix(8)).jpg" : "\(baseName).jpg"
    finalMimeType = "image/jpeg"
} else {
    // Keep original filename and MIME type
    finalFilename = filename
    finalMimeType = mimeType
}

let attachment = PendingAttachment(
    data: finalData,
    filename: finalFilename,
    mimeType: finalMimeType,
    thumbnail: thumbnail
)
attachments.append(attachment)
```

**Change 2: processFiles() already handles this correctly**

The `processFiles()` method already tracks compression properly with `wasCompressed` flag - no changes needed there.

## Testing

1. **PNG without compression**: Attach a small PNG (<10MB)
   - Expected: filename ends in `.png`, MIME type is `image/png`
   
2. **PNG with compression**: Attach a large PNG (>10MB)
   - Expected: filename ends in `.jpg`, MIME type is `image/jpeg`
   
3. **HEIC without compression**: Attach a small HEIC
   - Expected: filename ends in `.heic`, MIME type is `image/heic`
   
4. **JPEG passthrough**: Attach a JPEG
   - Expected: filename ends in `.jpg`, MIME type is `image/jpeg`

5. **Backend verification**: Check that uploaded files display correctly in chat history

## Acceptance Criteria

- [ ] PNG files retain `image/png` MIME type when not compressed
- [ ] HEIC files retain `image/heic` MIME type when not compressed
- [ ] Compressed files correctly use `image/jpeg` MIME type and `.jpg` extension
- [ ] Backend correctly parses and displays all attachment types
- [ ] No regression in existing attachment functionality
