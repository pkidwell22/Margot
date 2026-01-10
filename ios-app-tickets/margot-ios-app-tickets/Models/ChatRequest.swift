import Foundation

struct ChatRequest: Codable {
    let message: String
    let userId: String
    let conversationId: String?
    let useReasoning: Bool
    let useNanoBanana: Bool
    let useDeepResearchV2: Bool
    let useVeo: Bool
    let useFreya: Bool

    init(
        message: String,
        userId: String = Constants.defaultUserId,
        conversationId: String? = nil,
        useReasoning: Bool = false,
        useNanoBanana: Bool = false,
        useDeepResearchV2: Bool = false,
        useVeo: Bool = false,
        useFreya: Bool = false
    ) {
        self.message = message
        self.userId = userId
        self.conversationId = conversationId
        self.useReasoning = useReasoning
        self.useNanoBanana = useNanoBanana
        self.useDeepResearchV2 = useDeepResearchV2
        self.useVeo = useVeo
        self.useFreya = useFreya
    }

    enum CodingKeys: String, CodingKey {
        case message
        case userId = "user_id"
        case conversationId = "conversation_id"
        case useReasoning = "use_reasoning"
        case useNanoBanana = "use_nano_banana"
        case useDeepResearchV2 = "use_deep_research_v2"
        case useVeo = "use_veo"
        case useFreya = "use_freya"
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
