# iOS-007: Settings View & Feature Toggles

## Overview
Build the settings sheet with configurable server URL, connection testing, and feature toggles.

## Priority
🟢 **Medium** - Enhances functionality but not blocking

## Estimated Effort
~1 hour

## Dependencies
- iOS-001 (Project Setup)
- iOS-004 (Chat ViewModel) - AppSettings integration
- iOS-005 (Chat UI) - for presenting sheet

---

## Requirements

### 1. Views/SettingsView.swift
```swift
import SwiftUI

struct SettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(AppSettings.self) private var settings
    @Environment(AppState.self) private var appState
    
    @State private var serverURL: String = ""
    @State private var isTestingConnection = false
    @State private var connectionTestResult: ConnectionTestResult?
    
    enum ConnectionTestResult {
        case success
        case failure(String)
    }
    
    var body: some View {
        NavigationStack {
            List {
                // Server Configuration
                Section {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Server URL")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                        
                        TextField("http://100.109.119.79:8000", text: $serverURL)
                            .textFieldStyle(.plain)
                            .autocapitalization(.none)
                            .autocorrectionDisabled()
                            .keyboardType(.URL)
                    }
                    .listRowBackground(Color.white.opacity(0.05))
                    
                    HStack {
                        Button(action: testConnection) {
                            HStack {
                                if isTestingConnection {
                                    ProgressView()
                                        .scaleEffect(0.8)
                                        .tint(.white)
                                } else {
                                    Image(systemName: "antenna.radiowaves.left.and.right")
                                }
                                Text("Test Connection")
                            }
                        }
                        .disabled(isTestingConnection)
                        
                        Spacer()
                        
                        if let result = connectionTestResult {
                            switch result {
                            case .success:
                                Image(systemName: "checkmark.circle.fill")
                                    .foregroundStyle(.green)
                            case .failure:
                                Image(systemName: "xmark.circle.fill")
                                    .foregroundStyle(.red)
                            }
                        }
                    }
                    .listRowBackground(Color.white.opacity(0.05))
                    
                    if case .failure(let message) = connectionTestResult {
                        Text(message)
                            .font(.caption)
                            .foregroundStyle(.red)
                            .listRowBackground(Color.white.opacity(0.05))
                    }
                } header: {
                    Text("Server")
                } footer: {
                    Text("Tailscale IP address of your Margot backend. Changes take effect immediately.")
                }
                
                // AI Features
                Section {
                    ToggleRow(
                        title: "Extended Thinking",
                        subtitle: "Show chain-of-thought reasoning",
                        systemImage: "brain.head.profile",
                        isOn: Binding(
                            get: { settings.enableReasoning },
                            set: { settings.enableReasoning = $0 }
                        )
                    )
                    
                    ToggleRow(
                        title: "Memory",
                        subtitle: "Remember context from past conversations",
                        systemImage: "memorychip",
                        isOn: Binding(
                            get: { settings.enableMemory },
                            set: { settings.enableMemory = $0 }
                        )
                    )
                    
                    ToggleRow(
                        title: "Light Research",
                        subtitle: "Enhanced web search with follow-ups",
                        systemImage: "magnifyingglass",
                        isOn: Binding(
                            get: { settings.useLightResearch },
                            set: { settings.useLightResearch = $0 }
                        )
                    )
                } header: {
                    Text("AI Features")
                } footer: {
                    Text("These settings affect how Margot processes your messages. Changes apply to the next message you send.")
                }
                
                // Connection Status
                Section {
                    ConnectionStatusRow()
                } header: {
                    Text("Status")
                }
                
                // About
                Section {
                    AboutRow(title: "Version", value: appVersion)
                    AboutRow(title: "User ID", value: settings.userId)
                } header: {
                    Text("About")
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Color.black)
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") { dismiss() }
                        .foregroundStyle(.brandGreen)
                }
            }
            .onAppear {
                serverURL = settings.serverBaseURL
            }
            .onChange(of: serverURL) { _, newValue in
                // Auto-save valid URLs
                if settings.setServerURL(newValue) {
                    connectionTestResult = nil // Clear previous result
                }
            }
        }
        .preferredColorScheme(.dark)
    }
    
    private var appVersion: String {
        let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
        let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "1"
        return "\(version) (\(build))"
    }
    
    private func testConnection() {
        isTestingConnection = true
        connectionTestResult = nil
        
        Task {
            await appState.connectionMonitor.checkBackend()
            
            await MainActor.run {
                isTestingConnection = false
                if appState.connectionMonitor.isBackendReachable {
                    connectionTestResult = .success
                } else {
                    connectionTestResult = .failure(
                        APIClient.shared.connectionState == .error("Connection timed out") 
                            ? "Connection timed out - check Tailscale"
                            : "Cannot reach backend"
                    )
                }
            }
        }
    }
}

// MARK: - Supporting Views

struct ToggleRow: View {
    let title: String
    let subtitle: String
    let systemImage: String
    @Binding var isOn: Bool
    
    var body: some View {
        Toggle(isOn: $isOn) {
            HStack(spacing: 12) {
                Image(systemName: systemImage)
                    .font(.system(size: 20))
                    .foregroundStyle(.brandGreen)
                    .frame(width: 28)
                
                VStack(alignment: .leading, spacing: 2) {
                    Text(title)
                        .font(.body)
                        .foregroundStyle(.white)
                    
                    Text(subtitle)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
        }
        .tint(.brandGreen)
        .listRowBackground(Color.white.opacity(0.05))
    }
}

struct ConnectionStatusRow: View {
    @Environment(AppState.self) private var appState
    
    var body: some View {
        HStack {
            HStack(spacing: 12) {
                Image(systemName: statusIcon)
                    .font(.system(size: 20))
                    .foregroundStyle(statusColor)
                    .frame(width: 28)
                
                VStack(alignment: .leading, spacing: 2) {
                    Text("Backend")
                        .font(.body)
                        .foregroundStyle(.white)
                    
                    Text(statusText)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }
            
            Spacer()
            
            Button(action: {
                Task { await appState.connectionMonitor.checkBackend() }
            }) {
                Image(systemName: "arrow.clockwise")
                    .foregroundStyle(.brandGreen)
            }
        }
        .listRowBackground(Color.white.opacity(0.05))
    }
    
    private var statusIcon: String {
        appState.connectionMonitor.isBackendReachable ? "checkmark.circle.fill" : "xmark.circle.fill"
    }
    
    private var statusColor: Color {
        appState.connectionMonitor.isBackendReachable ? .green : .red
    }
    
    private var statusText: String {
        if appState.connectionMonitor.isBackendReachable {
            return "Connected"
        } else if !appState.connectionMonitor.isNetworkAvailable {
            return "No network"
        } else {
            return "Disconnected"
        }
    }
}

struct AboutRow: View {
    let title: String
    let value: String
    
    var body: some View {
        HStack {
            Text(title).foregroundStyle(.white)
            Spacer()
            Text(value).foregroundStyle(.secondary).font(.footnote)
        }
        .listRowBackground(Color.white.opacity(0.05))
    }
}

#Preview {
    SettingsView()
        .environment(AppSettings())
        .environment(AppState())
}
```

### 2. Views/ConnectionBadge.swift
```swift
import SwiftUI

struct ConnectionBadge: View {
    @Environment(AppState.self) private var appState
    
    var body: some View {
        if !appState.connectionMonitor.isBackendReachable {
            HStack(spacing: 6) {
                Circle()
                    .fill(Color.red)
                    .frame(width: 8, height: 8)
                
                Text(badgeText)
                    .font(.caption)
                    .fontWeight(.medium)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 6)
            .background(.ultraThinMaterial)
            .clipShape(Capsule())
            .transition(.move(edge: .top).combined(with: .opacity))
        }
    }
    
    private var badgeText: String {
        if !appState.connectionMonitor.isNetworkAvailable {
            return "No Network"
        } else {
            return "Offline"
        }
    }
}
```

### 3. Add ConnectionBadge to ChatView
In ChatView.swift, add below the header overlay:
```swift
// Connection status badge
VStack {
    HStack {
        Spacer()
        ConnectionBadge()
        Spacer()
    }
    .padding(.top, 60)
    Spacer()
}
.animation(Constants.Animation.standard, value: appState.connectionMonitor.isBackendReachable)
```

---

## Settings Data Flow

```
┌─────────────────────────────────────────────────────────────┐
│                   SettingsView                               │
│  TextField: serverBaseURL ───────────────────┐              │
│  Toggle: enableReasoning ────────────────────┤              │
│  Toggle: enableMemory ───────────────────────┤              │
│  Toggle: useLightResearch ───────────────────┤              │
└──────────────────────────────────────────────┼──────────────┘
                                               │
                                               ▼
┌─────────────────────────────────────────────────────────────┐
│                   AppSettings                                │
│  @AppStorage("serverBaseURL")  ← used by APIClient          │
│  @AppStorage("enableReasoning")                             │
│  @AppStorage("enableMemory")                                │
│  @AppStorage("useLightResearch")                            │
│  @AppStorage("userId")                                      │
└──────────────────────────────────────────────┬──────────────┘
                                               │
          ┌────────────────────────────────────┼───────────────┐
          │                                    │               │
          ▼                                    ▼               │
┌─────────────────────┐            ┌─────────────────────┐    │
│    APIClient        │            │   ChatViewModel     │    │
│ reads serverBaseURL │            │ reads toggles on    │    │
│ for all requests    │            │ each sendMessage()  │    │
└─────────────────────┘            └─────────────────────┘    │
```

---

## Acceptance Criteria
- [ ] Settings sheet opens from header button
- [ ] **Server URL is editable and persists**
- [ ] **Test Connection button works and shows result**
- [ ] All toggles persist across app launches
- [ ] Toggle changes reflect in next chat request
- [ ] Connection status shows current state
- [ ] Refresh button checks backend connectivity
- [ ] Version and user ID display correctly
- [ ] Connection badge shows when offline
- [ ] Connection badge hides when connected
- [ ] Dark theme styling consistent throughout

---

## Visual Reference

```
┌────────────────────────────────────────┐
│              Settings           Done   │
├────────────────────────────────────────┤
│                                        │
│  SERVER                                │
│  ┌────────────────────────────────┐   │
│  │ Server URL                     │   │
│  │ http://100.109.119.79:8000     │   │
│  ├────────────────────────────────┤   │
│  │ 📡 Test Connection         ✓  │   │
│  └────────────────────────────────┘   │
│  Tailscale IP of your Margot backend  │
│                                        │
│  AI FEATURES                           │
│  ┌────────────────────────────────┐   │
│  │ 🧠 Extended Thinking      [  ]│   │
│  ├────────────────────────────────┤   │
│  │ 💾 Memory                 [══]│   │
│  ├────────────────────────────────┤   │
│  │ 🔍 Light Research         [  ]│   │
│  └────────────────────────────────┘   │
│                                        │
│  STATUS                                │
│  ┌────────────────────────────────┐   │
│  │ ✅ Backend            Connected│   │
│  └────────────────────────────────┘   │
│                                        │
│  ABOUT                                 │
│  ┌────────────────────────────────┐   │
│  │ Version              1.0 (1)   │   │
│  │ User ID              default   │   │
│  └────────────────────────────────┘   │
│                                        │
└────────────────────────────────────────┘
```
