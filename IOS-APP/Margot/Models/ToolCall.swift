import Foundation

struct ToolCall: Codable, Identifiable, Equatable, Sendable {
    let id: String
    let type: String
    let function: ToolFunction
}

struct ToolFunction: Codable, Equatable, Sendable {
    let name: String
    let arguments: String
}

/// For displaying tool/status during streaming
struct ToolStatus: Equatable, Sendable {
    let tool: String
    let status: ToolStatusType
    let detail: String?
    let timestamp: Date

    enum ToolStatusType: String, Sendable {
        case starting
        case running
        case completed
        case failed
        // Status event types from backend
        case searching
        case processing
        case thinking
        case generating
    }

    /// Human-readable status text
    var displayText: String {
        if let detail = detail, !detail.isEmpty {
            return detail
        }

        switch status {
        case .starting:
            return detail ?? "Starting..."
        case .running:
            return "Running \(humanizedToolName)..."
        case .completed:
            return "\(humanizedToolName) complete"
        case .failed:
            return "\(humanizedToolName) failed"
        case .searching:
            return "Searching..."
        case .processing:
            return "Processing..."
        case .thinking:
            return "Thinking..."
        case .generating:
            return "Writing response..."
        }
    }

    private var humanizedToolName: String {
        tool.replacingOccurrences(of: "_", with: " ")
            .capitalized
    }
}
