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
                        Button(action: {
                            Haptics.light()
                            testConnection()
                        }) {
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
                        title: "AI Memory",
                        subtitle: "Learn preferences from past conversations",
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

                // Notifications
                Section {
                    NotificationPermissionRow()
                } header: {
                    Text("Notifications")
                } footer: {
                    Text("Receive alerts when Margot has updates, even when the app is in the background.")
                }

                // Connection Status
                Section {
                    ConnectionStatusRow()
                    NotificationStreamRow()
                } header: {
                    Text("Status")
                }

                // About
                Section {
                    AboutRow(title: "Version", value: appVersion)
                    UserIdRow(settings: settings)

                    NavigationLink(destination: AdvancedSettingsView()) {
                        HStack(spacing: 12) {
                            Image(systemName: "gearshape.2")
                                .font(.system(size: 20))
                                .foregroundStyle(.brandGreen)
                                .frame(width: 28)
                            Text("Advanced Settings")
                                .foregroundStyle(.white)
                        }
                    }
                    .listRowBackground(Color.white.opacity(0.05))
                } header: {
                    Text("About")
                }

                // Reset
                Section {
                    Button(action: {
                        Haptics.medium()
                        resetToDefaults()
                    }) {
                        HStack {
                            Image(systemName: "arrow.counterclockwise")
                                .foregroundStyle(Color.orange)
                            Text("Reset to Defaults")
                                .foregroundStyle(Color.orange)
                        }
                    }
                    .listRowBackground(Color.white.opacity(0.05))
                } footer: {
                    Text("Resets server URL and user ID to default values. Use this if OAuth or connections aren't working.")
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Constants.UI.backgroundMain)
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") {
                        Haptics.light()
                        dismiss()
                    }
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
        .presentationBackground(Constants.UI.backgroundMain)
        .preferredColorScheme(.dark)
    }

    private var appVersion: String {
        let version = Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
        let build = Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "1"
        return "\(version) (\(build))"
    }

    private func resetToDefaults() {
        settings.serverBaseURL = Constants.API.defaultBaseURL
        settings.userId = AppSettings.primaryUserId
        serverURL = settings.serverBaseURL
        connectionTestResult = nil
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
        .onChange(of: isOn) { _, _ in Haptics.light() }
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
                Haptics.light()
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

struct UserIdRow: View {
    let settings: AppSettings

    var body: some View {
        let isCorrect = settings.userId == AppSettings.primaryUserId
        let displayId = settings.userId.count > 12
            ? String(settings.userId.prefix(8)) + "..."
            : settings.userId

        return HStack {
            Text("User ID").foregroundStyle(.white)
            Spacer()
            if isCorrect {
                Image(systemName: "checkmark.circle.fill")
                    .foregroundStyle(Color.green)
                    .font(.caption)
            } else {
                Image(systemName: "exclamationmark.triangle.fill")
                    .foregroundStyle(Color.orange)
                    .font(.caption)
            }
            Text(displayId)
                .foregroundStyle(isCorrect ? Color.secondary : Color.orange)
                .font(.footnote)
        }
        .listRowBackground(Color.white.opacity(0.05))
    }
}

struct NotificationPermissionRow: View {
    @Environment(NotificationManager.self) private var notificationManager

    var body: some View {
        HStack {
            HStack(spacing: 12) {
                Image(systemName: "bell.badge")
                    .font(.system(size: 20))
                    .foregroundStyle(.brandGreen)
                    .frame(width: 28)

                VStack(alignment: .leading, spacing: 2) {
                    Text("Push Notifications")
                        .font(.body)
                        .foregroundStyle(.white)

                    Text(statusText)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }

            Spacer()

            if notificationManager.authorizationStatus == .denied {
                Button("Open Settings") {
                    Haptics.light()
                    notificationManager.openSystemSettings()
                }
                .font(.caption)
                .foregroundStyle(.brandGreen)
            } else if notificationManager.authorizationStatus == .notDetermined {
                Button("Enable") {
                    Haptics.light()
                    Task { await notificationManager.requestAuthorization() }
                }
                .font(.caption)
                .foregroundStyle(.brandGreen)
            }
        }
        .listRowBackground(Color.white.opacity(0.05))
    }

    private var statusText: String {
        switch notificationManager.authorizationStatus {
        case .authorized, .provisional, .ephemeral:
            return "Enabled"
        case .denied:
            return "Disabled"
        case .notDetermined:
            return "Not Determined"
        @unknown default:
            return "Unknown"
        }
    }
}

struct NotificationStreamRow: View {
    @Environment(WebSocketManager.self) private var webSocketManager

    var body: some View {
        HStack {
            HStack(spacing: 12) {
                Image(systemName: statusIcon)
                    .font(.system(size: 20))
                    .foregroundStyle(statusColor)
                    .frame(width: 28)

                VStack(alignment: .leading, spacing: 2) {
                    Text("Notification Stream")
                        .font(.body)
                        .foregroundStyle(.white)

                    Text(statusText)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }
            }

            Spacer()

            if !webSocketManager.isConnected {
                Button(action: {
                    Haptics.light()
                    webSocketManager.connect()
                }) {
                    Image(systemName: "arrow.clockwise")
                        .foregroundStyle(.brandGreen)
                }
            }
        }
        .listRowBackground(Color.white.opacity(0.05))
    }

    private var statusIcon: String {
        webSocketManager.isConnected ? "checkmark.circle.fill" : "xmark.circle.fill"
    }

    private var statusColor: Color {
        switch webSocketManager.connectionState {
        case .connected:
            return .green
        case .reconnecting:
            return .orange
        default:
            return .red
        }
    }

    private var statusText: String {
        switch webSocketManager.connectionState {
        case .connected:
            return "Connected"
        case .connecting:
            return "Connecting..."
        case .reconnecting:
            return "Reconnecting..."
        case .disconnected:
            return "Disconnected"
        }
    }
}

#Preview {
    SettingsView()
        .environment(AppSettings())
        .environment(AppState())
        .environment(NotificationManager.shared)
        .environment(WebSocketManager.shared)
}
