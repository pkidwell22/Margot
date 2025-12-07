import Foundation

// MARK: - Backend Search Response (for future API integration)

struct ConversationSearchResponse: Codable {
    let results: [ConversationSearchResult]
    let total: Int
    let query: String
}

struct ConversationSearchResult: Identifiable, Codable {
    let conversation: Conversation
    let matches: [MessageMatch]
    let matchCount: Int

    var id: String { conversation.id }

    enum CodingKeys: String, CodingKey {
        case conversation
        case matches
        case matchCount = "match_count"
    }
}

struct MessageMatch: Identifiable, Codable {
    let messageId: String
    let contentSnippet: String
    let matchPosition: Int
    let role: String

    var id: String { messageId }

    enum CodingKeys: String, CodingKey {
        case messageId = "message_id"
        case contentSnippet = "content_snippet"
        case matchPosition = "match_position"
        case role
    }
}

// MARK: - Local Search Result (for client-side filtering)

struct LocalSearchResult: Identifiable {
    let conversation: Conversation
    let matchType: MatchType
    let matchedText: String

    var id: String { conversation.id }

    enum MatchType {
        case title
        case preview
        case both
    }
}
