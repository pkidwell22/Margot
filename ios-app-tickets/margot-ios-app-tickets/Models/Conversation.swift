import Foundation

struct Conversation: Identifiable, Codable {
    let id: String
    var title: String?
    var messages: [Message]
    let createdAt: Date
    var updatedAt: Date

    init(id: String = UUID().uuidString, title: String? = nil, messages: [Message] = [], createdAt: Date = Date()) {
        self.id = id
        self.title = title
        self.messages = messages
        self.createdAt = createdAt
        self.updatedAt = createdAt
    }
}
