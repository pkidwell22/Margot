import Foundation

struct Conversation: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let userId: String?  // Optional - not returned in list endpoint
    let title: String?
    let previewText: String?
    let createdAt: Date
    let updatedAt: Date  // Maps to last_message_at from backend
    let messageCount: Int
    let isPinned: Bool
    let pinOrder: Int?
    let conversationType: String
    let metadata: ConversationMetadata?

    enum CodingKeys: String, CodingKey {
        case id
        case userId = "user_id"
        case title
        case previewText = "preview_text"
        case createdAt = "created_at"
        case updatedAt = "last_message_at"  // Backend uses last_message_at
        case messageCount = "message_count"
        case isPinned = "is_pinned"
        case pinOrder = "pin_order"
        case conversationType = "conversation_type"
        case metadata
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.container(keyedBy: CodingKeys.self)

        id = try container.decode(String.self, forKey: .id)
        userId = try container.decodeIfPresent(String.self, forKey: .userId)
        title = try container.decodeIfPresent(String.self, forKey: .title)
        previewText = try container.decodeIfPresent(String.self, forKey: .previewText)
        createdAt = try container.decode(Date.self, forKey: .createdAt)
        updatedAt = try container.decode(Date.self, forKey: .updatedAt)
        messageCount = try container.decode(Int.self, forKey: .messageCount)
        isPinned = try container.decode(Bool.self, forKey: .isPinned)
        pinOrder = try container.decodeIfPresent(Int.self, forKey: .pinOrder)
        conversationType = try container.decodeIfPresent(String.self, forKey: .conversationType) ?? "main"
        metadata = try container.decodeIfPresent(ConversationMetadata.self, forKey: .metadata)
    }
}

struct ConversationMetadata: Codable, Equatable, Sendable {
    let internetProvider: String?

    enum CodingKeys: String, CodingKey {
        case internetProvider = "internet_provider"
    }
}

struct ConversationListResponse: Codable, Sendable {
    let conversations: [Conversation]
    let total: Int
    let page: Int
    let limit: Int
    let hasMore: Bool
    let nextCursor: String?

    enum CodingKeys: String, CodingKey {
        case conversations, total, page, limit
        case hasMore = "has_more"
        case nextCursor = "next_cursor"
    }
}
