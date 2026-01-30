# IOS-045: Improve SSE Client Thread Safety

## Priority: MEDIUM
## Effort: 1 hour
## Type: Concurrency Safety

---

## Problem

`SSEClient` and `SSEParser` use `@unchecked Sendable` with shared mutable state that's accessed from multiple threads without proper synchronization:

```swift
final class SSEClient: NSObject, URLSessionDataDelegate, @unchecked Sendable {
    private var continuation: AsyncThrowingStream<SSEEvent, Error>.Continuation?
    private let parser = SSEParser()  // Mutable state, no sync
    // ...
    
    nonisolated func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        // Accesses parser and continuation without locks
        let events = parser.parse(text)
        continuation?.yield(event)
    }
}
```

While URLSession typically calls delegates on a serial queue, this isn't guaranteed by the API contract. Race conditions could occur between:
- `cancel()` clearing `continuation` while delegate yields events
- Multiple delegate callbacks if URLSession behavior changes
- Parser state corruption from concurrent `parse()` calls

## Current Architecture

```
┌─────────────────┐     ┌──────────────────┐
│   Main Thread   │     │ URLSession Queue │
│                 │     │   (nonisolated)  │
│  cancel()       │ ──► │  didReceive()    │
│  stream()       │     │  didComplete()   │
└─────────────────┘     └──────────────────┘
         │                      │
         └──────────┬───────────┘
                    ▼
         ┌──────────────────┐
         │  Shared State    │
         │  - continuation  │  ← Race potential
         │  - parser        │  ← Race potential
         │  - isActive      │  ← Has lock ✓
         └──────────────────┘
```

## Solution

Convert `SSEClient` to an actor pattern for proper isolation, or add explicit synchronization for the shared state.

### Option A: Actor-Based (Recommended)

Convert to actor for automatic isolation. This is cleaner but requires adapting the URLSession delegate pattern.

### Option B: Lock-Based (Simpler)

Add explicit locks around shared state access. Less invasive change.

## Implementation (Option B - Lock-Based)

This approach minimizes changes while fixing the safety issue.

### File: `Services/SSEClient.swift`

```swift
import Foundation
import os

/// Delegate-based SSE client wrapped in AsyncThrowingStream
/// Supports cancellation, timeout handling, and automatic cleanup
final class SSEClient: NSObject, URLSessionDataDelegate, @unchecked Sendable {
    private var session: URLSession?
    private var task: URLSessionDataTask?
    
    // MARK: - Thread-Safe State
    
    /// Lock protecting continuation and parser access
    private let stateLock = NSLock()
    
    /// Continuation for the async stream (protected by stateLock)
    private var _continuation: AsyncThrowingStream<SSEEvent, Error>.Continuation?
    private var continuation: AsyncThrowingStream<SSEEvent, Error>.Continuation? {
        get { stateLock.withLock { _continuation } }
        set { stateLock.withLock { _continuation = newValue } }
    }
    
    /// Parser instance (protected by stateLock for parse calls)
    private let parser = SSEParser()
    
    /// Active state with its own lock (unchanged)
    private let isActiveLock = OSAllocatedUnfairLock(initialState: false)
    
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
        
        stateLock.withLock {
            _continuation?.finish()
            _continuation = nil
            parser.reset()
        }
    }

    // MARK: - URLSessionDataDelegate

    nonisolated func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        guard isActive, let text = String(data: data, encoding: .utf8) else { return }

        // Parse with lock protection
        let events: [SSEEvent] = stateLock.withLock {
            parser.parse(text)
        }
        
        for event in events {
            // Skip keepalive in stream output
            if case .keepalive = event { continue }

            // Yield with lock protection
            stateLock.withLock {
                _continuation?.yield(event)
            }

            // Finish stream on done or error
            if case .done = event {
                isActive = false
                stateLock.withLock {
                    _continuation?.finish()
                }
            } else if case .error(let message) = event {
                isActive = false
                stateLock.withLock {
                    _continuation?.finish(throwing: SSEError.serverError(message))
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
                    _continuation?.finish()
                    return
                }
                _continuation?.finish(throwing: error)
            } else {
                _continuation?.finish()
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
                _continuation?.finish(throwing: SSEError.invalidResponse)
            }
            return
        }

        if httpResponse.statusCode != 200 {
            completionHandler(.cancel)
            stateLock.withLock {
                _continuation?.finish(throwing: SSEError.httpError(httpResponse.statusCode))
            }
            return
        }

        completionHandler(.allow)
    }
}
```

### File: `Services/SSEParser.swift`

Add documentation that parser is not thread-safe and must be externally synchronized:

```swift
/// Parses Server-Sent Events from chunked data
/// Handles multi-line data segments and keepalive lines
/// 
/// - Important: This class is NOT thread-safe. External synchronization
///   is required when calling `parse()` from multiple threads.
final class SSEParser: @unchecked Sendable {
    // ... existing implementation unchanged
}
```

## Alternative: Actor Implementation (Option A)

For a cleaner long-term solution, convert to an actor:

```swift
actor SSEClientActor {
    private var continuation: AsyncThrowingStream<SSEEvent, Error>.Continuation?
    private let parser = SSEParser()
    private var isActive = false
    
    // All methods automatically isolated
    func handleData(_ data: Data) { ... }
    func cancel() { ... }
}

// Bridge from URLSession delegate
final class SSEClient: NSObject, URLSessionDataDelegate {
    private let actor = SSEClientActor()
    
    nonisolated func urlSession(...didReceive data: Data) {
        Task { await actor.handleData(data) }
    }
}
```

This adds Task overhead but provides compile-time safety guarantees.

## Testing

1. **Rapid send/cancel**: Send message immediately followed by cancel
2. **Background/foreground**: Background app during streaming, return
3. **Network interruption**: Toggle airplane mode during stream
4. **Concurrent operations**: Start new stream while previous finishing
5. **Memory**: Profile for retain cycles after stream completion

## Acceptance Criteria

- [ ] Shared state (`continuation`, `parser`) protected by locks
- [ ] No data races detectable with Thread Sanitizer
- [ ] Existing functionality unchanged
- [ ] Cancel operations are safe from any thread
- [ ] No deadlocks in lock acquisition order
