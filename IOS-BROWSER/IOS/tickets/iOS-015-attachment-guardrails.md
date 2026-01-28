# iOS-015: Add Attachment Guardrails

## Overview
The attachment system lacks client-side validation for file count, size limits, and optional image compression. Backend has limits, but catching issues early improves UX.

## Priority
🟡 **P2 - MEDIUM** - Prevents wasted uploads and confusing backend errors

## Estimated Effort
30 minutes

## Dependencies
- iOS-009 (Attachments) - Attachment system exists

---

## Current Gaps

1. **Photo Picker**: Limited to 5 (`maxSelectionCount: 5`) ✅
2. **File Picker**: No limit - can select unlimited files ❌
3. **Size Limits**: No client-side check - backend returns error after full upload ❌
4. **Image Compression**: Full-res photos uploaded, wasting bandwidth ❌
5. **Combined Limit**: Can have 5 photos + unlimited files ❌

---

## Solution

### 1. Add Constants for Limits
```swift
// Constants.swift
enum Attachments {
    static let maxTotalAttachments = 10       // Total files + photos
    static let maxPhotos = 5                  // Photos from library
    static let maxFiles = 5                   // Files from picker
    static let maxFileSizeBytes = 10_485_760  // 10 MB
    static let maxImageDimension: CGFloat = 2048  // Compress larger images
    static let jpegCompressionQuality: CGFloat = 0.8
}
```

### 2. Update AttachmentButton with Validation
```swift
// AttachmentButton.swift
struct AttachmentButton: View {
    @Binding var pendingAttachments: [PendingAttachment]
    @State private var showAlert = false
    @State private var alertMessage = ""
    
    // ... existing state ...
    
    private var remainingSlots: Int {
        Constants.Attachments.maxTotalAttachments - pendingAttachments.count
    }
    
    private var canAddMore: Bool {
        remainingSlots > 0
    }
    
    var body: some View {
        Menu {
            Button(action: { 
                guard canAddMore else {
                    showLimitAlert()
                    return
                }
                showPhotoPicker = true 
            }) {
                Label("Photo Library", systemImage: "photo.on.rectangle")
            }
            .disabled(!canAddMore)

            Button(action: { 
                guard canAddMore else {
                    showLimitAlert()
                    return
                }
                showDocumentPicker = true 
            }) {
                Label("Choose File", systemImage: "doc")
            }
            .disabled(!canAddMore)
        } label: {
            Image(systemName: "plus.circle.fill")
                .font(.system(size: 24))
                .foregroundStyle(canAddMore ? .brandGreen : .gray)
        }
        .disabled(!canAddMore)
        .alert("Attachment Limit", isPresented: $showAlert) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(alertMessage)
        }
        // ... pickers ...
    }
    
    private func showLimitAlert() {
        alertMessage = "Maximum \(Constants.Attachments.maxTotalAttachments) attachments allowed"
        showAlert = true
    }
}
```

### 3. Add Size Validation in Photo Processing
```swift
@MainActor
private func processSelectedPhotos(_ items: [PhotosPickerItem]) async {
    let available = min(items.count, remainingSlots)
    
    for item in items.prefix(available) {
        if let data = try? await item.loadTransferable(type: Data.self) {
            var processedData = data
            var thumbnail: UIImage?
            let mimeType: String
            let filename: String
            
            // Check size limit
            if data.count > Constants.Attachments.maxFileSizeBytes {
                // Try to compress if it's an image
                if let image = UIImage(data: data) {
                    if let compressed = compressImage(image) {
                        processedData = compressed
                    } else {
                        // Still too large after compression - skip
                        alertMessage = "File too large (max \(Constants.Attachments.maxFileSizeBytes / 1_048_576)MB)"
                        showAlert = true
                        continue
                    }
                } else {
                    // Non-image file too large
                    alertMessage = "File too large (max \(Constants.Attachments.maxFileSizeBytes / 1_048_576)MB)"
                    showAlert = true
                    continue
                }
            }
            
            // ... rest of existing processing ...
        }
    }
}

private func compressImage(_ image: UIImage) -> Data? {
    // Resize if needed
    var targetImage = image
    let maxDim = Constants.Attachments.maxImageDimension
    
    if image.size.width > maxDim || image.size.height > maxDim {
        let scale = min(maxDim / image.size.width, maxDim / image.size.height)
        let newSize = CGSize(
            width: image.size.width * scale,
            height: image.size.height * scale
        )
        
        UIGraphicsBeginImageContextWithOptions(newSize, false, 1.0)
        image.draw(in: CGRect(origin: .zero, size: newSize))
        targetImage = UIGraphicsGetImageFromCurrentImageContext() ?? image
        UIGraphicsEndImageContext()
    }
    
    // Compress to JPEG
    guard let data = targetImage.jpegData(compressionQuality: Constants.Attachments.jpegCompressionQuality) else {
        return nil
    }
    
    // Check if still within limit
    if data.count <= Constants.Attachments.maxFileSizeBytes {
        return data
    }
    
    // Try more aggressive compression
    return targetImage.jpegData(compressionQuality: 0.5)
}
```

### 4. Add Size Validation in File Import
```swift
private func handleFileImportResult(_ result: Result<[URL], Error>) {
    switch result {
    case .success(let urls):
        let available = min(urls.count, remainingSlots)
        
        for url in urls.prefix(available) {
            guard url.startAccessingSecurityScopedResource() else { continue }
            defer { url.stopAccessingSecurityScopedResource() }

            do {
                // Check file size BEFORE reading
                let attributes = try FileManager.default.attributesOfItem(atPath: url.path)
                let fileSize = attributes[.size] as? Int ?? 0
                
                if fileSize > Constants.Attachments.maxFileSizeBytes {
                    alertMessage = "\(url.lastPathComponent) is too large (max \(Constants.Attachments.maxFileSizeBytes / 1_048_576)MB)"
                    showAlert = true
                    continue
                }
                
                let data = try Data(contentsOf: url)
                // ... rest of existing processing ...
            } catch {
                print("[AttachmentButton] Failed to read file: \(error)")
            }
        }
    case .failure(let error):
        print("[AttachmentButton] File import failed: \(error)")
    }
}
```

---

## Files to Modify
1. `Utilities/Constants.swift` - Add Attachments namespace
2. `Views/AttachmentButton.swift` - Add validation, compression, alerts

---

## Testing
1. Try to add more than 10 total attachments → Alert shown
2. Select a 15MB file → Alert shown, file not added
3. Select a 4000x3000 photo → Resized and compressed before adding
4. Attachment button grays out at limit
5. Can still remove attachments to make room

---

## Acceptance Criteria
- [ ] Maximum 10 total attachments enforced
- [ ] Files over 10MB rejected with clear message
- [ ] Large images automatically compressed
- [ ] Attachment button disabled when at limit
- [ ] Clear error messages for limit violations
