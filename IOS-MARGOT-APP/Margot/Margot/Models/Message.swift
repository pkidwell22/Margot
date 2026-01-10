import Foundation

struct Message: Identifiable, Codable, Equatable {
    let id: UUID
    let role: MessageRole
    var content: String
    let timestamp: Date
    var isStreaming: Bool
    var toolStatus: String?
    var images: [ImageAttachment]?
    var videos: [VideoAttachment]?
    var toolCalls: [ToolCall]?

    init(
        id: UUID = UUID(),
        role: MessageRole,
        content: String,
        timestamp: Date = Date(),
        isStreaming: Bool = false,
        toolStatus: String? = nil,
        images: [ImageAttachment]? = nil,
        videos: [VideoAttachment]? = nil,
        toolCalls: [ToolCall]? = nil
    ) {
        self.id = id
        self.role = role
        self.content = content
        self.timestamp = timestamp
        self.isStreaming = isStreaming
        self.toolStatus = toolStatus
        self.images = images
        self.videos = videos
        self.toolCalls = toolCalls
    }
}

enum MessageRole: String, Codable {
    case user
    case assistant
    case system
    case tool
}
