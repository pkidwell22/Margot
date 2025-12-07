# IOS-004: Feature Toggles & Settings

**Status**: 🔲 Not Started  
**Effort**: 2-3 hours  
**Priority**: P1 (Enhanced Feature)  
**Dependencies**: IOS-001, IOS-002, IOS-003

---

## Objective

Implement the settings screen with feature toggles matching the desktop app: Extended Thinking, Nano Banana, Deep Research, Veo, and Coding Mode. Also include app configuration like backend URL.

---

## Desktop Reference

The desktop app has these toggles in a dropdown menu:
- **Extended Thinking** (reasoning) - Enhanced multi-step reasoning
- **Nano Banana** - Image generation via Flux
- **Deep Research** - Multi-agent research with 4 researchers
- **Veo 3.1** - Video generation
- **Coding Mode** - Freya coding subagent

---

## Tasks

### 1. Settings Model

Create `Models/AppSettings.swift`:

```swift
import Foundation
import SwiftUI

class AppSettings: ObservableObject {
    static let shared = AppSettings()
    
    // Feature Toggles
    @AppStorage("enableReasoning") var enableReasoning = false
    @AppStorage("useNanoBanana") var useNanoBanana = false
    @AppStorage("useDeepResearch") var useDeepResearch = false
    @AppStorage("useVeo") var useVeo = false
    @AppStorage("useCodingMode") var useCodingMode = false
    
    // App Configuration
    @AppStorage("backendURL") var backendURL = "http://100.64.0.1:8000"
    @AppStorage("userId") var userId = "patrick"
    
    // Security
    @AppStorage("requireFaceID") var requireFaceID = false
    
    // UI Preferences
    @AppStorage("hapticFeedback") var hapticFeedback = true
    
    private init() {}
    
    /// Reset all toggles to default
    func resetToggles() {
        enableReasoning = false
        useNanoBanana = false
        useDeepResearch = false
        useVeo = false
        useCodingMode = false
    }
}
```

### 2. Update Constants

Update `Utilities/Constants.swift` to use dynamic URL:

```swift
import Foundation

enum Constants {
    static var baseURL: String {
        AppSettings.shared.backendURL
    }
    
    static var chatEndpoint: String {
        "\(baseURL)/api/chat/completions"
    }
    
    static var healthEndpoint: String {
        "\(baseURL)/health"
    }
    
    static var conversationsEndpoint: String {
        "\(baseURL)/api/conversations"
    }
    
    static var defaultUserId: String {
        AppSettings.shared.userId
    }
    
    static let appName = "Margot"
}
```

### 3. Feature Toggle Row Component

Create `Views/Components/ToggleRow.swift`:

```swift
import SwiftUI

struct ToggleRow: View {
    let title: String
    let subtitle: String
    let icon: String
    let iconColor: Color
    @Binding var isOn: Bool
    
    var body: some View {
        HStack(spacing: 14) {
            // Icon
            Image(systemName: icon)
                .font(.system(size: 20))
                .foregroundColor(iconColor)
                .frame(width: 32, height: 32)
                .background(iconColor.opacity(0.15))
                .clipShape(RoundedRectangle(cornerRadius: 8))
            
            // Text
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(.body)
                    .foregroundColor(.margotText)
                
                Text(subtitle)
                    .font(.caption)
                    .foregroundColor(.margotTextMuted)
            }
            
            Spacer()
            
            // Toggle
            Toggle("", isOn: $isOn)
                .labelsHidden()
                .tint(.margotGreen)
        }
        .padding(.vertical, 8)
        .contentShape(Rectangle())
        .onTapGesture {
            withAnimation(.easeInOut(duration: 0.2)) {
                isOn.toggle()
            }
            
            if AppSettings.shared.hapticFeedback {
                let generator = UIImpactFeedbackGenerator(style: .light)
                generator.impactOccurred()
            }
        }
    }
}

#Preview {
    ZStack {
        Color.margotBackground.ignoresSafeArea()
        
        ToggleRow(
            title: "Extended Thinking",
            subtitle: "Enhanced multi-step reasoning",
            icon: "brain",
            iconColor: .purple,
            isOn: .constant(true)
        )
        .padding()
    }
}
```

### 4. Settings View

Create `Views/SettingsView.swift`:

```swift
import SwiftUI
import LocalAuthentication

struct SettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @ObservedObject var settings = AppSettings.shared
    @State private var showingURLEditor = false
    @State private var tempURL = ""
    @State private var connectionStatus: ConnectionStatus = .unknown
    
    enum ConnectionStatus {
        case unknown, checking, connected, failed
    }
    
    var body: some View {
        NavigationStack {
            ZStack {
                Color.margotBackground.ignoresSafeArea()
                
                ScrollView {
                    VStack(spacing: 24) {
                        // Feature Toggles Section
                        featureTogglesSection
                        
                        // Connection Section
                        connectionSection
                        
                        // Preferences Section
                        preferencesSection
                        
                        // About Section
                        aboutSection
                    }
                    .padding()
                }
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") {
                        dismiss()
                    }
                    .foregroundColor(.margotGreen)
                }
            }
            .toolbarBackground(Color.margotBackground, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
        }
    }
    
    // MARK: - Feature Toggles
    
    private var featureTogglesSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            sectionHeader("Features")
            
            VStack(spacing: 4) {
                ToggleRow(
                    title: "Extended Thinking",
                    subtitle: "Enhanced multi-step reasoning",
                    icon: "brain",
                    iconColor: .purple,
                    isOn: $settings.enableReasoning
                )
                
                Divider().background(Color.margotBorder)
                
                ToggleRow(
                    title: "Nano Banana",
                    subtitle: "AI image generation",
                    icon: "photo.artframe",
                    iconColor: .orange,
                    isOn: $settings.useNanoBanana
                )
                
                Divider().background(Color.margotBorder)
                
                ToggleRow(
                    title: "Deep Research",
                    subtitle: "Multi-agent research (4 researchers)",
                    icon: "magnifyingglass.circle",
                    iconColor: .blue,
                    isOn: $settings.useDeepResearch
                )
                
                Divider().background(Color.margotBorder)
                
                ToggleRow(
                    title: "Veo 3.1",
                    subtitle: "AI video generation",
                    icon: "video.fill",
                    iconColor: .red,
                    isOn: $settings.useVeo
                )
                
                Divider().background(Color.margotBorder)
                
                ToggleRow(
                    title: "Coding Mode",
                    subtitle: "Freya coding assistant",
                    icon: "chevron.left.forwardslash.chevron.right",
                    iconColor: .margotGreen,
                    isOn: $settings.useCodingMode
                )
            }
            .padding()
            .background(Color.margotInputBackground)
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
    }
    
    // MARK: - Connection
    
    private var connectionSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            sectionHeader("Connection")
            
            VStack(spacing: 16) {
                // Backend URL
                HStack {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Backend URL")
                            .font(.body)
                            .foregroundColor(.margotText)
                        
                        Text(settings.backendURL)
                            .font(.caption)
                            .foregroundColor(.margotTextMuted)
                            .lineLimit(1)
                    }
                    
                    Spacer()
                    
                    Button("Edit") {
                        tempURL = settings.backendURL
                        showingURLEditor = true
                    }
                    .font(.caption)
                    .foregroundColor(.margotGreen)
                }
                
                Divider().background(Color.margotBorder)
                
                // Connection Status
                HStack {
                    Text("Status")
                        .foregroundColor(.margotText)
                    
                    Spacer()
                    
                    HStack(spacing: 8) {
                        switch connectionStatus {
                        case .unknown:
                            Circle()
                                .fill(Color.gray)
                                .frame(width: 8, height: 8)
                            Text("Unknown")
                                .foregroundColor(.margotTextMuted)
                        case .checking:
                            ProgressView()
                                .scaleEffect(0.7)
                            Text("Checking...")
                                .foregroundColor(.margotTextMuted)
                        case .connected:
                            Circle()
                                .fill(Color.margotGreen)
                                .frame(width: 8, height: 8)
                            Text("Connected")
                                .foregroundColor(.margotGreen)
                        case .failed:
                            Circle()
                                .fill(Color.red)
                                .frame(width: 8, height: 8)
                            Text("Failed")
                                .foregroundColor(.red)
                        }
                    }
                    .font(.caption)
                }
                
                // Test Connection Button
                Button(action: testConnection) {
                    HStack {
                        Image(systemName: "wifi")
                        Text("Test Connection")
                    }
                    .font(.body)
                    .foregroundColor(.margotGreen)
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 12)
                    .background(Color.margotGreen.opacity(0.15))
                    .clipShape(RoundedRectangle(cornerRadius: 8))
                }
            }
            .padding()
            .background(Color.margotInputBackground)
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
        .sheet(isPresented: $showingURLEditor) {
            URLEditorSheet(url: $tempURL) { newURL in
                settings.backendURL = newURL
                connectionStatus = .unknown
            }
        }
    }
    
    // MARK: - Preferences
    
    private var preferencesSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            sectionHeader("Preferences")
            
            VStack(spacing: 4) {
                ToggleRow(
                    title: "Require Face ID",
                    subtitle: "Lock app with biometrics",
                    icon: "faceid",
                    iconColor: .blue,
                    isOn: $settings.requireFaceID
                )
                
                Divider().background(Color.margotBorder)
                
                ToggleRow(
                    title: "Haptic Feedback",
                    subtitle: "Vibration on interactions",
                    icon: "waveform",
                    iconColor: .cyan,
                    isOn: $settings.hapticFeedback
                )
            }
            .padding()
            .background(Color.margotInputBackground)
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
    }
    
    // MARK: - About
    
    private var aboutSection: some View {
        VStack(alignment: .leading, spacing: 12) {
            sectionHeader("About")
            
            VStack(spacing: 12) {
                HStack {
                    Text("Version")
                        .foregroundColor(.margotText)
                    Spacer()
                    Text("1.0.0")
                        .foregroundColor(.margotTextMuted)
                }
                
                Divider().background(Color.margotBorder)
                
                HStack {
                    Text("User ID")
                        .foregroundColor(.margotText)
                    Spacer()
                    Text(settings.userId)
                        .foregroundColor(.margotTextMuted)
                }
            }
            .padding()
            .background(Color.margotInputBackground)
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
    }
    
    // MARK: - Helpers
    
    private func sectionHeader(_ title: String) -> some View {
        Text(title.uppercased())
            .font(.caption)
            .fontWeight(.semibold)
            .foregroundColor(.margotTextMuted)
            .tracking(1)
    }
    
    private func testConnection() {
        connectionStatus = .checking
        
        Task {
            let success = await APIClient.shared.checkHealth()
            await MainActor.run {
                connectionStatus = success ? .connected : .failed
            }
        }
    }
}

// MARK: - URL Editor Sheet

struct URLEditorSheet: View {
    @Environment(\.dismiss) private var dismiss
    @Binding var url: String
    let onSave: (String) -> Void
    
    var body: some View {
        NavigationStack {
            ZStack {
                Color.margotBackground.ignoresSafeArea()
                
                VStack(spacing: 20) {
                    Text("Enter your Tailscale IP and port")
                        .font(.subheadline)
                        .foregroundColor(.margotTextMuted)
                    
                    TextField("http://100.x.x.x:8000", text: $url)
                        .textFieldStyle(.plain)
                        .font(.body)
                        .foregroundColor(.margotText)
                        .padding()
                        .background(Color.margotInputBackground)
                        .clipShape(RoundedRectangle(cornerRadius: 12))
                        .autocapitalization(.none)
                        .autocorrectionDisabled()
                        .keyboardType(.URL)
                    
                    Text("Find your Mac's Tailscale IP in the Tailscale app or run 'tailscale ip -4' in Terminal")
                        .font(.caption)
                        .foregroundColor(.margotTextMuted)
                        .multilineTextAlignment(.center)
                    
                    Spacer()
                }
                .padding()
            }
            .navigationTitle("Backend URL")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button("Cancel") {
                        dismiss()
                    }
                    .foregroundColor(.margotTextMuted)
                }
                
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Save") {
                        onSave(url)
                        dismiss()
                    }
                    .foregroundColor(.margotGreen)
                    .fontWeight(.semibold)
                }
            }
        }
    }
}

#Preview {
    SettingsView()
}
```

### 5. Update ChatView Header

Update `Views/ChatView.swift` to open settings:

```swift
// In ChatView, add state variable
@State private var showingSettings = false

// Update header
private var header: some View {
    HStack {
        Text("Margot")
            .font(.headline)
            .foregroundColor(.margotText)
        
        Spacer()
        
        // Active toggles indicator
        if hasActiveToggles {
            HStack(spacing: 4) {
                ForEach(activeToggleIcons, id: \.self) { icon in
                    Image(systemName: icon)
                        .font(.caption)
                        .foregroundColor(.margotGreen)
                }
            }
            .padding(.horizontal, 8)
            .padding(.vertical, 4)
            .background(Color.margotGreen.opacity(0.15))
            .clipShape(Capsule())
        }
        
        // Connection indicator
        Circle()
            .fill(viewModel.isConnected ? Color.margotGreen : Color.red)
            .frame(width: 8, height: 8)
        
        // Settings button
        Button(action: { showingSettings = true }) {
            Image(systemName: "gearshape")
                .foregroundColor(.margotTextSecondary)
        }
    }
    .padding(.horizontal, 16)
    .padding(.vertical, 12)
    .background(Color.margotBackground.opacity(0.8))
}

// Computed properties for toggle indicators
private var hasActiveToggles: Bool {
    let settings = AppSettings.shared
    return settings.enableReasoning || settings.useNanoBanana || 
           settings.useDeepResearch || settings.useVeo || settings.useCodingMode
}

private var activeToggleIcons: [String] {
    var icons: [String] = []
    let settings = AppSettings.shared
    if settings.enableReasoning { icons.append("brain") }
    if settings.useNanoBanana { icons.append("photo.artframe") }
    if settings.useDeepResearch { icons.append("magnifyingglass.circle") }
    if settings.useVeo { icons.append("video.fill") }
    if settings.useCodingMode { icons.append("chevron.left.forwardslash.chevron.right") }
    return icons
}

// Add sheet modifier to main body
.sheet(isPresented: $showingSettings) {
    SettingsView()
}
```

### 6. Update ChatViewModel to Use Settings

Update `ViewModels/ChatViewModel.swift`:

```swift
// In sendMessage(), use AppSettings instead of local properties:

let request = ChatRequest(
    messages: Array(chatMessages),
    model: nil,
    temperature: 0.7,
    maxTokens: 4096,
    stream: true,
    conversationId: conversationId,
    userId: Constants.defaultUserId,
    enableReasoning: AppSettings.shared.enableReasoning,
    useNanoBanana: AppSettings.shared.useNanoBanana,
    useDeepResearch: AppSettings.shared.useDeepResearch,
    useVeo: AppSettings.shared.useVeo,
    useCodingMode: AppSettings.shared.useCodingMode
)
```

---

## Verification

### Success Criteria

- [ ] Settings screen opens from header
- [ ] All toggles persist across app restarts
- [ ] Backend URL can be edited and saved
- [ ] Connection test works correctly
- [ ] Active toggles show in header
- [ ] Haptic feedback works when toggling

### Test Cases

1. Enable "Extended Thinking", close app, reopen - should still be enabled
2. Change backend URL, test connection - should reflect new URL
3. Enable multiple toggles - header should show icons
4. Test with Tailscale disconnected - should show "Failed" status

---

## Notes

- Settings use `@AppStorage` for automatic persistence
- Toggle states are read directly by ChatViewModel
- URL changes require reconnection test

---

## Next Ticket

→ **IOS-005**: Push Notifications (APNs)
