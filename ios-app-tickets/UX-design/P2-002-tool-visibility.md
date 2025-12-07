# P2-002: Tool Visibility & Call Display

**Priority**: P2 - Medium
**Effort**: Medium (4-6 hours)
**Dependencies**: P0-001 (Status Indicators)

---

## Overview

Display tool calls and their results in the chat interface, giving users transparency into what Margot is doing. Shows collapsible sections for each tool invocation with inputs and outputs.

## Current State

- Tools execute invisibly
- Users only see final text response
- No visibility into what tools were called
- No way to see tool inputs or outputs

## Target State

- Collapsible tool call sections in chat
- Tool name with icon
- Expandable input parameters
- Expandable output/results
- Timing information
- Visual distinction from regular messages

---

## Technical Design

### SSE Tool Events

Backend sends tool call events that need to be captured:

```json
// Tool call initiated
{
  "event": "tool_call",
  "data": {
    "id": "call_abc123",
    "name": "web_search",
    "arguments": {
      "query": "latest AI news"
    }
  }
}

// Tool result received
{
  "event": "tool_result", 
  "data": {
    "id": "call_abc123",
    "name": "web_search",
    "result": { ... },
    "duration_ms": 1234
  }
}
```

### New Model: `ToolCall.swift`

```swift
import Foundation

struct ToolCall: Identifiable, Codable {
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
struct AnyCodable: Codable {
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
}
```

### New View: `ToolCallView.swift`

```swift
import SwiftUI

struct ToolCallView: View {
    let toolCall: ToolCall
    @State private var isExpanded = false
    
    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Header - always visible
            Button(action: { withAnimation { isExpanded.toggle() } }) {
                HStack(spacing: 10) {
                    // Tool icon
                    Image(systemName: toolCall.icon)
                        .font(.system(size: 14, weight: .medium))
                        .foregroundColor(statusColor)
                        .frame(width: 24, height: 24)
                        .background(statusColor.opacity(0.15))
                        .cornerRadius(6)
                    
                    // Tool name
                    Text(toolCall.displayName)
                        .font(.system(size: 14, weight: .medium))
                        .foregroundColor(.white)
                    
                    // Status indicator
                    if toolCall.status == .running {
                        ProgressView()
                            .scaleEffect(0.7)
                            .tint(Colors.margotGreen)
                    }
                    
                    Spacer()
                    
                    // Duration
                    if let duration = toolCall.formattedDuration {
                        Text(duration)
                            .font(.system(size: 12, design: .monospaced))
                            .foregroundColor(.white.opacity(0.4))
                    }
                    
                    // Expand/collapse chevron
                    Image(systemName: isExpanded ? "chevron.up" : "chevron.down")
                        .font(.system(size: 12, weight: .medium))
                        .foregroundColor(.white.opacity(0.4))
                }
                .padding(.horizontal, 12)
                .padding(.vertical, 10)
            }
            .buttonStyle(.plain)
            
            // Expandable content
            if isExpanded {
                VStack(alignment: .leading, spacing: 12) {
                    Divider()
                        .background(Color.white.opacity(0.1))
                    
                    // Input section
                    if !toolCall.arguments.isEmpty {
                        VStack(alignment: .leading, spacing: 6) {
                            Text("INPUT")
                                .font(.system(size: 10, weight: .bold))
                                .foregroundColor(.white.opacity(0.4))
                            
                            Text(formatJSON(toolCall.arguments))
                                .font(.system(size: 12, design: .monospaced))
                                .foregroundColor(.white.opacity(0.7))
                                .textSelection(.enabled)
                        }
                    }
                    
                    // Output section
                    if let result = toolCall.result {
                        VStack(alignment: .leading, spacing: 6) {
                            Text("OUTPUT")
                                .font(.system(size: 10, weight: .bold))
                                .foregroundColor(.white.opacity(0.4))
                            
                            Text(formatJSON(result))
                                .font(.system(size: 12, design: .monospaced))
                                .foregroundColor(.white.opacity(0.7))
                                .lineLimit(10)
                                .textSelection(.enabled)
                        }
                    }
                    
                    // Error message if failed
                    if toolCall.status == .failed {
                        HStack(spacing: 6) {
                            Image(systemName: "exclamationmark.triangle.fill")
                                .foregroundColor(.red)
                            Text("Tool call failed")
                                .font(.system(size: 12))
                                .foregroundColor(.red)
                        }
                    }
                }
                .padding(.horizontal, 12)
                .padding(.bottom, 10)
                .transition(.opacity.combined(with: .move(edge: .top)))
            }
        }
        .background(Color.white.opacity(0.03))
        .cornerRadius(10)
        .overlay(
            RoundedRectangle(cornerRadius: 10)
                .stroke(statusColor.opacity(0.2), lineWidth: 1)
        )
    }
    
    private var statusColor: Color {
        switch toolCall.status {
        case .pending, .running:
            return Colors.margotGreen
        case .completed:
            return Colors.margotGreen
        case .failed:
            return .red
        }
    }
    
    private func formatJSON(_ dict: [String: AnyCodable]) -> String {
        // Simple formatting for display
        var lines: [String] = []
        for (key, value) in dict.sorted(by: { $0.key < $1.key }) {
            let valueStr = formatValue(value.value)
            lines.append("\(key): \(valueStr)")
        }
        return lines.joined(separator: "\n")
    }
    
    private func formatValue(_ value: Any) -> String {
        switch value {
        case let string as String:
            return string.count > 100 ? String(string.prefix(100)) + "..." : string
        case let array as [Any]:
            return "[\(array.count) items]"
        case let dict as [String: Any]:
            return "{\(dict.count) fields}"
        default:
            return String(describing: value)
        }
    }
}

#Preview {
    VStack(spacing: 16) {
        ToolCallView(toolCall: ToolCall(
            id: "1",
            name: "web_search",
            arguments: ["query": AnyCodable("latest AI news 2024")],
            result: ["results": AnyCodable("Found 5 articles...")],
            status: .completed,
            durationMs: 1234,
            startedAt: Date(),
            completedAt: Date()
        ))
        
        ToolCallView(toolCall: ToolCall(
            id: "2",
            name: "gmail_send",
            arguments: [
                "to": AnyCodable("user@example.com"),
                "subject": AnyCodable("Meeting Follow-up")
            ],
            result: nil,
            status: .running,
            durationMs: nil,
            startedAt: Date(),
            completedAt: nil
        ))
        
        ToolCallView(toolCall: ToolCall(
            id: "3",
            name: "nano_banana",
            arguments: ["prompt": AnyCodable("A sunset over mountains")],
            result: nil,
            status: .failed,
            durationMs: 5000,
            startedAt: Date(),
            completedAt: Date()
        ))
    }
    .padding()
    .background(Color.black)
}
```

### New View: `ToolCallsSection.swift`

Grouped display of multiple tool calls:

```swift
import SwiftUI

struct ToolCallsSection: View {
    let toolCalls: [ToolCall]
    @State private var isCollapsed = false
    
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Section header
            Button(action: { withAnimation { isCollapsed.toggle() } }) {
                HStack {
                    Image(systemName: "wrench.and.screwdriver")
                        .font(.system(size: 12))
                        .foregroundColor(.white.opacity(0.5))
                    
                    Text("\(toolCalls.count) tool\(toolCalls.count == 1 ? "" : "s") used")
                        .font(.system(size: 12, weight: .medium))
                        .foregroundColor(.white.opacity(0.5))
                    
                    Spacer()
                    
                    Image(systemName: isCollapsed ? "chevron.right" : "chevron.down")
                        .font(.system(size: 10))
                        .foregroundColor(.white.opacity(0.4))
                }
                .padding(.horizontal, 4)
                .padding(.vertical, 6)
            }
            .buttonStyle(.plain)
            
            // Tool calls list
            if !isCollapsed {
                ForEach(toolCalls) { toolCall in
                    ToolCallView(toolCall: toolCall)
                }
            }
        }
    }
}

#Preview {
    ToolCallsSection(toolCalls: [
        ToolCall(
            id: "1",
            name: "web_search",
            arguments: ["query": AnyCodable("AI news")],
            result: ["count": AnyCodable(5)],
            status: .completed,
            durationMs: 800,
            startedAt: Date(),
            completedAt: Date()
        ),
        ToolCall(
            id: "2",
            name: "gmail_list",
            arguments: ["limit": AnyCodable(10)],
            result: ["emails": AnyCodable(10)],
            status: .completed,
            durationMs: 1200,
            startedAt: Date(),
            completedAt: Date()
        )
    ])
    .padding()
    .background(Color.black)
}
```

### Integration: Update `Message.swift`

```swift
struct Message: Identifiable, Codable {
    // ... existing properties ...
    
    var toolCalls: [ToolCall]?
}
```

### Integration: Update `ChatViewModel.swift`

```swift
@Observable
@MainActor
class ChatViewModel {
    // ... existing properties ...
    
    var activeToolCalls: [String: ToolCall] = [:]  // Track by ID
    
    func handleSSEEvent(_ event: SSEEvent) {
        switch event.type {
        case .toolCall:
            if let toolCallEvent = parseToolCallEvent(event.data) {
                let toolCall = ToolCall(
                    id: toolCallEvent.id,
                    name: toolCallEvent.name,
                    arguments: toolCallEvent.arguments,
                    result: nil,
                    status: .running,
                    durationMs: nil,
                    startedAt: Date(),
                    completedAt: nil
                )
                activeToolCalls[toolCall.id] = toolCall
                appendToolCallToMessage(toolCall)
            }
            
        case .toolResult:
            if let resultEvent = parseToolResultEvent(event.data) {
                if var toolCall = activeToolCalls[resultEvent.id] {
                    toolCall.result = resultEvent.result
                    toolCall.status = .completed
                    toolCall.durationMs = resultEvent.durationMs
                    toolCall.completedAt = Date()
                    
                    activeToolCalls[resultEvent.id] = toolCall
                    updateToolCallInMessage(toolCall)
                }
            }
            
        // ... existing cases ...
        }
    }
    
    private func appendToolCallToMessage(_ toolCall: ToolCall) {
        // Add to current assistant message or create placeholder
        if let lastIndex = messages.indices.last,
           messages[lastIndex].role == .assistant {
            var calls = messages[lastIndex].toolCalls ?? []
            calls.append(toolCall)
            messages[lastIndex].toolCalls = calls
        }
    }
    
    private func updateToolCallInMessage(_ toolCall: ToolCall) {
        // Update existing tool call with result
        for i in messages.indices.reversed() {
            if var calls = messages[i].toolCalls,
               let idx = calls.firstIndex(where: { $0.id == toolCall.id }) {
                calls[idx] = toolCall
                messages[i].toolCalls = calls
                break
            }
        }
    }
}
```

### Integration: Update `MessageBubble.swift`

```swift
struct MessageBubble: View {
    let message: Message
    
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            // Tool calls section (if any)
            if let toolCalls = message.toolCalls, !toolCalls.isEmpty {
                ToolCallsSection(toolCalls: toolCalls)
            }
            
            // Text content
            if !message.content.isEmpty {
                MarkdownView(content: message.content)
            }
            
            // Images
            if let images = message.images {
                ForEach(images) { image in
                    ChatImageView(image: image)
                }
            }
        }
        .padding()
        .background(...)
    }
}
```

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `Models/ToolCall.swift` | CREATE | Tool call model with status |
| `Views/ToolCallView.swift` | CREATE | Individual tool call display |
| `Views/ToolCallsSection.swift` | CREATE | Grouped tool calls section |
| `Models/Message.swift` | MODIFY | Add toolCalls array |
| `ViewModels/ChatViewModel.swift` | MODIFY | Track and update tool calls |
| `Views/MessageBubble.swift` | MODIFY | Include ToolCallsSection |
| `Services/SSEParser.swift` | MODIFY | Parse tool_call/tool_result events |

---

## Testing Checklist

- [ ] Tool calls appear in chat
- [ ] Tool icon and name display correctly
- [ ] Running status shows spinner
- [ ] Completed status shows duration
- [ ] Failed status shows error
- [ ] Tap expands to show input
- [ ] Tap again collapses
- [ ] Input parameters display
- [ ] Output results display (truncated)
- [ ] Multiple tool calls group together
- [ ] Section header shows count
- [ ] Section can be collapsed
- [ ] Tool calls appear before response text
- [ ] Long-running tools update in real-time

---

## Success Criteria

1. Users can see exactly what tools Margot used
2. Tool inputs and outputs are accessible
3. Performance overhead is minimal
4. Visual design is clean and non-intrusive

---

## Rollback

```bash
git checkout HEAD~1 -- Margot/Views/ToolCallView.swift Margot/Models/ToolCall.swift
```
