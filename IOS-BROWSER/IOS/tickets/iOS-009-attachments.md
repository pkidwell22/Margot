# iOS-009: File Attachments & Media Upload (Phase 2)

## Overview
Add file upload capability and richer media display for images/videos in messages.

## Priority
🟢 **Phase 2** - Enhances functionality after core MVP

## Estimated Effort
~3 hours

## Dependencies
- iOS-001 through iOS-008 (Core MVP complete)

---

## Scope

This ticket covers:
1. File picker integration (photos, files)
2. Upload to backend `/api/files/upload`
3. Attachment preview before send
4. Enhanced image/video display in messages
5. Image gallery viewer (tap to expand)

---

## Backend Reference

**Endpoint:** `POST /api/files/upload`

**Request:**
- Multipart form data
- `file`: The uploaded file
- `user_id`: User identifier
- `conversation_id`: Optional conversation context

**Response:**
```json
{
  "id": "uuid",
  "filename": "document.pdf",
  "original_filename": "My Document.pdf",
  "mime_type": "application/pdf",
  "file_size_bytes": 102400,
  "text_content": "Extracted text...",
  "preview_text": "First 500 chars...",
  "metadata": {},
  "processing_status": "completed",
  "created_at": "2025-01-27T10:00:00Z"
}
```

**Supported Types:**
- Text: .txt, .md, .json, .csv
- Code: .py, .js, .ts, .tsx, .jsx
- Documents: .pdf
- Images: .png, .jpg, .jpeg, .gif, .webp
- Archives: .zip

---

## Requirements

### 1. Models/FileUpload.swift
```swift
struct FileUploadRequest {
    let data: Data
    let filename: String
    let mimeType: String
    let userId: String
    let conversationId: String?
}

struct FileUploadResponse: Codable, Identifiable {
    let id: String
    let filename: String
    let originalFilename: String
    let mimeType: String
    let fileSizeBytes: Int
    let textContent: String?
    let previewText: String?
    let processingStatus: String
    let createdAt: Date
    
    enum CodingKeys: String, CodingKey {
        case id, filename, metadata
        case originalFilename = "original_filename"
        case mimeType = "mime_type"
        case fileSizeBytes = "file_size_bytes"
        case textContent = "text_content"
        case previewText = "preview_text"
        case processingStatus = "processing_status"
        case createdAt = "created_at"
    }
}
```

### 2. Services/FileUploadService.swift
```swift
@MainActor
final class FileUploadService {
    static let shared = FileUploadService()
    
    private var baseURL: URL {
        let urlString = UserDefaults.standard.string(forKey: "serverBaseURL") 
            ?? Constants.API.defaultBaseURL
        return URL(string: urlString)!
    }
    
    func upload(_ request: FileUploadRequest) async throws -> FileUploadResponse {
        let url = baseURL.appendingPathComponent(Constants.API.filesEndpoint).appendingPathComponent("upload")
        
        var urlRequest = URLRequest(url: url)
        urlRequest.httpMethod = "POST"
        
        let boundary = UUID().uuidString
        urlRequest.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        
        var body = Data()
        
        // Add file data
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(request.filename)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: \(request.mimeType)\r\n\r\n".data(using: .utf8)!)
        body.append(request.data)
        body.append("\r\n".data(using: .utf8)!)
        
        // Add user_id
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"user_id\"\r\n\r\n".data(using: .utf8)!)
        body.append(request.userId.data(using: .utf8)!)
        body.append("\r\n".data(using: .utf8)!)
        
        // Add conversation_id if present
        if let convId = request.conversationId {
            body.append("--\(boundary)\r\n".data(using: .utf8)!)
            body.append("Content-Disposition: form-data; name=\"conversation_id\"\r\n\r\n".data(using: .utf8)!)
            body.append(convId.data(using: .utf8)!)
            body.append("\r\n".data(using: .utf8)!)
        }
        
        body.append("--\(boundary)--\r\n".data(using: .utf8)!)
        urlRequest.httpBody = body
        
        let (data, response) = try await URLSession.shared.data(for: urlRequest)
        
        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw FileUploadError.uploadFailed
        }
        
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return try decoder.decode(FileUploadResponse.self, from: data)
    }
}

enum FileUploadError: LocalizedError {
    case uploadFailed
    case fileTooLarge
    case unsupportedType
    
    var errorDescription: String? {
        switch self {
        case .uploadFailed: return "Failed to upload file"
        case .fileTooLarge: return "File is too large"
        case .unsupportedType: return "File type not supported"
        }
    }
}
```

### 3. Views/AttachmentButton.swift
```swift
struct AttachmentButton: View {
    @Binding var pendingAttachments: [PendingAttachment]
    @State private var showingPicker = false
    @State private var showingPhotos = false
    
    var body: some View {
        Menu {
            Button(action: { showingPhotos = true }) {
                Label("Photo Library", systemImage: "photo.on.rectangle")
            }
            Button(action: { showingPicker = true }) {
                Label("Choose File", systemImage: "doc")
            }
        } label: {
            Image(systemName: "plus.circle.fill")
                .font(.system(size: 24))
                .foregroundStyle(.brandGreen)
        }
        .photosPicker(isPresented: $showingPhotos, selection: /* ... */)
        .fileImporter(isPresented: $showingPicker, /* ... */)
    }
}

struct PendingAttachment: Identifiable {
    let id = UUID()
    let data: Data
    let filename: String
    let mimeType: String
    let thumbnail: UIImage?
}
```

### 4. Views/AttachmentPreview.swift
```swift
struct AttachmentPreviewBar: View {
    let attachments: [PendingAttachment]
    let onRemove: (PendingAttachment) -> Void
    
    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(attachments) { attachment in
                    AttachmentChip(attachment: attachment, onRemove: { onRemove(attachment) })
                }
            }
            .padding(.horizontal)
        }
        .frame(height: 60)
    }
}

struct AttachmentChip: View {
    let attachment: PendingAttachment
    let onRemove: () -> Void
    
    var body: some View {
        HStack(spacing: 4) {
            if let thumb = attachment.thumbnail {
                Image(uiImage: thumb)
                    .resizable()
                    .frame(width: 40, height: 40)
                    .clipShape(RoundedRectangle(cornerRadius: 6))
            } else {
                Image(systemName: iconForMimeType(attachment.mimeType))
                    .frame(width: 40, height: 40)
            }
            
            Text(attachment.filename)
                .font(.caption)
                .lineLimit(1)
            
            Button(action: onRemove) {
                Image(systemName: "xmark.circle.fill")
                    .foregroundStyle(.secondary)
            }
        }
        .padding(8)
        .background(Color.white.opacity(0.1))
        .clipShape(RoundedRectangle(cornerRadius: 8))
    }
}
```

### 5. Views/ImageGalleryView.swift
```swift
struct ImageGalleryView: View {
    let images: [ImageAttachment]
    @State private var selectedIndex: Int
    @Environment(\.dismiss) private var dismiss
    
    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            
            TabView(selection: $selectedIndex) {
                ForEach(Array(images.enumerated()), id: \.offset) { index, image in
                    AsyncImage(url: URL(string: image.url)) { phase in
                        switch phase {
                        case .success(let img):
                            img
                                .resizable()
                                .aspectRatio(contentMode: .fit)
                        default:
                            ProgressView()
                        }
                    }
                    .tag(index)
                }
            }
            .tabViewStyle(.page)
            
            // Close button
            VStack {
                HStack {
                    Spacer()
                    Button(action: { dismiss() }) {
                        Image(systemName: "xmark.circle.fill")
                            .font(.title)
                            .foregroundStyle(.white)
                    }
                    .padding()
                }
                Spacer()
            }
        }
    }
}
```

---

## Integration Points

### Update ChatInputBar
- Add attachment button
- Show pending attachments bar
- Pass attachments to sendMessage

### Update ChatViewModel
- Accept attachments in sendMessage
- Upload files before sending message
- Include file IDs in chat request

### Update ChatRequest
- Add `attached_files: [String]` field for file IDs
- Add `attached_images: [String]` field for image URLs

---

## Acceptance Criteria
- [ ] Can select photos from library
- [ ] Can select files from Files app
- [ ] Pending attachments show as preview chips
- [ ] Can remove pending attachments
- [ ] Files upload to backend before message sends
- [ ] Upload progress indicator shown
- [ ] Images in messages can be tapped to view full-screen
- [ ] Gallery supports swipe between multiple images
- [ ] Error handling for upload failures

---

## Notes
- Max file size: Check backend config (typically 10MB)
- Images should be compressed before upload
- Consider caching downloaded images
