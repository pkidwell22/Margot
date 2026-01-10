import Foundation

@MainActor
class APIClient: ObservableObject {
    static let shared = APIClient()

    @Published var isConnected = false
    @Published var connectionError: String?

    private init() {}

    /// Check backend connectivity
    func checkHealth() async -> Bool {
        guard let url = URL(string: Constants.healthEndpoint) else {
            connectionError = "Invalid URL"
            return false
        }

        do {
            let (_, response) = try await URLSession.shared.data(from: url)
            if let httpResponse = response as? HTTPURLResponse {
                isConnected = httpResponse.statusCode == 200
                if isConnected {
                    connectionError = nil
                }
                return isConnected
            }
        } catch {
            connectionError = error.localizedDescription
            isConnected = false
        }

        return false
    }
}
