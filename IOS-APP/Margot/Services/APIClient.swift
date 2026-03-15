import Foundation

struct PaginatedMessagesResponse: Codable, Sendable {
    let conversationId: String
    let messages: [Message]
    let hasMore: Bool
    let nextCursor: String?
    let totalCount: Int

    enum CodingKeys: String, CodingKey {
        case conversationId = "conversation_id"
        case messages
        case hasMore = "has_more"
        case nextCursor = "next_cursor"
        case totalCount = "total_count"
    }
}

struct BulkDeleteConversationsResponse: Codable, Sendable {
    let deletedIds: [String]
    let deletedCount: Int

    enum CodingKeys: String, CodingKey {
        case deletedIds = "deleted_ids"
        case deletedCount = "deleted_count"
    }
}

struct BulkExportArchive: Sendable {
    let data: Data
    let filename: String
}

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
            formatter.timeZone = TimeZone(identifier: "UTC")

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

    private func resolveSynchronizedUserId(candidate _: String?) async -> String {
        let canonicalUserId = AppSettings.primaryUserId

        if UserDefaults.standard.string(forKey: "userId") != canonicalUserId {
            UserDefaults.standard.set(canonicalUserId, forKey: "userId")
        }

        if UserDefaults.standard.string(forKey: "margot_user_id") != canonicalUserId {
            UserDefaults.standard.set(canonicalUserId, forKey: "margot_user_id")
        }

        return canonicalUserId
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
        limit: Int = 20,
        cursor: String? = nil,
        pinnedOnly: Bool = false
    ) async throws -> ConversationListResponse {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.conversationsEndpoint),
            resolvingAgainstBaseURL: false
        )!

        var queryItems = [
            URLQueryItem(name: "user_id", value: resolvedUserId),
            URLQueryItem(name: "limit", value: String(limit)),
            URLQueryItem(name: "sort", value: "recent")
        ]

        if let cursor, !cursor.isEmpty {
            queryItems.append(URLQueryItem(name: "cursor", value: cursor))
        } else {
            queryItems.append(URLQueryItem(name: "page", value: String(page)))
        }

        if pinnedOnly {
            queryItems.append(URLQueryItem(name: "pinned_only", value: "true"))
        }

        components.queryItems = queryItems

        let (data, response) = try await URLSession.shared.data(from: components.url!)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        guard httpResponse.statusCode == 200 else {
            throw APIError.httpError(httpResponse.statusCode)
        }

        return try decoder.decode(ConversationListResponse.self, from: data)
    }

    func reorderPinnedConversations(
        userId: String = "default",
        orderedIds: [String]
    ) async throws {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        guard !orderedIds.isEmpty else {
            return
        }

        var components = URLComponents(
            url: baseURL
                .appendingPathComponent(Constants.API.conversationsEndpoint)
                .appendingPathComponent("reorder-pins"),
            resolvingAgainstBaseURL: false
        )!

        components.queryItems = [
            URLQueryItem(name: "user_id", value: resolvedUserId)
        ]

        struct PinReorderRequest: Codable {
            let orderedIds: [String]

            enum CodingKeys: String, CodingKey {
                case orderedIds = "ordered_ids"
            }
        }

        var request = URLRequest(url: components.url!)
        request.httpMethod = "PATCH"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(PinReorderRequest(orderedIds: orderedIds))

        let (_, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        guard httpResponse.statusCode == 200 else {
            throw APIError.httpError(httpResponse.statusCode)
        }
    }

    func bulkDeleteConversations(
        userId: String = "default",
        ids: [String]
    ) async throws -> BulkDeleteConversationsResponse {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        guard !ids.isEmpty else {
            return BulkDeleteConversationsResponse(deletedIds: [], deletedCount: 0)
        }

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.conversationsEndpoint).appendingPathComponent("bulk"),
            resolvingAgainstBaseURL: false
        )!

        components.queryItems = [
            URLQueryItem(name: "user_id", value: resolvedUserId)
        ]

        struct BulkDeleteRequest: Codable {
            let ids: [String]
        }

        var request = URLRequest(url: components.url!)
        request.httpMethod = "DELETE"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(BulkDeleteRequest(ids: ids))

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        guard httpResponse.statusCode == 200 else {
            if let detail = parseErrorDetail(from: data) {
                throw NSError(domain: "APIClient", code: httpResponse.statusCode, userInfo: [NSLocalizedDescriptionKey: detail])
            }
            throw APIError.httpError(httpResponse.statusCode)
        }

        return try decoder.decode(BulkDeleteConversationsResponse.self, from: data)
    }

    func bulkExportConversations(
        userId: String = "default",
        ids: [String],
        format: String = "json"
    ) async throws -> BulkExportArchive {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        guard !ids.isEmpty else {
            return BulkExportArchive(data: Data(), filename: "conversations-export-0.zip")
        }

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.conversationsEndpoint).appendingPathComponent("bulk-export"),
            resolvingAgainstBaseURL: false
        )!

        components.queryItems = [
            URLQueryItem(name: "user_id", value: resolvedUserId)
        ]

        struct BulkExportRequest: Codable {
            let ids: [String]
            let format: String
        }

        let normalizedFormat = format.lowercased() == "markdown" ? "markdown" : "json"

        var request = URLRequest(url: components.url!)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(BulkExportRequest(ids: ids, format: normalizedFormat))

        let (data, response) = try await URLSession.shared.data(for: request)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        guard httpResponse.statusCode == 200 else {
            if let detail = parseErrorDetail(from: data) {
                throw NSError(domain: "APIClient", code: httpResponse.statusCode, userInfo: [NSLocalizedDescriptionKey: detail])
            }
            throw APIError.httpError(httpResponse.statusCode)
        }

        let filename = parseFilename(from: httpResponse.value(forHTTPHeaderField: "Content-Disposition"))
            ?? "conversations-export-\(ids.count).zip"

        return BulkExportArchive(data: data, filename: filename)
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
        userId: String = "default",
        limit: Int = 50,
        before: String? = nil
    ) async throws -> PaginatedMessagesResponse {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL
                .appendingPathComponent(Constants.API.conversationsEndpoint)
                .appendingPathComponent(conversationId)
                .appendingPathComponent("messages"),
            resolvingAgainstBaseURL: false
        )!

        var queryItems = [
            URLQueryItem(name: "user_id", value: resolvedUserId),
            URLQueryItem(name: "limit", value: String(limit))
        ]

        if let before {
            queryItems.append(URLQueryItem(name: "before", value: before))
        }

        components.queryItems = queryItems

        let (data, response) = try await URLSession.shared.data(from: components.url!)

        guard let httpResponse = response as? HTTPURLResponse else {
            throw APIError.invalidResponse
        }

        guard httpResponse.statusCode == 200 else {
            throw APIError.httpError(httpResponse.statusCode)
        }

        return try decoder.decode(PaginatedMessagesResponse.self, from: data)
    }

    // MARK: - Scheduled Tasks

    func fetchScheduledTasks(
        userId: String? = nil
    ) async throws -> ScheduledTaskListResponse {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.scheduledTasksEndpoint),
            resolvingAgainstBaseURL: false
        )!
        components.queryItems = [URLQueryItem(name: "user_id", value: resolvedUserId)]

        let (data, response) = try await URLSession.shared.data(from: components.url!)
        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }
        return try decoder.decode(ScheduledTaskListResponse.self, from: data)
    }

    func getScheduledTask(
        id: String,
        userId: String? = nil
    ) async throws -> ScheduledTask {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.scheduledTasksEndpoint).appendingPathComponent(id),
            resolvingAgainstBaseURL: false
        )!
        components.queryItems = [URLQueryItem(name: "user_id", value: resolvedUserId)]

        let (data, response) = try await URLSession.shared.data(from: components.url!)
        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }
        return try decoder.decode(ScheduledTask.self, from: data)
    }

    func createScheduledTask(
        _ createRequest: CreateTaskRequest,
        userId: String? = nil
    ) async throws -> ScheduledTask {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.scheduledTasksEndpoint),
            resolvingAgainstBaseURL: false
        )!
        components.queryItems = [URLQueryItem(name: "user_id", value: resolvedUserId)]

        var request = URLRequest(url: components.url!)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(createRequest)

        let (data, response) = try await URLSession.shared.data(for: request)
        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 201 else {
            if let detail = parseErrorDetail(from: data) {
                throw NSError(domain: "APIClient", code: (response as? HTTPURLResponse)?.statusCode ?? -1, userInfo: [NSLocalizedDescriptionKey: detail])
            }
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }
        return try decoder.decode(ScheduledTask.self, from: data)
    }

    func updateScheduledTask(
        id: String,
        updates: UpdateTaskRequest,
        userId: String? = nil
    ) async throws -> ScheduledTask {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.scheduledTasksEndpoint).appendingPathComponent(id),
            resolvingAgainstBaseURL: false
        )!
        components.queryItems = [URLQueryItem(name: "user_id", value: resolvedUserId)]

        var request = URLRequest(url: components.url!)
        request.httpMethod = "PATCH"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.httpBody = try JSONEncoder().encode(updates)

        let (data, response) = try await URLSession.shared.data(for: request)
        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            if let detail = parseErrorDetail(from: data) {
                throw NSError(domain: "APIClient", code: (response as? HTTPURLResponse)?.statusCode ?? -1, userInfo: [NSLocalizedDescriptionKey: detail])
            }
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }
        return try decoder.decode(ScheduledTask.self, from: data)
    }

    func deleteScheduledTask(
        id: String,
        userId: String? = nil
    ) async throws {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.scheduledTasksEndpoint).appendingPathComponent(id),
            resolvingAgainstBaseURL: false
        )!
        components.queryItems = [URLQueryItem(name: "user_id", value: resolvedUserId)]

        var request = URLRequest(url: components.url!)
        request.httpMethod = "DELETE"

        let (_, response) = try await URLSession.shared.data(for: request)
        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 204 else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }
    }

    func pauseScheduledTask(
        id: String,
        userId: String? = nil
    ) async throws -> ScheduledTask {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.scheduledTasksEndpoint).appendingPathComponent(id).appendingPathComponent("pause"),
            resolvingAgainstBaseURL: false
        )!
        components.queryItems = [URLQueryItem(name: "user_id", value: resolvedUserId)]

        var request = URLRequest(url: components.url!)
        request.httpMethod = "POST"

        let (data, response) = try await URLSession.shared.data(for: request)
        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }
        return try decoder.decode(ScheduledTask.self, from: data)
    }

    func resumeScheduledTask(
        id: String,
        userId: String? = nil
    ) async throws -> ScheduledTask {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.scheduledTasksEndpoint).appendingPathComponent(id).appendingPathComponent("resume"),
            resolvingAgainstBaseURL: false
        )!
        components.queryItems = [URLQueryItem(name: "user_id", value: resolvedUserId)]

        var request = URLRequest(url: components.url!)
        request.httpMethod = "POST"

        let (data, response) = try await URLSession.shared.data(for: request)
        guard let httpResponse = response as? HTTPURLResponse, httpResponse.statusCode == 200 else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }
        return try decoder.decode(ScheduledTask.self, from: data)
    }

    struct RunTaskResponse: Codable {
        let taskId: String
        let executionId: String?
        let status: String  // "started" | "already_running"
        let message: String

        enum CodingKeys: String, CodingKey {
            case taskId = "task_id"
            case executionId = "execution_id"
            case status, message
        }
    }

    func runScheduledTask(
        id: String,
        userId: String? = nil
    ) async throws -> RunTaskResponse {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.scheduledTasksEndpoint).appendingPathComponent(id).appendingPathComponent("run"),
            resolvingAgainstBaseURL: false
        )!
        components.queryItems = [URLQueryItem(name: "user_id", value: resolvedUserId)]

        var request = URLRequest(url: components.url!)
        request.httpMethod = "POST"

        let (data, response) = try await URLSession.shared.data(for: request)
        guard let httpResponse = response as? HTTPURLResponse, (200...299).contains(httpResponse.statusCode) else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }
        return try decoder.decode(RunTaskResponse.self, from: data)
    }

    struct StopTaskResponse: Codable {
        let taskId: String
        let executionId: String?
        let status: String  // "stop_requested" | "not_running"
        let message: String

        enum CodingKeys: String, CodingKey {
            case taskId = "task_id"
            case executionId = "execution_id"
            case status, message
        }
    }

    func stopScheduledTask(
        id: String,
        userId: String? = nil
    ) async throws -> StopTaskResponse {
        let resolvedUserId = await resolveSynchronizedUserId(candidate: userId)

        var components = URLComponents(
            url: baseURL.appendingPathComponent(Constants.API.scheduledTasksEndpoint).appendingPathComponent(id).appendingPathComponent("stop"),
            resolvingAgainstBaseURL: false
        )!
        components.queryItems = [URLQueryItem(name: "user_id", value: resolvedUserId)]

        var request = URLRequest(url: components.url!)
        request.httpMethod = "POST"

        let (data, response) = try await URLSession.shared.data(for: request)
        guard let httpResponse = response as? HTTPURLResponse, (200...299).contains(httpResponse.statusCode) else {
            throw APIError.httpError((response as? HTTPURLResponse)?.statusCode ?? -1)
        }
        return try decoder.decode(StopTaskResponse.self, from: data)
    }

    private func parseErrorDetail(from data: Data) -> String? {
        guard let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            return nil
        }
        return json["detail"] as? String
    }

    private func parseFilename(from contentDisposition: String?) -> String? {
        guard let contentDisposition else { return nil }

        let parts = contentDisposition
            .split(separator: ";")
            .map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }

        guard let filenamePart = parts.first(where: { $0.lowercased().hasPrefix("filename=") }) else {
            return nil
        }

        let rawFilename = String(filenamePart.dropFirst("filename=".count))
        return rawFilename.trimmingCharacters(in: CharacterSet(charactersIn: "\""))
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
