import Foundation

// MARK: - AssistantPart (decoded from metadata.parts)

/// A single rendering unit from the persisted `metadata.parts` array.
///
/// The backend produces three part types during streaming and persists them
/// in order via `PartsAccumulator`. This enum decodes that JSON array so
/// completed turns can render from parts instead of reconstructing from trace.
///
/// Unknown part types are silently ignored (forward compatibility).
///
/// Ticket: CONV-001
enum AssistantPart: Equatable, Sendable {
    case text(TextPartData)
    case reasoning(ReasoningPartData)
    case tool(ToolPartData)
}

// MARK: - Part Data Types

struct TextPartData: Codable, Equatable, Sendable {
    let content: String
}

struct ReasoningPartData: Codable, Equatable, Sendable {
    let text: String
    let source: String       // "coordinator" or "provider"
    let step: Int?
    let hasOpaque: Bool?
}

struct ToolPartData: Codable, Equatable, Sendable {
    let callId: String?
    let toolName: String?
    let displayName: String?
    let category: String?
    let status: String?        // "success", "error", "running"
    let inputSummary: String?
    let outputSummary: String?
    let outputType: String?
    let durationMs: Int?
    let error: String?
    let errorType: String?
    let step: Int?
}

// MARK: - Codable Conformance

extension AssistantPart: Codable {
    private enum TypeKey: String, CodingKey {
        case type
    }

    init(from decoder: Decoder) throws {
        let typeContainer = try decoder.container(keyedBy: TypeKey.self)
        let partType = try typeContainer.decode(String.self, forKey: .type)

        switch partType {
        case "text":
            self = .text(try TextPartData(from: decoder))
        case "reasoning":
            self = .reasoning(try ReasoningPartData(from: decoder))
        case "tool":
            self = .tool(try ToolPartData(from: decoder))
        default:
            // Forward compatibility: treat unknown types as empty text
            self = .text(TextPartData(content: ""))
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.container(keyedBy: TypeKey.self)
        switch self {
        case .text(let data):
            try container.encode("text", forKey: .type)
            try data.encode(to: encoder)
        case .reasoning(let data):
            try container.encode("reasoning", forKey: .type)
            try data.encode(to: encoder)
        case .tool(let data):
            try container.encode("tool", forKey: .type)
            try data.encode(to: encoder)
        }
    }
}

// MARK: - Display Helpers

extension AssistantPart {
    /// Whether this part should be visible in the trace summary above the message.
    var isTraceWorthy: Bool {
        switch self {
        case .text: return false
        case .reasoning: return true
        case .tool: return true
        }
    }
}

extension ToolPartData {
    /// Convert to the shared DisplayToolCall model used by ToolTraceRow.
    var asDisplay: DisplayToolCall {
        DisplayToolCall(
            id: callId ?? UUID().uuidString,
            displayName: displayName ?? toolName ?? "Unknown",
            category: category ?? "tool",
            inputSummary: inputSummary ?? "",
            inputDetail: [:],
            status: TraceToolStatus(from: status ?? "success"),
            durationMs: durationMs,
            outputSummary: outputSummary,
            outputType: outputType,
            error: error,
            errorType: errorType
        )
    }
}

// MARK: - Parts → DisplayTraceItem Conversion

/// Convert a parts array into DisplayTraceItem array for ToolTraceSummary.
/// Groups parts by step and synthesizes step headers, matching the structure
/// produced by MessageTrace.displayItems in TraceModels.swift.
func displayItemsFromParts(_ parts: [AssistantPart]) -> [DisplayTraceItem] {
    // First pass: group trace-worthy parts by step
    struct StepBucket {
        var step: Int
        var toolCount: Int = 0
        var durationMs: Int = 0
        var items: [DisplayTraceItem] = []
    }

    var buckets: [Int: StepBucket] = [:]
    var stepOrder: [Int] = []

    for part in parts {
        switch part {
        case .text:
            continue

        case .reasoning(let data):
            let step = data.step ?? 0
            if buckets[step] == nil {
                buckets[step] = StepBucket(step: step)
                stepOrder.append(step)
            }
            let hasOpaque = data.hasOpaque ?? false
            if !data.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || hasOpaque {
                let questionTitle = ReasoningHelpers.extractQuestion(from: data.text)
                buckets[step]!.items.append(.reasoning(
                    id: "reasoning-\(step)",
                    step: step,
                    text: data.text,
                    questionTitle: questionTitle,
                    hasOpaque: hasOpaque
                ))
            }

        case .tool(let data):
            let step = data.step ?? 0
            if buckets[step] == nil {
                buckets[step] = StepBucket(step: step)
                stepOrder.append(step)
            }
            buckets[step]!.toolCount += 1
            buckets[step]!.durationMs += data.durationMs ?? 0
            buckets[step]!.items.append(.toolCall(data.asDisplay))
        }
    }

    // Second pass: emit step headers followed by their items
    var result: [DisplayTraceItem] = []
    for step in stepOrder {
        guard let bucket = buckets[step] else { continue }
        result.append(.stepHeader(
            step: bucket.step,
            toolCount: bucket.toolCount,
            durationMs: bucket.durationMs
        ))
        result.append(contentsOf: bucket.items)
    }

    return result
}
