import Foundation

actor ConversationService {
    private let baseURL: String
    private let userId: String

    init(baseURL: String = Constants.baseURL, userId: String = "patrick") {
        self.baseURL = baseURL
        self.userId = userId
    }

    func fetchConversations() async throws -> [Conversation] {
        guard let url = URL(string: "\(baseURL)/api/conversations?user_id=\(userId)") else {
            throw ConversationError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw ConversationError.invalidResponse
        }

        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { decoder in
            let container = try decoder.singleValueContainer()
            let dateString = try container.decode(String.self)

            // Try ISO8601 with fractional seconds first
            let formatters = [
                ISO8601DateFormatter(),
                {
                    let f = ISO8601DateFormatter()
                    f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
                    return f
                }()
            ]

            for formatter in formatters {
                if let date = formatter.date(from: dateString) {
                    return date
                }
            }

            // Fallback to DateFormatter
            let dateFormatter = DateFormatter()
            dateFormatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss.SSSSSS"
            dateFormatter.locale = Locale(identifier: "en_US_POSIX")
            dateFormatter.timeZone = TimeZone(secondsFromGMT: 0)

            if let date = dateFormatter.date(from: dateString) {
                return date
            }

            throw DecodingError.dataCorruptedError(in: container, debugDescription: "Cannot decode date: \(dateString)")
        }

        let conversationsResponse = try decoder.decode(ConversationsResponseDTO.self, from: data)
        return conversationsResponse.conversations.map { $0.toConversation() }
    }

    func fetchConversation(id: String) async throws -> (Conversation, [Message]) {
        guard let url = URL(string: "\(baseURL)/api/conversations/\(id)?user_id=\(userId)") else {
            throw ConversationError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw ConversationError.invalidResponse
        }

        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { decoder in
            let container = try decoder.singleValueContainer()
            let dateString = try container.decode(String.self)

            let dateFormatter = DateFormatter()
            dateFormatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss.SSSSSS"
            dateFormatter.locale = Locale(identifier: "en_US_POSIX")
            dateFormatter.timeZone = TimeZone(secondsFromGMT: 0)

            if let date = dateFormatter.date(from: dateString) {
                return date
            }

            let isoFormatter = ISO8601DateFormatter()
            if let date = isoFormatter.date(from: dateString) {
                return date
            }

            throw DecodingError.dataCorruptedError(in: container, debugDescription: "Cannot decode date: \(dateString)")
        }

        let detail = try decoder.decode(ConversationDetailDTO.self, from: data)

        // Convert DTO to domain models
        let conversation = detail.conversation.toConversation()
        let messages = detail.messages.map { msg in
            Message(
                id: UUID(uuidString: msg.id) ?? UUID(),
                role: msg.role == "user" ? .user : .assistant,
                content: msg.content,
                timestamp: msg.createdAt
            )
        }

        return (conversation, messages)
    }

    func deleteConversation(id: String) async throws {
        guard let url = URL(string: "\(baseURL)/api/conversations/\(id)?user_id=\(userId)") else {
            throw ConversationError.invalidURL
        }

        var request = URLRequest(url: url)
        request.httpMethod = "DELETE"

        let (_, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse,
              (200...299).contains(httpResponse.statusCode) else {
            throw ConversationError.invalidResponse
        }
    }
}

// MARK: - DTOs for actor-safe decoding

private struct ConversationsResponseDTO: Codable, Sendable {
    let conversations: [ConversationDTO]
}

private struct ConversationDetailDTO: Codable, Sendable {
    let conversation: ConversationDTO
    let messages: [ConversationMessageDTO]
}

private struct ConversationDTO: Codable, Sendable {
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

    func toConversation() -> Conversation {
        Conversation(
            id: id,
            title: title,
            previewText: previewText,
            isPinned: isPinned,
            lastMessageAt: lastMessageAt,
            messageCount: messageCount,
            createdAt: createdAt,
            conversationType: conversationType
        )
    }
}

private struct ConversationMessageDTO: Codable, Sendable, Identifiable {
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

enum ConversationError: Error, LocalizedError {
    case invalidURL
    case invalidResponse
    case decodingError

    var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "Invalid URL"
        case .invalidResponse:
            return "Invalid response from server"
        case .decodingError:
            return "Failed to decode response"
        }
    }
}
