# IOS-047: Add Video Temp File Cleanup

## Priority: LOW
## Effort: 30 minutes
## Type: Resource Management

---

## Problem

`VideoAttachment.getPlayableURL()` writes base64 video data to temp files but:
1. Creates a new file on every call (no caching)
2. Never cleans up files explicitly
3. Runs on `@MainActor` (file I/O on main thread)

```swift
@MainActor
func getPlayableURL() -> URL? {
    if let base64Data = videoData,
       let videoBytes = Data(base64Encoded: base64Data) {
        let tempDir = FileManager.default.temporaryDirectory
        let filename = "video_\(UUID().uuidString).mp4"  // New file every time!
        let fileURL = tempDir.appendingPathComponent(filename)
        try videoBytes.write(to: fileURL)  // No cleanup
        return fileURL
    }
    return nil
}
```

## Impact

- Wasted disk space from orphaned temp files
- Redundant file writes when video is viewed multiple times
- Main thread blocked during large video writes

## Solution

1. Cache the playable URL after first creation
2. Clean up temp files when no longer needed
3. Move file I/O off main thread

## Implementation

### File: `Models/Attachments.swift`

Replace the `VideoAttachment` struct with a class to enable caching, or use a separate cache manager.

**Option A: Add Static Cache (Simpler)**

```swift
/// Video attachment (generated)
struct VideoAttachment: Codable, Equatable, Sendable {
    let url: String?
    let videoData: String?
    let mimeType: String?
    let thumbnailUrl: String?
    let duration: Int?
    let resolution: String?
    let aspectRatio: String?
    let hasAudio: Bool?
    let costEstimate: Double?

    enum CodingKeys: String, CodingKey {
        case url, duration, resolution
        case videoData = "video_data"
        case mimeType = "mime_type"
        case thumbnailUrl = "thumbnail_url"
        case aspectRatio = "aspect_ratio"
        case hasAudio = "has_audio"
        case costEstimate = "cost_estimate"
    }
    
    /// Unique identifier for caching (based on content hash or URL)
    var cacheKey: String {
        if let url = url { return url }
        if let data = videoData { return String(data.hashValue) }
        return UUID().uuidString
    }
}

// MARK: - Video Cache Manager

@MainActor
final class VideoCacheManager {
    static let shared = VideoCacheManager()
    
    /// Cache of video attachment hash -> temp file URL
    private var urlCache: [String: URL] = [:]
    
    /// Track all temp files we've created for cleanup
    private var tempFiles: Set<URL> = []
    
    private init() {
        // Clean up old temp files on app launch
        cleanupOldTempFiles()
        
        // Register for memory warnings
        NotificationCenter.default.addObserver(
            self,
            selector: #selector(handleMemoryWarning),
            name: UIApplication.didReceiveMemoryWarningNotification,
            object: nil
        )
    }
    
    /// Get or create playable URL for video attachment
    func getPlayableURL(for video: VideoAttachment) async -> URL? {
        let cacheKey = video.cacheKey
        
        // Return cached URL if available and file exists
        if let cachedURL = urlCache[cacheKey],
           FileManager.default.fileExists(atPath: cachedURL.path) {
            return cachedURL
        }
        
        // If direct URL, use it
        if let urlString = video.url, let url = URL(string: urlString) {
            return url
        }
        
        // Create temp file from base64 data (in background)
        guard let base64Data = video.videoData else { return nil }
        
        let fileURL = await Task.detached(priority: .userInitiated) { [base64Data] in
            guard let videoBytes = Data(base64Encoded: base64Data) else { return nil as URL? }
            
            let tempDir = FileManager.default.temporaryDirectory
            let filename = "video_\(cacheKey.prefix(16)).mp4"
            let fileURL = tempDir.appendingPathComponent(filename)
            
            do {
                try videoBytes.write(to: fileURL)
                return fileURL
            } catch {
                print("[VideoCacheManager] Failed to write temp video: \(error)")
                return nil
            }
        }.value
        
        // Cache the result
        if let fileURL = fileURL {
            urlCache[cacheKey] = fileURL
            tempFiles.insert(fileURL)
        }
        
        return fileURL
    }
    
    /// Clear cache for a specific conversation (call when conversation changes)
    func clearCache(for conversationId: String? = nil) {
        // Remove cached URLs
        urlCache.removeAll()
        
        // Delete temp files
        for fileURL in tempFiles {
            try? FileManager.default.removeItem(at: fileURL)
        }
        tempFiles.removeAll()
    }
    
    /// Clean up old temp files from previous sessions
    private func cleanupOldTempFiles() {
        let tempDir = FileManager.default.temporaryDirectory
        
        do {
            let contents = try FileManager.default.contentsOfDirectory(
                at: tempDir,
                includingPropertiesForKeys: [.creationDateKey],
                options: []
            )
            
            let videoFiles = contents.filter { $0.lastPathComponent.hasPrefix("video_") }
            
            for file in videoFiles {
                // Delete files older than 1 hour
                if let attrs = try? FileManager.default.attributesOfItem(atPath: file.path),
                   let creationDate = attrs[.creationDate] as? Date,
                   Date().timeIntervalSince(creationDate) > 3600 {
                    try? FileManager.default.removeItem(at: file)
                }
            }
        } catch {
            // Ignore cleanup errors
        }
    }
    
    @objc private func handleMemoryWarning() {
        // Clear cache on memory warning
        clearCache()
    }
}

// MARK: - VideoAttachment Extension

extension VideoAttachment {
    /// Returns a playable URL for the video (cached)
    @MainActor
    func getPlayableURL() async -> URL? {
        await VideoCacheManager.shared.getPlayableURL(for: self)
    }

    /// Generate thumbnail from video's first frame
    func generateThumbnail(from url: URL) async -> UIImage? {
        let asset = AVAsset(url: url)
        let imageGenerator = AVAssetImageGenerator(asset: asset)
        imageGenerator.appliesPreferredTrackTransform = true

        let time = CMTime(seconds: 0.5, preferredTimescale: 600)

        do {
            let cgImage = try await imageGenerator.image(at: time).image
            return UIImage(cgImage: cgImage)
        } catch {
            print("[VideoAttachment] Thumbnail generation failed: \(error)")
            return nil
        }
    }
}
```

### Update VideoPlayerView Usage

The view that calls `getPlayableURL()` needs to be updated to use the async version:

```swift
// In VideoPlayerView or wherever video is displayed
.task {
    if let url = await video.getPlayableURL() {
        self.playableURL = url
    }
}
```

### Clear Cache on Conversation Change

In `ChatViewModel`:

```swift
func newConversation() {
    cancelStream()
    messages = []
    conversationId = nil
    conversationTitle = nil
    streamingState = nil
    errorMessage = nil
    isUploading = false
    uploadProgress = nil
    
    // Clear video cache
    VideoCacheManager.shared.clearCache()
}

func loadConversation(_ conversation: Conversation) async {
    // Clear previous conversation's cache
    VideoCacheManager.shared.clearCache()
    
    // ... rest of implementation
}
```

## Testing

1. **Caching works**: View same video twice, second should be instant (no file write)
2. **Cleanup on conversation change**: Temp files deleted when switching conversations
3. **Memory warning**: Cache cleared on memory warning
4. **Old file cleanup**: Files from previous sessions cleaned on launch
5. **Performance**: Video playback start time same or better than before

## Verification Commands

Check temp files created:
```bash
# In simulator, find temp directory
ls ~/Library/Developer/CoreSimulator/Devices/*/data/Containers/Data/Application/*/tmp/
```

## Acceptance Criteria

- [ ] Video URLs cached after first creation
- [ ] Temp files cleaned up on conversation change
- [ ] Old temp files cleaned up on app launch
- [ ] File I/O happens off main thread
- [ ] Memory warnings trigger cache clearing
- [ ] Video playback functionality unchanged
