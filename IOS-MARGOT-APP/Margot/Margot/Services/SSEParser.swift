import Foundation

class SSEParser {
    private var buffer = ""

    /// Parse incoming SSE data and extract events
    func parse(_ data: Data) -> [SSEEvent] {
        guard let string = String(data: data, encoding: .utf8) else {
            return []
        }

        buffer += string
        var events: [SSEEvent] = []

        // Split by double newline (SSE event separator)
        let parts = buffer.components(separatedBy: "\n\n")

        // Keep incomplete data in buffer
        if !buffer.hasSuffix("\n\n") {
            buffer = parts.last ?? ""
            // Process all complete events
            for part in parts.dropLast() {
                if let event = parseEvent(part) {
                    events.append(event)
                }
            }
        } else {
            buffer = ""
            // Process all events
            for part in parts {
                if let event = parseEvent(part) {
                    events.append(event)
                }
            }
        }

        return events
    }

    private func parseEvent(_ eventString: String) -> SSEEvent? {
        let trimmed = eventString.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return nil }

        let lines = trimmed.components(separatedBy: "\n")

        for line in lines {
            if line.hasPrefix("data: ") {
                let data = String(line.dropFirst(6)).trimmingCharacters(in: .whitespaces)
                return parseData(data)
            } else if line.hasPrefix("data:") {
                let data = String(line.dropFirst(5)).trimmingCharacters(in: .whitespaces)
                return parseData(data)
            }
        }

        return nil
    }

    private func parseData(_ data: String) -> SSEEvent? {
        // Check for done signal
        if data == "[DONE]" {
            return .done
        }

        // Empty data
        if data.isEmpty {
            return nil
        }

        // Try to parse as JSON
        guard let jsonData = data.data(using: .utf8) else {
            return nil
        }

        // Try status event first
        if let statusEvent = try? JSONDecoder().decode(StatusEvent.self, from: jsonData),
           statusEvent.type == "status" {
            return .status(statusEvent)
        }

        // Try simple content format: {"content": "..."}
        if let simpleContent = try? JSONDecoder().decode(SimpleContent.self, from: jsonData),
           let content = simpleContent.content {
            return .content(content)
        }

        // Try streaming response (OpenAI format)
        if let streamResponse = try? JSONDecoder().decode(StreamingResponse.self, from: jsonData) {
            // Check for conversation ID
            if let convId = streamResponse.conversationId {
                return .conversationId(convId)
            }

            // Check for content
            if let content = streamResponse.choices?.first?.delta?.content {
                return .content(content)
            }
        }

        return nil
    }

    /// Reset the parser buffer
    func reset() {
        buffer = ""
    }
}
