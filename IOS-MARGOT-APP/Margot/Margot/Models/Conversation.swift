import Foundation

struct Conversation: Identifiable, Codable, Equatable {
    let id: String
    var title: String?
    var previewText: String?
    var isPinned: Bool
    var lastMessageAt: Date?
    var messageCount: Int
    var createdAt: Date
    var conversationType: String?

    enum CodingKeys: String, CodingKey {
        case id
        case title
        case previewText = "preview_text"
        case isPinned = "is_pinned"
        case lastMessageAt = "last_message_at"
        case messageCount = "message_count"
        case createdAt = "created_at"
        case conversationType = "conversation_type"
    }

    init(
        id: String = UUID().uuidString,
        title: String? = nil,
        previewText: String? = nil,
        isPinned: Bool = false,
        lastMessageAt: Date? = nil,
        messageCount: Int = 0,
        createdAt: Date = Date(),
        conversationType: String? = "main"
    ) {
        self.id = id
        self.title = title
        self.previewText = previewText
        self.isPinned = isPinned
        self.lastMessageAt = lastMessageAt
        self.messageCount = messageCount
        self.createdAt = createdAt
        self.conversationType = conversationType
    }

    var displayTitle: String {
        if let title = title, !title.isEmpty {
            return title
        }
        return "New Conversation"
    }

    var relativeDate: String {
        let formatter = RelativeDateTimeFormatter()
        formatter.unitsStyle = .abbreviated
        return formatter.localizedString(for: lastMessageAt ?? createdAt, relativeTo: Date())
    }

    var formattedDate: String {
        let calendar = Calendar.current
        let date = lastMessageAt ?? createdAt

        if calendar.isDateInToday(date) {
            return "Today"
        } else if calendar.isDateInYesterday(date) {
            return "Yesterday"
        } else if calendar.isDate(date, equalTo: Date(), toGranularity: .weekOfYear) {
            let formatter = DateFormatter()
            formatter.dateFormat = "EEEE"
            return formatter.string(from: date)
        } else {
            let formatter = DateFormatter()
            formatter.dateFormat = "MMM d"
            return formatter.string(from: date)
        }
    }

    static func == (lhs: Conversation, rhs: Conversation) -> Bool {
        lhs.id == rhs.id
    }
}

struct ConversationsResponse: Codable {
    let conversations: [Conversation]
}

struct ConversationDetail: Codable {
    let conversation: Conversation
    let messages: [ConversationMessage]
}

struct ConversationMessage: Codable, Identifiable {
    let id: String
    let role: String
    let content: String
    let createdAt: Date

    enum CodingKeys: String, CodingKey {
        case id
        case role
        case content
        case createdAt = "created_at"
    }
}
