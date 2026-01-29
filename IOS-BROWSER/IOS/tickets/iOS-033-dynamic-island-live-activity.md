# iOS-033: Dynamic Island Integration - Live Activity Status

**Priority:** Medium  
**Effort:** High (4-6 hours)  
**Component:** New `MargotActivityWidget` extension  
**Created:** 2026-01-28  
**iOS Requirement:** iOS 16.1+ (Live Activities), iOS 16.2+ (Dynamic Island)

---

## Overview

Integrate with the Dynamic Island to show Margot's processing state. When Margot is thinking, executing tools, or streaming a response, the Dynamic Island provides a persistent, glanceable status indicator that works even when the app is in the background.

## Use Cases

### Production Mode
- **Thinking**: Animated dots or pulsing Margot logo
- **Tool Execution**: Tool icon + name (e.g., "🔍 Searching web...")
- **Streaming**: Progress indicator or word count
- **Complete**: Brief checkmark animation, then dismiss

### Debug Mode (Enhanced)
- Token count (input/output)
- API latency in ms
- Model name being used
- Memory retrieval status
- Tool call count

## Dynamic Island States

### Compact View (Pill - Default)
Small indicators on left and right of the pill:

```
┌─────────────────────────────┐
│  [M]          ●●●          │  ← Margot logo + thinking dots
└─────────────────────────────┘

┌─────────────────────────────┐
│  [M]        🔍 Web...      │  ← Tool execution
└─────────────────────────────┘
```

### Minimal View (Single Side)
When other apps use the Dynamic Island:

```
┌───┐
│ M │  ← Just the logo, pulsing green
└───┘
```

### Expanded View (Long Press)
Full details when user long-presses:

```
┌─────────────────────────────────────┐
│                                     │
│     [Margot Logo]                   │
│                                     │
│     Searching the web...            │
│     ━━━━━━━━━━━━━━━━━━━━━ 45%      │
│                                     │
│     Tools: web_search (2/3)         │
│     Elapsed: 2.3s                   │
│                                     │
└─────────────────────────────────────┘
```

### Debug Mode Expanded View

```
┌─────────────────────────────────────┐
│                                     │
│     [Margot Logo] DEBUG             │
│                                     │
│     Model: grok-3-fast              │
│     Input: 12,450 tokens            │
│     Output: 342 tokens (streaming)  │
│     Latency: 180ms TTFT             │
│                                     │
│     Tools: 2 calls                  │
│     Memory: 3 retrievals            │
│                                     │
└─────────────────────────────────────┘
```

## Technical Implementation

### 1. Create Activity Attributes

```swift
// MargotActivityAttributes.swift
import ActivityKit

struct MargotActivityAttributes: ActivityAttributes {
    // Static data that doesn't change during the activity
    public struct ContentState: Codable, Hashable {
        var status: ProcessingStatus
        var toolName: String?
        var progress: Double?  // 0.0 - 1.0
        var elapsedSeconds: Double
        
        // Debug mode fields
        var isDebugMode: Bool
        var inputTokens: Int?
        var outputTokens: Int?
        var modelName: String?
        var latencyMs: Int?
        var toolCallCount: Int?
    }
    
    // Fixed context
    var conversationId: String
    var startTime: Date
}

enum ProcessingStatus: String, Codable {
    case thinking
    case toolExecution
    case streaming
    case complete
    case error
}
```

### 2. Create Widget Extension

Add new target: `MargotWidgetExtension`

```swift
// MargotLiveActivity.swift
import WidgetKit
import SwiftUI

struct MargotLiveActivity: Widget {
    var body: some WidgetConfiguration {
        ActivityConfiguration(for: MargotActivityAttributes.self) { context in
            // Lock screen / banner view
            LockScreenView(context: context)
        } dynamicIsland: { context in
            DynamicIsland {
                // Expanded view regions
                DynamicIslandExpandedRegion(.leading) {
                    MargotLogoView()
                }
                DynamicIslandExpandedRegion(.trailing) {
                    StatusIconView(status: context.state.status)
                }
                DynamicIslandExpandedRegion(.center) {
                    ExpandedContentView(context: context)
                }
                DynamicIslandExpandedRegion(.bottom) {
                    if context.state.isDebugMode {
                        DebugInfoView(context: context)
                    } else {
                        ProgressBarView(progress: context.state.progress)
                    }
                }
            } compactLeading: {
                // Left side of pill
                Image("MargotLogoSmall")
                    .resizable()
                    .frame(width: 20, height: 20)
            } compactTrailing: {
                // Right side of pill
                CompactStatusView(context: context)
            } minimal: {
                // Single circular view when sharing space
                Image("MargotLogoSmall")
                    .resizable()
                    .frame(width: 16, height: 16)
            }
        }
    }
}
```

### 3. Compact Status View

```swift
struct CompactStatusView: View {
    let context: ActivityViewContext<MargotActivityAttributes>
    
    var body: some View {
        switch context.state.status {
        case .thinking:
            ThinkingDotsView()
        case .toolExecution:
            HStack(spacing: 4) {
                Image(systemName: toolIcon)
                    .font(.caption2)
                if let name = context.state.toolName {
                    Text(name.prefix(8))
                        .font(.caption2)
                }
            }
        case .streaming:
            HStack(spacing: 4) {
                Image(systemName: "text.bubble")
                if let tokens = context.state.outputTokens {
                    Text("\(tokens)")
                        .font(.caption2)
                        .monospacedDigit()
                }
            }
        case .complete:
            Image(systemName: "checkmark.circle.fill")
                .foregroundColor(Color("MargotGreen"))
        case .error:
            Image(systemName: "exclamationmark.circle.fill")
                .foregroundColor(.red)
        }
    }
    
    var toolIcon: String {
        guard let tool = context.state.toolName?.lowercased() else { return "gearshape" }
        if tool.contains("search") { return "magnifyingglass" }
        if tool.contains("calendar") { return "calendar" }
        if tool.contains("email") || tool.contains("gmail") { return "envelope" }
        if tool.contains("drive") { return "folder" }
        if tool.contains("analytics") || tool.contains("ga4") { return "chart.bar" }
        return "gearshape"
    }
}
```

### 4. Thinking Dots Animation

```swift
struct ThinkingDotsView: View {
    @State private var animationPhase = 0
    
    let timer = Timer.publish(every: 0.3, on: .main, in: .common).autoconnect()
    
    var body: some View {
        HStack(spacing: 3) {
            ForEach(0..<3) { index in
                Circle()
                    .fill(Color("MargotGreen"))
                    .frame(width: 6, height: 6)
                    .opacity(animationPhase == index ? 1.0 : 0.3)
            }
        }
        .onReceive(timer) { _ in
            animationPhase = (animationPhase + 1) % 3
        }
    }
}
```

### 5. Start/Update/End Activity from App

```swift
// In ChatViewModel.swift or dedicated ActivityManager

import ActivityKit

class MargotActivityManager {
    static let shared = MargotActivityManager()
    
    private var currentActivity: Activity<MargotActivityAttributes>?
    
    func startProcessing(conversationId: String, isDebugMode: Bool = false) {
        guard ActivityAuthorizationInfo().areActivitiesEnabled else { return }
        
        let attributes = MargotActivityAttributes(
            conversationId: conversationId,
            startTime: Date()
        )
        
        let initialState = MargotActivityAttributes.ContentState(
            status: .thinking,
            toolName: nil,
            progress: nil,
            elapsedSeconds: 0,
            isDebugMode: isDebugMode,
            inputTokens: nil,
            outputTokens: nil,
            modelName: nil,
            latencyMs: nil,
            toolCallCount: nil
        )
        
        do {
            currentActivity = try Activity.request(
                attributes: attributes,
                content: .init(state: initialState, staleDate: nil),
                pushType: nil  // Use local updates, not push
            )
        } catch {
            print("Failed to start Live Activity: \(error)")
        }
    }
    
    func updateToolExecution(toolName: String, progress: Double? = nil) {
        Task {
            let state = MargotActivityAttributes.ContentState(
                status: .toolExecution,
                toolName: toolName,
                progress: progress,
                elapsedSeconds: elapsedTime,
                isDebugMode: currentActivity?.content.state.isDebugMode ?? false,
                inputTokens: nil,
                outputTokens: nil,
                modelName: nil,
                latencyMs: nil,
                toolCallCount: (currentActivity?.content.state.toolCallCount ?? 0) + 1
            )
            await currentActivity?.update(using: state)
        }
    }
    
    func updateStreaming(outputTokens: Int, latencyMs: Int? = nil) {
        Task {
            var state = currentActivity?.content.state ?? defaultState
            state.status = .streaming
            state.outputTokens = outputTokens
            state.latencyMs = latencyMs
            state.elapsedSeconds = elapsedTime
            await currentActivity?.update(using: state)
        }
    }
    
    func complete() {
        Task {
            var state = currentActivity?.content.state ?? defaultState
            state.status = .complete
            await currentActivity?.update(using: state)
            
            // Dismiss after brief delay
            try? await Task.sleep(nanoseconds: 1_500_000_000)  // 1.5 seconds
            await currentActivity?.end(nil, dismissalPolicy: .immediate)
            currentActivity = nil
        }
    }
    
    func error() {
        Task {
            var state = currentActivity?.content.state ?? defaultState
            state.status = .error
            await currentActivity?.update(using: state)
            
            try? await Task.sleep(nanoseconds: 2_000_000_000)  // 2 seconds
            await currentActivity?.end(nil, dismissalPolicy: .immediate)
            currentActivity = nil
        }
    }
    
    private var elapsedTime: Double {
        guard let start = currentActivity?.attributes.startTime else { return 0 }
        return Date().timeIntervalSince(start)
    }
}
```

### 6. Integration with SSE Streaming

```swift
// In APIClient.swift or ChatViewModel.swift

func handleSSEEvent(_ event: SSEEvent) {
    switch event.type {
    case "thinking":
        MargotActivityManager.shared.startProcessing(
            conversationId: currentConversationId,
            isDebugMode: SettingsManager.shared.debugMode
        )
        
    case "tool_start":
        if let toolName = event.data["tool_name"] as? String {
            MargotActivityManager.shared.updateToolExecution(toolName: toolName)
        }
        
    case "content":
        // Update streaming token count
        outputTokenCount += estimateTokens(event.data["content"] as? String ?? "")
        MargotActivityManager.shared.updateStreaming(outputTokens: outputTokenCount)
        
    case "done":
        MargotActivityManager.shared.complete()
        
    case "error":
        MargotActivityManager.shared.error()
    }
}
```

## Project Setup Requirements

### 1. Add Widget Extension Target

1. File → New → Target
2. Select "Widget Extension"
3. Name: `MargotWidgetExtension`
4. Uncheck "Include Configuration Intent"
5. Check "Include Live Activity"

### 2. Enable Live Activities in Info.plist

```xml
<!-- Main app Info.plist -->
<key>NSSupportsLiveActivities</key>
<true/>
```

### 3. Add App Group (for shared data)

1. Add App Group capability to both main app and widget
2. Group identifier: `group.ai.margot.shared`

### 4. Asset Catalog

Add to widget's asset catalog:
- `MargotLogoSmall` - 20x20, 40x40 (@2x), 60x60 (@3x)
- `MargotGreen` color

## Acceptance Criteria

### Basic Functionality
- [ ] Live Activity starts when Margot begins processing
- [ ] Dynamic Island shows thinking animation during processing
- [ ] Tool execution shows tool name and icon
- [ ] Streaming shows token count or progress
- [ ] Activity dismisses after completion
- [ ] Works when app is backgrounded

### Debug Mode
- [ ] Toggle in Settings enables debug mode
- [ ] Expanded view shows token counts
- [ ] Shows model name and latency
- [ ] Shows tool call count

### Polish
- [ ] Animations are smooth (60fps)
- [ ] Thinking dots animate correctly
- [ ] Colors match Margot theme
- [ ] Graceful fallback on devices without Dynamic Island

## Files to Create

```
Margot/
├── MargotWidgetExtension/
│   ├── MargotWidgetExtension.swift
│   ├── MargotLiveActivity.swift
│   ├── Views/
│   │   ├── CompactStatusView.swift
│   │   ├── ExpandedContentView.swift
│   │   ├── DebugInfoView.swift
│   │   ├── ThinkingDotsView.swift
│   │   └── ProgressBarView.swift
│   ├── Assets.xcassets/
│   └── Info.plist
├── Shared/
│   └── MargotActivityAttributes.swift
└── Margot/
    └── Services/
        └── MargotActivityManager.swift
```

## Files to Modify

- `Margot/Services/APIClient.swift` - Trigger activity updates on SSE events
- `Margot/ViewModels/ChatViewModel.swift` - Start/stop activity lifecycle
- `Margot/Views/SettingsView.swift` - Add debug mode toggle
- `Margot.xcodeproj` - Add widget extension target

## Testing

1. Send message on iPhone 14 Pro or newer
2. Verify Dynamic Island shows thinking animation
3. Ask question requiring tools (web search)
4. Verify tool name appears in Dynamic Island
5. Verify streaming progress updates
6. Background app during processing
7. Verify Dynamic Island persists and updates
8. Enable debug mode in settings
9. Long-press Dynamic Island to see expanded debug info
10. Test on device without Dynamic Island (should gracefully skip)

## Future Enhancements

- Push notification updates for long-running tasks
- Lock screen widget showing last response preview
- Haptic feedback on completion
- Custom animations for different tool types
- Audio cue option when complete (while backgrounded)

## Notes

This is a premium feature that showcases iOS platform integration. The Dynamic Island is underutilized by most apps, so this would be a differentiator for Margot. 

Start with basic thinking/complete states, then iterate on tool-specific UI and debug mode features.

## References

- [Apple Live Activities Documentation](https://developer.apple.com/documentation/activitykit/displaying-live-data-with-live-activities)
- [Dynamic Island Human Interface Guidelines](https://developer.apple.com/design/human-interface-guidelines/live-activities)
- [ActivityKit Framework](https://developer.apple.com/documentation/activitykit)
