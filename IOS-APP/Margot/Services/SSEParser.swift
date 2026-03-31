import Foundation
import os

/// Simple content event for backend format without type field
private struct SimpleContentEvent: Codable {
    let content: String?
}

/// Parses Server-Sent Events from chunked data
/// Handles multi-line data segments and keepalive lines
///
/// Thread Safety: This class is marked @unchecked Sendable because it maintains
/// internal mutable state (buffer). Callers must ensure serialized access to
/// `parse()` and `reset()` methods. In SSEClient, this is handled via `stateLock`.
final class SSEParser: @unchecked Sendable {
    private var buffer = ""

    /// Parse a chunk of data and return any complete events
    func parse(_ chunk: String) -> [SSEEvent] {
        buffer += chunk
        var events: [SSEEvent] = []

        // SSE events are separated by double newlines
        while let range = buffer.range(of: "\n\n") {
            let eventText = String(buffer[..<range.lowerBound])
            buffer = String(buffer[range.upperBound...])

            // Skip empty events
            guard !eventText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                continue
            }

            if let event = parseEvent(eventText) {
                events.append(event)
            }
        }

        return events
    }

    /// Parse a single SSE event (may have multiple lines)
    private func parseEvent(_ text: String) -> SSEEvent? {
        let lines = text.components(separatedBy: "\n")
        var dataLines: [String] = []

        for line in lines {
            // Skip empty lines
            if line.isEmpty { continue }

            // Skip comment/keepalive lines (start with :)
            if line.hasPrefix(":") { continue }

            // Parse event type (we don't use it, type is in JSON)
            if line.hasPrefix("event:") {
                continue
            }

            // Parse data lines
            if line.hasPrefix("data:") {
                let data = String(line.dropFirst(5)).trimmingCharacters(in: .whitespaces)
                dataLines.append(data)
            } else if line.hasPrefix("data: ") {
                let data = String(line.dropFirst(6))
                dataLines.append(data)
            }
        }

        // Combine multi-line data
        let jsonString = dataLines.joined(separator: "\n")

        guard !jsonString.isEmpty else { return nil }

        // Handle [DONE] marker
        if jsonString == "[DONE]" {
            return .done(usage: nil, reason: nil, model: nil)
        }

        // Parse JSON
        guard let data = jsonString.data(using: .utf8) else {
            Logger.sse.warning("Failed to convert to data: \(jsonString)")
            return nil
        }

        do {
            let raw = try JSONDecoder().decode(SSEEventRaw.self, from: data)
            return raw.toEvent()
        } catch {
            // Try parsing as simple content event (backend sends {"content": "..."} without type)
            if let simpleEvent = try? JSONDecoder().decode(SimpleContentEvent.self, from: data),
               let content = simpleEvent.content {
                return .content(content)
            }
            Logger.sse.error("JSON decode error: \(error.localizedDescription) for: \(String(jsonString.prefix(200)))")
            return nil
        }
    }

    /// Reset parser state (call between requests)
    func reset() {
        buffer = ""
    }
}
