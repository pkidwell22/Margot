import Foundation

struct ChatMessage: Codable {
    let role: String
    let content: String
}

struct ChatRequest: Codable {
    let messages: [ChatMessage]
    let model: String?
    let temperature: Double
    let maxTokens: Int
    let stream: Bool
    let conversationId: String?
    let userId: String
    let enableReasoning: Bool
    let useNanoBanana: Bool
    let useDeepResearch: Bool
    let useVeo: Bool
    let useCodingMode: Bool

    enum CodingKeys: String, CodingKey {
        case messages
        case model
        case temperature
        case maxTokens = "max_tokens"
        case stream
        case conversationId = "conversation_id"
        case userId = "user_id"
        case enableReasoning = "enable_reasoning"
        case useNanoBanana = "use_nano_banana"
        case useDeepResearch = "use_deep_research"
        case useVeo = "use_veo"
        case useCodingMode = "use_coding_mode"
    }

    init(
        messages: [ChatMessage],
        model: String? = nil,
        temperature: Double = 0.7,
        maxTokens: Int = 4096,
        stream: Bool = true,
        conversationId: String? = nil,
        userId: String = Constants.defaultUserId,
        enableReasoning: Bool = false,
        useNanoBanana: Bool = false,
        useDeepResearch: Bool = false,
        useVeo: Bool = false,
        useCodingMode: Bool = false
    ) {
        self.messages = messages
        self.model = model
        self.temperature = temperature
        self.maxTokens = maxTokens
        self.stream = stream
        self.conversationId = conversationId
        self.userId = userId
        self.enableReasoning = enableReasoning
        self.useNanoBanana = useNanoBanana
        self.useDeepResearch = useDeepResearch
        self.useVeo = useVeo
        self.useCodingMode = useCodingMode
    }
}

struct ChatResponse: Codable {
    let conversationId: String
    let messageId: String?
    let content: String?
    let done: Bool?

    enum CodingKeys: String, CodingKey {
        case conversationId = "conversation_id"
        case messageId = "message_id"
        case content
        case done
    }
}
