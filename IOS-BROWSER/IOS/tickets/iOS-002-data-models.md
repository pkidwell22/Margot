# iOS-002: Data Models

## Overview
Define all Codable structs that mirror the backend API, including the complete SSE event schema and attachment models.

## Priority
🔴 **Critical** - Required before networking layer

## Estimated Effort
~45 minutes

## Dependencies
- iOS-001 (Project Setup)

---

## Requirements

### 1. Models/Message.swift
```swift
import Foundation

enum MessageRole: String, Codable {
    case user
    case assistant
    case system
}

struct Message: Codable, Identifiable, Equatable {
    let id: String
    let role: MessageRole
    let content: String
    let createdAt: Date?
    let toolCalls: [ToolCall]?
    let metadata: MessageMetadata?
    
    enum CodingKeys: String, CodingKey {
        case id, role, content, metadata
        case createdAt = "created_at"
        case toolCalls = "tool_calls"
    }
    
    // Convenience initializer for creating user messages
    init(
        id: String = UUID().uuidString,
        role: MessageRole,
        content: String,
        createdAt: Date? = nil,
        toolCalls: [ToolCall]? = nil,
        metadata: MessageMetadata? = nil
    ) {
        self.id = id
        self.role = role
        self.content = content
        self.createdAt = createdAt
        self.toolCalls = toolCalls
        self.metadata = metadata
    }
}

extension Message {
    var isUser: Bool { role == .user }
    var isAssistant: Bool { role == .assistant }
    
    /// Check if message has images (from search or generation)
    var hasImages: Bool {
        metadata?.images?.isEmpty == false || metadata?.searchImages?.isEmpty == false
    }
    
    /// All images associated with this message
    var allImages: [ImageAttachment] {
        var images: [ImageAttachment] = []
        if let msgImages = metadata?.images {
            images.append(contentsOf: msgImages)
        }
        if let searchImages = metadata?.searchImages {
            images.append(contentsOf: searchImages.map { 
                ImageAttachment(url: $0.url, thumbnailUrl: $0.thumbnailUrl, title: $0.title)
            })
        }
        return images
    }
}

struct MessageMetadata: Codable, Equatable {
    let images: [ImageAttachment]?
    let searchImages: [SearchImage]?
    let video: VideoAttachment?
    let files: [FileAttachment]?
}
```

### 2. Models/Attachments.swift
```swift
import Foundation

/// Image attachment (generated or uploaded)
struct ImageAttachment: Codable, Identifiable, Equatable {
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
    
    init(url: String, thumbnailUrl: String? = nil, title: String? = nil, width: Int? = nil, height: Int? = nil, costEstimate: Double? = nil) {
        self.url = url
        self.thumbnailUrl = thumbnailUrl
        self.title = title
        self.width = width
        self.height = height
        self.costEstimate = costEstimate
    }
}

/// Search result image
struct SearchImage: Codable, Equatable {
    let url: String
    let thumbnailUrl: String?
    let title: String?
    let source: String?
    
    enum CodingKeys: String, CodingKey {
        case url, title, source
        case thumbnailUrl = "thumbnail_url"
    }
}

/// Video attachment (generated)
struct VideoAttachment: Codable, Equatable {
    let url: String
    let thumbnailUrl: String?
    let duration: Int?
    let resolution: String?
    let costEstimate: Double?
    
    enum CodingKeys: String, CodingKey {
        case url, duration, resolution
        case thumbnailUrl = "thumbnail_url"
        case costEstimate = "cost_estimate"
    }
}

/// File attachment (uploaded)
struct FileAttachment: Codable, Identifiable, Equatable {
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
```

### 3. Models/ToolCall.swift
```swift
import Foundation

struct ToolCall: Codable, Identifiable, Equatable {
    let id: String
    let type: String
    let function: ToolFunction
}

struct ToolFunction: Codable, Equatable {
    let name: String
    let arguments: String
}

/// For displaying tool/status during streaming
struct ToolStatus: Equatable {
    let tool: String
    let status: ToolStatusType
    let detail: String?
    let timestamp: Date
    
    enum ToolStatusType: String {
        case running
        case completed
        case failed
        // Status event types from backend
        case searching
        case processing
        case thinking
        case generating
    }
    
    /// Human-readable status text
    var displayText: String {
        if let detail = detail, !detail.isEmpty {
            return detail
        }
        
        switch status {
        case .running:
            return "Running \(humanizedToolName)..."
        case .completed:
            return "\(humanizedToolName) complete"
        case .failed:
            return "\(humanizedToolName) failed"
        case .searching:
            return "Searching..."
        case .processing:
            return "Processing..."
        case .thinking:
            return "Thinking..."
        case .generating:
            return "Writing response..."
        }
    }
    
    private var humanizedToolName: String {
        tool.replacingOccurrences(of: "_", with: " ")
            .capitalized
    }
}
```

### 4. Models/Conversation.swift
```swift
import Foundation

struct Conversation: Codable, Identifiable, Equatable {
    let id: String
    let userId: String
    let title: String?
    let createdAt: Date
    let updatedAt: Date
    let messageCount: Int
    let isPinned: Bool
    let conversationType: String
    
    enum CodingKeys: String, CodingKey {
        case id
        case userId = "user_id"
        case title
        case createdAt = "created_at"
        case updatedAt = "updated_at"
        case messageCount = "message_count"
        case isPinned = "is_pinned"
        case conversationType = "conversation_type"
    }
}

struct ConversationListResponse: Codable {
    let conversations: [Conversation]
    let total: Int
    let page: Int
    let limit: Int
    let hasMore: Bool
    
    enum CodingKeys: String, CodingKey {
        case conversations, total, page, limit
        case hasMore = "has_more"
    }
}
```

### 5. Models/ChatRequest.swift
```swift
import Foundation

struct ChatRequest: Codable {
    let messages: [ChatMessage]
    var model: String? = nil
    var temperature: Double = 0.3
    var maxTokens: Int = 4096
    var stream: Bool = true
    var userId: String? = nil
    var conversationId: String? = nil
    var enableMemory: Bool = true
    var enableReasoning: Bool = false
    // Research modes
    var useLightResearch: Bool = false
    var useDeepResearchV2: Bool = false
    
    enum CodingKeys: String, CodingKey {
        case messages, model, temperature, stream
        case maxTokens = "max_tokens"
        case userId = "user_id"
        case conversationId = "conversation_id"
        case enableMemory = "enable_memory"
        case enableReasoning = "enable_reasoning"
        case useLightResearch = "use_light_research"
        case useDeepResearchV2 = "use_deep_research_v2"
    }
}

/// Simplified message for requests (doesn't need all fields)
struct ChatMessage: Codable {
    let role: String
    let content: String
}
```

### 6. Models/SSEEvent.swift
```swift
import Foundation

/// Represents a Server-Sent Event from the chat stream
enum SSEEvent: Equatable {
    // Content streaming
    case content(String)
    
    // Status updates (type: "status")
    case status(status: String, detail: String?)
    
    // Search images from web search
    case searchImages([SearchImage])
    
    // Generated images (Nano Banana)
    case images([ImageAttachment])
    
    // Generated video (Veo)
    case video(VideoAttachment)
    
    // Conversation title generated
    case titleUpdate(conversationId: String, title: String)
    
    // Stream complete
    case done(usage: UsageStats?)
    
    // Error occurred
    case error(message: String)
    
    // Keep-alive (ignore in UI)
    case keepalive
    
    // Unknown event type (log but don't crash)
    case unknown(type: String, data: String)
}

struct UsageStats: Codable, Equatable {
    let promptTokens: Int?
    let completionTokens: Int?
    
    enum CodingKeys: String, CodingKey {
        case promptTokens = "prompt_tokens"
        case completionTokens = "completion_tokens"
    }
}

/// Raw JSON structure for parsing SSE events
struct SSEEventRaw: Codable {
    let type: String
    // Content
    let content: String?
    // Status
    let status: String?
    let detail: String?
    let timestamp: String?
    // Images
    let images: [ImageAttachment]?
    let searchImages: [SearchImage]?
    // Video
    let video: VideoAttachment?
    // Title update
    let conversationId: String?
    let title: String?
    // Done
    let usage: UsageStats?
    // Error
    let message: String?
    let error: String?
    
    enum CodingKeys: String, CodingKey {
        case type, content, status, detail, timestamp
        case images, video, title, usage, message, error
        case searchImages = "search_images"
        case conversationId = "conversation_id"
    }
    
    func toEvent() -> SSEEvent {
        switch type {
        case "content":
            return .content(content ?? "")
            
        case "status":
            return .status(status: status ?? "unknown", detail: detail)
            
        case "search_images":
            return .searchImages(searchImages ?? [])
            
        case "images":
            return .images(images ?? [])
            
        case "video":
            if let video = video {
                return .video(video)
            }
            return .unknown(type: type, data: "missing video data")
            
        case "title_update":
            return .titleUpdate(
                conversationId: conversationId ?? "",
                title: title ?? ""
            )
            
        case "done":
            return .done(usage: usage)
            
        case "error":
            return .error(message: message ?? error ?? "Unknown error")
            
        case "keepalive":
            return .keepalive
            
        default:
            return .unknown(type: type, data: content ?? "")
        }
    }
}
```

### 7. Models/StreamingState.swift
```swift
import Foundation

/// Represents the current state of a streaming response
struct StreamingState: Equatable {
    var content: String = ""
    var currentStatus: ToolStatus? = nil
    var images: [ImageAttachment] = []
    var searchImages: [SearchImage] = []
    var video: VideoAttachment? = nil
    var isComplete: Bool = false
    var error: String? = nil
    
    mutating func appendContent(_ text: String) {
        content += text
    }
    
    mutating func setStatus(_ status: String, detail: String?) {
        let statusType: ToolStatus.ToolStatusType
        switch status {
        case "searching": statusType = .searching
        case "processing": statusType = .processing
        case "thinking": statusType = .thinking
        case "generating": statusType = .generating
        default: statusType = .running
        }
        
        currentStatus = ToolStatus(
            tool: status,
            status: statusType,
            detail: detail,
            timestamp: Date()
        )
    }
    
    mutating func clearStatus() {
        currentStatus = nil
    }
    
    mutating func addImages(_ newImages: [ImageAttachment]) {
        images.append(contentsOf: newImages)
    }
    
    mutating func addSearchImages(_ newImages: [SearchImage]) {
        searchImages.append(contentsOf: newImages)
    }
    
    mutating func setVideo(_ newVideo: VideoAttachment) {
        video = newVideo
    }
    
    mutating func complete() {
        isComplete = true
        currentStatus = nil
    }
    
    mutating func fail(with message: String) {
        error = message
        isComplete = true
        currentStatus = nil
    }
}
```

---

## Acceptance Criteria
- [ ] All models compile without errors
- [ ] Models correctly decode sample JSON from backend
- [ ] Equatable conformance works for SwiftUI diffing
- [ ] Date decoding handles ISO8601 format
- [ ] SSEEvent enum covers all backend event types including `status`
- [ ] Attachment models support images, videos, and files
- [ ] StreamingState tracks all streaming content types

---

## Testing Notes
Sample JSON payloads for testing:

```json
// SSE status event (NEW - was missing before)
{"type": "status", "status": "searching", "detail": "Searching the web...", "timestamp": "2025-01-27T10:30:00Z"}

// SSE content event
{"type": "content", "content": "Hello"}

// SSE search_images event
{"type": "search_images", "search_images": [{"url": "https://...", "title": "Result", "thumbnail_url": "https://..."}]}

// SSE images event (Nano Banana)
{"type": "images", "images": [{"url": "https://...", "cost_estimate": 0.04}]}

// SSE done event
{"type": "done", "usage": {"prompt_tokens": 150, "completion_tokens": 45}}

// Conversation
{
  "id": "uuid-here",
  "user_id": "default",
  "title": "Test Conversation",
  "created_at": "2025-01-15T10:30:00Z",
  "updated_at": "2025-01-15T10:35:00Z",
  "message_count": 5,
  "is_pinned": false,
  "conversation_type": "main"
}
```
