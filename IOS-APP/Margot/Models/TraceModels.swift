import Foundation

// MARK: - SSE Trace Event Parsing

/// Parsed from SSE trace events
enum TraceEventPayload: Equatable, Sendable {
    case toolStart(ToolStartPayload)
    case toolComplete(ToolCompletePayload)
    case toolError(ToolErrorPayload)
    case stepComplete(step: Int)
    case reasoning(ReasoningPayload)
    case providerReasoning(ProviderReasoningPayload)
    case stepStart(step: Int)
    case unhandled
}

// MARK: - Reasoning Payloads

struct ReasoningPayload: Codable, Equatable, Sendable {
    let step: Int
    let text: String
    let isPartial: Bool

    enum CodingKeys: String, CodingKey {
        case step, text
        case isPartial = "is_partial"
    }
}

struct ProviderReasoningPayload: Codable, Equatable, Sendable {
    let step: Int?
    let text: String?
    let details: [RawJSON]?
    let hasOpaque: Bool?
    let isPartial: Bool?

    enum CodingKeys: String, CodingKey {
        case step, text, details
        case hasOpaque = "has_opaque"
        case isPartial = "is_partial"
    }
}

struct ReasoningSegment: Identifiable, Equatable, Sendable {
    let id: String  // "reasoning-{step}"
    let step: Int
    var text: String
    var isPartial: Bool
    var providerText: String = ""
    var hasOpaque: Bool = false
    var providerUnlocked: Bool = false
    var optimistic: Bool = false
}

struct ToolStartPayload: Codable, Equatable, Sendable {
    let step: Int
    let callId: String
    let toolName: String
    let displayName: String
    let category: String
    let inputSummary: String
    let inputFull: [String: AnyCodableValue]?

    enum CodingKeys: String, CodingKey {
        case step
        case callId = "call_id"
        case toolName = "tool_name"
        case displayName = "display_name"
        case category
        case inputSummary = "input_summary"
        case inputFull = "input_full"
    }
}

struct ToolCompletePayload: Codable, Equatable, Sendable {
    let callId: String
    let status: String
    let durationMs: Int
    let outputSummary: String?
    let outputType: String?

    enum CodingKeys: String, CodingKey {
        case callId = "call_id"
        case status
        case durationMs = "duration_ms"
        case outputSummary = "output_summary"
        case outputType = "output_type"
    }
}

struct ToolErrorPayload: Codable, Equatable, Sendable {
    let callId: String
    let error: String
    let errorType: String
    let durationMs: Int

    enum CodingKeys: String, CodingKey {
        case callId = "call_id"
        case error
        case errorType = "error_type"
        case durationMs = "duration_ms"
    }
}

// MARK: - AnyCodableValue

/// Type-erased JSON value for arbitrary tool input/output dicts
enum AnyCodableValue: Equatable, Sendable, Codable {
    case string(String)
    case int(Int)
    case double(Double)
    case bool(Bool)
    case array([AnyCodableValue])
    case object([String: AnyCodableValue])
    case null

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        if container.decodeNil() { self = .null }
        else if let v = try? container.decode(Bool.self) { self = .bool(v) }
        else if let v = try? container.decode(Int.self) { self = .int(v) }
        else if let v = try? container.decode(Double.self) { self = .double(v) }
        else if let v = try? container.decode(String.self) { self = .string(v) }
        else if let v = try? container.decode([AnyCodableValue].self) { self = .array(v) }
        else if let v = try? container.decode([String: AnyCodableValue].self) { self = .object(v) }
        else { self = .null }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        switch self {
        case .string(let s): try container.encode(s)
        case .int(let i): try container.encode(i)
        case .double(let d): try container.encode(d)
        case .bool(let b): try container.encode(b)
        case .array(let a): try container.encode(a)
        case .object(let o): try container.encode(o)
        case .null: try container.encodeNil()
        }
    }

    var displayString: String {
        switch self {
        case .string(let s): return s
        case .int(let i): return "\(i)"
        case .double(let d): return "\(d)"
        case .bool(let b): return b ? "true" : "false"
        case .array(let a): return a.map(\.displayString).joined(separator: ", ")
        case .object: return "{...}"
        case .null: return ""
        }
    }
}

// MARK: - RawJSON

/// Captures a JSON value as raw Data during initial decode, deferring typed decode
struct RawJSON: Equatable, Sendable, Codable {
    let data: Data

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()
        let value = try container.decode(AnyCodableValue.self)
        self.data = try JSONEncoder().encode(value)
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()
        let value = try JSONDecoder().decode(AnyCodableValue.self, from: data)
        try container.encode(value)
    }

    func decode<T: Decodable>(_ type: T.Type) -> T? {
        try? JSONDecoder().decode(type, from: data)
    }
}

// MARK: - Unified Display Model

/// Unified model consumed by ToolTraceRow — both live and persisted trace normalize to this
struct DisplayToolCall: Identifiable, Equatable {
    let id: String
    let displayName: String
    let category: String
    let inputSummary: String
    let inputDetail: [String: String]
    let status: TraceToolStatus
    let durationMs: Int?
    let outputSummary: String?
    let outputType: String?
    let error: String?
    let errorType: String?
}

enum TraceToolStatus: String, Equatable, Sendable {
    case running, success, error, timeout

    init(from string: String) {
        switch string {
        case "success": self = .success
        case "error": self = .error
        case "timeout": self = .timeout
        default: self = .running
        }
    }
}

// MARK: - LiveToolCall (streaming accumulator)

struct LiveToolCall: Identifiable, Equatable, Sendable {
    let id: String
    let step: Int
    let toolName: String
    let displayName: String
    let category: String
    let inputSummary: String
    let inputFull: [String: String]
    var status: TraceToolStatus
    var durationMs: Int?
    var outputSummary: String?
    var error: String?
    var errorType: String?
}

extension LiveToolCall {
    var asDisplay: DisplayToolCall {
        DisplayToolCall(
            id: id, displayName: displayName, category: category,
            inputSummary: inputSummary, inputDetail: inputFull,
            status: status, durationMs: durationMs,
            outputSummary: outputSummary, outputType: nil,
            error: error, errorType: errorType
        )
    }
}

// MARK: - Persisted Trace (decoded from MessageMetadata)

struct MessageTrace: Codable, Equatable, Sendable {
    let traceId: String?
    let steps: [TraceStep]?
    let status: String?

    var allToolCalls: [PersistedToolCall] {
        (steps ?? []).flatMap { $0.toolCalls ?? [] }
    }

    var toolCallCount: Int { allToolCalls.count }

    var stepCount: Int { steps?.count ?? 0 }

    var totalDurationMs: Int {
        allToolCalls.compactMap(\.durationMs).reduce(0, +)
    }
}

struct TraceStep: Codable, Equatable, Sendable {
    let step: Int?
    let toolCalls: [PersistedToolCall]?
    let status: String?
    let reasoning: String?
    let reasoningPartial: Bool?
    let providerReasoningText: String?
    let hasOpaqueReasoning: Bool?
}

struct PersistedToolCall: Codable, Equatable, Sendable {
    let callId: String?
    let toolName: String?
    let displayName: String?
    let category: String?
    let status: String?
    let inputSummary: String?
    let inputFull: [String: AnyCodableValue]?
    let outputSummary: String?
    let outputType: String?
    let durationMs: Int?
    let error: String?
    let errorType: String?
}

extension PersistedToolCall {
    var asDisplay: DisplayToolCall {
        DisplayToolCall(
            id: callId ?? UUID().uuidString,
            displayName: displayName ?? toolName ?? "Unknown",
            category: category ?? "tool",
            inputSummary: inputSummary ?? "",
            inputDetail: flattenAnyCodableDict(inputFull),
            status: TraceToolStatus(from: status ?? "success"),
            durationMs: durationMs,
            outputSummary: outputSummary,
            outputType: outputType,
            error: error, errorType: errorType
        )
    }
}

func flattenAnyCodableDict(_ dict: [String: AnyCodableValue]?) -> [String: String] {
    guard let dict else { return [:] }
    return dict.reduce(into: [:]) { result, pair in
        let display = pair.value.displayString
        if !display.isEmpty { result[pair.key] = display }
    }
}

// MARK: - Debug Partition Models

struct DebugPartitionResponse: Codable, Sendable {
    let task: String
    let url: String?
    let agentType: String
    let highThreshold: Int
    let lowThreshold: Int
    let injectBudget: Int
    let injectTokensUsed: Int
    let totalCandidates: Int
    let injectSkills: [PartitionedSkillDebug]
    let availableSkills: [PartitionedSkillDebug]
    let ignoredSkills: [PartitionedSkillDebug]

    enum CodingKeys: String, CodingKey {
        case task, url
        case agentType = "agent_type"
        case highThreshold = "high_threshold"
        case lowThreshold = "low_threshold"
        case injectBudget = "inject_budget"
        case injectTokensUsed = "inject_tokens_used"
        case totalCandidates = "total_candidates"
        case injectSkills = "inject_skills"
        case availableSkills = "available_skills"
        case ignoredSkills = "ignored_skills"
    }
}

struct PartitionedSkillDebug: Codable, Sendable, Identifiable {
    var id: String { name }
    let name: String
    let score: Int
    let reasons: [SkillMatchReason]
    let forceInject: Bool
    let availableOnly: Bool

    enum CodingKeys: String, CodingKey {
        case name, score, reasons
        case forceInject = "force_inject"
        case availableOnly = "available_only"
    }
}

struct SkillMatchReason: Codable, Sendable {
    let kind: String
    let weight: Int
    let detail: String
}

// MARK: - Unified Display Item (reasoning + tool calls interleaved)

enum DisplayTraceItem: Identifiable {
    case stepHeader(step: Int, toolCount: Int, durationMs: Int)
    case reasoning(id: String, step: Int, text: String, questionTitle: String?, hasOpaque: Bool)
    case toolCall(DisplayToolCall)

    var id: String {
        switch self {
        case .stepHeader(let step, _, _): return "step-header-\(step)"
        case .reasoning(let id, _, _, _, _): return id
        case .toolCall(let call): return call.id
        }
    }
}

// MARK: - MessageTrace Reasoning Helpers

extension MessageTrace {
    var hasReasoning: Bool {
        (steps ?? []).contains { step in
            if let r = step.reasoning, !r.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                return true
            }
            if let pr = step.providerReasoningText, !pr.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                return true
            }
            return step.hasOpaqueReasoning == true
        }
    }

    var displayItems: [DisplayTraceItem] {
        guard let steps else { return [] }
        var items: [DisplayTraceItem] = []
        for step in steps {
            let stepNum = step.step ?? 0
            let toolCount = step.toolCalls?.count ?? 0
            let durationMs = (step.toolCalls ?? []).compactMap(\.durationMs).reduce(0, +)
            items.append(.stepHeader(step: stepNum, toolCount: toolCount, durationMs: durationMs))

            // Prefer provider reasoning text (upgrade-in-place result), fall back to synthetic
            let displayText = step.providerReasoningText ?? step.reasoning
            let hasOpaque = step.hasOpaqueReasoning ?? false

            if let reasoning = displayText,
               !reasoning.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                let questionTitle = ReasoningHelpers.extractQuestion(from: step.reasoning ?? reasoning)
                items.append(.reasoning(
                    id: "reasoning-\(stepNum)",
                    step: stepNum,
                    text: reasoning,
                    questionTitle: questionTitle,
                    hasOpaque: hasOpaque
                ))
            } else if hasOpaque {
                // Opaque-only: show notice even if no readable text
                items.append(.reasoning(
                    id: "reasoning-\(stepNum)",
                    step: stepNum,
                    text: "",
                    questionTitle: nil,
                    hasOpaque: true
                ))
            }
            for tc in step.toolCalls ?? [] {
                items.append(.toolCall(tc.asDisplay))
            }
        }
        return items
    }
}
