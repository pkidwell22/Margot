import SwiftUI
import PhotosUI
import UniformTypeIdentifiers

struct AttachmentButton: View {
    @Binding var pendingAttachments: [PendingAttachment]

    @State private var showPhotoPicker = false
    @State private var showDocumentPicker = false
    @State private var selectedPhotoItems: [PhotosPickerItem] = []
    @State private var showAlert = false
    @State private var alertMessage = ""

    private var remainingSlots: Int {
        Constants.Attachments.maxTotalAttachments - pendingAttachments.count
    }

    private var canAddMore: Bool {
        remainingSlots > 0
    }

    var body: some View {
        Menu {
            Button(action: { showPhotoPicker = true }) {
                Label("Photo Library", systemImage: "photo.on.rectangle")
            }
            .disabled(!canAddMore)

            Button(action: { showDocumentPicker = true }) {
                Label("Choose File", systemImage: "doc")
            }
            .disabled(!canAddMore)
        } label: {
            Image(systemName: "plus.circle.fill")
                .font(.system(size: 24))
                .foregroundStyle(canAddMore ? .brandGreen : .gray)
        }
        .disabled(!canAddMore)
        .menuActionDismissBehavior(.enabled)
        .photosPicker(
            isPresented: $showPhotoPicker,
            selection: $selectedPhotoItems,
            maxSelectionCount: min(5, remainingSlots),
            matching: .any(of: [.images, .videos])
        )
        .onChange(of: selectedPhotoItems) { _, newItems in
            Task {
                await processSelectedPhotos(newItems)
                selectedPhotoItems = []
            }
        }
        .fileImporter(
            isPresented: $showDocumentPicker,
            allowedContentTypes: supportedContentTypes,
            allowsMultipleSelection: true
        ) { result in
            handleFileImportResult(result)
        }
        .alert("Attachment Limit", isPresented: $showAlert) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(alertMessage)
        }
        .accessibilityLabel("Add attachment")
        .accessibilityHint(canAddMore ? "Opens menu to choose photos or files" : "Attachment limit reached")
    }

    private var supportedContentTypes: [UTType] {
        [
            .pdf,
            .plainText,
            .rtf,
            .html,
            .json,
            .xml,
            .spreadsheet,
            .presentation,
            .image,
            .movie,
            .audio,
            .data
        ]
    }

    @MainActor
    private func processSelectedPhotos(_ items: [PhotosPickerItem]) async {
        let itemsToProcess = Array(items.prefix(remainingSlots))
        var skippedFiles: [String] = []

        for item in itemsToProcess {
            if let data = try? await item.loadTransferable(type: Data.self) {
                let mimeType: String
                let filename: String
                var thumbnail: UIImage?
                var finalData = data

                if item.supportedContentTypes.contains(.png) {
                    mimeType = "image/png"
                    filename = "image_\(UUID().uuidString.prefix(8)).png"
                    thumbnail = UIImage(data: data)
                } else if item.supportedContentTypes.contains(.jpeg) {
                    mimeType = "image/jpeg"
                    filename = "image_\(UUID().uuidString.prefix(8)).jpg"
                    thumbnail = UIImage(data: data)
                } else if item.supportedContentTypes.contains(.heic) {
                    mimeType = "image/heic"
                    filename = "image_\(UUID().uuidString.prefix(8)).heic"
                    thumbnail = UIImage(data: data)
                } else if item.supportedContentTypes.contains(.movie) || item.supportedContentTypes.contains(.quickTimeMovie) {
                    mimeType = "video/quicktime"
                    filename = "video_\(UUID().uuidString.prefix(8)).mov"
                    thumbnail = nil
                } else if item.supportedContentTypes.contains(.mpeg4Movie) {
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
                pendingAttachments.append(attachment)
            }
        }

        if !skippedFiles.isEmpty {
            showFileTooLargeAlert(filenames: skippedFiles)
        }
    }

    private func compressImage(_ image: UIImage) -> Data? {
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

    private func handleFileImportResult(_ result: Result<[URL], Error>) {
        switch result {
        case .success(let urls):
            let urlsToProcess = Array(urls.prefix(remainingSlots))
            var skippedFiles: [String] = []

            for url in urlsToProcess {
                guard url.startAccessingSecurityScopedResource() else { continue }
                defer { url.stopAccessingSecurityScopedResource() }

                let filename = url.lastPathComponent

                // Check file size before reading into memory
                do {
                    let attributes = try FileManager.default.attributesOfItem(atPath: url.path)
                    if let fileSize = attributes[.size] as? Int,
                       fileSize > Constants.Attachments.maxFileSizeBytes {
                        skippedFiles.append(filename)
                        continue
                    }
                } catch {
                    print("[AttachmentButton] Failed to get file attributes: \(error)")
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

                    let attachment = PendingAttachment(
                        data: finalData,
                        filename: mimeType.hasPrefix("image/") && data.count > Constants.Attachments.maxFileSizeBytes
                            ? filename.replacingOccurrences(of: ".\(url.pathExtension)", with: ".jpg")
                            : filename,
                        mimeType: mimeType.hasPrefix("image/") && data.count > Constants.Attachments.maxFileSizeBytes
                            ? "image/jpeg"
                            : mimeType,
                        thumbnail: thumbnail
                    )
                    pendingAttachments.append(attachment)
                } catch {
                    print("[AttachmentButton] Failed to read file: \(error)")
                }
            }

            if !skippedFiles.isEmpty {
                showFileTooLargeAlert(filenames: skippedFiles)
            }

            // Alert if some files were skipped due to limit
            let skippedCount = urls.count - urlsToProcess.count
            if skippedCount > 0 {
                alertMessage = "Only \(urlsToProcess.count) file(s) added. Maximum \(Constants.Attachments.maxTotalAttachments) attachments allowed."
                showAlert = true
            }

        case .failure(let error):
            print("[AttachmentButton] File import failed: \(error)")
        }
    }

    private func showFileTooLargeAlert(filenames: [String]) {
        let maxSizeMB = Constants.Attachments.maxFileSizeBytes / 1_048_576
        if filenames.count == 1 {
            alertMessage = "\(filenames[0]) is too large (max \(maxSizeMB)MB)"
        } else {
            alertMessage = "\(filenames.count) files skipped - exceed \(maxSizeMB)MB limit"
        }
        showAlert = true
    }

    private func mimeTypeForURL(_ url: URL) -> String {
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

#Preview {
    HStack {
        AttachmentButton(pendingAttachments: .constant([]))
        Spacer()
    }
    .padding()
    .background(Color.black)
}
