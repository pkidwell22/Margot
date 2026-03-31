import Foundation

/// A single coordinator model entry from the backend catalog.
struct CoordinatorModelEntry: Codable, Identifiable, Sendable {
    let id: String
    let displayName: String
    let subtitle: String?
    let provider: String
    let tier: String
    let badges: [String]
    let warnings: [String]
    let latencyClass: String
    let costClass: String
    let isDefault: Bool
    let selectionPolicy: SelectionPolicy
    let recommendedFor: [String]
    let reasoning: Reasoning?

    struct Reasoning: Codable, Sendable {
        let supported: Bool
        let levelsSupported: Bool

        enum CodingKeys: String, CodingKey {
            case supported
            case levelsSupported = "levels_supported"
        }
    }

    struct SelectionPolicy: Codable, Sendable {
        let allowed: Bool
        let requiresConfirmation: Bool

        enum CodingKeys: String, CodingKey {
            case allowed
            case requiresConfirmation = "requires_confirmation"
        }
    }

    enum CodingKeys: String, CodingKey {
        case id
        case displayName = "display_name"
        case subtitle, provider, tier, badges, warnings
        case latencyClass = "latency_class"
        case costClass = "cost_class"
        case isDefault = "is_default"
        case selectionPolicy = "selection_policy"
        case recommendedFor = "recommended_for"
        case reasoning
    }
}

/// Response envelope from GET /api/models/coordinator.
struct CatalogResponse: Codable, Sendable {
    let defaultModel: String
    let recommendedModel: String
    let catalogVersion: String
    let models: [CoordinatorModelEntry]

    enum CodingKeys: String, CodingKey {
        case defaultModel = "default_model"
        case recommendedModel = "recommended_model"
        case catalogVersion = "catalog_version"
        case models
    }
}

/// Fetches the coordinator model catalog from the backend.
@MainActor
enum ModelCatalogClient {
    static func fetchCoordinatorModels(
        baseURL: String,
        includeExperimental: Bool = false
    ) async throws -> CatalogResponse {
        var urlString = "\(baseURL)/api/models/coordinator"
        if includeExperimental {
            urlString += "?include_experimental=true"
        }

        guard let url = URL(string: urlString) else {
            throw URLError(.badURL)
        }

        let (data, response) = try await URLSession.shared.data(from: url)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw URLError(.badServerResponse)
        }

        return try JSONDecoder().decode(CatalogResponse.self, from: data)
    }
}
