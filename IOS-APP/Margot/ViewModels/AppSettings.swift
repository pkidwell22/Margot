import Foundation
import SwiftUI

/// Persisted app settings using @AppStorage
/// Settings are read dynamically by ChatViewModel on each message send
@MainActor
@Observable
final class AppSettings {
    // MARK: - Server Configuration

    @ObservationIgnored
    @AppStorage("serverBaseURL") var serverBaseURL = Constants.API.defaultBaseURL

    // MARK: - User Identity
    static let canonicalUserId = "c1d707fd-3cee-4ad4-a20d-3ba4eda2258e"
    static let primaryUserId = canonicalUserId

    @ObservationIgnored
    @AppStorage("userId") var userId = AppSettings.primaryUserId

    init() {
        normalizeUserIdentity()
        migrateReasoningSettings()
    }

    /// Migrate boolean-only reasoning to level-based. If the old toggle was
    /// on but no level was ever set, bump the level to "default".
    private func migrateReasoningSettings() {
        if enableReasoning && selectedReasoningLevel == "none" {
            selectedReasoningLevel = "default"
        }
    }

    private func normalizeUserIdentity() {
        if userId != Self.canonicalUserId {
            userId = Self.canonicalUserId
        }

        if UserDefaults.standard.string(forKey: "margot_user_id") != Self.canonicalUserId {
            UserDefaults.standard.set(Self.canonicalUserId, forKey: "margot_user_id")
        }
    }

    // MARK: - Feature Toggles

    @ObservationIgnored
    @AppStorage("enableReasoning") var enableReasoning = false

    @ObservationIgnored
    @AppStorage("selectedReasoningLevel") var selectedReasoningLevel: String = "none"

    @ObservationIgnored
    @AppStorage("enableMemory") var enableMemory = true

    @ObservationIgnored
    @AppStorage("useLightResearch") var useLightResearch = false

    @ObservationIgnored
    @AppStorage("useDeepResearch") var useDeepResearch = false

    // MARK: - Specialized Agents

    @ObservationIgnored
    @AppStorage("useNanoBanana") var useNanoBanana = false

    @ObservationIgnored
    @AppStorage("useVeo") var useVeo = false

    @ObservationIgnored
    @AppStorage("useBrowserControl") var useBrowserControl = false

    // MARK: - Internet Provider

    @ObservationIgnored
    @AppStorage("defaultInternetProvider") var defaultInternetProvider: String = "brave"

    // MARK: - Coordinator Model Selection (Phase 3)

    @ObservationIgnored
    @AppStorage("selectedCoordinatorModel") var selectedCoordinatorModel: String = ""

    @ObservationIgnored
    @AppStorage("showExperimentalModels") var showExperimentalModels: Bool = false

    // MARK: - Model Parameters

    @ObservationIgnored
    @AppStorage("temperature") var temperature: Double = 0.3

    @ObservationIgnored
    @AppStorage("maxTokens") var maxTokens: Int = 4096

    // MARK: - Debug

    @ObservationIgnored
    @AppStorage("showDebugInfo") var showDebugInfo = false

    // MARK: - Validation

    /// Validate and normalize server URL
    func validateServerURL(_ url: String) -> String? {
        var normalized = url.trimmingCharacters(in: .whitespacesAndNewlines)

        // Add http:// if no scheme
        if !normalized.contains("://") {
            normalized = "http://" + normalized
        }

        // Remove trailing slash
        while normalized.hasSuffix("/") {
            normalized.removeLast()
        }

        // Validate URL format
        guard URL(string: normalized) != nil else {
            return nil
        }

        return normalized
    }

    /// Update server URL with validation
    func setServerURL(_ url: String) -> Bool {
        guard let normalized = validateServerURL(url) else {
            return false
        }
        serverBaseURL = normalized
        return true
    }
}
