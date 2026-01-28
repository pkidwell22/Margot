import Foundation

/// Main API client for Margot backend
/// Base URL is configurable via AppSettings
@MainActor
final class APIClient: ObservableObject {
    static let shared = APIClient()

    private let sseClient = SSEClient()
    private let decoder: JSONDecoder

    @Published private(set) var connectionState: ConnectionState = .disconnected

    enum ConnectionState: Equatable {
        case disconnected
        case connecting
        case connected
        case error(String)
    }

    private init() {
        self.decoder = JSONDecoder()
        self.decoder.dateDecodingStrategy = .custom { decoder in
            let container = try decoder.singleValueContainer()
            var dateString = try container.decode(String.self)

            // Truncate microseconds to milliseconds (DateFormatter only supports 3 fractional digits)
            // "2026-01-28T01:02:50.340642" -> "2026-01-28T01:02:50.340"
            if let dotIndex = dateString.firstIndex(of: "."),
               dateString.distance(from: dotIndex, to: dateString.endIndex) > 4 {
                let msEndIndex = dateString.index(dotIndex, offsetBy: 4)
                dateString = String(dateString[..<msEndIndex])
            }

            let formatter = DateFormatter()
            formatter.locale = Locale(identifier: "en_US_POSIX")
            formatter.timeZone = TimeZone(identifier: "America/New_York")

            // Try with milliseconds
            formatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss.SSS"
            if let date = formatter.date(from: dateString) {
                return date
            }

            // Try without fractional seconds
            formatter.dateFormat = "yyyy-MM-dd'T'HH:mm:ss"
            if let date = formatter.date(from: dateString) {
                return date
            }

            throw DecodingError.dataCorrupted(.init(
                codingPath: decoder.codingPath,
                debugDescription: "Cannot decode date: \(dateString)"
            ))
        }
    }

    /// Get current base URL from settings
    private var baseURL: URL {
        let urlString = UserDefaults.standard.string(forKey: "serverBaseURL")
            ?? Constants.API.defaultBaseURL
        return URL(string: urlString) ?? URL(string: Constants.API.defaultBaseURL)!
    }

    // MARK: - Health Check

    func checkConnection() async {
        connectionState = .connecting

        do {
            let url = baseURL.appendingPathComponent(Constants.API.healthEndpoint)
            var request = URLRequest(url: url)
            request.timeoutInterval = Constants.Timeouts.healthCheck

            let (_, response) = try await URLSession.shared.data(for: request)

            if let httpResponse = response as? HTTPURLResponse,
               httpResponse.statusCode == 200 {
                connectionState = .connected
            } else {
                connectionState = .error("Backend unreachable")
            }
        } catch let error as URLError {
            switch error.code {
            case .timedOut:
                connectionState = .error("Connection timed out")
            case .cannotConnectToHost:
                connectionState = .error("Cannot connect - check Tailscale")
            case .notConnectedToInternet:
                connectionState = .error("No internet connection")
            default:
                connectionState = .error(error.localizedDescription)
            }
        } catch {
            connectionState = .error(error.localizedDescription)
        }
    }

    // MARK: - Chat Streaming

    func streamChat(request: ChatRequest) -> AsyncThrowingStream<SSEEvent, Error> {
        let url = baseURL.appendingPathComponent(Constants.API.chatEndpoint)

        var urlRequest = URLRequest(url: url)
        urlRequest.httpMethod = "POST"
        urlRequest.setValue("application/json", forHTTPHeaderField: "Content-Type")
        urlRequest.setValue("text/event-stream", forHTTPHeaderField: "Accept")

        do {
            let encoder = JSONEncoder()
            encoder.keyEncodingStrategy = .convertToSnakeCase
            urlRequest.httpBody = try encoder.encode(request)
        } catch {
            return AsyncThrowingStream { continuation in
                continuation.finish(throwing: error)
            }
        }

        return sseClient.stream(request: urlRequest)
    }

    func cancelStream() {
        sseClient.cancel()
    }

    // MARK: - Conversations

    func listConversations(
        userId: String = "default",
        page: Int = 1,
        limit: Int = 20
    ) async throws -> ConversationListResponse {
        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.conversationsEndpoint),
            resolvingAgainstBaseURL: false
        )!

        components.queryItems = [
            URLQueryItem(name: "user_id", value: userId),
            URLQueryItem(name: "page", value: String(page)),
            URLQueryItem(name: "limit", value: String(limit)),
            URLQueryItem(name: "sort", value: "recent")
        ]

        let (data, response) = try await URLSession.shared.data(from: components.url!)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        guard httpResponse.statusCode == 200 else {
            throw APIError.httpError(httpResponse.statusCode)
        }

        return try decoder.decode(ConversationListResponse.self, from: data)
    }

    // MARK: - File Upload

    func uploadFile(_ attachment: PendingAttachment, userId: String = "default") async throws -> FileUploadResponse {
        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.filesUploadEndpoint),
            resolvingAgainstBaseURL: false
        )!

        components.queryItems = [
            URLQueryItem(name: "user_id", value: userId)
        ]

        let boundary = "Boundary-\(UUID().uuidString)"

        var request = URLRequest(url: components.url!)
        request.httpMethod = "POST"
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 60 // Longer timeout for uploads

        // Build multipart form data
        var body = Data()

        // Add file data
        body.append("--\(boundary)\r\n".data(using: .utf8)!)
        body.append("Content-Disposition: form-data; name=\"file\"; filename=\"\(attachment.filename)\"\r\n".data(using: .utf8)!)
        body.append("Content-Type: \(attachment.mimeType)\r\n\r\n".data(using: .utf8)!)
        body.append(attachment.data)
        body.append("\r\n".data(using: .utf8)!)

        // Close boundary
        body.append("--\(boundary)--\r\n".data(using: .utf8)!)

        request.httpBody = body

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        guard httpResponse.statusCode == 200 || httpResponse.statusCode == 201 else {
            // Try to parse error message from response
            if let errorBody = try? JSONDecoder().decode([String: String].self, from: data),
               let detail = errorBody["detail"] {
                throw FileUploadError.uploadFailed(detail)
            }
            throw APIError.httpError(httpResponse.statusCode)
        }

        return try decoder.decode(FileUploadResponse.self, from: data)
    }

    func getConversationMessages(
        conversationId: String,
        userId: String = "default"
    ) async throws -> [Message] {
        var components = URLComponents(
            url: baseURL
                .appendingPathComponent(Constants.API.conversationsEndpoint)
                .appendingPathComponent(conversationId)
                .appendingPathComponent("messages"),
            resolvingAgainstBaseURL: false
        )!

        components.queryItems = [
            URLQueryItem(name: "user_id", value: userId)
        ]

        let (data, response) = try await URLSession.shared.data(from: components.url!)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        guard httpResponse.statusCode == 200 else {
            throw APIError.httpError(httpResponse.statusCode)
        }

        struct MessagesResponse: Codable {
            let conversationId: String
            let messages: [Message]

            enum CodingKeys: String, CodingKey {
                case conversationId = "conversation_id"
                case messages
            }
        }

        let decoded = try decoder.decode(MessagesResponse.self, from: data)
        return decoded.messages
    }
}

enum APIError: LocalizedError {
    case invalidResponse
    case httpError(Int)
    case decodingFailed
    case notConnected

    var errorDescription: String? {
        switch self {
        case .invalidResponse:
            return "Invalid server response"
        case .httpError(let code):
            return "Server error (\(code))"
        case .decodingFailed:
            return "Failed to decode response"
        case .notConnected:
            return "Not connected to backend"
        }
    }
}
