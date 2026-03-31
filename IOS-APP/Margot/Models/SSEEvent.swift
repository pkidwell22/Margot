import Foundation

/// Represents a Server-Sent Event from the chat stream
enum SSEEvent: Equatable, Sendable {
    // Content streaming
    case content(String)

    // Status updates (type: "status")
    case status(status: String, detail: String?)

    // Search images from web search
    case searchImages([SearchImage])

    // Generated images (Nano Banana)
    case images([ImageAttachment])

    // Generated video (Veo)
    case video(VideoAttachment)

    // Conversation title generated
    case titleUpdate(conversationId: String, title: String)

    // Stream complete
    case done(usage: UsageStats?, reason: String?, model: String?)

    // Error occurred
    case error(message: String)

    // Heartbeat (for watchdog reset)
    case heartbeat

    // Keep-alive (ignore in UI)
    case keepalive

    // Tool trace events (parsed from backend trace stream)
    case trace(TraceEventPayload)

    // Known but unrendered event type (silently consumed)
    case ignored(type: String)

    // Unknown event type (log but don't crash)
    case unknown(type: String, data: String)
}

struct UsageStats: Codable, Equatable, Sendable {
    let promptTokens: Int?
    let completionTokens: Int?

    enum CodingKeys: String, CodingKey {
        case promptTokens = "prompt_tokens"
        case completionTokens = "completion_tokens"
    }
}

/// Raw JSON structure for parsing SSE events
struct SSEEventRaw: Codable, Sendable {
    let type: String?  // Optional - backend may not include type field
    // Content
    let content: String?
    // Status
    let status: String?
    let detail: String?
    let timestamp: String?
    // Images
    let images: [ImageAttachment]?
    // Search images - backend may send as "searchImages" (camelCase) or "search_images" (snake_case)
    private let searchImagesSnake: [SearchImage]?
    private let searchImagesCamel: [SearchImage]?
    var searchImages: [SearchImage]? {
        searchImagesCamel ?? searchImagesSnake
    }
    // Video
    let video: VideoAttachment?
    // Title update
    let conversationId: String?
    let title: String?
    // Done
    let usage: UsageStats?
    let reason: String?
    let model: String?
    // Error
    let message: String?
    let error: String?
    // Trace events
    let traceId: String?
    let traceEvent: String?
    let traceDataRaw: RawJSON?

    enum CodingKeys: String, CodingKey {
        case type, content, status, detail, timestamp, model
        case images, video, title, usage, reason, message, error
        case searchImagesSnake = "search_images"
        case searchImagesCamel = "searchImages"
        case conversationId = "conversation_id"
        case traceId = "trace_id"
        case traceEvent = "event"
        case traceDataRaw = "data"
    }

    func toEvent() -> SSEEvent {
        // Infer type from fields if not provided
        let eventType = type ?? inferType()

        switch eventType {
        case "content":
            return .content(content ?? "")

        case "status":
            return .status(status: status ?? "unknown", detail: detail)

        case "search_images", "searchImages":
            return .searchImages(searchImages ?? [])

        case "images":
            return .images(images ?? [])

        case "video":
            if let video = video {
                return .video(video)
            }
            return .unknown(type: eventType, data: "missing video data")

        case "title_update":
            return .titleUpdate(
                conversationId: conversationId ?? "",
                title: title ?? ""
            )

        case "done":
            return .done(usage: usage, reason: reason, model: model)

        case "error":
            return .error(message: message ?? error ?? "Unknown error")

        case "heartbeat":
            return .heartbeat

        case "keepalive":
            return .keepalive

        case "trace":
            guard let traceEvent = traceEvent else { return .ignored(type: "trace") }
            return .trace(parseTracePayload(event: traceEvent, rawData: traceDataRaw))

        default:
            if eventType.hasPrefix("deep_v2_") {
                return .ignored(type: eventType)
            }
            return .unknown(type: eventType, data: content ?? "")
        }
    }

    private func parseTracePayload(event: String, rawData: RawJSON?) -> TraceEventPayload {
        switch event {
        case "tool_start":
            if let p = rawData?.decode(ToolStartPayload.self) { return .toolStart(p) }
        case "tool_complete":
            if let p = rawData?.decode(ToolCompletePayload.self) { return .toolComplete(p) }
        case "tool_error":
            if let p = rawData?.decode(ToolErrorPayload.self) { return .toolError(p) }
        case "step_complete":
            struct StepData: Codable { let step: Int? }
            return .stepComplete(step: rawData?.decode(StepData.self)?.step ?? 0)
        case "reasoning":
            if let p = rawData?.decode(ReasoningPayload.self) { return .reasoning(p) }
        case "provider_reasoning":
            if let p = rawData?.decode(ProviderReasoningPayload.self) { return .providerReasoning(p) }
        case "step_start":
            struct StepStartData: Codable { let step: Int? }
            return .stepStart(step: rawData?.decode(StepStartData.self)?.step ?? 0)
        default: break
        }
        return .unhandled
    }

    /// Infer event type from present fields when type is missing
    private func inferType() -> String {
        if content != nil { return "content" }
        if status != nil { return "status" }
        if images != nil { return "images" }
        if searchImages != nil { return "search_images" }
        if video != nil { return "video" }
        if title != nil && conversationId != nil { return "title_update" }
        if error != nil || message != nil { return "error" }
        if usage != nil { return "done" }
        return "unknown"
    }
}
