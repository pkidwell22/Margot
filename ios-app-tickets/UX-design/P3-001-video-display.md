# P3-001: Video Display (Veo Output)

**Priority**: P3 - Lower
**Effort**: Medium (4-6 hours)
**Dependencies**: P2-001 (Image Display)

---

## Overview

Implement video playback for Veo-generated videos, including inline preview, full-screen playback, progress controls, and save functionality.

## Current State

- Video generation works but output not displayed
- Video URLs appear as plain text
- No playback capability
- No save functionality

## Target State

- Inline video thumbnail in chat
- Tap to play with native controls
- Full-screen playback option
- Progress bar and play/pause
- Save to Photos
- Share sheet integration
- Loading/error states

---

## Technical Design

### SSE Video Events

Backend sends video results in tool responses:

```json
{
  "type": "tool_result",
  "tool_name": "veo_generate",
  "result": {
    "video_url": "https://storage.googleapis.com/...",
    "thumbnail_url": "https://storage.googleapis.com/...",
    "prompt": "A cat playing piano",
    "duration": 5.0,
    "model": "veo-3.1"
  }
}
```

### Model: `VideoAttachment.swift`

```swift
import Foundation

struct VideoAttachment: Identifiable, Codable {
    let id: String
    let url: String
    let thumbnailUrl: String?
    let prompt: String?
    let duration: Double?
    let model: String?
    
    init(
        id: String = UUID().uuidString,
        url: String,
        thumbnailUrl: String? = nil,
        prompt: String? = nil,
        duration: Double? = nil,
        model: String? = nil
    ) {
        self.id = id
        self.url = url
        self.thumbnailUrl = thumbnailUrl
        self.prompt = prompt
        self.duration = duration
        self.model = model
    }
    
    var formattedDuration: String? {
        guard let dur = duration else { return nil }
        let minutes = Int(dur) / 60
        let seconds = Int(dur) % 60
        if minutes > 0 {
            return String(format: "%d:%02d", minutes, seconds)
        }
        return "\(seconds)s"
    }
}
```

### New View: `ChatVideoView.swift`

```swift
import SwiftUI
import AVKit

struct ChatVideoView: View {
    let video: VideoAttachment
    
    @State private var showPlayer = false
    @State private var thumbnail: UIImage?
    @State private var isLoading = true
    @State private var loadError = false
    
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Video thumbnail with play button
            ZStack {
                if isLoading {
                    VideoLoadingPlaceholder()
                } else if loadError {
                    VideoErrorView(onRetry: loadThumbnail)
                } else {
                    // Thumbnail
                    if let thumb = thumbnail {
                        Image(uiImage: thumb)
                            .resizable()
                            .aspectRatio(contentMode: .fill)
                            .frame(maxWidth: 280, maxHeight: 180)
                            .clipped()
                            .cornerRadius(12)
                    } else {
                        Rectangle()
                            .fill(Color.white.opacity(0.1))
                            .frame(width: 280, height: 180)
                            .cornerRadius(12)
                    }
                    
                    // Play button overlay
                    Circle()
                        .fill(Color.black.opacity(0.6))
                        .frame(width: 56, height: 56)
                        .overlay(
                            Image(systemName: "play.fill")
                                .font(.system(size: 24))
                                .foregroundColor(.white)
                                .offset(x: 2)
                        )
                    
                    // Duration badge
                    if let duration = video.formattedDuration {
                        VStack {
                            Spacer()
                            HStack {
                                Spacer()
                                Text(duration)
                                    .font(.system(size: 12, weight: .medium, design: .monospaced))
                                    .foregroundColor(.white)
                                    .padding(.horizontal, 8)
                                    .padding(.vertical, 4)
                                    .background(Color.black.opacity(0.7))
                                    .cornerRadius(4)
                                    .padding(8)
                            }
                        }
                        .frame(maxWidth: 280, maxHeight: 180)
                    }
                }
            }
            .frame(maxWidth: 280, maxHeight: 180)
            .onTapGesture {
                showPlayer = true
            }
            
            // Prompt caption
            if let prompt = video.prompt {
                Text(prompt)
                    .font(.system(size: 12))
                    .foregroundColor(.white.opacity(0.5))
                    .lineLimit(2)
            }
        }
        .task {
            await loadThumbnail()
        }
        .fullScreenCover(isPresented: $showPlayer) {
            VideoPlayerView(video: video)
        }
    }
    
    @MainActor
    private func loadThumbnail() async {
        isLoading = true
        loadError = false
        
        // Try thumbnail URL first
        if let thumbUrl = video.thumbnailUrl,
           let url = URL(string: thumbUrl) {
            do {
                let (data, _) = try await URLSession.shared.data(from: url)
                if let image = UIImage(data: data) {
                    thumbnail = image
                    isLoading = false
                    return
                }
            } catch {
                // Fall through to video thumbnail extraction
            }
        }
        
        // Extract thumbnail from video
        guard let videoUrl = URL(string: video.url) else {
            loadError = true
            isLoading = false
            return
        }
        
        let asset = AVAsset(url: videoUrl)
        let generator = AVAssetImageGenerator(asset: asset)
        generator.appliesPreferredTrackTransform = true
        
        do {
            let cgImage = try await generator.image(at: .zero).image
            thumbnail = UIImage(cgImage: cgImage)
        } catch {
            loadError = true
        }
        
        isLoading = false
    }
}

struct VideoLoadingPlaceholder: View {
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Color.white.opacity(0.05))
            
            VStack(spacing: 12) {
                ProgressView()
                    .scaleEffect(1.2)
                    .tint(Colors.margotGreen)
                
                Text("Loading video...")
                    .font(.system(size: 13))
                    .foregroundColor(.white.opacity(0.5))
            }
        }
        .frame(width: 280, height: 180)
    }
}

struct VideoErrorView: View {
    let onRetry: () async -> Void
    
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Color.white.opacity(0.05))
            
            VStack(spacing: 12) {
                Image(systemName: "video.slash")
                    .font(.system(size: 32))
                    .foregroundColor(.orange)
                
                Text("Failed to load video")
                    .font(.system(size: 13))
                    .foregroundColor(.white.opacity(0.6))
                
                Button("Retry") {
                    Task { await onRetry() }
                }
                .font(.system(size: 14, weight: .medium))
                .foregroundColor(Colors.margotGreen)
            }
        }
        .frame(width: 280, height: 180)
    }
}

#Preview {
    VStack {
        ChatVideoView(video: VideoAttachment(
            url: "https://example.com/video.mp4",
            thumbnailUrl: "https://picsum.photos/400/225",
            prompt: "A cat playing piano in a studio",
            duration: 5.0
        ))
    }
    .padding()
    .background(Color.black)
}
```

### New View: `VideoPlayerView.swift`

```swift
import SwiftUI
import AVKit
import Photos

struct VideoPlayerView: View {
    let video: VideoAttachment
    
    @Environment(\.dismiss) private var dismiss
    @State private var player: AVPlayer?
    @State private var isPlaying = false
    @State private var showControls = true
    @State private var progress: Double = 0
    @State private var duration: Double = 0
    @State private var isSaving = false
    @State private var saveSuccess = false
    @State private var showShareSheet = false
    
    private let timer = Timer.publish(every: 0.1, on: .main, in: .common).autoconnect()
    
    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            
            // Video player
            if let player = player {
                VideoPlayer(player: player)
                    .ignoresSafeArea()
                    .onTapGesture {
                        withAnimation { showControls.toggle() }
                    }
            } else {
                ProgressView()
                    .scaleEffect(1.5)
                    .tint(.white)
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
                        
                        // Share
                        Button(action: { showShareSheet = true }) {
                            Image(systemName: "square.and.arrow.up")
                                .font(.system(size: 18, weight: .medium))
                                .foregroundColor(.white)
                                .padding(12)
                                .background(Color.black.opacity(0.5))
                                .clipShape(Circle())
                        }
                        
                        // Save
                        Button(action: saveVideo) {
                            Group {
                                if isSaving {
                                    ProgressView()
                                        .scaleEffect(0.8)
                                        .tint(.white)
                                } else {
                                    Image(systemName: saveSuccess ? "checkmark" : "arrow.down.to.line")
                                        .font(.system(size: 18, weight: .medium))
                                        .foregroundColor(saveSuccess ? Colors.margotGreen : .white)
                                }
                            }
                            .frame(width: 44, height: 44)
                            .background(Color.black.opacity(0.5))
                            .clipShape(Circle())
                        }
                        .disabled(isSaving)
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 60)
                    
                    Spacer()
                    
                    // Bottom controls
                    VStack(spacing: 16) {
                        // Progress bar
                        HStack(spacing: 12) {
                            Text(formatTime(progress))
                                .font(.system(size: 12, design: .monospaced))
                                .foregroundColor(.white)
                            
                            Slider(value: $progress, in: 0...max(duration, 1)) { editing in
                                if !editing {
                                    player?.seek(to: CMTime(seconds: progress, preferredTimescale: 600))
                                }
                            }
                            .tint(Colors.margotGreen)
                            
                            Text(formatTime(duration))
                                .font(.system(size: 12, design: .monospaced))
                                .foregroundColor(.white)
                        }
                        .padding(.horizontal, 16)
                        
                        // Play/pause button
                        Button(action: togglePlayback) {
                            Image(systemName: isPlaying ? "pause.fill" : "play.fill")
                                .font(.system(size: 28))
                                .foregroundColor(.white)
                                .frame(width: 64, height: 64)
                                .background(Color.black.opacity(0.5))
                                .clipShape(Circle())
                        }
                        
                        // Prompt
                        if let prompt = video.prompt {
                            Text(prompt)
                                .font(.system(size: 14))
                                .foregroundColor(.white.opacity(0.8))
                                .multilineTextAlignment(.center)
                                .padding(.horizontal, 32)
                        }
                    }
                    .padding(.bottom, 40)
                    .background(
                        LinearGradient(
                            colors: [Color.clear, Color.black.opacity(0.8)],
                            startPoint: .top,
                            endPoint: .bottom
                        )
                    )
                }
            }
        }
        .statusBarHidden(!showControls)
        .onAppear {
            setupPlayer()
        }
        .onDisappear {
            player?.pause()
            player = nil
        }
        .onReceive(timer) { _ in
            updateProgress()
        }
        .sheet(isPresented: $showShareSheet) {
            if let url = URL(string: video.url) {
                ShareSheet(items: [url])
            }
        }
    }
    
    private func setupPlayer() {
        guard let url = URL(string: video.url) else { return }
        
        player = AVPlayer(url: url)
        
        // Get duration
        Task {
            if let item = player?.currentItem {
                let dur = try? await item.asset.load(.duration)
                if let dur = dur {
                    await MainActor.run {
                        duration = dur.seconds
                    }
                }
            }
        }
        
        // Auto-play
        player?.play()
        isPlaying = true
        
        // Loop
        NotificationCenter.default.addObserver(
            forName: .AVPlayerItemDidPlayToEndTime,
            object: player?.currentItem,
            queue: .main
        ) { _ in
            player?.seek(to: .zero)
            player?.play()
        }
    }
    
    private func togglePlayback() {
        if isPlaying {
            player?.pause()
        } else {
            player?.play()
        }
        isPlaying.toggle()
    }
    
    private func updateProgress() {
        guard let player = player else { return }
        progress = player.currentTime().seconds
    }
    
    private func formatTime(_ seconds: Double) -> String {
        let mins = Int(seconds) / 60
        let secs = Int(seconds) % 60
        return String(format: "%d:%02d", mins, secs)
    }
    
    private func saveVideo() {
        guard let url = URL(string: video.url) else { return }
        
        isSaving = true
        
        Task {
            do {
                // Download video
                let (tempURL, _) = try await URLSession.shared.download(from: url)
                
                // Move to temp with .mp4 extension
                let destinationURL = FileManager.default.temporaryDirectory
                    .appendingPathComponent(UUID().uuidString)
                    .appendingPathExtension("mp4")
                try FileManager.default.moveItem(at: tempURL, to: destinationURL)
                
                // Save to Photos
                try await PHPhotoLibrary.shared().performChanges {
                    PHAssetChangeRequest.creationRequestForAssetFromVideo(atFileURL: destinationURL)
                }
                
                // Cleanup
                try? FileManager.default.removeItem(at: destinationURL)
                
                await MainActor.run {
                    isSaving = false
                    saveSuccess = true
                    
                    let generator = UINotificationFeedbackGenerator()
                    generator.notificationOccurred(.success)
                    
                    DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                        saveSuccess = false
                    }
                }
            } catch {
                await MainActor.run {
                    isSaving = false
                    // Show error
                }
            }
        }
    }
}

#Preview {
    VideoPlayerView(video: VideoAttachment(
        url: "https://example.com/video.mp4",
        prompt: "A cat playing piano",
        duration: 5.0
    ))
}
```

### Integration: Update `MessageBubble.swift`

```swift
struct MessageBubble: View {
    let message: Message
    
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            // Tool calls
            if let toolCalls = message.toolCalls, !toolCalls.isEmpty {
                ToolCallsSection(toolCalls: toolCalls)
            }
            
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
            
            // Videos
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

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `Models/VideoAttachment.swift` | CREATE | Video metadata model |
| `Views/ChatVideoView.swift` | CREATE | Inline video preview |
| `Views/VideoPlayerView.swift` | CREATE | Full-screen player |
| `Views/VideoLoadingPlaceholder.swift` | CREATE | Loading state |
| `Views/VideoErrorView.swift` | CREATE | Error state |
| `Views/MessageBubble.swift` | MODIFY | Include videos |
| `ViewModels/ChatViewModel.swift` | MODIFY | Parse video results |
| `Info.plist` | MODIFY | Add photo library usage description |

---

## Info.plist Additions

```xml
<key>NSPhotoLibraryAddUsageDescription</key>
<string>Margot needs access to save generated videos to your Photos library.</string>
```

---

## Testing Checklist

- [ ] Video thumbnail appears in chat
- [ ] Play button overlay shows
- [ ] Duration badge displays
- [ ] Tap opens full-screen player
- [ ] Video plays automatically
- [ ] Play/pause button works
- [ ] Progress slider works
- [ ] Seeking works
- [ ] Video loops at end
- [ ] Close button dismisses
- [ ] Save button downloads and saves
- [ ] Save feedback shows
- [ ] Share sheet opens
- [ ] Prompt caption displays
- [ ] Loading state shows
- [ ] Error state shows with retry

---

## Success Criteria

1. All generated videos play correctly
2. Playback controls are intuitive
3. Save to Photos works reliably
4. Performance is smooth

---

## Rollback

```bash
git checkout HEAD~1 -- Margot/Views/ChatVideoView.swift Margot/Views/VideoPlayerView.swift
```
