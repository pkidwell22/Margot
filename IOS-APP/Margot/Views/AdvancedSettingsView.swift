import SwiftUI

struct AdvancedSettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(AppSettings.self) private var settings

    var body: some View {
        List {
            // Specialized Agents
            Section {
                ToggleRow(
                    title: "Freya",
                    subtitle: "Code generation and debugging",
                    systemImage: "chevron.left.forwardslash.chevron.right",
                    isOn: Binding(
                        get: { settings.useFreya },
                        set: { settings.useFreya = $0 }
                    )
                )

                ToggleRow(
                    title: "Nano Banana",
                    subtitle: "Image generation with FLUX",
                    systemImage: "photo.artframe",
                    isOn: Binding(
                        get: { settings.useNanoBanana },
                        set: { settings.useNanoBanana = $0 }
                    )
                )

                ToggleRow(
                    title: "Veo",
                    subtitle: "Video generation with Google Veo",
                    systemImage: "video.fill",
                    isOn: Binding(
                        get: { settings.useVeo },
                        set: { settings.useVeo = $0 }
                    )
                )

                ToggleRow(
                    title: "Browser Control",
                    subtitle: "Automated web browsing",
                    systemImage: "globe",
                    isOn: Binding(
                        get: { settings.useBrowserControl },
                        set: { settings.useBrowserControl = $0 }
                    )
                )
            } header: {
                Text("Specialized Agents")
            } footer: {
                Text("Enable specialized AI agents for specific tasks. These may increase response time and API costs.")
            }

            // Model Parameters
            Section {
                VStack(alignment: .leading, spacing: 12) {
                    HStack {
                        Image(systemName: "thermometer.medium")
                            .font(.system(size: 20))
                            .foregroundStyle(.brandGreen)
                            .frame(width: 28)

                        VStack(alignment: .leading, spacing: 2) {
                            Text("Temperature")
                                .font(.body)
                                .foregroundStyle(.white)
                            Text("Controls randomness in responses")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }

                        Spacer()

                        Text(String(format: "%.1f", settings.temperature))
                            .font(.footnote.monospacedDigit())
                            .foregroundStyle(.brandGreen)
                            .frame(width: 32)
                    }

                    Slider(
                        value: Binding(
                            get: { settings.temperature },
                            set: { settings.temperature = $0 }
                        ),
                        in: 0...1,
                        step: 0.1
                    )
                    .tint(.brandGreen)
                }
                .listRowBackground(Color.white.opacity(0.05))

                VStack(alignment: .leading, spacing: 12) {
                    HStack {
                        Image(systemName: "number")
                            .font(.system(size: 20))
                            .foregroundStyle(.brandGreen)
                            .frame(width: 28)

                        VStack(alignment: .leading, spacing: 2) {
                            Text("Max Tokens")
                                .font(.body)
                                .foregroundStyle(.white)
                            Text("Maximum response length")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }

                        Spacer()

                        Text(formatTokens(settings.maxTokens))
                            .font(.footnote.monospacedDigit())
                            .foregroundStyle(.brandGreen)
                            .frame(width: 44)
                    }

                    Slider(
                        value: Binding(
                            get: { Double(settings.maxTokens) },
                            set: { settings.maxTokens = Int($0) }
                        ),
                        in: 1024...16384,
                        step: 1024
                    )
                    .tint(.brandGreen)
                }
                .listRowBackground(Color.white.opacity(0.05))
            } header: {
                Text("Model Parameters")
            } footer: {
                Text("Lower temperature (0.1-0.3) for focused, deterministic responses. Higher (0.7-1.0) for creative, varied outputs.")
            }

            // Debug
            Section {
                ToggleRow(
                    title: "Show Debug Info",
                    subtitle: "Display token usage and timing",
                    systemImage: "ladybug",
                    isOn: Binding(
                        get: { settings.showDebugInfo },
                        set: { settings.showDebugInfo = $0 }
                    )
                )

                Button(action: {
                    Haptics.medium()
                    exportLogs()
                }) {
                    HStack(spacing: 12) {
                        Image(systemName: "square.and.arrow.up")
                            .font(.system(size: 20))
                            .foregroundStyle(.brandGreen)
                            .frame(width: 28)

                        VStack(alignment: .leading, spacing: 2) {
                            Text("Export Logs")
                                .font(.body)
                                .foregroundStyle(.white)
                            Text("Share app diagnostics")
                                .font(.caption)
                                .foregroundStyle(.secondary)
                        }

                        Spacer()

                        Image(systemName: "chevron.right")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }
                .listRowBackground(Color.white.opacity(0.05))
            } header: {
                Text("Debug")
            } footer: {
                Text("Debug info shows token counts and response times in the chat. Useful for monitoring API usage.")
            }
        }
        .listStyle(.insetGrouped)
        .scrollContentBackground(.hidden)
        .background(Constants.UI.backgroundMain)
        .navigationTitle("Advanced")
        .navigationBarTitleDisplayMode(.inline)
        .preferredColorScheme(.dark)
    }

    private func formatTokens(_ tokens: Int) -> String {
        if tokens >= 1000 {
            return String(format: "%.0fK", Double(tokens) / 1000)
        }
        return "\(tokens)"
    }

    private func exportLogs() {
        let appInfo = """
        Margot iOS App Diagnostics
        ==========================

        Version: \(Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0")
        Build: \(Bundle.main.infoDictionary?["CFBundleVersion"] as? String ?? "1")
        User ID: \(settings.userId)
        Server: \(settings.serverBaseURL)

        Settings:
        - Memory: \(settings.enableMemory)
        - Reasoning: \(settings.enableReasoning)
        - Light Research: \(settings.useLightResearch)
        - Deep Research: \(settings.useDeepResearch)
        - Freya: \(settings.useFreya)
        - Nano Banana: \(settings.useNanoBanana)
        - Veo: \(settings.useVeo)
        - Browser Control: \(settings.useBrowserControl)
        - Temperature: \(settings.temperature)
        - Max Tokens: \(settings.maxTokens)

        Device: \(UIDevice.current.model)
        iOS: \(UIDevice.current.systemVersion)
        Date: \(Date())
        """

        let activityVC = UIActivityViewController(
            activityItems: [appInfo],
            applicationActivities: nil
        )

        if let windowScene = UIApplication.shared.connectedScenes.first as? UIWindowScene,
           let rootVC = windowScene.windows.first?.rootViewController {
            rootVC.present(activityVC, animated: true)
        }
    }
}

#Preview {
    NavigationStack {
        AdvancedSettingsView()
            .environment(AppSettings())
    }
}
