import Foundation

/// Maps OpenRouter model IDs to human-readable display names.
/// Fallback formatter splits on "/" and title-cases the tail.
enum ModelDisplayNames {
    private static let knownModels: [String: String] = [
        "x-ai/grok-4.1-fast": "Grok 4.1 Fast",
        "x-ai/grok-4.1-fast:free": "Grok 4.1 Fast",
        "x-ai/grok-4": "Grok 4",
        "anthropic/claude-sonnet-4.6": "Claude Sonnet 4.6",
        "anthropic/claude-opus-4.1": "Claude Opus 4.1",
        "openai/gpt-5.4": "GPT-5.4",
        "google/gemini-3.1-pro-preview-customtools": "Gemini 3.1 Pro",
        "google/gemini-3-flash-preview": "Gemini 3 Flash",
        "google/gemini-2.5-flash": "Gemini 2.5 Flash",
        "moonshotai/kimi-k2.5": "Kimi K2.5",
        "z-ai/glm-5": "GLM-5",
        "minimax/minimax-m2.5": "MiniMax M2.5",
        "minimax/minimax-m2.7": "MiniMax M2.7",
    ]

    static func format(_ modelId: String) -> String {
        let normalized = modelId.trimmingCharacters(in: .whitespaces)
        guard !normalized.isEmpty else { return "" }

        if let known = knownModels[normalized] {
            return known
        }

        // Fallback: take text after "/", split on separators, title-case each part
        let tail = normalized.split(separator: "/").last.map(String.init) ?? normalized
        return tail
            .components(separatedBy: CharacterSet(charactersIn: "-_:"))
            .filter { !$0.isEmpty }
            .map { part in
                if part.count == 1 && part.first?.isLetter == true {
                    return part.uppercased()
                }
                return part.prefix(1).uppercased() + part.dropFirst()
            }
            .joined(separator: " ")
    }
}
