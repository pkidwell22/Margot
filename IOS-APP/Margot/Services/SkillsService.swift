import Foundation

actor SkillsService {
    static let shared = SkillsService()

    private var cachedSkills: [SkillSummary]?
    private var cacheTimestamp: Date?
    private let cacheTTL: TimeInterval = 300 // 5 minutes

    private var baseURL: URL {
        let urlString = UserDefaults.standard.string(forKey: "serverBaseURL")
            ?? Constants.API.defaultBaseURL
        return URL(string: urlString) ?? URL(string: Constants.API.defaultBaseURL)!
    }

    func fetchSkills(forceRefresh: Bool = false) async throws -> [SkillSummary] {
        if !forceRefresh,
           let cached = cachedSkills,
           let timestamp = cacheTimestamp,
           Date().timeIntervalSince(timestamp) < cacheTTL {
            return cached
        }

        let url = baseURL.appendingPathComponent(Constants.API.skillsEndpoint)
        let (data, response) = try await URLSession.shared.data(from: url)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }

        let skills = try JSONDecoder().decode([SkillSummary].self, from: data)
        cachedSkills = skills
        cacheTimestamp = Date()
        return skills
    }

    func fetchSkillDetail(name: String) async throws -> SkillDetail {
        let url = baseURL
            .appendingPathComponent(Constants.API.skillsEndpoint)
            .appendingPathComponent(name)

        let (data, response) = try await URLSession.shared.data(from: url)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }

        return try JSONDecoder().decode(SkillDetail.self, from: data)
    }

    func debugPartition(task: String, agentType: String = "coordinator", url: String? = nil) async throws -> DebugPartitionResponse {
        var components = URLComponents(url: baseURL.appendingPathComponent("skills/debug-partition"), resolvingAgainstBaseURL: false)!
        components.queryItems = [
            URLQueryItem(name: "task", value: task),
            URLQueryItem(name: "agent_type", value: agentType)
        ]
        if let url, !url.isEmpty {
            components.queryItems?.append(URLQueryItem(name: "url", value: url))
        }
        var request = URLRequest(url: components.url!)
        request.httpMethod = "POST"
        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }

        return try JSONDecoder().decode(DebugPartitionResponse.self, from: data)
    }

    func invalidateCache() {
        cachedSkills = nil
        cacheTimestamp = nil
    }
}
