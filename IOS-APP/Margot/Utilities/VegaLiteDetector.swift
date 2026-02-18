import Foundation

/// Content segment types for mixed markdown/chart content
enum ContentSegment: Equatable {
    case markdown(String)
    case vegaLiteChart(spec: String)
}

/// Utility for detecting and extracting Vega-Lite specifications from markdown content
struct VegaLiteDetector {

    /// Cheap pre-check to avoid expensive regex/JSON parsing for normal markdown.
    static func shouldAttemptChartParsing(_ content: String) -> Bool {
        guard content.contains("```") else { return false }

        if content.localizedCaseInsensitiveContains("vega-lite") || content.contains("\"$schema\"") {
            return true
        }

        let hasDataKey = content.contains("\"data\"")
        let hasMarkOrEncodingKey = content.contains("\"mark\"") || content.contains("\"encoding\"")
        return hasDataKey && hasMarkOrEncodingKey
    }

    /// Check if a JSON string is a Vega-Lite specification
    /// - Parameter json: The JSON string to check
    /// - Returns: true if the JSON is a valid Vega-Lite spec
    static func isVegaLiteSpec(_ json: String) -> Bool {
        guard let data = json.data(using: .utf8),
              let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return false
        }

        // Check for $schema containing vega-lite
        if let schema = obj["$schema"] as? String, schema.contains("vega-lite") {
            return true
        }

        // Check for Vega-Lite structure (mark + encoding + data)
        let hasData = obj["data"] != nil
        let hasMark = obj["mark"] != nil
        let hasEncoding = obj["encoding"] != nil

        // Must have data and either mark or encoding to be a valid Vega-Lite spec
        return hasData && (hasMark || hasEncoding)
    }

    /// Split markdown content into text and chart segments
    /// - Parameter content: The markdown content that may contain Vega-Lite code blocks
    /// - Returns: Array of content segments (markdown text or Vega-Lite charts)
    static func splitContentByCharts(_ content: String) -> [ContentSegment] {
        guard shouldAttemptChartParsing(content) else {
            return [.markdown(content)]
        }

        var segments: [ContentSegment] = []
        var remaining = content

        // Regex for code blocks: ```json or ```vega-lite or ``` followed by content and closing ```
        let pattern = #"```(?:json|vega-lite)?\s*\n([\s\S]*?)\n```"#

        guard let regex = try? NSRegularExpression(pattern: pattern, options: []) else {
            return [.markdown(content)]
        }

        while true {
            let range = NSRange(remaining.startIndex..., in: remaining)
            guard let match = regex.firstMatch(in: remaining, options: [], range: range) else {
                break
            }

            let matchRange = Range(match.range, in: remaining)!

            // Add text before code block
            let before = String(remaining[..<matchRange.lowerBound]).trimmingCharacters(in: .whitespacesAndNewlines)
            if !before.isEmpty {
                segments.append(.markdown(before))
            }

            // Extract code block content
            let codeBlock = String(remaining[matchRange])
            if let codeContent = extractCodeContent(from: codeBlock),
               isVegaLiteSpec(codeContent) {
                segments.append(.vegaLiteChart(spec: codeContent))
            } else {
                // Not Vega-Lite, keep as markdown
                segments.append(.markdown(codeBlock))
            }

            remaining = String(remaining[matchRange.upperBound...])
        }

        // Add remaining text
        let trimmed = remaining.trimmingCharacters(in: .whitespacesAndNewlines)
        if !trimmed.isEmpty {
            segments.append(.markdown(trimmed))
        }

        // If no segments, return original as markdown
        return segments.isEmpty ? [.markdown(content)] : segments
    }

    /// Check if content contains any Vega-Lite specifications
    /// - Parameter content: The markdown content to check
    /// - Returns: true if content contains at least one Vega-Lite spec
    static func containsVegaLiteSpec(_ content: String) -> Bool {
        let segments = splitContentByCharts(content)
        return segments.contains { segment in
            if case .vegaLiteChart = segment {
                return true
            }
            return false
        }
    }

    /// Extract the code content from a fenced code block
    /// - Parameter codeBlock: The full code block including ``` markers
    /// - Returns: The code content without markers, or nil if invalid
    private static func extractCodeContent(from codeBlock: String) -> String? {
        let lines = codeBlock.components(separatedBy: "\n")
        guard lines.count >= 2 else { return nil }

        // Drop first line (opening ```) and last line (closing ```)
        let contentLines = lines.dropFirst().dropLast()
        let content = contentLines.joined(separator: "\n")
        return content.trimmingCharacters(in: .whitespacesAndNewlines)
    }
}
