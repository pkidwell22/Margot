# IOS-003: SSE Streaming Implementation

**Status**: 🔲 Not Started  
**Effort**: 3-4 hours  
**Priority**: P0 (Core Feature)  
**Dependencies**: IOS-001, IOS-002

---

## Objective

Implement Server-Sent Events (SSE) streaming to receive real-time token-by-token responses from the Margot backend, matching the desktop app's streaming behavior.

---

## Background

The Margot backend uses SSE to stream responses. The desktop app uses `fetch` with `ReadableStream` to process these events. iOS requires a different approach using `URLSession` with a streaming delegate.

### SSE Event Format (from backend)

```
data: {"type": "status", "status": "analyzing", "detail": "Understanding query..."}

data: {"choices": [{"delta": {"content": "Hello"}}]}

data: {"choices": [{"delta": {"content": " there"}}]}

data: {"type": "status", "status": "tool_call", "detail": "Web Search"}

data: [DONE]
```

---

## Tasks

### 1. SSE Event Models

Create `Models/SSEEvent.swift`:

```swift
import Foundation

// Standard OpenAI-style streaming response
struct StreamingResponse: Codable {
    let choices: [StreamingChoice]?
    let conversationId: String?
    
    enum CodingKeys: String, CodingKey {
        case choices
        case conversationId = "conversation_id"
    }
}

struct StreamingChoice: Codable {
    let delta: StreamingDelta?
    let finishReason: String?
    
    enum CodingKeys: String, CodingKey {
        case delta
        case finishReason = "finish_reason"
    }
}

struct StreamingDelta: Codable {
    let content: String?
    let role: String?
}

// Status events from Margot backend
struct StatusEvent: Codable {
    let type: String
    let status: String
    let detail: String?
    let timestamp: String?
    let conversationId: String?
    
    enum CodingKeys: String, CodingKey {
        case type
        case status
        case detail
        case timestamp
        case conversationId = "conversation_id"
    }
}

// Unified SSE event enum
enum SSEEvent {
    case status(StatusEvent)
    case content(String)
    case conversationId(String)
    case done
    case error(String)
}
```

### 2. SSE Parser

Create `Services/SSEParser.swift`:

```swift
import Foundation

class SSEParser {
    private var buffer = ""
    
    /// Parse incoming SSE data and extract events
    func parse(_ data: Data) -> [SSEEvent] {
        guard let string = String(data: data, encoding: .utf8) else {
            return []
        }
        
        buffer += string
        var events: [SSEEvent] = []
        
        // Split by double newline (SSE event separator)
        let parts = buffer.components(separatedBy: "\n\n")
        
        // Keep incomplete data in buffer
        if !buffer.hasSuffix("\n\n") {
            buffer = parts.last ?? ""
        } else {
            buffer = ""
        }
        
        // Process complete events
        let completeEvents = buffer.isEmpty ? parts : parts.dropLast()
        
        for part in completeEvents {
            if let event = parseEvent(part) {
                events.append(event)
            }
        }
        
        return events
    }
    
    private func parseEvent(_ eventString: String) -> SSEEvent? {
        let lines = eventString.components(separatedBy: "\n")
        
        for line in lines {
            if line.hasPrefix("data: ") {
                let data = String(line.dropFirst(6)).trimmingCharacters(in: .whitespaces)
                return parseData(data)
            }
        }
        
        return nil
    }
    
    private func parseData(_ data: String) -> SSEEvent? {
        // Check for done signal
        if data == "[DONE]" {
            return .done
        }
        
        // Try to parse as JSON
        guard let jsonData = data.data(using: .utf8) else {
            return nil
        }
        
        // Try status event first
        if let statusEvent = try? JSONDecoder().decode(StatusEvent.self, from: jsonData),
           statusEvent.type == "status" {
            return .status(statusEvent)
        }
        
        // Try streaming response
        if let streamResponse = try? JSONDecoder().decode(StreamingResponse.self, from: jsonData) {
            // Check for conversation ID
            if let convId = streamResponse.conversationId {
                return .conversationId(convId)
            }
            
            // Check for content
            if let content = streamResponse.choices?.first?.delta?.content {
                return .content(content)
            }
        }
        
        return nil
    }
    
    /// Reset the parser buffer
    func reset() {
        buffer = ""
    }
}
```

### 3. Streaming API Client

Update `Services/APIClient.swift`:

```swift
import Foundation

class APIClient: NSObject, ObservableObject, URLSessionDataDelegate {
    static let shared = APIClient()
    
    @Published var isConnected = false
    @Published var connectionError: String?
    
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
            return false
        }
        
        do {
            let (_, response) = try await URLSession.shared.data(from: url)
            if let httpResponse = response as? HTTPURLResponse {
                await MainActor.run {
                    isConnected = httpResponse.statusCode == 200
                }
                return httpResponse.statusCode == 200
            }
        } catch {
            await MainActor.run {
                connectionError = error.localizedDescription
                isConnected = false
            }
        }
        
        return false
    }
    
    // MARK: - Streaming Chat
    
    func sendStreamingMessage(
        request: ChatRequest,
        onContent: @escaping (String) -> Void,
        onStatus: @escaping (String, String?) -> Void,
        onConversationId: @escaping (String) -> Void,
        onComplete: @escaping () -> Void,
        onError: @escaping (Error) -> Void
    ) {
        // Store callbacks
        self.onContent = onContent
        self.onStatus = onStatus
        self.onConversationId = onConversationId
        self.onComplete = onComplete
        self.onError = onError
        
        // Reset parser
        sseParser.reset()
        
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
        
        streamingSession = URLSession(configuration: config, delegate: self, delegateQueue: .main)
        streamingTask = streamingSession?.dataTask(with: urlRequest)
        streamingTask?.resume()
    }
    
    /// Cancel ongoing stream
    func cancelStream() {
        streamingTask?.cancel()
        streamingTask = nil
        streamingSession?.invalidateAndCancel()
        streamingSession = nil
    }
    
    // MARK: - URLSessionDataDelegate
    
    func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        let events = sseParser.parse(data)
        
        for event in events {
            switch event {
            case .content(let text):
                onContent?(text)
                
            case .status(let statusEvent):
                onStatus?(statusEvent.status, statusEvent.detail)
                
            case .conversationId(let id):
                onConversationId?(id)
                
            case .done:
                onComplete?()
                cleanup()
                
            case .error(let message):
                onError?(APIError.serverError(message))
            }
        }
    }
    
    func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        if let error = error {
            // Ignore cancellation errors
            if (error as NSError).code != NSURLErrorCancelled {
                onError?(error)
            }
        }
        cleanup()
    }
    
    func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive response: URLResponse, completionHandler: @escaping (URLSession.ResponseDisposition) -> Void) {
        // Check for conversation ID in headers
        if let httpResponse = response as? HTTPURLResponse,
           let convId = httpResponse.value(forHTTPHeaderField: "X-Conversation-ID") {
            onConversationId?(convId)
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
```

### 4. Update ChatViewModel

Replace `ViewModels/ChatViewModel.swift`:

```swift
import Foundation
import SwiftUI

@MainActor
class ChatViewModel: ObservableObject {
    @Published var messages: [Message] = []
    @Published var isLoading = false
    @Published var isConnected = true
    @Published var currentToolStatus: String?
    @Published var currentStatusDetail: String?
    
    // Settings
    @Published var enableReasoning = false
    @Published var useNanoBanana = false
    @Published var useDeepResearch = false
    @Published var useVeo = false
    @Published var useCodingMode = false
    
    private var conversationId: String?
    private let apiClient = APIClient.shared
    
    init() {
        // Add welcome message
        messages.append(Message(
            role: .assistant,
            content: "Hi! I'm Margot. How can I help you today?"
        ))
    }
    
    func sendMessage(_ content: String) async {
        // Add user message
        let userMessage = Message(role: .user, content: content)
        messages.append(userMessage)
        
        // Add placeholder for assistant response
        let assistantMessageId = UUID()
        let assistantMessage = Message(
            id: assistantMessageId,
            role: .assistant,
            content: "",
            isStreaming: true
        )
        messages.append(assistantMessage)
        
        isLoading = true
        currentToolStatus = nil
        currentStatusDetail = nil
        
        // Build request
        let chatMessages = messages.dropLast().map { msg in
            ChatMessage(role: msg.role.rawValue, content: msg.content)
        }
        
        let request = ChatRequest(
            messages: Array(chatMessages),
            model: nil,
            temperature: 0.7,
            maxTokens: 4096,
            stream: true,
            conversationId: conversationId,
            userId: Constants.defaultUserId,
            enableReasoning: enableReasoning,
            useNanoBanana: useNanoBanana,
            useDeepResearch: useDeepResearch,
            useVeo: useVeo,
            useCodingMode: useCodingMode
        )
        
        // Send streaming request
        apiClient.sendStreamingMessage(
            request: request,
            onContent: { [weak self] text in
                self?.appendContent(text, to: assistantMessageId)
            },
            onStatus: { [weak self] status, detail in
                self?.updateStatus(status: status, detail: detail, messageId: assistantMessageId)
            },
            onConversationId: { [weak self] id in
                self?.conversationId = id
            },
            onComplete: { [weak self] in
                self?.completeMessage(assistantMessageId)
            },
            onError: { [weak self] error in
                self?.handleError(error, messageId: assistantMessageId)
            }
        )
    }
    
    private func appendContent(_ text: String, to messageId: UUID) {
        guard let index = messages.firstIndex(where: { $0.id == messageId }) else { return }
        messages[index].content += text
    }
    
    private func updateStatus(status: String, detail: String?, messageId: UUID) {
        currentToolStatus = status
        currentStatusDetail = detail
        
        // Update message tool status
        if let index = messages.firstIndex(where: { $0.id == messageId }) {
            messages[index].toolStatus = detail ?? status
        }
    }
    
    private func completeMessage(_ messageId: UUID) {
        isLoading = false
        currentToolStatus = nil
        currentStatusDetail = nil
        
        if let index = messages.firstIndex(where: { $0.id == messageId }) {
            messages[index].isStreaming = false
            messages[index].toolStatus = nil
        }
    }
    
    private func handleError(_ error: Error, messageId: UUID) {
        isLoading = false
        currentToolStatus = nil
        
        if let index = messages.firstIndex(where: { $0.id == messageId }) {
            messages[index].content = "Error: \(error.localizedDescription)"
            messages[index].isStreaming = false
            messages[index].toolStatus = nil
        }
    }
    
    func cancelCurrentRequest() {
        apiClient.cancelStream()
        isLoading = false
        
        // Mark any streaming message as complete
        if let index = messages.lastIndex(where: { $0.isStreaming }) {
            messages[index].isStreaming = false
            messages[index].toolStatus = nil
            if messages[index].content.isEmpty {
                messages[index].content = "(Cancelled)"
            }
        }
    }
    
    func clearConversation() {
        messages = [Message(
            role: .assistant,
            content: "Hi! I'm Margot. How can I help you today?"
        )]
        conversationId = nil
    }
}
```

### 5. Update ChatInput for Cancel

Update the send button in `Views/ChatInput.swift` to support cancellation:

```swift
// In ChatInput.swift, update the Button action:

Button(action: {
    if isLoading {
        onCancel?()  // Add onCancel callback
    } else {
        onSend()
    }
}) {
    Image(systemName: isLoading ? "stop.circle.fill" : "arrow.up.circle.fill")
        .font(.system(size: 32))
        .foregroundColor(isLoading ? .red : (canSend ? .margotGreen : .margotTextMuted))
}
```

Add `onCancel` parameter:

```swift
struct ChatInput: View {
    @Binding var text: String
    @FocusState private var isFocused: Bool
    let onSend: () -> Void
    let onCancel: (() -> Void)?  // Add this
    let isLoading: Bool
    
    // ... rest of implementation
}
```

---

## Verification

### Success Criteria

- [ ] Messages stream in token-by-token
- [ ] Tool status updates display correctly
- [ ] Conversation ID is captured and reused
- [ ] Cancel button stops the stream
- [ ] Errors display gracefully
- [ ] Long-running requests don't timeout

### Test Cases

1. **Simple query**: "What is 2+2?"
   - Should stream response quickly

2. **Tool-using query**: "Search the web for today's news"
   - Should show "Web Search" status
   - Then stream results

3. **Long query**: Start typing a long message, then cancel
   - Should stop streaming
   - Message should show "(Cancelled)"

4. **Error handling**: Disconnect Tailscale
   - Should show connection error

---

## Notes

- SSE parsing handles partial chunks across multiple data callbacks
- 5-minute timeout allows for Deep Research and other long operations
- Conversation ID persists across messages for context continuity

---

## Next Ticket

→ **IOS-004**: Feature Toggles & Settings
