import Foundation

/// Reasoning level configuration — mirrors desktop ThinkingLevelPicker values.
enum ReasoningLevelConfig {
    static let allLevels = ["none", "default", "minimal", "low", "medium", "high", "xhigh"]

    static func displayName(for level: String) -> String {
        switch level {
        case "none": return "Off"
        case "default": return "Auto"
        case "minimal": return "Minimal"
        case "low": return "Low"
        case "medium": return "Medium"
        case "high": return "High"
        case "xhigh": return "Extreme"
        default: return level.capitalized
        }
    }
}

/// Ported from desktop TraceStep.tsx and useTrace.ts
enum ReasoningHelpers {

    /// Extract a question from reasoning text for "Thinking '...'" headers.
    /// Three regex patterns with priority: colon-question, quoted-question, bare-question.
    static func extractQuestion(from text: String) -> String? {
        let source = text.replacingOccurrences(of: "\\s+", with: " ", options: .regularExpression).trimmingCharacters(in: .whitespaces)
        guard !source.isEmpty else { return nil }

        // 1. Colon-question: text after a colon ending in "?"
        if let match = source.range(of: #":\s*([^.!?]{8,180}\?)"#, options: .regularExpression) {
            let full = String(source[match])
            // Extract the capture group (after the colon)
            if let colonIdx = full.firstIndex(of: ":") {
                let afterColon = full[full.index(after: colonIdx)...].trimmingCharacters(in: .whitespaces)
                if !afterColon.isEmpty { return afterColon }
            }
        }

        // 2. Quoted question
        let quotedPattern = #"["'`\u{201C}]([^"'`\u{201D}]{8,180}\?)["'`\u{201D}]"#
        if let match = source.range(of: quotedPattern, options: .regularExpression) {
            var extracted = String(source[match])
            // Strip quotes
            if extracted.count >= 2 {
                extracted = String(extracted.dropFirst().dropLast()).trimmingCharacters(in: .whitespaces)
            }
            if !extracted.isEmpty { return extracted }
        }

        // 3. Bare question
        let barePattern = #"([^.!\n]{8,180}\?)"#
        if let match = source.range(of: barePattern, options: .regularExpression) {
            let extracted = String(source[match]).trimmingCharacters(in: .whitespaces)
            if !extracted.isEmpty { return extracted }
        }

        return nil
    }

    /// Check if provider reasoning text is meaningful (not just a short question or fragment).
    /// Port of getMeaningfulProviderReasoning threshold logic.
    static func isMeaningfulProviderReasoning(_ text: String, unlocked: Bool = false) -> Bool {
        let normalized = normalizeText(text).trimmingCharacters(in: .whitespaces)
        guard !normalized.isEmpty else { return false }

        let stripped = normalized
            .replacingOccurrences(of: #"^['"`]+"#, with: "", options: .regularExpression)
            .replacingOccurrences(of: #"['"`]+$"#, with: "", options: .regularExpression)
            .trimmingCharacters(in: .whitespaces)

        let wordCount = stripped.split(separator: " ").filter { !$0.isEmpty }.count

        if unlocked {
            return wordCount >= 2 || stripped.count >= 10
        }

        if stripped.hasSuffix("?") && wordCount <= 12 { return false }
        if wordCount < 7 && stripped.count < 40 { return false }
        if !stripped.contains(where: { ".!?".contains($0) }) && wordCount < 10 { return false }

        return true
    }

    /// Normalize reasoning text: only join lines when the text looks like token-per-line
    /// provider output (8+ lines, 70%+ of them are short fragments).
    /// Preserves legitimate headings/lists by returning raw text when the heuristic doesn't fire.
    static func normalizeText(_ text: String) -> String {
        guard text.contains("\n") else { return text }

        let lines = text.components(separatedBy: .newlines)
        let nonEmpty = lines.map { $0.trimmingCharacters(in: .whitespaces) }.filter { !$0.isEmpty }
        guard nonEmpty.count >= 8 else { return text }

        // Count "short" lines (<=3 words and <=24 chars) — token-per-line indicator
        let shortLineCount = nonEmpty.filter { line in
            let wordCount = line.split(separator: " ").filter { !$0.isEmpty }.count
            return wordCount <= 3 && line.count <= 24
        }.count

        let shortLineRatio = Double(shortLineCount) / Double(nonEmpty.count)
        guard shortLineRatio >= 0.7 else { return text }

        // Token-per-line detected — flatten
        return nonEmpty.joined(separator: " ")
            .replacingOccurrences(of: #"\s+([.,!?;:])"#, with: "$1", options: .regularExpression)
            .replacingOccurrences(of: #"([(\"'])\s+"#, with: "$1", options: .regularExpression)
            .replacingOccurrences(of: #"\s+([)\"])"#, with: "$1", options: .regularExpression)
            .replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
            .trimmingCharacters(in: .whitespaces)
    }
}
