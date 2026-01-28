# iOS-014: Implement Video Playback

## Overview
`VideoThumbnail` shows a play button overlay but tapping does nothing. Users cannot play videos in messages.

## Priority
🟡 **P2 - MEDIUM** - Feature gap vs desktop, but non-blocking

## Estimated Effort
1 hour

## Dependencies
- iOS-009 (Attachments) - Video display structure exists

---

## Problem

**Current (Non-functional):**
```swift
// MessageBubble.swift
struct VideoThumbnail: View {
    let video: VideoAttachment

    var body: some View {
        AsyncImage(url: URL(string: video.thumbnailUrl ?? "")) { phase in
            ZStack {
                // ... thumbnail image ...
                
                // Play button overlay - but NO tap action!
                Image(systemName: "play.circle.fill")
                    .font(.system(size: 44))
                    .foregroundStyle(.white.opacity(0.9))
            }
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
    }
}
```

The play button is purely decorative - there's no `onTapGesture` or sheet presentation.

---

## Solution

### Option A: Full-Screen AVKit Player (Recommended)

#### 1. Create VideoPlayerView
```swift
// Views/VideoPlayerView.swift
import SwiftUI
import AVKit

struct VideoPlayerView: View {
    let url: URL
    @Environment(\.dismiss) private var dismiss
    @State private var player: AVPlayer?
    
    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            
            if let player = player {
                VideoPlayer(player: player)
                    .ignoresSafeArea()
            } else {
                ProgressView()
                    .tint(.brandGreen)
            }
            
            // Close button
            VStack {
                HStack {
                    Spacer()
                    Button(action: { dismiss() }) {
                        Image(systemName: "xmark.circle.fill")
                            .font(.title)
                            .foregroundStyle(.white)
                            .shadow(radius: 4)
                    }
                    .padding()
                }
                Spacer()
            }
        }
        .onAppear {
            player = AVPlayer(url: url)
            player?.play()
        }
        .onDisappear {
            player?.pause()
            player = nil
        }
    }
}
```

#### 2. Update VideoThumbnail
```swift
struct VideoThumbnail: View {
    let video: VideoAttachment
    @State private var showPlayer = false
    
    var body: some View {
        AsyncImage(url: URL(string: video.thumbnailUrl ?? "")) { phase in
            ZStack {
                switch phase {
                case .success(let img):
                    img
                        .resizable()
                        .aspectRatio(16/9, contentMode: .fill)
                case .failure, .empty:
                    Rectangle()
                        .fill(Color.white.opacity(0.1))
                        .aspectRatio(16/9, contentMode: .fill)
                @unknown default:
                    Rectangle()
                        .fill(Color.white.opacity(0.1))
                        .aspectRatio(16/9, contentMode: .fill)
                }

                // Play button overlay
                Image(systemName: "play.circle.fill")
                    .font(.system(size: 44))
                    .foregroundStyle(.white.opacity(0.9))
            }
            .clipShape(RoundedRectangle(cornerRadius: 12))
            .onTapGesture {
                Haptics.light()
                showPlayer = true
            }
        }
        .fullScreenCover(isPresented: $showPlayer) {
            if let url = URL(string: video.url) {
                VideoPlayerView(url: url)
            }
        }
        .accessibilityLabel("Video")
        .accessibilityHint("Double tap to play")
    }
}
```

### Option B: Inline Player (Alternative)
For shorter clips, could use inline VideoPlayer that expands on tap:

```swift
struct VideoThumbnail: View {
    let video: VideoAttachment
    @State private var isPlaying = false
    @State private var player: AVPlayer?
    
    var body: some View {
        Group {
            if isPlaying, let player = player {
                VideoPlayer(player: player)
                    .aspectRatio(16/9, contentMode: .fit)
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                    .onTapGesture {
                        isPlaying = false
                        player.pause()
                    }
            } else {
                // Thumbnail with play button
                thumbnailView
                    .onTapGesture {
                        if let url = URL(string: video.url) {
                            player = AVPlayer(url: url)
                            isPlaying = true
                            player?.play()
                        }
                    }
            }
        }
    }
}
```

---

## VideoAttachment Model Check
Ensure the model has the URL field:
```swift
// Models/Attachments.swift
struct VideoAttachment: Codable, Identifiable {
    let id: String
    let url: String           // Full video URL
    let thumbnailUrl: String? // Preview image
    let duration: Double?     // Optional duration in seconds
    let width: Int?
    let height: Int?
}
```

---

## Files to Modify
1. `Views/VideoPlayerView.swift` - New file
2. `Views/MessageBubble.swift` - Update `VideoThumbnail`
3. Possibly `Models/Attachments.swift` - Verify VideoAttachment has `url`

---

## Testing
1. Trigger a Veo video generation (or receive message with video)
2. See thumbnail with play button
3. Tap thumbnail
4. Verify full-screen player opens
5. Video plays automatically
6. Can tap X to close
7. Player releases resources on close

---

## Acceptance Criteria
- [ ] Tapping video thumbnail opens player
- [ ] Video plays in full-screen
- [ ] Player has close button
- [ ] Video auto-plays on open
- [ ] Resources released on close (no memory leak)
- [ ] Accessibility labels for VoiceOver
