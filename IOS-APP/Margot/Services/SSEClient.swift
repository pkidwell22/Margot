import Foundation
import os

/// Delegate-based SSE client wrapped in AsyncThrowingStream
/// Supports cancellation, timeout handling, and automatic cleanup
///
/// Thread Safety: This class is marked @unchecked Sendable because it manages
/// its own synchronization. All shared mutable state is protected by locks:
/// - `isActiveLock` protects the `isActive` flag
/// - `stateLock` protects `continuation` and `parser` access
final class SSEClient: NSObject, URLSessionDataDelegate, @unchecked Sendable {
    private var session: URLSession?
    private var task: URLSessionDataTask?
    private var continuation: AsyncThrowingStream<SSEEvent, Error>.Continuation?
    private let parser = SSEParser()
    private let isActiveLock = OSAllocatedUnfairLock(initialState: false)
    private let stateLock = NSLock()

    /// Non-200 status code being accumulated (nil = normal SSE mode)
    private var pendingErrorStatus: Int?
    /// Accumulated response body for non-200 responses
    private var errorBodyData = Data()

    private var isActive: Bool {
        get { isActiveLock.withLock { $0 } }
        set { isActiveLock.withLock { $0 = newValue } }
    }

    /// Create an async stream of SSE events for a request
    func stream(request: URLRequest) -> AsyncThrowingStream<SSEEvent, Error> {
        // Cancel any existing task
        cancel()
        stateLock.withLock {
            parser.reset()
        }

        return AsyncThrowingStream { [weak self] continuation in
            guard let self = self else {
                continuation.finish(throwing: SSEError.clientDeallocated)
                return
            }

            self.stateLock.withLock {
                self.continuation = continuation
                self.pendingErrorStatus = nil
                self.errorBodyData = Data()
            }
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
        stateLock.withLock {
            continuation?.finish()
            continuation = nil
            parser.reset()
        }
    }

    // MARK: - URLSessionDataDelegate

    nonisolated func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        guard isActive else { return }

        // If accumulating an error response body, don't parse as SSE
        let isErrorMode = stateLock.withLock { pendingErrorStatus != nil }
        if isErrorMode {
            stateLock.withLock { errorBodyData.append(data) }
            return
        }

        guard let text = String(data: data, encoding: .utf8) else { return }

        let events = stateLock.withLock {
            parser.parse(text)
        }
        for event in events {
            // Skip keepalive and ignored events in stream output
            if case .keepalive = event { continue }
            if case .ignored = event { continue }

            _ = stateLock.withLock {
                continuation?.yield(event)
            }

            // Finish stream on done or error
            if case .done = event {
                isActive = false
                stateLock.withLock {
                    continuation?.finish()
                }
            } else if case .error(let message) = event {
                isActive = false
                stateLock.withLock {
                    continuation?.finish(throwing: SSEError.serverError(message))
                }
            }
        }
    }

    nonisolated func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        guard isActive else { return }
        isActive = false

        stateLock.withLock {
            if let error = error {
                // Ignore cancellation errors
                if (error as NSError).code == NSURLErrorCancelled {
                    continuation?.finish()
                    return
                }
                continuation?.finish(throwing: error)
            } else if let status = pendingErrorStatus {
                // Non-200 response completed — throw with accumulated body
                let bodyString = String(data: errorBodyData, encoding: .utf8) ?? ""
                continuation?.finish(throwing: SSEError.httpErrorWithBody(status, bodyString))
            } else {
                continuation?.finish()
            }
        }
    }

    nonisolated func urlSession(
        _ session: URLSession,
        dataTask: URLSessionDataTask,
        didReceive response: URLResponse,
        completionHandler: @escaping (URLSession.ResponseDisposition) -> Void
    ) {
        guard let httpResponse = response as? HTTPURLResponse else {
            completionHandler(.cancel)
            stateLock.withLock {
                continuation?.finish(throwing: SSEError.invalidResponse)
            }
            return
        }

        if httpResponse.statusCode != 200 {
            // Allow the response body through so we can read the error payload
            stateLock.withLock {
                pendingErrorStatus = httpResponse.statusCode
                errorBodyData = Data()
            }
            completionHandler(.allow)
            return
        }

        completionHandler(.allow)
    }
}

enum SSEError: LocalizedError {
    case clientDeallocated
    case invalidResponse
    case httpError(Int)
    case httpErrorWithBody(Int, String)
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
        case .httpErrorWithBody(let code, _):
            return "Server error (\(code))"
        case .serverError(let message):
            return message
        case .connectionLost:
            return "Connection lost"
        }
    }
}
