import Foundation

enum Constants {
    // Patrick's Mac Tailscale IP (verified working 2025-12-06)
    static let baseURL = "http://100.109.119.79:8000"

    // API Endpoints
    static let chatEndpoint = "\(baseURL)/api/chat/completions"
    static let healthEndpoint = "\(baseURL)/api/health"
    static let conversationsEndpoint = "\(baseURL)/api/conversations"
    static let rootEndpoint = baseURL

    // App Configuration
    static let appName = "Margot"
    static let defaultUserId = "patrick"
}
