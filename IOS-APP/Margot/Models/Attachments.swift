import Foundation
import AVFoundation
import UIKit
import os

// MARK: - Video Cache Manager

/// Manages temporary video file caching and cleanup
/// - Caches decoded base64 video URLs by content hash
/// - Cleans up old temp files on app launch
/// - Clears cache on memory warning or conversation change
@MainActor
final class VideoCacheManager {
    static let shared = VideoCacheManager()

    /// Cache of decoded video URLs keyed by content hash
    private var urlCache: [String: URL] = [:]

    /// Set of temp files we've created (for cleanup tracking)
    private var tempFiles: Set<URL> = []

    /// Maximum age for temp files before cleanup (1 hour)
    private let maxTempFileAge: TimeInterval = 3600

    private init() {
        // Clean up old temp files on init
        cleanupOldTempFiles()

        // Listen for memory warnings
        NotificationCenter.default.addObserver(
            forName: UIApplication.didReceiveMemoryWarningNotification,
            object: nil,
            queue: .main
        ) { [weak self] _ in
            Task { @MainActor in
                self?.clearCache()
            }
        }
    }

    /// Get or create a playable URL for a video attachment
    func getPlayableURL(for video: VideoAttachment) async -> URL? {
        // If we have a direct URL, use it
        if let urlString = video.url, let url = URL(string: urlString) {
            return url
        }

        // If we have base64 video data, check cache or create temp file
        guard let base64Data = video.videoData else {
            return nil
        }

        // Use hash of base64 data as cache key
        let cacheKey = String(base64Data.hashValue)

        // Check cache first
        if let cachedURL = urlCache[cacheKey],
           FileManager.default.fileExists(atPath: cachedURL.path) {
            Logger.media.debug("Using cached video URL")
            return cachedURL
        }

        // Decode and write on background thread
        let fileURL = await Task.detached(priority: .userInitiated) { () -> URL? in
            guard let videoBytes = Data(base64Encoded: base64Data) else {
                return nil
            }

            let tempDir = FileManager.default.temporaryDirectory
            let filename = "video_\(UUID().uuidString).mp4"
            let fileURL = tempDir.appendingPathComponent(filename)

            do {
                try videoBytes.write(to: fileURL)
                return fileURL
            } catch {
                Logger.media.error("Failed to write temp video: \(error.localizedDescription)")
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

    /// Clear all cached URLs (call on conversation change or memory warning)
    func clearCache() {
        Logger.media.debug("Clearing video cache (\(self.urlCache.count) entries)")
        urlCache.removeAll()
        // Note: We don't delete temp files here - they'll be cleaned up by cleanupOldTempFiles
    }

    /// Clean up temp video files older than maxTempFileAge
    private func cleanupOldTempFiles() {
        Task.detached(priority: .background) {
            let tempDir = FileManager.default.temporaryDirectory
            let fileManager = FileManager.default

            do {
                let tempContents = try fileManager.contentsOfDirectory(
                    at: tempDir,
                    includingPropertiesForKeys: [.creationDateKey],
                    options: .skipsHiddenFiles
                )

                let cutoffDate = Date().addingTimeInterval(-self.maxTempFileAge)
                var cleanedCount = 0

                for fileURL in tempContents {
                    // Only clean up our video files
                    guard fileURL.lastPathComponent.hasPrefix("video_"),
                          fileURL.pathExtension == "mp4" else {
                        continue
                    }

                    // Check creation date
                    if let attributes = try? fileURL.resourceValues(forKeys: [.creationDateKey]),
                       let creationDate = attributes.creationDate,
                       creationDate < cutoffDate {
                        try? fileManager.removeItem(at: fileURL)
                        cleanedCount += 1
                    }
                }

                if cleanedCount > 0 {
                    Logger.media.info("Cleaned up \(cleanedCount) old temp video files")
                }
            } catch {
                Logger.media.error("Failed to clean up temp files: \(error.localizedDescription)")
            }
        }
    }
}

// MARK: - Attachments

/// Image attachment (generated or uploaded)
struct ImageAttachment: Codable, Identifiable, Equatable, Sendable {
    var id: String { url }
    let url: String
    let thumbnailUrl: String?
    let title: String?
    let width: Int?
    let height: Int?
    let costEstimate: Double?

    enum CodingKeys: String, CodingKey {
        case url, title, width, height
        case thumbnailUrl = "thumbnail_url"
        case costEstimate = "cost_estimate"
    }

    init(
        url: String,
        thumbnailUrl: String? = nil,
        title: String? = nil,
        width: Int? = nil,
        height: Int? = nil,
        costEstimate: Double? = nil
    ) {
        self.url = url
        self.thumbnailUrl = thumbnailUrl
        self.title = title
        self.width = width
        self.height = height
        self.costEstimate = costEstimate
    }
}

/// Search result image
/// Backend sends: imageUrl, sourceUrl, title, imageWidth, imageHeight
struct SearchImage: Codable, Equatable, Sendable {
    let url: String
    let thumbnailUrl: String?
    let title: String?
    let source: String?

    enum CodingKeys: String, CodingKey {
        case title
        case url = "imageUrl"           // Backend sends imageUrl
        case source = "sourceUrl"       // Backend sends sourceUrl
        case thumbnailUrl               // Not sent by backend, but kept for compatibility
    }
}

/// Video attachment (generated)
/// Supports both URL-based videos and base64-encoded video data from Veo
struct VideoAttachment: Codable, Equatable, Sendable {
    let url: String?  // Optional - may not be present for base64 videos
    let videoData: String?  // Base64-encoded video data from Veo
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

    /// Returns a playable URL for the video (async version with caching)
    /// For base64 data, uses VideoCacheManager to cache and reuse temp files
    @MainActor
    func getPlayableURL() async -> URL? {
        await VideoCacheManager.shared.getPlayableURL(for: self)
    }

    /// Synchronous version for backwards compatibility
    /// Note: For base64 videos, prefer the async version to use caching
    @MainActor
    func getPlayableURLSync() -> URL? {
        // If we have a direct URL, use it
        if let urlString = url, let url = URL(string: urlString) {
            return url
        }

        // For base64 data, create temp file without caching (legacy behavior)
        if let base64Data = videoData,
           let videoBytes = Data(base64Encoded: base64Data) {
            let tempDir = FileManager.default.temporaryDirectory
            let filename = "video_\(UUID().uuidString).mp4"
            let fileURL = tempDir.appendingPathComponent(filename)

            do {
                try videoBytes.write(to: fileURL)
                return fileURL
            } catch {
                Logger.media.error("Failed to write temp video: \(error.localizedDescription)")
                return nil
            }
        }

        return nil
    }

    /// Generate thumbnail from video's first frame
    @MainActor
    func generateThumbnail(from url: URL) async -> UIImage? {
        let asset = AVAsset(url: url)
        let imageGenerator = AVAssetImageGenerator(asset: asset)
        imageGenerator.appliesPreferredTrackTransform = true

        let time = CMTime(seconds: 0.5, preferredTimescale: 600)

        do {
            let cgImage = try await imageGenerator.image(at: time).image
            return UIImage(cgImage: cgImage)
        } catch {
            Logger.media.error("Thumbnail generation failed: \(error.localizedDescription)")
            return nil
        }
    }
}

/// File attachment (uploaded)
struct FileAttachment: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let filename: String
    let mimeType: String
    let fileSizeBytes: Int
    let previewText: String?

    enum CodingKeys: String, CodingKey {
        case id, filename
        case mimeType = "mime_type"
        case fileSizeBytes = "file_size_bytes"
        case previewText = "preview_text"
    }
}
