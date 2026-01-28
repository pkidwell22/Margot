# iOS-003: Networking Layer (SSE + API Client)

## Overview
Build the networking infrastructure: robust SSE streaming client with proper parsing, REST API client with configurable base URL, and connection management with retry logic.

## Priority
🔴 **Critical** - Core infrastructure for all features

## Estimated Effort
~2 hours

## Dependencies
- iOS-001 (Project Setup)
- iOS-002 (Data Models)

---

## Requirements

### 1. Services/SSEParser.swift
```swift
import Foundation

/// Parses Server-Sent Events from chunked data
/// Handles multi-line data segments and keepalive lines
final class SSEParser {
    private var buffer = ""
    
    /// Parse a chunk of data and return any complete events
    func parse(_ chunk: String) -> [SSEEvent] {
        buffer += chunk
        var events: [SSEEvent] = []
        
        // SSE events are separated by double newlines
        while let range = buffer.range(of: "\n\n") {
            let eventText = String(buffer[..<range.lowerBound])
            buffer = String(buffer[range.upperBound...])
            
            // Skip empty events
            guard !eventText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else {
                continue
            }
            
            if let event = parseEvent(eventText) {
                events.append(event)
            }
        }
        
        return events
    }
    
    /// Parse a single SSE event (may have multiple lines)
    private func parseEvent(_ text: String) -> SSEEvent? {
        let lines = text.components(separatedBy: "\n")
        var dataLines: [String] = []
        var eventType: String? = nil
        
        for line in lines {
            // Skip empty lines
            if line.isEmpty { continue }
            
            // Skip comment/keepalive lines (start with :)
            if line.hasPrefix(":") { continue }
            
            // Parse event type
            if line.hasPrefix("event:") {
                eventType = String(line.dropFirst(6)).trimmingCharacters(in: .whitespaces)
                continue
            }
            
            // Parse data lines
            if line.hasPrefix("data:") {
                let data = String(line.dropFirst(5)).trimmingCharacters(in: .whitespaces)
                dataLines.append(data)
            } else if line.hasPrefix("data: ") {
                let data = String(line.dropFirst(6))
                dataLines.append(data)
            }
        }
        
        // Combine multi-line data
        let jsonString = dataLines.joined(separator: "\n")
        
        guard !jsonString.isEmpty else { return nil }
        
        // Handle [DONE] marker
        if jsonString == "[DONE]" {
            return .done(usage: nil)
        }
        
        // Parse JSON
        guard let data = jsonString.data(using: .utf8) else {
            print("[SSEParser] Failed to convert to data: \(jsonString)")
            return nil
        }
        
        do {
            let raw = try JSONDecoder().decode(SSEEventRaw.self, from: data)
            return raw.toEvent()
        } catch {
            print("[SSEParser] JSON decode error: \(error) for: \(jsonString.prefix(200))")
            return nil
        }
    }
    
    /// Reset parser state (call between requests)
    func reset() {
        buffer = ""
    }
}
```

### 2. Services/SSEClient.swift
```swift
import Foundation

/// Delegate-based SSE client wrapped in AsyncThrowingStream
/// Supports cancellation, timeout handling, and automatic cleanup
final class SSEClient: NSObject, URLSessionDataDelegate, @unchecked Sendable {
    private var session: URLSession?
    private var task: URLSessionDataTask?
    private var continuation: AsyncThrowingStream<SSEEvent, Error>.Continuation?
    private let parser = SSEParser()
    private var isActive = false
    
    /// Create an async stream of SSE events for a request
    func stream(request: URLRequest) -> AsyncThrowingStream<SSEEvent, Error> {
        // Cancel any existing task
        cancel()
        parser.reset()
        
        return AsyncThrowingStream { [weak self] continuation in
            guard let self = self else {
                continuation.finish(throwing: SSEError.clientDeallocated)
                return
            }
            
            self.continuation = continuation
            self.isActive = true
            
            let config = URLSessionConfiguration.default
            config.timeoutIntervalForRequest = Constants.Timeouts.sseRequest
            config.timeoutIntervalForResource = Constants.Timeouts.sseResource
            
            self.session = URLSession(
                configuration: config,
                delegate: self,
                delegateQueue: nil
            )
            
            self.task = self.session?.dataTask(with: request)
            self.task?.resume()
            
            continuation.onTermination = { [weak self] _ in
                self?.cancel()
            }
        }
    }
    
    /// Cancel the current stream
    func cancel() {
        guard isActive else { return }
        isActive = false
        
        task?.cancel()
        task = nil
        session?.invalidateAndCancel()
        session = nil
        continuation?.finish()
        continuation = nil
        parser.reset()
    }
    
    // MARK: - URLSessionDataDelegate
    
    func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        guard isActive, let text = String(data: data, encoding: .utf8) else { return }
        
        let events = parser.parse(text)
        for event in events {
            // Skip keepalive in stream output
            if case .keepalive = event { continue }
            
            continuation?.yield(event)
            
            // Finish stream on done or error
            if case .done = event {
                isActive = false
                continuation?.finish()
            } else if case .error(let message) = event {
                isActive = false
                continuation?.finish(throwing: SSEError.serverError(message))
            }
        }
    }
    
    func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        guard isActive else { return }
        isActive = false
        
        if let error = error {
            // Ignore cancellation errors
            if (error as NSError).code == NSURLErrorCancelled { 
                continuation?.finish()
                return 
            }
            continuation?.finish(throwing: error)
        } else {
            continuation?.finish()
        }
    }
    
    func urlSession(
        _ session: URLSession,
        dataTask: URLSessionDataTask,
        didReceive response: URLResponse,
        completionHandler: @escaping (URLSession.ResponseDisposition) -> Void
    ) {
        guard let httpResponse = response as? HTTPURLResponse else {
            completionHandler(.cancel)
            continuation?.finish(throwing: SSEError.invalidResponse)
            return
        }
        
        if httpResponse.statusCode != 200 {
            completionHandler(.cancel)
            continuation?.finish(throwing: SSEError.httpError(httpResponse.statusCode))
            return
        }
        
        completionHandler(.allow)
    }
}

enum SSEError: LocalizedError {
    case clientDeallocated
    case invalidResponse
    case httpError(Int)
    case serverError(String)
    case connectionLost
    
    var errorDescription: String? {
        switch self {
        case .clientDeallocated:
            return "Connection was closed"
        case .invalidResponse:
            return "Invalid server response"
        case .httpError(let code):
            return "Server error (\(code))"
        case .serverError(let message):
            return message
        case .connectionLost:
            return "Connection lost"
        }
    }
}
```

### 3. Services/APIClient.swift
```swift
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
        self.decoder.dateDecodingStrategy = .iso8601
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
```

### 4. Services/ConnectionMonitor.swift
```swift
import Foundation
import Network

/// Monitors network connectivity and backend availability
@MainActor
@Observable
final class ConnectionMonitor {
    private let monitor = NWPathMonitor()
    private let queue = DispatchQueue(label: "ConnectionMonitor")
    
    var isNetworkAvailable = false
    var isBackendReachable = false
    
    /// Last successful connection time
    private(set) var lastConnectedAt: Date?
    
    /// Retry count for exponential backoff
    private var retryCount = 0
    private let maxRetries = 5
    
    init() {
        startMonitoring()
    }
    
    private func startMonitoring() {
        monitor.pathUpdateHandler = { [weak self] path in
            Task { @MainActor in
                let wasAvailable = self?.isNetworkAvailable ?? false
                self?.isNetworkAvailable = path.status == .satisfied
                
                // Check backend when network becomes available
                if path.status == .satisfied {
                    // Reset retry count on network restore
                    if !wasAvailable {
                        self?.retryCount = 0
                    }
                    await self?.checkBackend()
                } else {
                    self?.isBackendReachable = false
                }
            }
        }
        monitor.start(queue: queue)
    }
    
    func checkBackend() async {
        await APIClient.shared.checkConnection()
        let wasReachable = isBackendReachable
        isBackendReachable = APIClient.shared.connectionState == .connected
        
        if isBackendReachable {
            lastConnectedAt = Date()
            retryCount = 0
        } else if !wasReachable {
            // Schedule retry with exponential backoff
            scheduleRetry()
        }
    }
    
    private func scheduleRetry() {
        guard retryCount < maxRetries else { return }
        
        retryCount += 1
        let delay = pow(2.0, Double(retryCount)) // 2, 4, 8, 16, 32 seconds
        
        Task {
            try? await Task.sleep(for: .seconds(delay))
            if isNetworkAvailable && !isBackendReachable {
                await checkBackend()
            }
        }
    }
    
    deinit {
        monitor.cancel()
    }
}
```

---

## Acceptance Criteria
- [ ] SSEParser correctly parses single and multi-line data events
- [ ] SSEParser ignores keepalive/comment lines (starting with `:`)
- [ ] SSEParser handles chunked data across multiple parse() calls
- [ ] SSEClient streams events without blocking UI
- [ ] SSEClient cancels cleanly mid-response
- [ ] APIClient uses configurable base URL from UserDefaults
- [ ] APIClient.checkConnection() handles various error types
- [ ] ConnectionMonitor retries with exponential backoff
- [ ] listConversations() returns decoded conversations
- [ ] getConversationMessages() returns decoded messages
- [ ] Long-running requests don't timeout prematurely

---

## Testing Approach

### Manual Testing
1. Start backend: `cd margot-backend && uvicorn app.main:app --reload`
2. Run app on device connected to Tailscale
3. Verify connection indicator shows "Connected"
4. Send a test message and verify streaming works
5. Test cancellation by pressing stop mid-stream
6. Test offline handling by disconnecting Tailscale
7. Test reconnection after Tailscale reconnects

### Unit Tests
```swift
func testSSEParserMultiLineData() {
    let parser = SSEParser()
    let events = parser.parse("data: {\"type\": \"content\",\ndata: \"content\": \"Hello\"}\n\n")
    XCTAssertEqual(events.count, 1)
}

func testSSEParserIgnoresKeepalive() {
    let parser = SSEParser()
    let events = parser.parse(": keepalive\n\ndata: {\"type\": \"content\", \"content\": \"Hi\"}\n\n")
    XCTAssertEqual(events.count, 1) // Only content, not keepalive
}

func testSSEParserChunkedData() {
    let parser = SSEParser()
    var events = parser.parse("data: {\"type\": \"con")
    XCTAssertEqual(events.count, 0)
    events = parser.parse("tent\", \"content\": \"Hi\"}\n\n")
    XCTAssertEqual(events.count, 1)
}
```
