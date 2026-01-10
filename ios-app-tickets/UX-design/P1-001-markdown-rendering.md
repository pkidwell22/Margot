# P1-001: Markdown Rendering

**Priority**: P1 - High
**Effort**: Medium (4-6 hours)
**Dependencies**: None

---

## Overview

Implement markdown rendering for assistant messages to properly display formatted text including bold, italic, links, lists, headers, and inline code.

## Current State

- Messages render as plain text
- Markdown syntax visible to users (**, *, `, etc.)
- Links not tappable
- Lists appear as plain text with asterisks

## Target State

- Full markdown rendering matching desktop
- Bold, italic, strikethrough
- Ordered and unordered lists
- Headers (h1-h4)
- Links (tappable, opens Safari)
- Inline code with styling
- Block quotes
- Horizontal rules

---

## Technical Design

### Option A: Native AttributedString (Recommended)

iOS 15+ supports markdown in AttributedString natively. This is lightweight and performant.

```swift
import SwiftUI

struct MarkdownText: View {
    let content: String
    
    var body: some View {
        Text(attributedContent)
            .textSelection(.enabled)
    }
    
    private var attributedContent: AttributedString {
        do {
            var attributed = try AttributedString(markdown: content, options: .init(
                allowsExtendedAttributes: true,
                interpretedSyntax: .inlineOnlyPreservingWhitespace,
                failurePolicy: .returnPartiallyParsedIfPossible
            ))
            
            // Style links
            for run in attributed.runs {
                if run.link != nil {
                    attributed[run.range].foregroundColor = Colors.margotGreen
                    attributed[run.range].underlineStyle = .single
                }
            }
            
            return attributed
        } catch {
            return AttributedString(content)
        }
    }
}
```

**Limitations**: Native AttributedString doesn't support code blocks or complex structures. Need hybrid approach.

### Option B: Hybrid Approach (Recommended for full support)

Parse markdown into segments and render appropriate views for each.

### New Model: `MarkdownSegment.swift`

```swift
import Foundation

enum MarkdownSegment: Identifiable {
    case text(String)
    case codeBlock(language: String?, code: String)
    case inlineCode(String)
    case header(level: Int, text: String)
    case list(items: [String], ordered: Bool)
    case blockquote(String)
    case horizontalRule
    case image(url: String, alt: String?)
    
    var id: String {
        switch self {
        case .text(let s): return "text-\(s.hashValue)"
        case .codeBlock(_, let c): return "code-\(c.hashValue)"
        case .inlineCode(let s): return "inline-\(s.hashValue)"
        case .header(let l, let t): return "h\(l)-\(t.hashValue)"
        case .list(let items, _): return "list-\(items.hashValue)"
        case .blockquote(let s): return "quote-\(s.hashValue)"
        case .horizontalRule: return "hr-\(UUID().uuidString)"
        case .image(let u, _): return "img-\(u.hashValue)"
        }
    }
}
```

### New Service: `MarkdownParser.swift`

```swift
import Foundation

struct MarkdownParser {
    
    /// Parse markdown string into renderable segments
    static func parse(_ markdown: String) -> [MarkdownSegment] {
        var segments: [MarkdownSegment] = []
        let lines = markdown.components(separatedBy: "\n")
        var i = 0
        var currentText = ""
        
        while i < lines.count {
            let line = lines[i]
            
            // Code block (```)
            if line.hasPrefix("```") {
                // Flush accumulated text
                if !currentText.isEmpty {
                    segments.append(.text(currentText.trimmingCharacters(in: .whitespacesAndNewlines)))
                    currentText = ""
                }
                
                let language = String(line.dropFirst(3)).trimmingCharacters(in: .whitespaces)
                var codeLines: [String] = []
                i += 1
                
                while i < lines.count && !lines[i].hasPrefix("```") {
                    codeLines.append(lines[i])
                    i += 1
                }
                
                segments.append(.codeBlock(
                    language: language.isEmpty ? nil : language,
                    code: codeLines.joined(separator: "\n")
                ))
                i += 1
                continue
            }
            
            // Header (#, ##, etc.)
            if let headerMatch = line.firstMatch(of: /^(#{1,6})\s+(.+)$/) {
                if !currentText.isEmpty {
                    segments.append(.text(currentText.trimmingCharacters(in: .whitespacesAndNewlines)))
                    currentText = ""
                }
                
                let level = headerMatch.1.count
                let text = String(headerMatch.2)
                segments.append(.header(level: level, text: text))
                i += 1
                continue
            }
            
            // Horizontal rule
            if line.trimmingCharacters(in: .whitespaces).matches(of: /^[-*_]{3,}$/).count > 0 {
                if !currentText.isEmpty {
                    segments.append(.text(currentText.trimmingCharacters(in: .whitespacesAndNewlines)))
                    currentText = ""
                }
                segments.append(.horizontalRule)
                i += 1
                continue
            }
            
            // Unordered list
            if line.hasPrefix("- ") || line.hasPrefix("* ") || line.hasPrefix("• ") {
                if !currentText.isEmpty {
                    segments.append(.text(currentText.trimmingCharacters(in: .whitespacesAndNewlines)))
                    currentText = ""
                }
                
                var items: [String] = []
                while i < lines.count {
                    let listLine = lines[i]
                    if listLine.hasPrefix("- ") || listLine.hasPrefix("* ") || listLine.hasPrefix("• ") {
                        items.append(String(listLine.dropFirst(2)))
                        i += 1
                    } else if listLine.isEmpty {
                        i += 1
                        break
                    } else {
                        break
                    }
                }
                
                segments.append(.list(items: items, ordered: false))
                continue
            }
            
            // Ordered list
            if let _ = line.firstMatch(of: /^\d+\.\s+/) {
                if !currentText.isEmpty {
                    segments.append(.text(currentText.trimmingCharacters(in: .whitespacesAndNewlines)))
                    currentText = ""
                }
                
                var items: [String] = []
                while i < lines.count {
                    let listLine = lines[i]
                    if let match = listLine.firstMatch(of: /^\d+\.\s+(.+)$/) {
                        items.append(String(match.1))
                        i += 1
                    } else if listLine.isEmpty {
                        i += 1
                        break
                    } else {
                        break
                    }
                }
                
                segments.append(.list(items: items, ordered: true))
                continue
            }
            
            // Blockquote
            if line.hasPrefix("> ") {
                if !currentText.isEmpty {
                    segments.append(.text(currentText.trimmingCharacters(in: .whitespacesAndNewlines)))
                    currentText = ""
                }
                
                var quoteLines: [String] = []
                while i < lines.count && lines[i].hasPrefix("> ") {
                    quoteLines.append(String(lines[i].dropFirst(2)))
                    i += 1
                }
                
                segments.append(.blockquote(quoteLines.joined(separator: "\n")))
                continue
            }
            
            // Regular text
            currentText += line + "\n"
            i += 1
        }
        
        // Flush remaining text
        if !currentText.isEmpty {
            segments.append(.text(currentText.trimmingCharacters(in: .whitespacesAndNewlines)))
        }
        
        return segments
    }
}
```

### New View: `MarkdownView.swift`

```swift
import SwiftUI

struct MarkdownView: View {
    let content: String
    
    private var segments: [MarkdownSegment] {
        MarkdownParser.parse(content)
    }
    
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            ForEach(segments) { segment in
                renderSegment(segment)
            }
        }
    }
    
    @ViewBuilder
    private func renderSegment(_ segment: MarkdownSegment) -> some View {
        switch segment {
        case .text(let text):
            InlineMarkdownText(text: text)
            
        case .codeBlock(let language, let code):
            CodeBlockView(language: language, code: code)
            
        case .inlineCode(let code):
            Text(code)
                .font(.system(.body, design: .monospaced))
                .padding(.horizontal, 6)
                .padding(.vertical, 2)
                .background(Color.white.opacity(0.1))
                .cornerRadius(4)
            
        case .header(let level, let text):
            Text(text)
                .font(headerFont(for: level))
                .fontWeight(.bold)
                .foregroundColor(.white)
            
        case .list(let items, let ordered):
            ListView(items: items, ordered: ordered)
            
        case .blockquote(let text):
            HStack(spacing: 12) {
                Rectangle()
                    .fill(Colors.margotGreen.opacity(0.5))
                    .frame(width: 3)
                
                InlineMarkdownText(text: text)
                    .foregroundColor(.white.opacity(0.8))
                    .italic()
            }
            .padding(.vertical, 4)
            
        case .horizontalRule:
            Divider()
                .background(Color.white.opacity(0.2))
                .padding(.vertical, 8)
            
        case .image(let url, _):
            AsyncImage(url: URL(string: url)) { image in
                image
                    .resizable()
                    .aspectRatio(contentMode: .fit)
                    .cornerRadius(8)
            } placeholder: {
                ProgressView()
            }
        }
    }
    
    private func headerFont(for level: Int) -> Font {
        switch level {
        case 1: return .title
        case 2: return .title2
        case 3: return .title3
        case 4: return .headline
        default: return .subheadline
        }
    }
}

struct InlineMarkdownText: View {
    let text: String
    
    var body: some View {
        Text(attributedText)
            .foregroundColor(.white)
            .textSelection(.enabled)
    }
    
    private var attributedText: AttributedString {
        do {
            var result = try AttributedString(markdown: text, options: .init(
                interpretedSyntax: .inlineOnlyPreservingWhitespace,
                failurePolicy: .returnPartiallyParsedIfPossible
            ))
            
            // Style inline code
            // Note: This is handled by AttributedString for basic markdown
            
            // Style links
            for run in result.runs {
                if run.link != nil {
                    result[run.range].foregroundColor = Colors.margotGreen
                }
            }
            
            return result
        } catch {
            return AttributedString(text)
        }
    }
}

struct ListView: View {
    let items: [String]
    let ordered: Bool
    
    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(Array(items.enumerated()), id: \.offset) { index, item in
                HStack(alignment: .top, spacing: 8) {
                    if ordered {
                        Text("\(index + 1).")
                            .foregroundColor(Colors.margotGreen)
                            .frame(width: 24, alignment: .trailing)
                    } else {
                        Text("•")
                            .foregroundColor(Colors.margotGreen)
                            .frame(width: 24, alignment: .center)
                    }
                    
                    InlineMarkdownText(text: item)
                }
            }
        }
    }
}

#Preview {
    ScrollView {
        MarkdownView(content: """
        # Header 1
        
        This is **bold** and *italic* text with `inline code`.
        
        ## Header 2
        
        - First item
        - Second item with **bold**
        - Third item
        
        1. Ordered one
        2. Ordered two
        3. Ordered three
        
        > This is a blockquote
        > with multiple lines
        
        ---
        
        Check out [this link](https://example.com)
        
        ```swift
        let x = 42
        print(x)
        ```
        """)
        .padding()
    }
    .background(Color.black)
}
```

### Integration: Update `MessageBubble.swift`

```swift
struct MessageBubble: View {
    let message: Message
    
    var body: some View {
        HStack {
            if message.role == .user {
                Spacer()
            }
            
            VStack(alignment: message.role == .user ? .trailing : .leading) {
                if message.role == .assistant {
                    // Use markdown rendering for assistant messages
                    MarkdownView(content: message.content)
                        .frame(maxWidth: .infinity, alignment: .leading)
                } else {
                    // Plain text for user messages
                    Text(message.content)
                        .foregroundColor(.white)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(
                message.role == .user 
                    ? Colors.margotGreen.opacity(0.2)
                    : Color.white.opacity(0.05)
            )
            .cornerRadius(16)
            
            if message.role == .assistant {
                Spacer()
            }
        }
    }
}
```

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `Models/MarkdownSegment.swift` | CREATE | Segment types enum |
| `Services/MarkdownParser.swift` | CREATE | Markdown parsing logic |
| `Views/MarkdownView.swift` | CREATE | Main markdown renderer |
| `Views/InlineMarkdownText.swift` | CREATE | Inline text renderer |
| `Views/ListView.swift` | CREATE | List component |
| `Views/MessageBubble.swift` | MODIFY | Use MarkdownView |

---

## Testing Checklist

- [ ] Bold text renders correctly
- [ ] Italic text renders correctly
- [ ] Bold + italic combination works
- [ ] Inline code has monospace styling
- [ ] Links are tappable and open Safari
- [ ] Unordered lists display with bullets
- [ ] Ordered lists display with numbers
- [ ] Headers render at different sizes
- [ ] Blockquotes have left border
- [ ] Horizontal rules display
- [ ] Code blocks render (separate ticket)
- [ ] Mixed content renders in order
- [ ] Long messages scroll properly
- [ ] Text is selectable

---

## Test Strings

```markdown
# Header 1

This is **bold** and *italic* and ***both***.

Here's `inline code` in a sentence.

## Lists

- Item one
- Item two with **bold**
- Item three

1. First
2. Second
3. Third

> This is a quote
> spanning lines

---

Check [this link](https://anthropic.com) out.
```

---

## Success Criteria

1. All basic markdown elements render correctly
2. Links are functional
3. Rendering is performant (no lag on long messages)
4. Matches desktop visual style

---

## Rollback

```bash
git checkout HEAD~1 -- Margot/Views/MarkdownView.swift Margot/Services/MarkdownParser.swift
```
