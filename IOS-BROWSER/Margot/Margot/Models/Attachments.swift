import Foundation
import AVFoundation
import UIKit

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

    /// Returns a playable URL for the video
    /// For base64 data, creates a temporary file and returns its URL
    @MainActor
    func getPlayableURL() -> URL? {
        // If we have a direct URL, use it
        if let urlString = url, let url = URL(string: urlString) {
            return url
        }

        // If we have base64 video data, save to temp file
        if let base64Data = videoData,
           let videoBytes = Data(base64Encoded: base64Data) {
            let tempDir = FileManager.default.temporaryDirectory
            let filename = "video_\(UUID().uuidString).mp4"
            let fileURL = tempDir.appendingPathComponent(filename)

            do {
                try videoBytes.write(to: fileURL)
                return fileURL
            } catch {
                print("[VideoAttachment] Failed to write temp video: \(error)")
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
            print("[VideoAttachment] Thumbnail generation failed: \(error)")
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
