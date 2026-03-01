import SwiftUI

struct AdvancedSettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(AppSettings.self) private var settings

    var body: some View {
        ScrollView {
            VStack(spacing: 0) {
                // MARK: - Specialized Agents
                AdvancedSectionHeader(title: "SPECIALIZED AGENTS")

                AdvancedCard {
                    AdvancedToggleRow(
                        title: "Freya",
                        subtitle: "Code generation and debugging",
                        isOn: Binding(
                            get: { settings.useFreya },
                            set: { settings.useFreya = $0 }
                        )
                    )

                    AdvancedDivider()

                    AdvancedToggleRow(
                        title: "Nano Banana",
                        subtitle: "Image generation with FLUX",
                        isOn: Binding(
                            get: { settings.useNanoBanana },
                            set: { settings.useNanoBanana = $0 }
                        )
                    )

                    AdvancedDivider()

                    AdvancedToggleRow(
                        title: "Veo",
                        subtitle: "Video generation with Google Veo",
                        isOn: Binding(
                            get: { settings.useVeo },
                            set: { settings.useVeo = $0 }
                        )
                    )

                    AdvancedDivider()

                    AdvancedToggleRow(
                        title: "Browser Control",
                        subtitle: "Automated web browsing",
                        isOn: Binding(
                            get: { settings.useBrowserControl },
                            set: { settings.useBrowserControl = $0 }
                        )
                    )
                }

                AdvancedSectionFooter(text: "Enable specialized AI agents for specific tasks. These may increase response time and API costs.")

                // MARK: - Model Parameters
                AdvancedSectionHeader(title: "MODEL PARAMETERS")

                AdvancedCard {
                    VStack(alignment: .leading, spacing: 12) {
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text("Temperature")
                                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                Text("Controls randomness in responses")
                                    .font(.system(size: 12))
                                    .foregroundStyle(.white.opacity(0.35))
                            }

                            Spacer()

                            Text(String(format: "%.1f", settings.temperature))
                                .font(.system(size: 13).monospacedDigit())
                                .foregroundStyle(.white.opacity(0.5))
                        }

                        Slider(
                            value: Binding(
                                get: { settings.temperature },
                                set: { settings.temperature = $0 }
                            ),
                            in: 0...1,
                            step: 0.1
                        )
                        .tint(.white.opacity(0.4))
                    }

                    AdvancedDivider()

                    VStack(alignment: .leading, spacing: 12) {
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text("Max Tokens")
                                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                Text("Maximum response length")
                                    .font(.system(size: 12))
                                    .foregroundStyle(.white.opacity(0.35))
                            }

                            Spacer()

                            Text(formatTokens(settings.maxTokens))
                                .font(.system(size: 13).monospacedDigit())
                                .foregroundStyle(.white.opacity(0.5))
                        }

                        Slider(
                            value: Binding(
                                get: { Double(settings.maxTokens) },
                                set: { settings.maxTokens = Int($0) }
                            ),
                            in: 1024...16384,
                            step: 1024
                        )
                        .tint(.white.opacity(0.4))
                    }
                }

                AdvancedSectionFooter(text: "Lower temperature (0.1–0.3) for focused, deterministic responses. Higher (0.7–1.0) for creative, varied outputs.")

                // MARK: - Debug
                AdvancedSectionHeader(title: "DEBUG")

                AdvancedCard {
                    AdvancedToggleRow(
                        title: "Show Debug Info",
                        subtitle: "Display token usage and timing",
                        isOn: Binding(
                            get: { settings.showDebugInfo },
                            set: { settings.showDebugInfo = $0 }
                        )
                    )

                    AdvancedDivider()

                    Button(action: {
                        Haptics.medium()
                        exportLogs()
                    }) {
                        HStack {
                            VStack(alignment: .leading, spacing: 2) {
                                Text("Export Logs")
                                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                Text("Share app diagnostics")
                                    .font(.system(size: 12))
                                    .foregroundStyle(.white.opacity(0.35))
                            }

                            Spacer()

                            Image(systemName: "square.and.arrow.up")
                                .font(.system(size: 14, weight: .medium))
                                .foregroundStyle(.white.opacity(0.3))
                        }
                    }
                }

                AdvancedSectionFooter(text: "Debug info shows token counts and response times in the chat. Useful for monitoring API usage.")

                Spacer(minLength: 24)
            }
        }
        .background(Constants.UI.backgroundMain)
        .navigationTitle("Advanced")
        .navigationBarTitleDisplayMode(.inline)
        .toolbarBackground(Constants.UI.backgroundMain, for: .navigationBar)
        .toolbarBackground(.visible, for: .navigationBar)
        .toolbarColorScheme(.dark, for: .navigationBar)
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

// MARK: - Layout Components

private struct AdvancedSectionHeader: View {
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

private struct AdvancedSectionFooter: View {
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

private struct AdvancedCard<Content: View>: View {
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

private struct AdvancedDivider: View {
    var body: some View {
        Rectangle()
            .fill(Color.white.opacity(0.06))
            .frame(height: 1)
            .padding(.vertical, 12)
    }
}

private struct AdvancedToggleRow: View {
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
        .tint(.brandGreen)
        .onChange(of: isOn) { _, _ in Haptics.light() }
    }
}

#Preview {
    NavigationStack {
        AdvancedSettingsView()
            .environment(AppSettings())
    }
}
