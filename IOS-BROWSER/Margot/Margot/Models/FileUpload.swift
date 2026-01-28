import Foundation
import UIKit

/// Represents a file pending upload (local data)
struct PendingAttachment: Identifiable, Sendable {
    let id = UUID()
    let data: Data
    let filename: String
    let mimeType: String
    let thumbnail: UIImage?

    /// File size in bytes
    var fileSizeBytes: Int { data.count }

    /// Formatted file size for display
    var formattedSize: String {
        let formatter = ByteCountFormatter()
        formatter.countStyle = .file
        return formatter.string(fromByteCount: Int64(fileSizeBytes))
    }

    /// Icon name based on mime type
    var iconName: String {
        if mimeType.hasPrefix("image/") {
            return "photo"
        } else if mimeType.hasPrefix("video/") {
            return "video"
        } else if mimeType.hasPrefix("audio/") {
            return "waveform"
        } else if mimeType == "application/pdf" {
            return "doc.text"
        } else if mimeType.contains("word") || mimeType.contains("document") {
            return "doc.richtext"
        } else if mimeType.contains("sheet") || mimeType.contains("excel") {
            return "tablecells"
        } else if mimeType.contains("presentation") || mimeType.contains("powerpoint") {
            return "slider.horizontal.below.rectangle"
        } else if mimeType.hasPrefix("text/") {
            return "doc.plaintext"
        } else {
            return "doc"
        }
    }
}

/// Response from file upload API
struct FileUploadResponse: Codable, Sendable {
    let id: String
    let filename: String
    let originalFilename: String
    let mimeType: String
    let fileSizeBytes: Int
    let processingStatus: String

    enum CodingKeys: String, CodingKey {
        case id, filename
        case originalFilename = "original_filename"
        case mimeType = "mime_type"
        case fileSizeBytes = "file_size_bytes"
        case processingStatus = "processing_status"
    }
}

/// Error types for file upload
enum FileUploadError: LocalizedError {
    case fileTooLarge(maxSize: Int)
    case unsupportedType(String)
    case uploadFailed(String)
    case networkError(Error)

    var errorDescription: String? {
        switch self {
        case .fileTooLarge(let maxSize):
            let formatter = ByteCountFormatter()
            formatter.countStyle = .file
            return "File exceeds maximum size of \(formatter.string(fromByteCount: Int64(maxSize)))"
        case .unsupportedType(let type):
            return "File type '\(type)' is not supported"
        case .uploadFailed(let message):
            return "Upload failed: \(message)"
        case .networkError(let error):
            return "Network error: \(error.localizedDescription)"
        }
    }
}
