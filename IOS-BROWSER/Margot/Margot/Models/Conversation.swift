import Foundation

struct Conversation: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let userId: String?  // Optional - not returned in list endpoint
    let title: String?
    let createdAt: Date
    let updatedAt: Date  // Maps to last_message_at from backend
    let messageCount: Int
    let isPinned: Bool
    let conversationType: String

    enum CodingKeys: String, CodingKey {
        case id
        case userId = "user_id"
        case title
        case createdAt = "created_at"
        case updatedAt = "last_message_at"  // Backend uses last_message_at
        case messageCount = "message_count"
        case isPinned = "is_pinned"
        case conversationType = "conversation_type"
    }
}

struct ConversationListResponse: Codable, Sendable {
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
