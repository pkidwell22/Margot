import SwiftUI

struct SyntaxHighlighter {

    // Color theme (OneDark inspired)
    struct Theme {
        static let keyword = Color(red: 0.77, green: 0.47, blue: 0.80)    // Purple
        static let string = Color(red: 0.59, green: 0.77, blue: 0.52)     // Green
        static let number = Color(red: 0.82, green: 0.64, blue: 0.47)     // Orange
        static let comment = Color(white: 0.5)                             // Gray
        static let function = Color(red: 0.38, green: 0.67, blue: 0.93)   // Blue
        static let type = Color(red: 0.90, green: 0.75, blue: 0.45)       // Yellow
        static let plain = Color.white.opacity(0.9)
    }

    static func highlight(_ code: String, language: String?) -> AttributedString {
        var result = AttributedString(code)

        guard let lang = language?.lowercased() else {
            result.foregroundColor = Theme.plain
            return result
        }

        let keywords: [String]
        let stringDelimiters: [Character]

        switch lang {
        case "swift":
            keywords = ["func", "var", "let", "if", "else", "for", "while", "return",
                       "struct", "class", "enum", "case", "import", "guard", "self",
                       "private", "public", "static", "true", "false", "nil", "@State",
                       "@Binding", "@Observable", "async", "await", "throws", "try",
                       "@MainActor", "actor", "nonisolated", "Task", "override", "init",
                       "deinit", "switch", "default", "break", "continue", "where",
                       "extension", "protocol", "typealias", "some", "any"]
            stringDelimiters = ["\""]

        case "python", "py":
            keywords = ["def", "class", "if", "elif", "else", "for", "while", "return",
                       "import", "from", "as", "try", "except", "with", "async", "await",
                       "True", "False", "None", "self", "lambda", "yield", "raise", "pass",
                       "break", "continue", "and", "or", "not", "in", "is", "global"]
            stringDelimiters = ["\"", "'"]

        case "javascript", "js", "typescript", "ts":
            keywords = ["function", "const", "let", "var", "if", "else", "for", "while",
                       "return", "import", "export", "from", "class", "async", "await",
                       "true", "false", "null", "undefined", "this", "new", "try", "catch",
                       "finally", "throw", "typeof", "instanceof", "switch", "case", "break",
                       "default", "continue", "interface", "type", "enum", "extends", "implements"]
            stringDelimiters = ["\"", "'", "`"]

        case "json":
            return highlightJSON(code)

        case "bash", "sh", "shell", "zsh":
            keywords = ["if", "then", "else", "fi", "for", "do", "done", "while", "case",
                       "esac", "function", "return", "export", "source", "echo", "cd",
                       "ls", "mkdir", "rm", "cp", "mv", "cat", "grep", "awk", "sed",
                       "curl", "git", "npm", "python", "pip", "brew", "sudo"]
            stringDelimiters = ["\"", "'"]

        case "html", "xml":
            return highlightHTML(code)

        case "css", "scss", "sass":
            return highlightCSS(code)

        default:
            result.foregroundColor = Theme.plain
            return result
        }

        // Apply base color
        result.foregroundColor = Theme.plain

        // Highlight comments first (they override everything)
        highlightComments(in: &result, code: code, language: lang)

        // Highlight strings
        for delimiter in stringDelimiters {
            highlightStrings(in: &result, code: code, delimiter: delimiter)
        }

        // Highlight keywords
        for keyword in keywords {
            highlightKeyword(in: &result, code: code, keyword: keyword)
        }

        // Highlight numbers
        highlightNumbers(in: &result, code: code)

        return result
    }

    private static func highlightKeyword(in result: inout AttributedString, code: String, keyword: String) {
        let pattern = "\\b\(NSRegularExpression.escapedPattern(for: keyword))\\b"
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return }

        let nsCode = code as NSString
        let matches = regex.matches(in: code, range: NSRange(location: 0, length: nsCode.length))

        for match in matches {
            if let range = Range(match.range, in: code),
               let attrRange = Range(range, in: result) {
                result[attrRange].foregroundColor = Theme.keyword
            }
        }
    }

    private static func highlightStrings(in result: inout AttributedString, code: String, delimiter: Character) {
        var inString = false
        var startIndex: String.Index?
        var escaped = false

        for (index, char) in code.enumerated() {
            let stringIndex = code.index(code.startIndex, offsetBy: index)

            if escaped {
                escaped = false
                continue
            }

            if char == "\\" {
                escaped = true
                continue
            }

            if char == delimiter {
                if inString {
                    // End of string
                    if let start = startIndex {
                        let range = start...stringIndex
                        if let attrRange = Range(range, in: result) {
                            result[attrRange].foregroundColor = Theme.string
                        }
                    }
                    inString = false
                    startIndex = nil
                } else {
                    // Start of string
                    inString = true
                    startIndex = stringIndex
                }
            }
        }
    }

    private static func highlightNumbers(in result: inout AttributedString, code: String) {
        let pattern = "\\b\\d+\\.?\\d*\\b"
        guard let regex = try? NSRegularExpression(pattern: pattern) else { return }

        let nsCode = code as NSString
        let matches = regex.matches(in: code, range: NSRange(location: 0, length: nsCode.length))

        for match in matches {
            if let range = Range(match.range, in: code),
               let attrRange = Range(range, in: result) {
                result[attrRange].foregroundColor = Theme.number
            }
        }
    }

    private static func highlightComments(in result: inout AttributedString, code: String, language: String) {
        let patterns: [String]

        switch language {
        case "python", "py", "bash", "sh", "shell", "zsh":
            patterns = ["#.*$"]
        case "swift", "javascript", "js", "typescript", "ts":
            patterns = ["//.*$", "/\\*.*?\\*/"]
        default:
            patterns = ["//.*$", "#.*$"]
        }

        for pattern in patterns {
            guard let regex = try? NSRegularExpression(pattern: pattern, options: [.anchorsMatchLines]) else { continue }

            let nsCode = code as NSString
            let matches = regex.matches(in: code, range: NSRange(location: 0, length: nsCode.length))

            for match in matches {
                if let range = Range(match.range, in: code),
                   let attrRange = Range(range, in: result) {
                    result[attrRange].foregroundColor = Theme.comment
                }
            }
        }
    }

    private static func highlightJSON(_ code: String) -> AttributedString {
        var result = AttributedString(code)
        result.foregroundColor = Theme.plain

        // Keys (in quotes before colon)
        let keyPattern = "\"[^\"]+\"\\s*:"
        if let regex = try? NSRegularExpression(pattern: keyPattern) {
            let nsCode = code as NSString
            let matches = regex.matches(in: code, range: NSRange(location: 0, length: nsCode.length))

            for match in matches {
                if let range = Range(match.range, in: code),
                   let attrRange = Range(range, in: result) {
                    result[attrRange].foregroundColor = Theme.function
                }
            }
        }

        // String values
        highlightStrings(in: &result, code: code, delimiter: "\"")

        // Numbers
        highlightNumbers(in: &result, code: code)

        // Booleans and null
        for keyword in ["true", "false", "null"] {
            highlightKeyword(in: &result, code: code, keyword: keyword)
        }

        return result
    }

    private static func highlightHTML(_ code: String) -> AttributedString {
        var result = AttributedString(code)
        result.foregroundColor = Theme.plain

        // Tags
        let tagPattern = "</?[a-zA-Z][a-zA-Z0-9]*"
        if let regex = try? NSRegularExpression(pattern: tagPattern) {
            let nsCode = code as NSString
            let matches = regex.matches(in: code, range: NSRange(location: 0, length: nsCode.length))

            for match in matches {
                if let range = Range(match.range, in: code),
                   let attrRange = Range(range, in: result) {
                    result[attrRange].foregroundColor = Theme.keyword
                }
            }
        }

        // Attributes
        let attrPattern = "\\s[a-zA-Z-]+="
        if let regex = try? NSRegularExpression(pattern: attrPattern) {
            let nsCode = code as NSString
            let matches = regex.matches(in: code, range: NSRange(location: 0, length: nsCode.length))

            for match in matches {
                if let range = Range(match.range, in: code),
                   let attrRange = Range(range, in: result) {
                    result[attrRange].foregroundColor = Theme.function
                }
            }
        }

        // Strings
        highlightStrings(in: &result, code: code, delimiter: "\"")

        return result
    }

    private static func highlightCSS(_ code: String) -> AttributedString {
        var result = AttributedString(code)
        result.foregroundColor = Theme.plain

        // Selectors (before {)
        let selectorPattern = "[.#]?[a-zA-Z][a-zA-Z0-9_-]*\\s*\\{"
        if let regex = try? NSRegularExpression(pattern: selectorPattern) {
            let nsCode = code as NSString
            let matches = regex.matches(in: code, range: NSRange(location: 0, length: nsCode.length))

            for match in matches {
                if let range = Range(match.range, in: code),
                   let attrRange = Range(range, in: result) {
                    result[attrRange].foregroundColor = Theme.keyword
                }
            }
        }

        // Properties (before :)
        let propPattern = "[a-zA-Z-]+\\s*:"
        if let regex = try? NSRegularExpression(pattern: propPattern) {
            let nsCode = code as NSString
            let matches = regex.matches(in: code, range: NSRange(location: 0, length: nsCode.length))

            for match in matches {
                if let range = Range(match.range, in: code),
                   let attrRange = Range(range, in: result) {
                    result[attrRange].foregroundColor = Theme.function
                }
            }
        }

        // Values with units
        highlightNumbers(in: &result, code: code)

        // Colors
        let colorPattern = "#[0-9a-fA-F]{3,8}"
        if let regex = try? NSRegularExpression(pattern: colorPattern) {
            let nsCode = code as NSString
            let matches = regex.matches(in: code, range: NSRange(location: 0, length: nsCode.length))

            for match in matches {
                if let range = Range(match.range, in: code),
                   let attrRange = Range(range, in: result) {
                    result[attrRange].foregroundColor = Theme.string
                }
            }
        }

        return result
    }
}
