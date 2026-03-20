import Foundation

/// Observable service that fetches and caches the coordinator model catalog.
/// Injected as an environment object and shared across the app.
@MainActor
@Observable
final class ModelCatalogService {
    private(set) var models: [CoordinatorModelEntry] = []
    private(set) var defaultModelId: String = ""
    private(set) var isFetching = false
    private var hasFetched = false

    /// Fetch the catalog once per session. Subsequent calls are no-ops.
    func fetchIfNeeded(baseURL: String) async {
        guard !hasFetched, !isFetching else { return }
        isFetching = true
        defer { isFetching = false }

        do {
            let response = try await ModelCatalogClient.fetchCoordinatorModels(
                baseURL: baseURL,
                includeExperimental: true
            )
            models = response.models
            defaultModelId = response.defaultModel
            hasFetched = true
        } catch {
            // Silent — bottom bar falls back to ModelDisplayNames
        }
    }

    /// Look up a catalog entry by model ID.
    func modelEntry(for id: String) -> CoordinatorModelEntry? {
        models.first { $0.id == id }
    }

    /// Human-readable name: catalog display_name → ModelDisplayNames fallback.
    func displayName(for modelId: String) -> String {
        if modelId.isEmpty { return "Auto" }
        if let entry = modelEntry(for: modelId) {
            return entry.displayName
        }
        return ModelDisplayNames.format(modelId)
    }

    /// Whether the resolved model supports reasoning level selection.
    func supportsReasoningLevels(for modelId: String) -> Bool {
        let resolvedId = modelId.isEmpty ? defaultModelId : modelId
        return modelEntry(for: resolvedId)?.reasoning?.levelsSupported ?? false
    }

    /// Whether the resolved model supports reasoning at all.
    func supportsReasoning(for modelId: String) -> Bool {
        let resolvedId = modelId.isEmpty ? defaultModelId : modelId
        guard let entry = modelEntry(for: resolvedId) else { return true }
        return entry.reasoning?.supported ?? true
    }
}
