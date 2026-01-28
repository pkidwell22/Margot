# iOS-020: Fix SSEClient Thread Safety

## Priority: Medium
## Estimate: 20 minutes
## Status: Open

## Problem

`SSEClient` accesses `isActive` from multiple threads without synchronization. The class is marked `@unchecked Sendable` but the `isActive` property is a plain `Bool` accessed from both the main thread (in `cancel()`) and URLSession delegate callbacks (background thread).

## Current Code

```swift
final class SSEClient: NSObject, URLSessionDataDelegate, @unchecked Sendable {
    private var isActive = false  // ⚠️ No synchronization
    
    func cancel() {
        guard isActive else { return }  // Main thread
        isActive = false
        // ...
    }
    
    nonisolated func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        guard isActive else { return }  // Background thread - DATA RACE
        // ...
    }
}
```

## Solution

Use `OSAllocatedUnfairLock` for thread-safe access to `isActive`.

```swift
import os

final class SSEClient: NSObject, URLSessionDataDelegate, @unchecked Sendable {
    private let isActiveLock = OSAllocatedUnfairLock(initialState: false)
    
    private var isActive: Bool {
        get { isActiveLock.withLock { $0 } }
        set { isActiveLock.withLock { $0 = newValue } }
    }
    
    // Or use atomic check-and-set pattern:
    private func setInactiveIfActive() -> Bool {
        isActiveLock.withLock { wasActive in
            guard wasActive else { return false }
            wasActive = false
            return true
        }
    }
    
    func cancel() {
        guard setInactiveIfActive() else { return }
        // ... rest of cleanup
    }
}
```

## Alternative: Actor

Could convert to actor but would require more refactoring of delegate pattern.

## Files to Modify

- `Margot/Services/SSEClient.swift`

## Acceptance Criteria

- [ ] No data races when calling `cancel()` during active streaming
- [ ] Thread Sanitizer shows no warnings
- [ ] SSE streaming still works correctly

## Testing

1. Start a long streaming response
2. Rapidly tap stop button multiple times
3. Verify no crashes or hangs
4. Enable Thread Sanitizer in scheme, run tests
