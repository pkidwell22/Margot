import Foundation

struct ChatRequest: Codable, Sendable {
    let messages: [ChatMessage]
    var model: String? = nil
    var temperature: Double = 0.3
    var maxTokens: Int = 4096
    var stream: Bool = true
    var userId: String? = nil
    var conversationId: String? = nil
    var enableMemory: Bool = true
    var enableReasoning: Bool = false
    // Research modes
    var useLightResearch: Bool = false
    var useDeepResearchV2: Bool = false
    // Specialized agents
    var useNanoBanana: Bool = false
    var useVeo: Bool = false
    var useBrowserControl: Bool = false
    var manualSkillNames: [String]? = nil

    enum CodingKeys: String, CodingKey {
        case messages, model, temperature, stream
        case maxTokens = "max_tokens"
        case userId = "user_id"
        case conversationId = "conversation_id"
        case enableMemory = "enable_memory"
        case enableReasoning = "enable_reasoning"
        case useLightResearch = "use_light_research"
        case useDeepResearchV2 = "use_deep_research_v2"
        case useNanoBanana = "use_nano_banana"
        case useVeo = "use_veo"
        case useBrowserControl = "use_browser_control"
        case manualSkillNames = "manual_skill_names"
    }
}

/// Simplified message for requests (doesn't need all fields)
struct ChatMessage: Codable, Sendable {
    let role: String
    let content: String
    let attachmentIds: [String]?

    enum CodingKeys: String, CodingKey {
        case role, content
        case attachmentIds = "attachment_ids"
    }

    init(role: String, content: String, attachmentIds: [String]? = nil) {
        self.role = role
        self.content = content
        self.attachmentIds = attachmentIds
    }
}
