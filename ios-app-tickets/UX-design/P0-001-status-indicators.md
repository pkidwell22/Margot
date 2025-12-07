# P0-001: Real-Time Status Indicators

**Priority**: P0 - Critical
**Effort**: Medium (4-6 hours)
**Dependencies**: None (uses existing SSE stream)

---

## Overview

Implement real-time status indicators showing users what Margot is doing during multi-step workflows. Critical for mobile UX since users can't see terminal logs.

## Current State

- iOS app shows streaming text but no indication of background activity
- Users see "Pending..." or nothing during tool execution
- No visual feedback during thinking/reasoning phases
- Desktop has terminal visibility; mobile has none

## Target State

- Animated indicator during any AI activity
- Current action text ("Searching web...", "Analyzing data...", "Running 3 tools...")
- Smooth transitions between states
- Disappears cleanly when response completes

---

## Technical Design

### SSE Event Types to Handle

The backend already sends status events. Parse these in `SSEParser.swift`:

```swift
enum MargotStatus: String, Codable {
    case thinking = "thinking"
    case toolCall = "tool_call"
    case toolResult = "tool_result"
    case generating = "generating"
    case complete = "complete"
    case error = "error"
}

struct StatusEvent: Codable {
    let status: MargotStatus
    let tool_name: String?      // Present for tool_call
    let tool_count: Int?        // Present for parallel tool calls
    let iteration: Int?         // ReAct loop iteration (1-15)
}
```

### New Model: `WorkflowStatus.swift`

```swift
import Foundation

@Observable
class WorkflowStatus {
    var isActive: Bool = false
    var currentStatus: MargotStatus = .thinking
    var statusText: String = ""
    var toolsInProgress: [String] = []
    var currentIteration: Int = 0
    
    var displayText: String {
        switch currentStatus {
        case .thinking:
            return "Thinking..."
        case .toolCall:
            if toolsInProgress.count > 1 {
                return "Running \(toolsInProgress.count) tools..."
            } else if let tool = toolsInProgress.first {
                return formatToolName(tool)
            }
            return "Executing..."
        case .toolResult:
            return "Processing results..."
        case .generating:
            return "Writing response..."
        case .complete, .error:
            return ""
        }
    }
    
    private func formatToolName(_ tool: String) -> String {
        // Convert tool_name to user-friendly text
        let mappings: [String: String] = [
            "web_search": "Searching the web...",
            "firecrawl_search": "Searching the web...",
            "read_file": "Reading file...",
            "write_file": "Writing file...",
            "list_directory": "Browsing files...",
            "gmail_send": "Sending email...",
            "gmail_search": "Searching emails...",
            "calendar_list": "Checking calendar...",
            "ga4_report": "Pulling analytics...",
            "github_search": "Searching GitHub...",
            "nano_banana": "Generating image...",
            "veo_generate": "Creating video...",
            "deep_research": "Deep researching..."
        ]
        return mappings[tool] ?? "Working..."
    }
    
    func update(from event: StatusEvent) {
        currentStatus = event.status
        
        if let toolName = event.tool_name {
            if !toolsInProgress.contains(toolName) {
                toolsInProgress.append(toolName)
            }
        }
        
        if let iteration = event.iteration {
            currentIteration = iteration
        }
        
        switch event.status {
        case .thinking, .toolCall, .toolResult, .generating:
            isActive = true
        case .complete, .error:
            isActive = false
            toolsInProgress.removeAll()
            currentIteration = 0
        }
    }
    
    func reset() {
        isActive = false
        currentStatus = .thinking
        toolsInProgress.removeAll()
        currentIteration = 0
    }
}
```

### New View: `StatusIndicatorView.swift`

```swift
import SwiftUI

struct StatusIndicatorView: View {
    let status: WorkflowStatus
    
    var body: some View {
        if status.isActive {
            HStack(spacing: 8) {
                // Animated dots
                ThinkingDotsView()
                
                // Status text
                Text(status.displayText)
                    .font(.system(size: 14, weight: .medium))
                    .foregroundColor(.white.opacity(0.7))
                
                Spacer()
                
                // Iteration badge (if in ReAct loop)
                if status.currentIteration > 0 {
                    Text("Step \(status.currentIteration)")
                        .font(.system(size: 12, weight: .medium))
                        .foregroundColor(Colors.margotGreen)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 4)
                        .background(Colors.margotGreen.opacity(0.15))
                        .cornerRadius(8)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(Color.white.opacity(0.05))
            .cornerRadius(12)
            .transition(.opacity.combined(with: .move(edge: .bottom)))
        }
    }
}

struct ThinkingDotsView: View {
    @State private var animationPhase: Int = 0
    
    let timer = Timer.publish(every: 0.3, on: .main, in: .common).autoconnect()
    
    var body: some View {
        HStack(spacing: 4) {
            ForEach(0..<3, id: \.self) { index in
                Circle()
                    .fill(Colors.margotGreen)
                    .frame(width: 6, height: 6)
                    .opacity(animationPhase == index ? 1.0 : 0.3)
            }
        }
        .onReceive(timer) { _ in
            withAnimation(.easeInOut(duration: 0.2)) {
                animationPhase = (animationPhase + 1) % 3
            }
        }
    }
}

#Preview {
    let status = WorkflowStatus()
    status.isActive = true
    status.currentStatus = .toolCall
    status.toolsInProgress = ["web_search"]
    status.currentIteration = 2
    
    return StatusIndicatorView(status: status)
        .padding()
        .background(Color.black)
}
```

### Integration Points

#### 1. Update `ChatViewModel.swift`

```swift
@Observable
@MainActor
class ChatViewModel {
    // ... existing properties ...
    
    var workflowStatus = WorkflowStatus()
    
    // Add to handleSSEEvent method:
    func handleSSEEvent(_ event: SSEEvent) {
        switch event.type {
        case .status:
            if let statusEvent = parseStatusEvent(event.data) {
                workflowStatus.update(from: statusEvent)
            }
        case .content:
            // existing content handling
            workflowStatus.currentStatus = .generating
        case .done:
            workflowStatus.reset()
        case .error:
            workflowStatus.reset()
        }
    }
    
    private func parseStatusEvent(_ data: String) -> StatusEvent? {
        guard let jsonData = data.data(using: .utf8) else { return nil }
        return try? JSONDecoder().decode(StatusEvent.self, from: jsonData)
    }
}
```

#### 2. Update `ChatView.swift`

```swift
var body: some View {
    VStack(spacing: 0) {
        // Messages scroll view
        ScrollView { ... }
        
        // Status indicator (above input)
        StatusIndicatorView(status: viewModel.workflowStatus)
            .padding(.horizontal, 16)
            .padding(.bottom, 8)
            .animation(.easeInOut(duration: 0.2), value: viewModel.workflowStatus.isActive)
        
        // Chat input
        ChatInput(...)
    }
}
```

#### 3. Update `SSEParser.swift`

Add status event parsing:

```swift
func parse(_ data: Data) -> [SSEEvent] {
    // ... existing parsing ...
    
    // Add case for status events
    if eventType == "status" {
        return SSEEvent(type: .status, data: eventData)
    }
}
```

---

## Backend Requirements

Verify these events are being sent from `margot-backend/app/services/chat_service.py`:

```python
# During ReAct loop
yield f"event: status\ndata: {json.dumps({'status': 'thinking', 'iteration': iteration})}\n\n"

# Before tool call
yield f"event: status\ndata: {json.dumps({'status': 'tool_call', 'tool_name': tool_name})}\n\n"

# After tool result
yield f"event: status\ndata: {json.dumps({'status': 'tool_result', 'tool_name': tool_name})}\n\n"

# During response generation
yield f"event: status\ndata: {json.dumps({'status': 'generating'})}\n\n"

# On completion
yield f"event: status\ndata: {json.dumps({'status': 'complete'})}\n\n"
```

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `Models/WorkflowStatus.swift` | CREATE | Status tracking model |
| `Models/StatusEvent.swift` | CREATE | SSE status event model |
| `Views/StatusIndicatorView.swift` | CREATE | Animated status UI |
| `ViewModels/ChatViewModel.swift` | MODIFY | Add workflowStatus property |
| `Services/SSEParser.swift` | MODIFY | Parse status events |
| `Views/ChatView.swift` | MODIFY | Add StatusIndicatorView |

---

## Testing Checklist

- [ ] Status appears when sending a message
- [ ] "Thinking..." shows during initial processing
- [ ] Tool names display correctly during execution
- [ ] Multiple parallel tools show count ("Running 3 tools...")
- [ ] Step counter shows ReAct iteration
- [ ] Status disappears on completion
- [ ] Status disappears on error
- [ ] Animation is smooth (60fps)
- [ ] Status persists correctly during long workflows
- [ ] Cancel button still works during status display

---

## Success Criteria

1. Users always know Margot is working (no blank/frozen UI)
2. Specific tool actions are visible
3. Multi-step workflows show progress
4. Performance: No UI lag from status updates

---

## Rollback

Revert files to previous commit if issues arise:
```bash
git checkout HEAD~1 -- Margot/Models/WorkflowStatus.swift Margot/Views/StatusIndicatorView.swift
```
