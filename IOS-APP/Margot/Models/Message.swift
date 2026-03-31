import Foundation

enum MessageRole: String, Codable, Sendable {
    case user
    case assistant
    case system
}

struct Message: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let role: MessageRole
    let content: String
    let createdAt: Date?
    let toolCalls: [ToolCall]?
    let metadata: MessageMetadata?

    enum CodingKeys: String, CodingKey {
        case id, role, content, metadata
        case createdAt = "created_at"
        case timestamp  // Backend uses "timestamp" instead of "created_at"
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

    // Custom decoder to handle backend response format
    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)

        // Backend doesn't return id, generate one
        self.id = (try? container.decode(String.self, forKey: .id)) ?? UUID().uuidString

        self.role = try container.decode(MessageRole.self, forKey: .role)
        self.content = try container.decode(String.self, forKey: .content)

        // Try "timestamp" first (backend format), then "created_at"
        if let timestamp = try? container.decode(Date.self, forKey: .timestamp) {
            self.createdAt = timestamp
        } else {
            self.createdAt = try? container.decode(Date.self, forKey: .createdAt)
        }

        self.toolCalls = try? container.decode([ToolCall].self, forKey: .toolCalls)
        self.metadata = try? container.decode(MessageMetadata.self, forKey: .metadata)
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(id, forKey: .id)
        try container.encode(role, forKey: .role)
        try container.encode(content, forKey: .content)
        try container.encodeIfPresent(createdAt, forKey: .createdAt)
        try container.encodeIfPresent(toolCalls, forKey: .toolCalls)
        try container.encodeIfPresent(metadata, forKey: .metadata)
    }
}

extension Message {
    var isUser: Bool { role == .user }
    var isAssistant: Bool { role == .assistant }
    var isInterrupted: Bool { metadata?.streamInterrupted == true }
    var modelId: String? { metadata?.model }

    /// Whether this completed message has trace-worthy content to show
    /// above the text bubble (reasoning or tool calls).
    /// Prefers parts (CONV-001) with trace fallback for historical messages.
    var hasTraceContent: Bool {
        if let parts = metadata?.parts {
            return parts.contains(where: \.isTraceWorthy)
        }
        if let trace = metadata?.trace {
            return trace.toolCallCount > 0 || trace.hasReasoning
        }
        return false
    }

    /// Ordered display items for the trace summary above the message.
    /// Prefers parts (CONV-001) with trace fallback for historical messages.
    var traceDisplayItems: [DisplayTraceItem] {
        if let parts = metadata?.parts {
            return displayItemsFromParts(parts)
        }
        return metadata?.trace?.displayItems ?? []
    }

    /// Check if message has images (from search or generation)
    var hasImages: Bool {
        metadata?.images?.isEmpty == false || metadata?.searchImages?.isEmpty == false
    }

    /// All images associated with this message (capped at 4)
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
        return Array(images.prefix(4))
    }
}

struct MessageMetadata: Codable, Equatable, Sendable {
    let images: [ImageAttachment]?
    let searchImages: [SearchImage]?
    let video: VideoAttachment?
    let files: [FileAttachment]?
    let streamInterrupted: Bool?
    let streamInterruptionReason: String?
    let trace: MessageTrace?
    let parts: [AssistantPart]?   // CONV-001: persisted rendering timeline
    let model: String?

    enum CodingKeys: String, CodingKey {
        case images, video, files, trace, parts, model
        case streamInterrupted
        case streamInterruptionReason
        // Backend may send as "searchImages" (camelCase) or "search_images" (snake_case)
        case searchImagesSnake = "search_images"
        case searchImagesCamel = "searchImages"
    }

    init(
        images: [ImageAttachment]? = nil,
        searchImages: [SearchImage]? = nil,
        video: VideoAttachment? = nil,
        files: [FileAttachment]? = nil,
        streamInterrupted: Bool? = nil,
        streamInterruptionReason: String? = nil,
        trace: MessageTrace? = nil,
        parts: [AssistantPart]? = nil,
        model: String? = nil
    ) {
        self.images = images
        self.searchImages = searchImages
        self.video = video
        self.files = files
        self.streamInterrupted = streamInterrupted
        self.streamInterruptionReason = streamInterruptionReason
        self.trace = trace
        self.parts = parts
        self.model = model
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)
        images = try container.decodeIfPresent([ImageAttachment].self, forKey: .images)
        video = try container.decodeIfPresent(VideoAttachment.self, forKey: .video)
        files = try container.decodeIfPresent([FileAttachment].self, forKey: .files)
        streamInterrupted = try container.decodeIfPresent(Bool.self, forKey: .streamInterrupted)
        streamInterruptionReason = try container.decodeIfPresent(String.self, forKey: .streamInterruptionReason)
        trace = try container.decodeIfPresent(MessageTrace.self, forKey: .trace)
        parts = try container.decodeIfPresent([AssistantPart].self, forKey: .parts)
        model = try container.decodeIfPresent(String.self, forKey: .model)

        // Try camelCase first (what backend saves), then snake_case
        if let camel = try container.decodeIfPresent([SearchImage].self, forKey: .searchImagesCamel) {
            searchImages = camel
        } else {
            searchImages = try container.decodeIfPresent([SearchImage].self, forKey: .searchImagesSnake)
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: CodingKeys.self)
        try container.encodeIfPresent(images, forKey: .images)
        try container.encodeIfPresent(searchImages, forKey: .searchImagesCamel)
        try container.encodeIfPresent(video, forKey: .video)
        try container.encodeIfPresent(files, forKey: .files)
        try container.encodeIfPresent(streamInterrupted, forKey: .streamInterrupted)
        try container.encodeIfPresent(streamInterruptionReason, forKey: .streamInterruptionReason)
        try container.encodeIfPresent(trace, forKey: .trace)
        try container.encodeIfPresent(parts, forKey: .parts)
        try container.encodeIfPresent(model, forKey: .model)
    }
}
