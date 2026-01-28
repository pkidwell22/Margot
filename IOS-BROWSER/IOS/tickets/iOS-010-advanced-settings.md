# iOS-010: Advanced Settings & Configuration (Phase 2)

## Overview
Enhanced settings for power users: additional model options, advanced feature flags, and debug/diagnostic tools.

## Priority
🟢 **Phase 2** - Nice-to-have after core MVP

## Estimated Effort
~1.5 hours

## Dependencies
- iOS-001 through iOS-008 (Core MVP complete)

---

## Scope

This ticket covers:
1. Additional feature toggles (Freya, Nano Banana, Veo, Browser Control)
2. Model selection (if backend supports multiple)
3. Temperature/max tokens sliders
4. Debug panel for developers
5. Log export functionality

---

## Requirements

### 1. Update AppSettings with Advanced Options
```swift
@MainActor
@Observable
final class AppSettings {
    // ... existing settings ...
    
    // MARK: - Advanced Feature Toggles
    
    @ObservationIgnored
    @AppStorage("useFreya") var useFreya = false  // Coding agent
    
    @ObservationIgnored
    @AppStorage("useNanoBanana") var useNanoBanana = false  // Image generation
    
    @ObservationIgnored
    @AppStorage("useVeo") var useVeo = false  // Video generation
    
    @ObservationIgnored
    @AppStorage("useBrowserControl") var useBrowserControl = false  // Browser automation
    
    // MARK: - Model Settings
    
    @ObservationIgnored
    @AppStorage("temperature") var temperature: Double = 0.3
    
    @ObservationIgnored
    @AppStorage("maxTokens") var maxTokens: Int = 4096
    
    // MARK: - Debug
    
    @ObservationIgnored
    @AppStorage("showDebugInfo") var showDebugInfo = false
}
```

### 2. Update ChatRequest
```swift
struct ChatRequest: Codable {
    // ... existing fields ...
    
    // Advanced agent modes
    var useFreya: Bool = false
    var useNanoBanana: Bool = false
    var useVeo: Bool = false
    var useBrowserControl: Bool = false
    
    enum CodingKeys: String, CodingKey {
        // ... existing keys ...
        case useFreya = "use_freya"
        case useNanoBanana = "use_nano_banana"
        case useVeo = "use_veo"
        case useBrowserControl = "use_browser_control"
    }
}
```

### 3. Views/AdvancedSettingsView.swift
```swift
struct AdvancedSettingsView: View {
    @Environment(AppSettings.self) private var settings
    @Environment(\.dismiss) private var dismiss
    
    var body: some View {
        NavigationStack {
            List {
                // Specialized Agents
                Section {
                    ToggleRow(
                        title: "Freya (Coding)",
                        subtitle: "Use MiniMax-M2 for code generation",
                        systemImage: "chevron.left.forwardslash.chevron.right",
                        isOn: Binding(get: { settings.useFreya }, set: { settings.useFreya = $0 })
                    )
                    
                    ToggleRow(
                        title: "Nano Banana",
                        subtitle: "AI image generation",
                        systemImage: "photo.artframe",
                        isOn: Binding(get: { settings.useNanoBanana }, set: { settings.useNanoBanana = $0 })
                    )
                    
                    ToggleRow(
                        title: "Veo",
                        subtitle: "AI video generation",
                        systemImage: "video",
                        isOn: Binding(get: { settings.useVeo }, set: { settings.useVeo = $0 })
                    )
                    
                    ToggleRow(
                        title: "Browser Control",
                        subtitle: "Automated web browsing",
                        systemImage: "globe",
                        isOn: Binding(get: { settings.useBrowserControl }, set: { settings.useBrowserControl = $0 })
                    )
                } header: {
                    Text("Specialized Agents")
                } footer: {
                    Text("Enable specific agent capabilities. Only enable what you need.")
                }
                
                // Model Parameters
                Section {
                    VStack(alignment: .leading) {
                        HStack {
                            Text("Temperature")
                            Spacer()
                            Text(String(format: "%.1f", settings.temperature))
                                .foregroundStyle(.secondary)
                        }
                        Slider(value: Binding(
                            get: { settings.temperature },
                            set: { settings.temperature = $0 }
                        ), in: 0...1, step: 0.1)
                        .tint(.brandGreen)
                    }
                    .listRowBackground(Color.white.opacity(0.05))
                    
                    VStack(alignment: .leading) {
                        HStack {
                            Text("Max Tokens")
                            Spacer()
                            Text("\(settings.maxTokens)")
                                .foregroundStyle(.secondary)
                        }
                        Slider(value: Binding(
                            get: { Double(settings.maxTokens) },
                            set: { settings.maxTokens = Int($0) }
                        ), in: 1024...16384, step: 1024)
                        .tint(.brandGreen)
                    }
                    .listRowBackground(Color.white.opacity(0.05))
                } header: {
                    Text("Model Parameters")
                } footer: {
                    Text("Lower temperature = more focused. Higher = more creative.")
                }
                
                // Debug
                Section {
                    ToggleRow(
                        title: "Show Debug Info",
                        subtitle: "Display token counts and timing",
                        systemImage: "ant",
                        isOn: Binding(get: { settings.showDebugInfo }, set: { settings.showDebugInfo = $0 })
                    )
                    
                    Button(action: exportLogs) {
                        HStack {
                            Image(systemName: "square.and.arrow.up")
                                .foregroundStyle(.brandGreen)
                            Text("Export Logs")
                        }
                    }
                    .listRowBackground(Color.white.opacity(0.05))
                } header: {
                    Text("Debug")
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Color.black)
            .navigationTitle("Advanced")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") { dismiss() }
                        .foregroundStyle(.brandGreen)
                }
            }
        }
        .preferredColorScheme(.dark)
    }
    
    private func exportLogs() {
        // Collect logs and present share sheet
        // Implementation depends on logging strategy
    }
}
```

### 4. Add Link from Main Settings
In SettingsView, add to About section:
```swift
Section {
    // ... existing rows ...
    
    NavigationLink(destination: AdvancedSettingsView()) {
        HStack {
            Image(systemName: "gearshape.2")
                .foregroundStyle(.brandGreen)
            Text("Advanced Settings")
        }
    }
    .listRowBackground(Color.white.opacity(0.05))
} header: {
    Text("About")
}
```

### 5. Debug Overlay (Optional)
```swift
struct DebugOverlay: View {
    @Environment(AppSettings.self) private var settings
    let usage: UsageStats?
    let responseTime: TimeInterval?
    
    var body: some View {
        if settings.showDebugInfo, let usage = usage {
            HStack(spacing: 12) {
                if let prompt = usage.promptTokens {
                    Label("\(prompt)", systemImage: "arrow.up.circle")
                }
                if let completion = usage.completionTokens {
                    Label("\(completion)", systemImage: "arrow.down.circle")
                }
                if let time = responseTime {
                    Label(String(format: "%.1fs", time), systemImage: "clock")
                }
            }
            .font(.caption2)
            .foregroundStyle(.secondary)
            .padding(6)
            .background(Color.black.opacity(0.5))
            .clipShape(RoundedRectangle(cornerRadius: 6))
        }
    }
}
```

---

## Update ChatViewModel

Apply advanced settings to request:
```swift
let request = ChatRequest(
    messages: chatMessages,
    temperature: settings?.temperature ?? 0.3,
    maxTokens: settings?.maxTokens ?? 4096,
    userId: settings?.userId ?? "default",
    conversationId: conversationId,
    enableMemory: settings?.enableMemory ?? true,
    enableReasoning: settings?.enableReasoning ?? false,
    useLightResearch: settings?.useLightResearch ?? false,
    useDeepResearchV2: settings?.useDeepResearch ?? false,
    useFreya: settings?.useFreya ?? false,
    useNanoBanana: settings?.useNanoBanana ?? false,
    useVeo: settings?.useVeo ?? false,
    useBrowserControl: settings?.useBrowserControl ?? false
)
```

---

## Acceptance Criteria
- [ ] All advanced toggles persist across app launches
- [ ] Temperature slider works (0.0 - 1.0)
- [ ] Max tokens slider works (1024 - 16384)
- [ ] Advanced settings apply to chat requests
- [ ] Debug overlay shows token counts when enabled
- [ ] Export logs functionality works
- [ ] Navigation to advanced settings works

---

## Notes
- Most users won't need advanced settings
- Consider hiding behind developer mode or settings gesture
- Log export should respect privacy (no message content)
