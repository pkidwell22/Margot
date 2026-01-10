import Foundation

/// Parses Server-Sent Events (SSE) from the streaming API
class StreamingParser {
    /// Parse a single SSE line and extract the data
    static func parseSSELine(_ line: String) -> String? {
        let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)

        // Skip empty lines and comments
        if trimmed.isEmpty || trimmed.hasPrefix(":") {
            return nil
        }

        // Parse "data: {...}" lines
        if trimmed.hasPrefix("data:") {
            let data = String(trimmed.dropFirst(5)).trimmingCharacters(in: .whitespaces)
            return data.isEmpty ? nil : data
        }

        return nil
    }

    /// Parse SSE data as JSON and extract content
    static func parseContent(from jsonString: String) -> (content: String?, done: Bool) {
        guard let data = jsonString.data(using: .utf8) else {
            return (nil, false)
        }

        do {
            if let json = try JSONSerialization.jsonObject(with: data) as? [String: Any] {
                let content = json["content"] as? String
                let done = json["done"] as? Bool ?? false
                return (content, done)
            }
        } catch {
            // Not valid JSON, might be raw content
        }

        return (nil, false)
    }
}
