# IOS-044: Replace print() with os.Logger

## Priority: MEDIUM
## Effort: 45 minutes
## Type: Code Quality

---

## Problem

The codebase uses `print()` statements for debugging and logging, which:
1. Don't appear in device Console.app (only Xcode console)
2. Can't be filtered by category/level
3. Always execute (no release stripping)
4. Look unprofessional in code reviews
5. Provide no context about log source

## Current Usage

```swift
// Scattered throughout codebase
print("[SSEParser] JSON decode error: \(error)")
print("[AttachmentProcessor] Failed to get file attributes: \(error)")
print("[ChatViewModel] Received \(images.count) search images")
print("[VideoAttachment] Failed to write temp video: \(error)")
```

## Solution

Replace with Apple's unified logging system (`os.Logger`) which provides:
- Categorized, filterable logs
- Privacy-aware formatting
- Performance optimization (lazy evaluation)
- Integration with Console.app and Instruments
- Automatic release stripping of debug logs

## Implementation

### Step 1: Create Logger Extension

**New File: `Utilities/Logger+Margot.swift`**

```swift
import os

extension Logger {
    /// Subsystem identifier for all Margot logs
    private static let subsystem = Bundle.main.bundleIdentifier ?? "com.mountainmeadowsystems.margot"
    
    // MARK: - Category Loggers
    
    /// API and networking operations
    static let api = Logger(subsystem: subsystem, category: "API")
    
    /// SSE streaming and parsing
    static let sse = Logger(subsystem: subsystem, category: "SSE")
    
    /// File attachments and processing
    static let attachments = Logger(subsystem: subsystem, category: "Attachments")
    
    /// Chat and messaging
    static let chat = Logger(subsystem: subsystem, category: "Chat")
    
    /// Media (images, video)
    static let media = Logger(subsystem: subsystem, category: "Media")
    
    /// UI and view lifecycle
    static let ui = Logger(subsystem: subsystem, category: "UI")
    
    /// General/uncategorized
    static let general = Logger(subsystem: subsystem, category: "General")
}
```

### Step 2: Update SSEParser.swift

```swift
import os

// Replace:
print("[SSEParser] Failed to convert to data: \(jsonString)")
print("[SSEParser] JSON decode error: \(error) for: \(jsonString.prefix(200))")

// With:
Logger.sse.warning("Failed to convert to data: \(jsonString, privacy: .public)")
Logger.sse.error("JSON decode error: \(error.localizedDescription, privacy: .public) for: \(String(jsonString.prefix(200)), privacy: .public)")
```

### Step 3: Update AttachmentProcessor.swift

```swift
import os

// Replace:
print("[AttachmentProcessor] Failed to get file attributes: \(error)")
print("[AttachmentProcessor] Failed to read file: \(error)")

// With:
Logger.attachments.error("Failed to get file attributes: \(error.localizedDescription, privacy: .public)")
Logger.attachments.error("Failed to read file: \(error.localizedDescription, privacy: .public)")
```

### Step 4: Update ChatViewModel.swift

```swift
import os

// Replace:
print("[ChatViewModel] Received \(images.count) search images")
print("[ChatViewModel] Received usage stats: prompt=\(usage.promptTokens ?? 0), completion=\(usage.completionTokens ?? 0)")
print("[ChatViewModel] Done event received with no usage stats")
print("[ChatViewModel] Unknown SSE event type: \(type)")

// With:
Logger.chat.info("Received \(images.count) search images")
Logger.chat.debug("Usage stats: prompt=\(usage.promptTokens ?? 0), completion=\(usage.completionTokens ?? 0)")
Logger.chat.debug("Done event received with no usage stats")
Logger.chat.warning("Unknown SSE event type: \(type, privacy: .public)")
```

### Step 5: Update Attachments.swift (VideoAttachment)

```swift
import os

// Replace:
print("[VideoAttachment] Failed to write temp video: \(error)")
print("[VideoAttachment] Thumbnail generation failed: \(error)")

// With:
Logger.media.error("Failed to write temp video: \(error.localizedDescription, privacy: .public)")
Logger.media.warning("Thumbnail generation failed: \(error.localizedDescription, privacy: .public)")
```

### Step 6: Update APIClient.swift (if any prints exist)

Check for any print statements and replace similarly.

## Log Level Guidelines

| Level | Use For | Example |
|-------|---------|---------|
| `.debug` | Verbose development info | Token counts, timing |
| `.info` | Notable events | "Received 5 images" |
| `.notice` | Important state changes | Connection established |
| `.warning` | Recoverable issues | Unknown event type |
| `.error` | Failures requiring attention | File read failed |
| `.fault` | Critical/unrecoverable | Should not happen |

## Privacy Guidelines

```swift
// Public - safe to log
Logger.api.info("Connecting to \(url, privacy: .public)")

// Private - redacted in release
Logger.api.debug("User ID: \(userId, privacy: .private)")

// Sensitive - always redacted
Logger.api.info("Token: \(token, privacy: .sensitive)")
```

## Testing

1. Run app in Xcode - logs should appear in console with category prefixes
2. Open Console.app, filter by "com.mountainmeadowsystems.margot"
3. Verify logs are categorized correctly
4. Test log levels (debug logs should not appear in release builds)

## Viewing Logs

**Xcode Console**: Logs appear automatically during debugging

**Console.app**:
1. Open Console.app
2. Select your device/simulator
3. Filter: `subsystem:com.mountainmeadowsystems.margot`
4. Optional: Filter by category: `category:SSE`

**Command Line**:
```bash
log stream --predicate 'subsystem == "com.mountainmeadowsystems.margot"'
```

## Acceptance Criteria

- [ ] Logger extension created with appropriate categories
- [ ] All `print()` statements replaced with `Logger` calls
- [ ] Appropriate log levels used (debug/info/warning/error)
- [ ] Privacy annotations applied where needed
- [ ] Logs visible in Console.app with correct categorization
- [ ] No print statements remain in codebase (except SwiftUI previews if needed)
