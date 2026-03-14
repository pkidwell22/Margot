import SwiftUI

struct SettingsView: View {
    var dismissToChat: () -> Void = {}

    @Environment(\.dismiss) private var dismiss
    @Environment(AppSettings.self) private var settings
    @Environment(AppState.self) private var appState

    @State private var serverURL: String = ""
    @State private var isTestingConnection = false
    @State private var connectionTestResult: ConnectionTestResult?
    @State private var memoryEnabled = true

    enum ConnectionTestResult {
        case success
        case failure(String)
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 0) {
                    // MARK: - Server Section
                    SettingsSectionHeader(title: "SERVER")

                    SettingsCard {
                        VStack(alignment: .leading, spacing: 8) {
                            Text("Server URL")
                                .font(.system(size: 11, weight: .medium))
                                .foregroundStyle(.white.opacity(0.35))

                            TextField("http://100.109.119.79:8000", text: $serverURL)
                                .textFieldStyle(.plain)
                                .font(.custom("BricolageGrotesque-Regular", size: 15))
                                .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                .autocapitalization(.none)
                                .autocorrectionDisabled()
                                .keyboardType(.URL)
                        }

                        SettingsDivider()

                        HStack {
                            Button(action: {
                                Haptics.light()
                                testConnection()
                            }) {
                                HStack(spacing: 8) {
                                    if isTestingConnection {
                                        ProgressView()
                                            .scaleEffect(0.7)
                                            .tint(.white.opacity(0.5))
                                    }
                                    Text("Test Connection")
                                        .font(.system(size: 14, weight: .medium))
                                        .foregroundStyle(.white.opacity(0.5))
                                }
                            }
                            .disabled(isTestingConnection)

                            Spacer()

                            if let result = connectionTestResult {
                                switch result {
                                case .success:
                                    Circle()
                                        .fill(Color.white.opacity(0.4))
                                        .frame(width: 8, height: 8)
                                case .failure:
                                    Circle()
                                        .fill(Color.white.opacity(0.2))
                                        .frame(width: 8, height: 8)
                                }
                            }
                        }

                        if case .failure(let message) = connectionTestResult {
                            Text(message)
                                .font(.system(size: 12))
                                .foregroundStyle(.white.opacity(0.35))
                                .padding(.top, 4)
                        }
                    }

                    SettingsSectionFooter(text: "Tailscale IP address of your Margot backend. Changes take effect immediately.")

                    // MARK: - Memory Section
                    SettingsSectionHeader(title: "MEMORY")

                    SettingsCard {
                        SettingsToggleRow(
                            title: "AI Memory",
                            subtitle: "Learn from past conversations",
                            isOn: $memoryEnabled
                        )
                    }

                    SettingsSectionFooter(text: "Memory helps Margot use past conversations as context.")

                    // MARK: - Skills Section
                    SettingsSectionHeader(title: "SKILLS")

                    SettingsCard {
                        NavigationLink {
                            SkillsLibraryView(dismissToChat: dismissToChat)
                        } label: {
                            HStack {
                                Image(systemName: "sparkles")
                                    .foregroundStyle(.blue)
                                    .frame(width: 24)
                                VStack(alignment: .leading, spacing: 2) {
                                    Text("Skills Library")
                                        .font(.custom("BricolageGrotesque-Medium", size: 15))
                                        .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                    Text("Browse and queue skills for chat")
                                        .font(.system(size: 12))
                                        .foregroundStyle(.white.opacity(0.35))
                                }
                                Spacer()
                                Image(systemName: "chevron.right")
                                    .font(.system(size: 12, weight: .medium))
                                    .foregroundStyle(.white.opacity(0.3))
                            }
                        }
                    }

                    SettingsCard {
                        NavigationLink {
                            InjectionDebuggerView()
                        } label: {
                            HStack {
                                Image(systemName: "stethoscope")
                                    .foregroundStyle(.orange)
                                    .frame(width: 24)
                                VStack(alignment: .leading, spacing: 2) {
                                    Text("Injection Debugger")
                                        .font(.custom("BricolageGrotesque-Medium", size: 15))
                                        .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                    Text("Test how skills are selected for tasks")
                                        .font(.system(size: 12))
                                        .foregroundStyle(.white.opacity(0.35))
                                }
                                Spacer()
                                Image(systemName: "chevron.right")
                                    .font(.system(size: 12, weight: .medium))
                                    .foregroundStyle(.white.opacity(0.3))
                            }
                        }
                    }

                    SettingsSectionFooter(text: "Skills extend Margot's capabilities. Queue a skill to include it in your next message.")

                    // MARK: - Notifications Section
                    SettingsSectionHeader(title: "NOTIFICATIONS")

                    SettingsCard {
                        NotificationPermissionRow()
                    }

                    SettingsSectionFooter(text: "Receive alerts when Margot has updates, even when the app is in the background.")

                    // MARK: - Status Section
                    SettingsSectionHeader(title: "STATUS")

                    SettingsCard {
                        ConnectionStatusRow()

                        SettingsDivider()

                        NotificationStreamRow()
                    }

                    // MARK: - About Section
                    SettingsSectionHeader(title: "ABOUT")

                    SettingsCard {
                        SettingsValueRow(title: "Version", value: appVersion)

                        SettingsDivider()

                        UserIdRow(settings: settings)

                        SettingsDivider()

                        NavigationLink(destination: AdvancedSettingsView()) {
                            HStack {
                                Text("Advanced Settings")
                                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                Spacer()
                                Image(systemName: "chevron.right")
                                    .font(.system(size: 12, weight: .medium))
                                    .foregroundStyle(.white.opacity(0.3))
                            }
                        }
                    }

                    // MARK: - Reset
                    Button(action: {
                        Haptics.medium()
                        resetToDefaults()
                    }) {
                        Text("Reset to Defaults")
                            .font(.custom("BricolageGrotesque-Medium", size: 15))
                            .foregroundStyle(.white.opacity(0.5))
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 14)
                            .background(Color.white.opacity(0.03))
                            .clipShape(RoundedRectangle(cornerRadius: 12))
                            .overlay(
                                RoundedRectangle(cornerRadius: 12)
                                    .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
                            )
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 24)

                    SettingsSectionFooter(text: "Resets server URL and user ID to default values.")

                    Spacer(minLength: 24)
                }
            }
            .background(Constants.UI.backgroundMain)
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button(action: { dismiss() }) {
                        Image(systemName: "chevron.left")
                            .font(.system(size: 16, weight: .medium))
                            .foregroundStyle(.white.opacity(0.7))
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") {
                        Haptics.light()
                        dismiss()
                    }
                    .font(.custom("BricolageGrotesque-Medium", size: 16))
                    .foregroundStyle(.white.opacity(0.5))
                }
            }
            .toolbarBackground(Constants.UI.backgroundMain, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
            .onAppear {
                serverURL = settings.serverBaseURL
                memoryEnabled = settings.enableMemory
            }
            .onChange(of: serverURL) { _, newValue in
                if settings.setServerURL(newValue) {
                    connectionTestResult = nil
                }
            }
            .onChange(of: memoryEnabled) { _, newValue in
                settings.enableMemory = newValue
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

// MARK: - Settings Layout Components

private struct SettingsSectionHeader: View {
    let title: String

    var body: some View {
        HStack {
            Text(title)
                .font(.system(size: 11, weight: .semibold))
                .tracking(0.88)
                .foregroundStyle(.white.opacity(0.35))
            Spacer()
        }
        .padding(.horizontal, 16)
        .padding(.top, 24)
        .padding(.bottom, 8)
    }
}

private struct SettingsSectionFooter: View {
    let text: String

    var body: some View {
        HStack {
            Text(text)
                .font(.system(size: 11))
                .foregroundStyle(.white.opacity(0.3))
            Spacer()
        }
        .padding(.horizontal, 16)
        .padding(.top, 8)
    }
}

private struct SettingsCard<Content: View>: View {
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            content
        }
        .padding(16)
        .background(Color.white.opacity(0.03))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(
            RoundedRectangle(cornerRadius: 12)
                .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
        )
        .padding(.horizontal, 16)
    }
}

private struct SettingsDivider: View {
    var body: some View {
        Rectangle()
            .fill(Color.white.opacity(0.06))
            .frame(height: 1)
            .padding(.vertical, 12)
    }
}

private struct SettingsToggleRow: View {
    let title: String
    let subtitle: String
    @Binding var isOn: Bool

    var body: some View {
        Toggle(isOn: $isOn) {
            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))

                Text(subtitle)
                    .font(.system(size: 12))
                    .foregroundStyle(.white.opacity(0.35))
            }
        }
        .tint(.blue)
        .onChange(of: isOn) { _, _ in Haptics.light() }
    }
}

private struct SettingsValueRow: View {
    let title: String
    let value: String

    var body: some View {
        HStack {
            Text(title)
                .font(.custom("BricolageGrotesque-Medium", size: 15))
                .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
            Spacer()
            Text(value)
                .font(.system(size: 13))
                .foregroundStyle(.white.opacity(0.35))
        }
    }
}

// MARK: - Supporting Views

struct ConnectionStatusRow: View {
    @Environment(AppState.self) private var appState

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text("Backend")
                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))

                Text(statusText)
                    .font(.system(size: 12))
                    .foregroundStyle(.white.opacity(0.35))
            }

            Spacer()

            Button(action: {
                Haptics.light()
                Task { await appState.connectionMonitor.checkBackend() }
            }) {
                Image(systemName: "arrow.clockwise")
                    .font(.system(size: 14))
                    .foregroundStyle(.white.opacity(0.4))
            }
        }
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

struct UserIdRow: View {
    let settings: AppSettings

    var body: some View {
        let displayId = settings.userId.count > 12
            ? String(settings.userId.prefix(8)) + "..."
            : settings.userId

        HStack {
            Text("User ID")
                .font(.custom("BricolageGrotesque-Medium", size: 15))
                .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
            Spacer()
            Text(displayId)
                .font(.system(size: 13))
                .foregroundStyle(.white.opacity(0.35))
        }
    }
}

struct NotificationPermissionRow: View {
    @Environment(NotificationManager.self) private var notificationManager

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text("Push Notifications")
                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))

                Text(statusText)
                    .font(.system(size: 12))
                    .foregroundStyle(.white.opacity(0.35))
            }

            Spacer()

            if notificationManager.authorizationStatus == .denied {
                Button("Open Settings") {
                    Haptics.light()
                    notificationManager.openSystemSettings()
                }
                .font(.system(size: 13, weight: .medium))
                .foregroundStyle(.white.opacity(0.5))
            } else if notificationManager.authorizationStatus == .notDetermined {
                Button("Enable") {
                    Haptics.light()
                    Task { await notificationManager.requestAuthorization() }
                }
                .font(.system(size: 13, weight: .medium))
                .foregroundStyle(.white.opacity(0.5))
            }
        }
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
            VStack(alignment: .leading, spacing: 2) {
                Text("Notification Stream")
                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))

                Text(statusText)
                    .font(.system(size: 12))
                    .foregroundStyle(.white.opacity(0.35))
            }

            Spacer()

            if !webSocketManager.isConnected {
                Button(action: {
                    Haptics.light()
                    webSocketManager.connect()
                }) {
                    Image(systemName: "arrow.clockwise")
                        .font(.system(size: 14))
                        .foregroundStyle(.white.opacity(0.4))
                }
            }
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
    SettingsView(dismissToChat: {})
        .environment(AppSettings())
        .environment(AppState())
        .environment(ChatViewModel())
        .environment(NotificationManager.shared)
        .environment(WebSocketManager.shared)
}
