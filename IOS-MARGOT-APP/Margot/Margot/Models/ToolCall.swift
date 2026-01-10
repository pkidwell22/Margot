import Foundation

struct ToolCall: Identifiable, Codable, Equatable {
    let id: String
    let name: String
    let arguments: [String: AnyCodable]
    var result: [String: AnyCodable]?
    var status: ToolCallStatus
    var durationMs: Int?
    var startedAt: Date
    var completedAt: Date?

    enum ToolCallStatus: String, Codable {
        case pending
        case running
        case completed
        case failed
    }

    var displayName: String {
        toolDisplayNames[name] ?? name.replacingOccurrences(of: "_", with: " ").capitalized
    }

    var icon: String {
        toolIcons[name] ?? "gearshape"
    }

    var formattedDuration: String? {
        guard let ms = durationMs else { return nil }
        if ms < 1000 {
            return "\(ms)ms"
        } else {
            return String(format: "%.1fs", Double(ms) / 1000.0)
        }
    }

    static func == (lhs: ToolCall, rhs: ToolCall) -> Bool {
        lhs.id == rhs.id && lhs.status == rhs.status && lhs.durationMs == rhs.durationMs
    }
}

// Tool display mappings
let toolDisplayNames: [String: String] = [
    "web_search": "Web Search",
    "firecrawl_search": "Web Search",
    "read_file": "Read File",
    "write_file": "Write File",
    "list_directory": "List Directory",
    "gmail_send": "Send Email",
    "gmail_search": "Search Emails",
    "gmail_list": "List Emails",
    "calendar_list": "List Calendar Events",
    "calendar_create": "Create Calendar Event",
    "ga4_report": "Analytics Report",
    "gsc_search_analytics": "Search Console",
    "github_search": "GitHub Search",
    "github_create_issue": "Create Issue",
    "nano_banana": "Generate Image",
    "veo_generate": "Generate Video",
    "deep_research": "Deep Research",
    "light_research": "Research"
]

let toolIcons: [String: String] = [
    "web_search": "globe",
    "firecrawl_search": "globe",
    "read_file": "doc.text",
    "write_file": "doc.badge.plus",
    "list_directory": "folder",
    "gmail_send": "envelope.arrow.triangle.branch",
    "gmail_search": "envelope.badge.magnifyingglass",
    "gmail_list": "envelope.open",
    "calendar_list": "calendar",
    "calendar_create": "calendar.badge.plus",
    "ga4_report": "chart.bar",
    "gsc_search_analytics": "chart.line.uptrend.xyaxis",
    "github_search": "text.magnifyingglass",
    "github_create_issue": "exclamationmark.circle",
    "nano_banana": "photo.artframe",
    "veo_generate": "video",
    "deep_research": "books.vertical",
    "light_research": "magnifyingglass"
]

// Helper for encoding arbitrary JSON
struct AnyCodable: Codable, Equatable {
    let value: Any

    init(_ value: Any) {
        self.value = value
    }

    init(from decoder: Decoder) throws {
        let container = try decoder.singleValueContainer()

        if let string = try? container.decode(String.self) {
            value = string
        } else if let int = try? container.decode(Int.self) {
            value = int
        } else if let double = try? container.decode(Double.self) {
            value = double
        } else if let bool = try? container.decode(Bool.self) {
            value = bool
        } else if let array = try? container.decode([AnyCodable].self) {
            value = array.map { $0.value }
        } else if let dict = try? container.decode([String: AnyCodable].self) {
            value = dict.mapValues { $0.value }
        } else {
            value = NSNull()
        }
    }

    func encode(to encoder: Encoder) throws {
        var container = encoder.singleValueContainer()

        switch value {
        case let string as String:
            try container.encode(string)
        case let int as Int:
            try container.encode(int)
        case let double as Double:
            try container.encode(double)
        case let bool as Bool:
            try container.encode(bool)
        default:
            try container.encodeNil()
        }
    }

    static func == (lhs: AnyCodable, rhs: AnyCodable) -> Bool {
        // Simple equality based on string representation
        String(describing: lhs.value) == String(describing: rhs.value)
    }
}
