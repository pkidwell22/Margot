# P1-002: Code Block Display

**Priority**: P1 - High
**Effort**: Medium (4-6 hours)
**Dependencies**: P1-001 (Markdown Rendering)

---

## Overview

Implement styled code blocks with syntax highlighting, copy functionality, and language indicators matching the desktop experience.

## Current State

- Code blocks render as plain text
- No syntax highlighting
- No copy button
- No language indicator
- Triple backticks visible to users

## Target State

- Dark background code containers
- Language label (top-right)
- Copy button with feedback
- Monospace font
- Optional syntax highlighting (language-specific colors)
- Horizontal scroll for long lines

---

## Technical Design

### Option A: Basic Styling (No Syntax Highlighting)

Simple approach with monospace font and container styling.

```swift
import SwiftUI

struct CodeBlockView: View {
    let language: String?
    let code: String
    
    @State private var copied = false
    
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Header with language and copy button
            HStack {
                if let lang = language {
                    Text(lang)
                        .font(.system(size: 12, weight: .medium, design: .monospaced))
                        .foregroundColor(.white.opacity(0.5))
                        .padding(.horizontal, 12)
                        .padding(.vertical, 6)
                }
                
                Spacer()
                
                Button(action: copyCode) {
                    HStack(spacing: 4) {
                        Image(systemName: copied ? "checkmark" : "doc.on.doc")
                            .font(.system(size: 12))
                        Text(copied ? "Copied" : "Copy")
                            .font(.system(size: 12, weight: .medium))
                    }
                    .foregroundColor(copied ? Colors.margotGreen : .white.opacity(0.6))
                    .padding(.horizontal, 12)
                    .padding(.vertical, 6)
                }
            }
            .background(Color.white.opacity(0.05))
            
            // Code content
            ScrollView(.horizontal, showsIndicators: false) {
                Text(code)
                    .font(.system(size: 14, design: .monospaced))
                    .foregroundColor(.white.opacity(0.9))
                    .textSelection(.enabled)
                    .padding(16)
            }
        }
        .background(Color(white: 0.1))
        .cornerRadius(8)
        .overlay(
            RoundedRectangle(cornerRadius: 8)
                .stroke(Color.white.opacity(0.1), lineWidth: 1)
        )
    }
    
    private func copyCode() {
        UIPasteboard.general.string = code
        
        withAnimation {
            copied = true
        }
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
            withAnimation {
                copied = false
            }
        }
    }
}

#Preview {
    VStack(spacing: 20) {
        CodeBlockView(language: "swift", code: """
        struct ContentView: View {
            @State private var count = 0
            
            var body: some View {
                Button("Count: \\(count)") {
                    count += 1
                }
            }
        }
        """)
        
        CodeBlockView(language: nil, code: "npm install @anthropic-ai/sdk")
    }
    .padding()
    .background(Color.black)
}
```

### Option B: Syntax Highlighting (Full Feature)

Use `Splash` or custom tokenizer for language-specific colors.

#### Using Splash Library

Add to `Package.swift` or via Xcode:
```
https://github.com/JohnSundell/Splash
```

```swift
import SwiftUI
import Splash

struct SyntaxHighlightedCodeBlock: View {
    let language: String?
    let code: String
    
    @State private var copied = false
    @State private var highlightedCode: AttributedString?
    
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Header
            HStack {
                if let lang = language {
                    Text(lang.uppercased())
                        .font(.system(size: 11, weight: .semibold, design: .monospaced))
                        .foregroundColor(.white.opacity(0.4))
                        .padding(.horizontal, 12)
                        .padding(.vertical, 8)
                }
                
                Spacer()
                
                CopyButton(text: code, copied: $copied)
            }
            .background(Color.white.opacity(0.03))
            
            // Code
            ScrollView(.horizontal, showsIndicators: false) {
                if let highlighted = highlightedCode {
                    Text(highlighted)
                        .font(.system(size: 13, design: .monospaced))
                        .textSelection(.enabled)
                        .padding(16)
                } else {
                    Text(code)
                        .font(.system(size: 13, design: .monospaced))
                        .foregroundColor(.white.opacity(0.9))
                        .textSelection(.enabled)
                        .padding(16)
                }
            }
        }
        .background(Color(red: 0.08, green: 0.08, blue: 0.08))
        .cornerRadius(8)
        .task {
            highlightCode()
        }
    }
    
    private func highlightCode() {
        guard let lang = language?.lowercased() else { return }
        
        // Splash only supports Swift natively
        // For other languages, use custom token highlighting
        switch lang {
        case "swift":
            highlightedCode = highlightSwift(code)
        case "python", "py":
            highlightedCode = highlightPython(code)
        case "javascript", "js", "typescript", "ts":
            highlightedCode = highlightJavaScript(code)
        case "json":
            highlightedCode = highlightJSON(code)
        case "bash", "sh", "shell", "zsh":
            highlightedCode = highlightBash(code)
        default:
            highlightedCode = nil
        }
    }
}
```

### Custom Syntax Highlighting

For cross-language support without external dependencies:

```swift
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
                       "@Binding", "@Observable", "async", "await", "throws", "try"]
            stringDelimiters = ["\""]
            
        case "python", "py":
            keywords = ["def", "class", "if", "elif", "else", "for", "while", "return",
                       "import", "from", "as", "try", "except", "with", "async", "await",
                       "True", "False", "None", "self", "lambda", "yield", "raise"]
            stringDelimiters = ["\"", "'"]
            
        case "javascript", "js", "typescript", "ts":
            keywords = ["function", "const", "let", "var", "if", "else", "for", "while",
                       "return", "import", "export", "from", "class", "async", "await",
                       "true", "false", "null", "undefined", "this", "new", "try", "catch"]
            stringDelimiters = ["\"", "'", "`"]
            
        case "json":
            // JSON: highlight keys and values
            return highlightJSON(code)
            
        case "bash", "sh", "shell", "zsh":
            keywords = ["if", "then", "else", "fi", "for", "do", "done", "while", "case",
                       "esac", "function", "return", "export", "source", "echo", "cd",
                       "ls", "mkdir", "rm", "cp", "mv", "cat", "grep", "awk", "sed"]
            stringDelimiters = ["\"", "'"]
            
        default:
            result.foregroundColor = Theme.plain
            return result
        }
        
        // Apply base color
        result.foregroundColor = Theme.plain
        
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
        
        // Highlight comments
        highlightComments(in: &result, code: code, language: lang)
        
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
}
```

### Copy Button Component

```swift
struct CopyButton: View {
    let text: String
    @Binding var copied: Bool
    
    var body: some View {
        Button(action: copy) {
            HStack(spacing: 4) {
                Image(systemName: copied ? "checkmark" : "doc.on.doc")
                    .font(.system(size: 11, weight: .medium))
                if copied {
                    Text("Copied!")
                        .font(.system(size: 11, weight: .medium))
                }
            }
            .foregroundColor(copied ? Colors.margotGreen : .white.opacity(0.5))
            .padding(.horizontal, 10)
            .padding(.vertical, 6)
            .background(Color.white.opacity(copied ? 0.1 : 0.05))
            .cornerRadius(6)
        }
    }
    
    private func copy() {
        UIPasteboard.general.string = text
        
        withAnimation(.easeInOut(duration: 0.15)) {
            copied = true
        }
        
        // Haptic feedback
        let generator = UIImpactFeedbackGenerator(style: .light)
        generator.impactOccurred()
        
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
            withAnimation(.easeInOut(duration: 0.15)) {
                copied = false
            }
        }
    }
}
```

### Final CodeBlockView

```swift
import SwiftUI

struct CodeBlockView: View {
    let language: String?
    let code: String
    
    @State private var copied = false
    
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Header bar
            HStack {
                // Language badge
                if let lang = language, !lang.isEmpty {
                    Text(lang.lowercased())
                        .font(.system(size: 11, weight: .medium, design: .monospaced))
                        .foregroundColor(.white.opacity(0.4))
                        .padding(.leading, 12)
                }
                
                Spacer()
                
                // Copy button
                CopyButton(text: code, copied: $copied)
                    .padding(.trailing, 8)
                    .padding(.vertical, 6)
            }
            .background(Color.white.opacity(0.03))
            
            // Code content with horizontal scroll
            ScrollView(.horizontal, showsIndicators: true) {
                Text(SyntaxHighlighter.highlight(code, language: language))
                    .font(.system(size: 13, design: .monospaced))
                    .textSelection(.enabled)
                    .padding(14)
                    .frame(minWidth: 0, maxWidth: .infinity, alignment: .leading)
            }
        }
        .background(Color(red: 0.07, green: 0.07, blue: 0.07))
        .cornerRadius(8)
        .overlay(
            RoundedRectangle(cornerRadius: 8)
                .stroke(Color.white.opacity(0.08), lineWidth: 1)
        )
    }
}

#Preview {
    ScrollView {
        VStack(spacing: 20) {
            CodeBlockView(language: "swift", code: """
            struct ContentView: View {
                @State private var count = 0
                
                var body: some View {
                    Button("Tap me: \\(count)") {
                        count += 1
                    }
                }
            }
            """)
            
            CodeBlockView(language: "python", code: """
            def fibonacci(n):
                if n <= 1:
                    return n
                return fibonacci(n-1) + fibonacci(n-2)
                
            # Print first 10 numbers
            for i in range(10):
                print(fibonacci(i))
            """)
            
            CodeBlockView(language: "json", code: """
            {
                "name": "Margot",
                "version": "2.0",
                "features": ["memory", "tools", "research"],
                "enabled": true
            }
            """)
            
            CodeBlockView(language: nil, code: "npm install @anthropic-ai/sdk")
        }
        .padding()
    }
    .background(Color.black)
}
```

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `Views/CodeBlockView.swift` | CREATE | Main code block component |
| `Views/CopyButton.swift` | CREATE | Reusable copy button |
| `Services/SyntaxHighlighter.swift` | CREATE | Multi-language highlighting |
| `Services/MarkdownParser.swift` | MODIFY | Integrate CodeBlockView |

---

## Testing Checklist

- [ ] Code blocks have dark background
- [ ] Language label displays correctly
- [ ] Copy button copies to clipboard
- [ ] Copied feedback shows for 2 seconds
- [ ] Haptic feedback on copy
- [ ] Monospace font renders correctly
- [ ] Long lines scroll horizontally
- [ ] Swift syntax highlighting works
- [ ] Python syntax highlighting works
- [ ] JavaScript syntax highlighting works
- [ ] JSON syntax highlighting works
- [ ] Bash syntax highlighting works
- [ ] Plain code (no language) renders in white
- [ ] Code is selectable
- [ ] Multiple code blocks in one message work

---

## Success Criteria

1. Code blocks are visually distinct from prose
2. Copy functionality works reliably
3. Syntax highlighting improves readability
4. Matches desktop visual quality

---

## Rollback

```bash
git checkout HEAD~1 -- Margot/Views/CodeBlockView.swift Margot/Services/SyntaxHighlighter.swift
```
