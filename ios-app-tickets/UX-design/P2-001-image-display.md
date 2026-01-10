# P2-001: Image Display (Nano Banana Output)

**Priority**: P2 - Medium
**Effort**: Medium (3-5 hours)
**Dependencies**: P1-001 (Markdown Rendering)

---

## Overview

Implement image display for generated images from Nano Banana (and potentially other sources), including loading states, error handling, full-screen viewing, and save functionality.

## Current State

- Image generation works but output not displayed
- Image URLs in responses appear as plain text
- No preview or full-screen viewing
- No save to Photos functionality

## Target State

- Inline image preview in chat
- Loading state while generating/downloading
- Full-screen viewer on tap
- Pinch to zoom in full-screen
- Save to Photos option
- Share sheet integration
- Error state for failed loads

---

## Technical Design

### SSE Image Events

The backend sends image results in tool responses. Parse the URL from:

```json
{
  "type": "tool_result",
  "tool_name": "nano_banana",
  "result": {
    "image_url": "https://storage.googleapis.com/...",
    "prompt": "A sunset over mountains",
    "model": "flux-schnell"
  }
}
```

### New Model: Update `Message.swift`

```swift
import Foundation

struct Message: Identifiable, Codable {
    let id: String
    var role: MessageRole
    var content: String
    var createdAt: Date
    
    // Media attachments
    var images: [ImageAttachment]?
    var videos: [VideoAttachment]?
    
    enum CodingKeys: String, CodingKey {
        case id, role, content
        case createdAt = "created_at"
        case images, videos
    }
}

struct ImageAttachment: Identifiable, Codable {
    let id: String
    let url: String
    let prompt: String?
    let width: Int?
    let height: Int?
    
    init(id: String = UUID().uuidString, url: String, prompt: String? = nil, width: Int? = nil, height: Int? = nil) {
        self.id = id
        self.url = url
        self.prompt = prompt
        self.width = width
        self.height = height
    }
}

struct VideoAttachment: Identifiable, Codable {
    let id: String
    let url: String
    let prompt: String?
    let duration: Double?
}
```

### New View: `ChatImageView.swift`

```swift
import SwiftUI
import PhotosUI

struct ChatImageView: View {
    let image: ImageAttachment
    
    @State private var showFullScreen = false
    @State private var loadedImage: UIImage?
    @State private var isLoading = true
    @State private var loadError = false
    
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Image container
            ZStack {
                if isLoading {
                    LoadingImagePlaceholder()
                } else if loadError {
                    ImageErrorView(onRetry: loadImage)
                } else if let uiImage = loadedImage {
                    Image(uiImage: uiImage)
                        .resizable()
                        .aspectRatio(contentMode: .fit)
                        .cornerRadius(12)
                        .onTapGesture {
                            showFullScreen = true
                        }
                }
            }
            .frame(maxWidth: 280, maxHeight: 280)
            
            // Prompt caption (if available)
            if let prompt = image.prompt {
                Text(prompt)
                    .font(.system(size: 12))
                    .foregroundColor(.white.opacity(0.5))
                    .lineLimit(2)
            }
        }
        .task {
            await loadImage()
        }
        .fullScreenCover(isPresented: $showFullScreen) {
            if let uiImage = loadedImage {
                FullScreenImageView(image: uiImage, prompt: image.prompt)
            }
        }
    }
    
    @MainActor
    private func loadImage() async {
        isLoading = true
        loadError = false
        
        guard let url = URL(string: image.url) else {
            loadError = true
            isLoading = false
            return
        }
        
        do {
            let (data, _) = try await URLSession.shared.data(from: url)
            if let uiImage = UIImage(data: data) {
                loadedImage = uiImage
            } else {
                loadError = true
            }
        } catch {
            loadError = true
        }
        
        isLoading = false
    }
}

struct LoadingImagePlaceholder: View {
    @State private var animationPhase = 0.0
    
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Color.white.opacity(0.05))
            
            VStack(spacing: 12) {
                ProgressView()
                    .scaleEffect(1.2)
                    .tint(Colors.margotGreen)
                
                Text("Generating image...")
                    .font(.system(size: 13))
                    .foregroundColor(.white.opacity(0.5))
            }
        }
        .frame(width: 200, height: 200)
    }
}

struct ImageErrorView: View {
    let onRetry: () async -> Void
    
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Color.white.opacity(0.05))
            
            VStack(spacing: 12) {
                Image(systemName: "exclamationmark.triangle")
                    .font(.system(size: 32))
                    .foregroundColor(.orange)
                
                Text("Failed to load image")
                    .font(.system(size: 13))
                    .foregroundColor(.white.opacity(0.6))
                
                Button("Retry") {
                    Task { await onRetry() }
                }
                .font(.system(size: 14, weight: .medium))
                .foregroundColor(Colors.margotGreen)
            }
        }
        .frame(width: 200, height: 200)
    }
}

#Preview {
    VStack {
        ChatImageView(image: ImageAttachment(
            url: "https://picsum.photos/400/300",
            prompt: "A beautiful sunset over mountains with clouds"
        ))
    }
    .padding()
    .background(Color.black)
}
```

### New View: `FullScreenImageView.swift`

```swift
import SwiftUI
import PhotosUI

struct FullScreenImageView: View {
    let image: UIImage
    let prompt: String?
    
    @Environment(\.dismiss) private var dismiss
    @State private var scale: CGFloat = 1.0
    @State private var lastScale: CGFloat = 1.0
    @State private var offset: CGSize = .zero
    @State private var lastOffset: CGSize = .zero
    @State private var showControls = true
    @State private var showShareSheet = false
    @State private var saveSuccess = false
    
    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            
            // Image with gestures
            Image(uiImage: image)
                .resizable()
                .aspectRatio(contentMode: .fit)
                .scaleEffect(scale)
                .offset(offset)
                .gesture(
                    MagnificationGesture()
                        .onChanged { value in
                            let delta = value / lastScale
                            lastScale = value
                            scale *= delta
                        }
                        .onEnded { _ in
                            lastScale = 1.0
                            if scale < 1.0 {
                                withAnimation {
                                    scale = 1.0
                                    offset = .zero
                                }
                            }
                        }
                )
                .simultaneousGesture(
                    DragGesture()
                        .onChanged { value in
                            offset = CGSize(
                                width: lastOffset.width + value.translation.width,
                                height: lastOffset.height + value.translation.height
                            )
                        }
                        .onEnded { _ in
                            lastOffset = offset
                        }
                )
                .onTapGesture {
                    withAnimation(.easeInOut(duration: 0.2)) {
                        showControls.toggle()
                    }
                }
                .onTapGesture(count: 2) {
                    withAnimation {
                        if scale > 1.0 {
                            scale = 1.0
                            offset = .zero
                            lastOffset = .zero
                        } else {
                            scale = 2.0
                        }
                    }
                }
            
            // Controls overlay
            if showControls {
                VStack {
                    // Top bar
                    HStack {
                        Button(action: { dismiss() }) {
                            Image(systemName: "xmark")
                                .font(.system(size: 18, weight: .medium))
                                .foregroundColor(.white)
                                .padding(12)
                                .background(Color.black.opacity(0.5))
                                .clipShape(Circle())
                        }
                        
                        Spacer()
                        
                        // Share button
                        Button(action: { showShareSheet = true }) {
                            Image(systemName: "square.and.arrow.up")
                                .font(.system(size: 18, weight: .medium))
                                .foregroundColor(.white)
                                .padding(12)
                                .background(Color.black.opacity(0.5))
                                .clipShape(Circle())
                        }
                        
                        // Save button
                        Button(action: saveToPhotos) {
                            Image(systemName: saveSuccess ? "checkmark" : "arrow.down.to.line")
                                .font(.system(size: 18, weight: .medium))
                                .foregroundColor(saveSuccess ? Colors.margotGreen : .white)
                                .padding(12)
                                .background(Color.black.opacity(0.5))
                                .clipShape(Circle())
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 60)
                    
                    Spacer()
                    
                    // Bottom caption
                    if let prompt = prompt {
                        Text(prompt)
                            .font(.system(size: 14))
                            .foregroundColor(.white.opacity(0.8))
                            .multilineTextAlignment(.center)
                            .padding(.horizontal, 32)
                            .padding(.vertical, 16)
                            .background(Color.black.opacity(0.6))
                            .cornerRadius(12)
                            .padding(.bottom, 40)
                    }
                }
            }
        }
        .statusBarHidden(!showControls)
        .sheet(isPresented: $showShareSheet) {
            ShareSheet(items: [image])
        }
    }
    
    private func saveToPhotos() {
        UIImageWriteToSavedPhotosAlbum(image, nil, nil, nil)
        
        // Haptic feedback
        let generator = UINotificationFeedbackGenerator()
        generator.notificationOccurred(.success)
        
        withAnimation {
            saveSuccess = true
        }
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
            withAnimation {
                saveSuccess = false
            }
        }
    }
}

struct ShareSheet: UIViewControllerRepresentable {
    let items: [Any]
    
    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: items, applicationActivities: nil)
    }
    
    func updateUIViewController(_ uiViewController: UIActivityViewController, context: Context) {}
}

#Preview {
    FullScreenImageView(
        image: UIImage(systemName: "photo.fill")!,
        prompt: "A beautiful sunset over mountains"
    )
}
```

### Integration: Update `MarkdownParser.swift`

Detect image URLs in tool results:

```swift
// Add to MarkdownSegment enum
case image(url: String, alt: String?)

// Add to parser - detect image URLs from tool results
if line.contains("image_url") || line.hasSuffix(".png") || line.hasSuffix(".jpg") || line.hasSuffix(".webp") {
    // Extract URL and create image segment
}
```

### Integration: Update `MessageBubble.swift`

```swift
struct MessageBubble: View {
    let message: Message
    
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            // Text content
            if !message.content.isEmpty {
                MarkdownView(content: message.content)
            }
            
            // Images
            if let images = message.images {
                ForEach(images) { image in
                    ChatImageView(image: image)
                }
            }
            
            // Videos (future)
            if let videos = message.videos {
                ForEach(videos) { video in
                    ChatVideoView(video: video)
                }
            }
        }
        .padding()
        .background(...)
    }
}
```

### Update `ChatViewModel.swift`

Parse image results from SSE:

```swift
func handleToolResult(_ result: ToolResult) {
    if result.toolName == "nano_banana" || result.toolName == "generate_image" {
        if let imageUrl = result.data["image_url"] as? String {
            let attachment = ImageAttachment(
                url: imageUrl,
                prompt: result.data["prompt"] as? String
            )
            
            // Append to current assistant message
            if var lastMessage = messages.last, lastMessage.role == .assistant {
                var images = lastMessage.images ?? []
                images.append(attachment)
                lastMessage.images = images
                messages[messages.count - 1] = lastMessage
            }
        }
    }
}
```

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `Models/Message.swift` | MODIFY | Add images/videos arrays |
| `Models/ImageAttachment.swift` | CREATE | Image metadata model |
| `Views/ChatImageView.swift` | CREATE | Inline image display |
| `Views/FullScreenImageView.swift` | CREATE | Full-screen viewer |
| `Views/LoadingImagePlaceholder.swift` | CREATE | Loading state |
| `Views/ImageErrorView.swift` | CREATE | Error state |
| `Views/ShareSheet.swift` | CREATE | UIKit share wrapper |
| `Views/MessageBubble.swift` | MODIFY | Include images |
| `ViewModels/ChatViewModel.swift` | MODIFY | Parse image results |
| `Info.plist` | MODIFY | Add NSPhotoLibraryAddUsageDescription |

---

## Info.plist Additions

```xml
<key>NSPhotoLibraryAddUsageDescription</key>
<string>Margot needs access to save generated images to your Photos library.</string>
```

---

## Testing Checklist

- [ ] Generated images appear in chat
- [ ] Loading placeholder shows while downloading
- [ ] Error state shows on failed load
- [ ] Retry button works
- [ ] Tapping image opens full-screen
- [ ] Pinch to zoom works
- [ ] Double-tap zooms in/out
- [ ] Pan gesture works when zoomed
- [ ] Close button dismisses full-screen
- [ ] Share button opens share sheet
- [ ] Save button saves to Photos
- [ ] Save confirmation feedback shows
- [ ] Prompt caption displays
- [ ] Multiple images in one message work
- [ ] Images don't break message layout

---

## Success Criteria

1. All generated images display correctly
2. Full-screen viewing is smooth and intuitive
3. Save to Photos works reliably
4. Loading/error states provide good feedback

---

## Rollback

```bash
git checkout HEAD~1 -- Margot/Views/ChatImageView.swift Margot/Views/FullScreenImageView.swift
```
