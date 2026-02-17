import Foundation

/// Represents a Server-Sent Event from the chat stream
enum SSEEvent: Equatable, Sendable {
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

struct UsageStats: Codable, Equatable, Sendable {
    let promptTokens: Int?
    let completionTokens: Int?

    enum CodingKeys: String, CodingKey {
        case promptTokens = "prompt_tokens"
        case completionTokens = "completion_tokens"
    }
}

/// Raw JSON structure for parsing SSE events
struct SSEEventRaw: Codable, Sendable {
    let type: String?  // Optional - backend may not include type field
    // Content
    let content: String?
    // Status
    let status: String?
    let detail: String?
    let timestamp: String?
    // Images
    let images: [ImageAttachment]?
    // Search images - backend may send as "searchImages" (camelCase) or "search_images" (snake_case)
    private let searchImagesSnake: [SearchImage]?
    private let searchImagesCamel: [SearchImage]?
    var searchImages: [SearchImage]? {
        searchImagesCamel ?? searchImagesSnake
    }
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
        case searchImagesSnake = "search_images"
        case searchImagesCamel = "searchImages"
        case conversationId = "conversation_id"
    }

    func toEvent() -> SSEEvent {
        // Infer type from fields if not provided
        let eventType = type ?? inferType()

        switch eventType {
        case "content":
            return .content(content ?? "")

        case "status":
            return .status(status: status ?? "unknown", detail: detail)

        case "search_images", "searchImages":
            return .searchImages(searchImages ?? [])

        case "images":
            return .images(images ?? [])

        case "video":
            if let video = video {
                return .video(video)
            }
            return .unknown(type: eventType, data: "missing video data")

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
            return .unknown(type: eventType, data: content ?? "")
        }
    }

    /// Infer event type from present fields when type is missing
    private func inferType() -> String {
        if content != nil { return "content" }
        if status != nil { return "status" }
        if images != nil { return "images" }
        if searchImages != nil { return "search_images" }
        if video != nil { return "video" }
        if title != nil && conversationId != nil { return "title_update" }
        if error != nil || message != nil { return "error" }
        if usage != nil { return "done" }
        return "unknown"
    }
}
