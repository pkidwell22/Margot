import SwiftUI

struct AdvancedSettingsView: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(AppSettings.self) private var settings

    @State private var catalogModels: [CoordinatorModelEntry] = []
    @State private var catalogLoading = false
    @State private var catalogError: String?

    var body: some View {
        ScrollView {
            VStack(spacing: 0) {
                // MARK: - Coordinator Model
                AdvancedSectionHeader(title: "COORDINATOR MODEL")

                AdvancedCard {
                    if catalogLoading {
                        HStack {
                            ProgressView()
                                .tint(.white.opacity(0.4))
                            Text("Loading models...")
                                .font(.system(size: 13))
                                .foregroundStyle(.white.opacity(0.4))
                        }
                        .frame(maxWidth: .infinity, alignment: .center)
                        .padding(.vertical, 8)
                    } else if let error = catalogError {
                        Text(error)
                            .font(.system(size: 12))
                            .foregroundStyle(.red.opacity(0.7))
                            .padding(.vertical, 4)
                    } else {
                        // Default option
                        Button(action: {
                            Haptics.light()
                            settings.selectedCoordinatorModel = ""
                        }) {
                            HStack {
                                VStack(alignment: .leading, spacing: 2) {
                                    Text("Default")
                                        .font(.custom("BricolageGrotesque-Medium", size: 15))
                                        .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                    Text("Uses backend default coordinator")
                                        .font(.system(size: 12))
                                        .foregroundStyle(.white.opacity(0.35))
                                }
                                Spacer()
                                if settings.selectedCoordinatorModel.isEmpty {
                                    Image(systemName: "checkmark")
                                        .font(.system(size: 14, weight: .semibold))
                                        .foregroundStyle(.blue)
                                }
                            }
                        }

                        ForEach(catalogModels) { model in
                            AdvancedDivider()

                            Button(action: {
                                Haptics.light()
                                settings.selectedCoordinatorModel = model.id
                            }) {
                                HStack {
                                    VStack(alignment: .leading, spacing: 2) {
                                        HStack(spacing: 6) {
                                            Text(model.displayName)
                                                .font(.custom("BricolageGrotesque-Medium", size: 15))
                                                .foregroundStyle(.white.opacity(Constants.UI.textPrimary))

                                            ForEach(model.badges, id: \.self) { badge in
                                                Text(badge)
                                                    .font(.system(size: 9, weight: .semibold))
                                                    .textCase(.uppercase)
                                                    .padding(.horizontal, 5)
                                                    .padding(.vertical, 1)
                                                    .background(badgeColor(for: badge).opacity(0.15))
                                                    .foregroundStyle(badgeColor(for: badge))
                                                    .clipShape(RoundedRectangle(cornerRadius: 3))
                                            }
                                        }

                                        if let subtitle = model.subtitle, !subtitle.isEmpty {
                                            Text(subtitle)
                                                .font(.system(size: 12))
                                                .foregroundStyle(.white.opacity(0.35))
                                        }

                                        if !model.warnings.isEmpty {
                                            Text(model.warnings[0])
                                                .font(.system(size: 10))
                                                .foregroundStyle(.orange.opacity(0.7))
                                        }
                                    }
                                    Spacer()
                                    if settings.selectedCoordinatorModel == model.id {
                                        Image(systemName: "checkmark")
                                            .font(.system(size: 14, weight: .semibold))
                                            .foregroundStyle(.blue)
                                    }
                                }
                            }
                        }

                        AdvancedDivider()

                        AdvancedToggleRow(
                            title: "Show Experimental",
                            subtitle: "Include untested models",
                            isOn: Binding(
                                get: { settings.showExperimentalModels },
                                set: {
                                    settings.showExperimentalModels = $0
                                    Task { await loadCatalog() }
                                }
                            )
                        )
                    }
                }

                AdvancedSectionFooter(text: "Experimental models are untested and may behave unpredictably. The default model is production-certified.")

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
        .task {
            await loadCatalog()
        }
    }

    private func loadCatalog() async {
        catalogLoading = true
        catalogError = nil
        do {
            let response = try await ModelCatalogClient.fetchCoordinatorModels(
                baseURL: settings.serverBaseURL,
                includeExperimental: settings.showExperimentalModels
            )
            catalogModels = response.models
        } catch {
            catalogError = "Failed to load models"
        }
        catalogLoading = false
    }

    private func badgeColor(for badge: String) -> Color {
        switch badge.lowercased() {
        case "certified": return .green
        case "experimental": return .orange
        case "reasoning": return .blue
        default: return .gray
        }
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
        - Coordinator Model: \(settings.selectedCoordinatorModel.isEmpty ? "Default" : settings.selectedCoordinatorModel)
        - Memory: \(settings.enableMemory)
        - Reasoning: \(settings.enableReasoning)
        - Light Research: \(settings.useLightResearch)
        - Deep Research: \(settings.useDeepResearch)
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
        .tint(.blue)
        .onChange(of: isOn) { _, _ in Haptics.light() }
    }
}

#Preview {
    NavigationStack {
        AdvancedSettingsView()
            .environment(AppSettings())
    }
}
