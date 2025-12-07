import Foundation
import Observation

@Observable
@MainActor
class APIClient: NSObject, URLSessionDataDelegate {
    static let shared = APIClient()

    var isConnected = false
    var connectionError: String?

    private var streamingSession: URLSession?
    private var streamingTask: URLSessionDataTask?
    private var sseParser = SSEParser()

    // Callbacks for streaming
    private var onContent: ((String) -> Void)?
    private var onStatus: ((String, String?) -> Void)?
    private var onConversationId: ((String) -> Void)?
    private var onComplete: (() -> Void)?
    private var onError: ((Error) -> Void)?

    private override init() {
        super.init()
    }

    // MARK: - Health Check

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

    // MARK: - Streaming Chat

    nonisolated func sendStreamingMessage(
        request: ChatRequest,
        onContent: @escaping @Sendable (String) -> Void,
        onStatus: @escaping @Sendable (String, String?) -> Void,
        onConversationId: @escaping @Sendable (String) -> Void,
        onComplete: @escaping @Sendable () -> Void,
        onError: @escaping @Sendable (Error) -> Void
    ) {
        Task { @MainActor in
            // Store callbacks
            self.onContent = onContent
            self.onStatus = onStatus
            self.onConversationId = onConversationId
            self.onComplete = onComplete
            self.onError = onError

            // Reset parser
            self.sseParser.reset()

            // Create URL
            guard let url = URL(string: Constants.chatEndpoint) else {
                onError(APIError.invalidURL)
                return
            }

            // Create request
            var urlRequest = URLRequest(url: url)
            urlRequest.httpMethod = "POST"
            urlRequest.setValue("application/json", forHTTPHeaderField: "Content-Type")
            urlRequest.setValue("text/event-stream", forHTTPHeaderField: "Accept")

            // Encode body
            do {
                urlRequest.httpBody = try JSONEncoder().encode(request)
            } catch {
                onError(error)
                return
            }

            // Create streaming session with delegate
            let config = URLSessionConfiguration.default
            config.timeoutIntervalForRequest = 300  // 5 min timeout for long operations
            config.timeoutIntervalForResource = 600

            self.streamingSession = URLSession(configuration: config, delegate: self, delegateQueue: .main)
            self.streamingTask = self.streamingSession?.dataTask(with: urlRequest)
            self.streamingTask?.resume()
        }
    }

    /// Cancel ongoing stream
    func cancelStream() {
        streamingTask?.cancel()
        streamingTask = nil
        streamingSession?.invalidateAndCancel()
        streamingSession = nil
    }

    // MARK: - URLSessionDataDelegate

    nonisolated func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        Task { @MainActor in
            let events = self.sseParser.parse(data)

            for event in events {
                switch event {
                case .content(let text):
                    self.onContent?(text)

                case .status(let statusEvent):
                    self.onStatus?(statusEvent.status, statusEvent.detail)

                case .conversationId(let id):
                    self.onConversationId?(id)

                case .done:
                    self.onComplete?()
                    self.cleanup()

                case .error(let message):
                    self.onError?(APIError.serverError(message))
                }
            }
        }
    }

    nonisolated func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        Task { @MainActor in
            if let error = error {
                // Ignore cancellation errors
                if (error as NSError).code != NSURLErrorCancelled {
                    self.onError?(error)
                }
            }
            self.cleanup()
        }
    }

    nonisolated func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive response: URLResponse, completionHandler: @escaping (URLSession.ResponseDisposition) -> Void) {
        // Check for conversation ID in headers
        if let httpResponse = response as? HTTPURLResponse,
           let convId = httpResponse.value(forHTTPHeaderField: "X-Conversation-ID") {
            Task { @MainActor in
                self.onConversationId?(convId)
            }
        }
        completionHandler(.allow)
    }

    private func cleanup() {
        streamingTask = nil
        streamingSession = nil
        onContent = nil
        onStatus = nil
        onConversationId = nil
        onComplete = nil
        onError = nil
    }
}

// MARK: - Errors

enum APIError: LocalizedError {
    case invalidURL
    case serverError(String)
    case decodingError

    var errorDescription: String? {
        switch self {
        case .invalidURL:
            return "Invalid URL"
        case .serverError(let message):
            return message
        case .decodingError:
            return "Failed to decode response"
        }
    }
}
