import Foundation

// Standard OpenAI-style streaming response
struct StreamingResponse: Codable {
    let choices: [StreamingChoice]?
    let conversationId: String?

    enum CodingKeys: String, CodingKey {
        case choices
        case conversationId = "conversation_id"
    }
}

struct StreamingChoice: Codable {
    let delta: StreamingDelta?
    let finishReason: String?

    enum CodingKeys: String, CodingKey {
        case delta
        case finishReason = "finish_reason"
    }
}

struct StreamingDelta: Codable {
    let content: String?
    let role: String?
}

// Simple content format from Margot backend: {"content": "..."}
struct SimpleContent: Codable {
    let content: String?
}

// Status events from Margot backend
struct StatusEvent: Codable {
    let type: String
    let status: String
    let detail: String?
    let timestamp: String?
    let conversationId: String?

    enum CodingKeys: String, CodingKey {
        case type
        case status
        case detail
        case timestamp
        case conversationId = "conversation_id"
    }
}

// Unified SSE event enum
enum SSEEvent {
    case status(StatusEvent)
    case content(String)
    case conversationId(String)
    case done
    case error(String)
}
