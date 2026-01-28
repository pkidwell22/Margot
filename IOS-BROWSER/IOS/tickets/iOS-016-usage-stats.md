# iOS-016: Capture Usage Stats from SSE Done Event

## Overview
The backend sends usage statistics (tokens, timing) with the `.done` SSE event, but the iOS app discards this data. Desktop shows this in debug overlay.

## Priority
🟢 **P3 - LOW** - Nice to have for parity, not blocking

## Estimated Effort
30 minutes

## Dependencies
- iOS-010 (Advanced Settings) - Debug toggle exists

---

## Problem

**Current:**
```swift
// ChatViewModel.swift
case .done:
    streamingState?.complete()  // Just marks complete, ignores payload
```

**Backend Sends (example):**
```json
{
  "event": "done",
  "data": {
    "usage": {
      "prompt_tokens": 1234,
      "completion_tokens": 567,
      "total_tokens": 1801
    },
    "timing": {
      "first_token_ms": 450,
      "total_ms": 3200
    }
  }
}
```

---

## Solution

### 1. Update SSEEvent Model
```swift
// Models/SSEEvent.swift
enum SSEEvent {
    // ... existing cases ...
    case done(UsageStats?)  // CHANGE from `case done`
    // ...
}

struct UsageStats: Codable {
    let promptTokens: Int?
    let completionTokens: Int?
    let totalTokens: Int?
    let firstTokenMs: Int?
    let totalMs: Int?
    
    enum CodingKeys: String, CodingKey {
        case promptTokens = "prompt_tokens"
        case completionTokens = "completion_tokens"
        case totalTokens = "total_tokens"
        case firstTokenMs = "first_token_ms"
        case totalMs = "total_ms"
    }
}
```

### 2. Update SSEParser
```swift
// Services/SSEParser.swift
private func parseEvent(type: String, data: String) -> SSEEvent? {
    switch type {
    case "done":
        // Try to parse usage stats
        if let jsonData = data.data(using: .utf8) {
            struct DonePayload: Codable {
                let usage: UsageStats?
                let timing: TimingStats?
                
                struct TimingStats: Codable {
                    let firstTokenMs: Int?
                    let totalMs: Int?
                    
                    enum CodingKeys: String, CodingKey {
                        case firstTokenMs = "first_token_ms"
                        case totalMs = "total_ms"
                    }
                }
            }
            
            if let payload = try? JSONDecoder().decode(DonePayload.self, from: jsonData) {
                var stats = payload.usage ?? UsageStats(promptTokens: nil, completionTokens: nil, totalTokens: nil, firstTokenMs: nil, totalMs: nil)
                // Merge timing if present
                if let timing = payload.timing {
                    stats = UsageStats(
                        promptTokens: stats.promptTokens,
                        completionTokens: stats.completionTokens,
                        totalTokens: stats.totalTokens,
                        firstTokenMs: timing.firstTokenMs,
                        totalMs: timing.totalMs
                    )
                }
                return .done(stats)
            }
        }
        return .done(nil)
    // ... rest unchanged
    }
}
```

### 3. Store Stats in StreamingState
```swift
// Models/StreamingState.swift
struct StreamingState {
    // ... existing properties ...
    var usageStats: UsageStats?
    
    mutating func complete(with stats: UsageStats? = nil) {
        isComplete = true
        usageStats = stats
    }
}
```

### 4. Update ChatViewModel Handler
```swift
// ChatViewModel.swift
case .done(let stats):
    streamingState?.complete(with: stats)
```

### 5. Display in Debug Overlay (Optional)
```swift
// Views/ChatView.swift
private var debugOverlay: some View {
    Group {
        if settings.showDebugInfo, let stats = lastUsageStats {
            VStack(alignment: .leading, spacing: 4) {
                if let total = stats.totalTokens {
                    Text("Tokens: \(total)")
                }
                if let ms = stats.totalMs {
                    Text("Time: \(ms)ms")
                }
                if let ttft = stats.firstTokenMs {
                    Text("TTFT: \(ttft)ms")
                }
            }
            .font(.caption.monospaced())
            .foregroundStyle(.secondary)
            .padding(8)
            .background(.ultraThinMaterial)
            .clipShape(RoundedRectangle(cornerRadius: 8))
        }
    }
}
```

---

## Files to Modify
1. `Models/SSEEvent.swift` - Add UsageStats, update done case
2. `Services/SSEParser.swift` - Parse done payload
3. `Models/StreamingState.swift` - Store stats
4. `ViewModels/ChatViewModel.swift` - Pass stats through
5. `Views/ChatView.swift` (optional) - Debug overlay

---

## Testing
1. Enable "Show Debug Info" in Advanced Settings
2. Send a message
3. After response completes, check if usage stats display
4. Verify token counts and timing match backend logs

---

## Acceptance Criteria
- [ ] UsageStats model captures backend data
- [ ] SSE parser extracts stats from done event
- [ ] Stats stored in completed message (or lastUsageStats)
- [ ] Debug overlay shows stats when enabled
