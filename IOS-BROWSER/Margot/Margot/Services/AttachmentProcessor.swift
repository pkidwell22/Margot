import Foundation
import UIKit
import SwiftUI
import PhotosUI
import UniformTypeIdentifiers

/// Shared service for processing attachments with consistent guardrails
/// - Slot limit enforcement
/// - File size validation
/// - Image compression
/// - Skipped file tracking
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

        for item in itemsToProcess {
            guard let data = try? await item.loadTransferable(type: Data.self) else { continue }

            let mimeType: String
            let filename: String
            var thumbnail: UIImage?
            var finalData = data

            if item.supportedContentTypes.contains(UTType.png) {
                mimeType = "image/png"
                filename = "image_\(UUID().uuidString.prefix(8)).png"
                thumbnail = UIImage(data: data)
            } else if item.supportedContentTypes.contains(UTType.jpeg) {
                mimeType = "image/jpeg"
                filename = "image_\(UUID().uuidString.prefix(8)).jpg"
                thumbnail = UIImage(data: data)
            } else if item.supportedContentTypes.contains(UTType.heic) {
                mimeType = "image/heic"
                filename = "image_\(UUID().uuidString.prefix(8)).heic"
                thumbnail = UIImage(data: data)
            } else if item.supportedContentTypes.contains(UTType.movie) || item.supportedContentTypes.contains(UTType.quickTimeMovie) {
                mimeType = "video/quicktime"
                filename = "video_\(UUID().uuidString.prefix(8)).mov"
                thumbnail = nil
            } else if item.supportedContentTypes.contains(UTType.mpeg4Movie) {
                mimeType = "video/mp4"
                filename = "video_\(UUID().uuidString.prefix(8)).mp4"
                thumbnail = nil
            } else {
                mimeType = "image/jpeg"
                filename = "image_\(UUID().uuidString.prefix(8)).jpg"
                thumbnail = UIImage(data: data)
            }

            // Check file size and compress if needed
            if finalData.count > Constants.Attachments.maxFileSizeBytes {
                if mimeType.hasPrefix("image/"), let image = UIImage(data: data) {
                    if let compressedData = compressImage(image) {
                        finalData = compressedData
                        thumbnail = UIImage(data: compressedData)
                    } else {
                        skippedFiles.append(filename)
                        continue
                    }
                } else {
                    // Non-image file too large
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

            let attachment = PendingAttachment(
                data: finalData,
                filename: filename,
                mimeType: mimeType.hasPrefix("image/") ? "image/jpeg" : mimeType,
                thumbnail: thumbnail
            )
            attachments.append(attachment)
        }

        return ProcessingResult(
            attachments: attachments,
            skippedFiles: skippedFiles,
            slotLimitReached: slotLimitReached
        )
    }

    // MARK: - File Processing

    func processFiles(_ urls: [URL], remainingSlots: Int) -> ProcessingResult {
        var attachments: [PendingAttachment] = []
        var skippedFiles: [String] = []

        let urlsToProcess = Array(urls.prefix(remainingSlots))
        let slotLimitReached = urls.count > remainingSlots

        for url in urlsToProcess {
            guard url.startAccessingSecurityScopedResource() else { continue }
            defer { url.stopAccessingSecurityScopedResource() }

            let filename = url.lastPathComponent

            // Check file size before reading into memory
            do {
                let attributes = try FileManager.default.attributesOfItem(atPath: url.path)
                if let fileSize = attributes[.size] as? Int,
                   fileSize > Constants.Attachments.maxFileSizeBytes {
                    // For images, we might be able to compress
                    let mimeType = mimeTypeForURL(url)
                    if mimeType.hasPrefix("image/") {
                        // Try to load and compress
                        if let data = try? Data(contentsOf: url),
                           let image = UIImage(data: data),
                           let compressedData = compressImage(image),
                           compressedData.count <= Constants.Attachments.maxFileSizeBytes {
                            let attachment = PendingAttachment(
                                data: compressedData,
                                filename: filename.replacingOccurrences(of: ".\(url.pathExtension)", with: ".jpg"),
                                mimeType: "image/jpeg",
                                thumbnail: UIImage(data: compressedData)
                            )
                            attachments.append(attachment)
                            continue
                        }
                    }
                    skippedFiles.append(filename)
                    continue
                }
            } catch {
                print("[AttachmentProcessor] Failed to get file attributes: \(error)")
            }

            do {
                let data = try Data(contentsOf: url)
                let mimeType = mimeTypeForURL(url)

                var thumbnail: UIImage?
                var finalData = data

                if mimeType.hasPrefix("image/"), let image = UIImage(data: data) {
                    thumbnail = image

                    // Compress image if too large
                    if data.count > Constants.Attachments.maxFileSizeBytes {
                        if let compressedData = compressImage(image) {
                            finalData = compressedData
                            thumbnail = UIImage(data: compressedData)
                        } else {
                            skippedFiles.append(filename)
                            continue
                        }
                    }

                    // Final size check
                    if finalData.count > Constants.Attachments.maxFileSizeBytes {
                        skippedFiles.append(filename)
                        continue
                    }
                }

                let wasCompressed = data.count > Constants.Attachments.maxFileSizeBytes && finalData.count <= Constants.Attachments.maxFileSizeBytes
                let attachment = PendingAttachment(
                    data: finalData,
                    filename: wasCompressed && mimeType.hasPrefix("image/")
                        ? filename.replacingOccurrences(of: ".\(url.pathExtension)", with: ".jpg")
                        : filename,
                    mimeType: wasCompressed && mimeType.hasPrefix("image/")
                        ? "image/jpeg"
                        : mimeType,
                    thumbnail: thumbnail
                )
                attachments.append(attachment)
            } catch {
                print("[AttachmentProcessor] Failed to read file: \(error)")
            }
        }

        return ProcessingResult(
            attachments: attachments,
            skippedFiles: skippedFiles,
            slotLimitReached: slotLimitReached
        )
    }

    // MARK: - Image Compression

    func compressImage(_ image: UIImage) -> Data? {
        var targetImage = image
        let maxDim = Constants.Attachments.maxImageDimension

        // Resize if exceeds max dimension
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

        // Return if within limit
        if data.count <= Constants.Attachments.maxFileSizeBytes {
            return data
        }

        // Try more aggressive compression
        return targetImage.jpegData(compressionQuality: 0.5)
    }

    // MARK: - Alert Message Formatting

    func formatFileTooLargeMessage(filenames: [String]) -> String {
        let maxSizeMB = Constants.Attachments.maxFileSizeBytes / 1_048_576
        if filenames.count == 1 {
            return "\(filenames[0]) is too large (max \(maxSizeMB)MB)"
        } else {
            return "\(filenames.count) files skipped - exceed \(maxSizeMB)MB limit"
        }
    }

    func formatSlotLimitMessage(added: Int) -> String {
        return "Only \(added) file(s) added. Maximum \(Constants.Attachments.maxTotalAttachments) attachments allowed."
    }

    // MARK: - MIME Type Detection

    func mimeTypeForURL(_ url: URL) -> String {
        let pathExtension = url.pathExtension.lowercased()

        let mimeTypes: [String: String] = [
            "pdf": "application/pdf",
            "txt": "text/plain",
            "rtf": "application/rtf",
            "html": "text/html",
            "htm": "text/html",
            "json": "application/json",
            "xml": "application/xml",
            "csv": "text/csv",
            "doc": "application/msword",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "xls": "application/vnd.ms-excel",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "ppt": "application/vnd.ms-powerpoint",
            "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "gif": "image/gif",
            "heic": "image/heic",
            "webp": "image/webp",
            "mp4": "video/mp4",
            "mov": "video/quicktime",
            "mp3": "audio/mpeg",
            "wav": "audio/wav",
            "m4a": "audio/mp4"
        ]

        return mimeTypes[pathExtension] ?? "application/octet-stream"
    }
}
