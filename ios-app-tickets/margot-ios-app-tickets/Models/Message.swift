import Foundation

struct Message: Identifiable, Codable {
    let id: String
    let role: MessageRole
    var content: String
    let createdAt: Date

    enum MessageRole: String, Codable {
        case user
        case assistant
        case system
        case tool
    }

    init(id: String = UUID().uuidString, role: MessageRole, content: String, createdAt: Date = Date()) {
        self.id = id
        self.role = role
        self.content = content
        self.createdAt = createdAt
    }
}
