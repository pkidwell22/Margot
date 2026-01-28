# iOS-004: Chat ViewModel & Core Logic

## Overview
Implement the ChatViewModel that orchestrates message sending, streaming response handling, and conversation state management. Settings are applied dynamically on each send.

## Priority
🔴 **Critical** - Brain of the chat functionality

## Estimated Effort
~1.5 hours

## Dependencies
- iOS-001 (Project Setup)
- iOS-002 (Data Models)
- iOS-003 (Networking Layer)

---

## Requirements

### 1. ViewModels/ChatViewModel.swift
```swift
import Foundation
import SwiftUI

@MainActor
@Observable
final class ChatViewModel {
    // MARK: - Published State
    
    /// All messages in the current conversation
    private(set) var messages: [Message] = []
    
    /// Current streaming state (nil when not streaming)
    private(set) var streamingState: StreamingState?
    
    /// Current conversation ID
    private(set) var conversationId: String?
    
    /// Current conversation title
    private(set) var conversationTitle: String?
    
    /// Whether we're currently streaming a response
    var isStreaming: Bool { streamingState != nil && !streamingState!.isComplete }
    
    /// Whether we're loading conversation history
    private(set) var isLoadingHistory = false
    
    /// Error message to display (auto-clears)
    private(set) var errorMessage: String?
    
    // MARK: - Dependencies
    
    private let apiClient = APIClient.shared
    private var streamTask: Task<Void, Never>?
    
    // MARK: - Settings Reference (read dynamically on each send)
    
    private weak var settings: AppSettings?
    
    // MARK: - Initialization
    
    init() {}
    
    /// Bind settings for dynamic reading (call from app setup)
    func bind(settings: AppSettings) {
        self.settings = settings
    }
    
    // MARK: - Public Methods
    
    /// Start a new conversation
    func newConversation() {
        cancelStream()
        messages = []
        conversationId = nil
        conversationTitle = nil
        streamingState = nil
        errorMessage = nil
    }
    
    /// Load an existing conversation
    func loadConversation(_ conversation: Conversation) async {
        // Cancel any existing stream first
        cancelStream()
        
        isLoadingHistory = true
        errorMessage = nil
        
        // Clear current state before loading
        messages = []
        conversationId = conversation.id
        conversationTitle = conversation.title
        streamingState = nil
        
        do {
            let loadedMessages = try await apiClient.getConversationMessages(
                conversationId: conversation.id,
                userId: settings?.userId ?? "default"
            )
            
            messages = loadedMessages
            
        } catch {
            errorMessage = "Failed to load conversation: \(error.localizedDescription)"
            // Reset state on failure
            conversationId = nil
            conversationTitle = nil
        }
        
        isLoadingHistory = false
    }
    
    /// Send a message and stream the response
    func sendMessage(_ content: String) {
        let trimmed = content.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        guard !isStreaming else { return }
        
        // Create conversation ID if new
        if conversationId == nil {
            conversationId = UUID().uuidString
        }
        
        // Add user message immediately (optimistic UI)
        let userMessage = Message(
            id: UUID().uuidString,
            role: .user,
            content: trimmed,
            createdAt: Date()
        )
        messages.append(userMessage)
        
        // Initialize streaming state
        streamingState = StreamingState()
        errorMessage = nil
        
        // Build request with CURRENT settings (read dynamically)
        let chatMessages = messages.map { msg in
            ChatMessage(role: msg.role.rawValue, content: msg.content)
        }
        
        let request = ChatRequest(
            messages: chatMessages,
            userId: settings?.userId ?? "default",
            conversationId: conversationId,
            enableMemory: settings?.enableMemory ?? true,
            enableReasoning: settings?.enableReasoning ?? false,
            useLightResearch: settings?.useLightResearch ?? false,
            useDeepResearchV2: settings?.useDeepResearch ?? false
        )
        
        // Start streaming task
        streamTask = Task {
            await streamResponse(request: request)
        }
    }
    
    /// Cancel the current streaming response
    func cancelStream() {
        streamTask?.cancel()
        streamTask = nil
        apiClient.cancelStream()
        
        // If we were streaming, finalize the partial message
        if var state = streamingState, !state.isComplete {
            state.complete()
            finalizeStreamingMessage(state)
        }
        
        streamingState = nil
    }
    
    /// Clear error message
    func clearError() {
        errorMessage = nil
    }
    
    /// Update title (called when sidebar refreshes)
    func updateTitle(_ newTitle: String) {
        conversationTitle = newTitle
    }
    
    // MARK: - Private Methods
    
    private func streamResponse(request: ChatRequest) async {
        let stream = apiClient.streamChat(request: request)
        
        do {
            for try await event in stream {
                // Check for cancellation
                if Task.isCancelled { break }
                
                handleSSEEvent(event)
            }
        } catch {
            if !Task.isCancelled {
                streamingState?.fail(with: error.localizedDescription)
                errorMessage = error.localizedDescription
            }
        }
        
        // Finalize the streaming message
        if let state = streamingState {
            finalizeStreamingMessage(state)
        }
        
        streamingState = nil
    }
    
    private func handleSSEEvent(_ event: SSEEvent) {
        switch event {
        case .content(let text):
            streamingState?.appendContent(text)
            
        case .status(let status, let detail):
            streamingState?.setStatus(status, detail: detail)
            
        case .searchImages(let images):
            streamingState?.addSearchImages(images)
            
        case .images(let images):
            streamingState?.addImages(images)
            
        case .video(let video):
            streamingState?.setVideo(video)
            
        case .titleUpdate(_, let title):
            conversationTitle = title
            // Post notification for sidebar to refresh
            NotificationCenter.default.post(
                name: .conversationTitleUpdated,
                object: nil,
                userInfo: ["conversationId": conversationId ?? "", "title": title]
            )
            
        case .done:
            streamingState?.complete()
            
        case .error(let message):
            streamingState?.fail(with: message)
            errorMessage = message
            
        case .keepalive:
            break // Handled by SSEClient, shouldn't reach here
            
        case .unknown(let type, _):
            print("[ChatViewModel] Unknown SSE event type: \(type)")
        }
    }
    
    private func finalizeStreamingMessage(_ state: StreamingState) {
        // Don't create empty messages
        guard !state.content.isEmpty || !state.images.isEmpty || !state.searchImages.isEmpty || state.video != nil else {
            return
        }
        
        // Build metadata if we have attachments
        var metadata: MessageMetadata? = nil
        if !state.images.isEmpty || !state.searchImages.isEmpty || state.video != nil {
            metadata = MessageMetadata(
                images: state.images.isEmpty ? nil : state.images,
                searchImages: state.searchImages.isEmpty ? nil : state.searchImages,
                video: state.video,
                files: nil
            )
        }
        
        let assistantMessage = Message(
            id: UUID().uuidString,
            role: .assistant,
            content: state.content,
            createdAt: Date(),
            metadata: metadata
        )
        
        messages.append(assistantMessage)
    }
}

// MARK: - Notifications

extension Notification.Name {
    static let conversationTitleUpdated = Notification.Name("conversationTitleUpdated")
}
```

### 2. ViewModels/AppState.swift
```swift
import Foundation
import SwiftUI

/// Global app state shared across views
@MainActor
@Observable
final class AppState {
    /// Current conversation ID (for sidebar highlighting)
    var currentConversationId: String?
    
    /// Whether sidebar is visible
    var isSidebarOpen = false
    
    /// Connection monitor
    let connectionMonitor = ConnectionMonitor()
    
    /// Toggle sidebar visibility
    func toggleSidebar() {
        withAnimation(Constants.Animation.standard) {
            isSidebarOpen.toggle()
        }
    }
    
    func closeSidebar() {
        withAnimation(Constants.Animation.standard) {
            isSidebarOpen = false
        }
    }
    
    func openSidebar() {
        withAnimation(Constants.Animation.standard) {
            isSidebarOpen = true
        }
    }
}
```

### 3. ViewModels/AppSettings.swift
```swift
import Foundation
import SwiftUI

/// Persisted app settings using @AppStorage
/// Settings are read dynamically by ChatViewModel on each message send
@MainActor
@Observable
final class AppSettings {
    // MARK: - Server Configuration
    
    @ObservationIgnored
    @AppStorage("serverBaseURL") var serverBaseURL = Constants.API.defaultBaseURL
    
    // MARK: - User Identity
    
    @ObservationIgnored
    @AppStorage("userId") var userId = "default"
    
    // MARK: - Feature Toggles
    
    @ObservationIgnored
    @AppStorage("enableReasoning") var enableReasoning = false
    
    @ObservationIgnored
    @AppStorage("enableMemory") var enableMemory = true
    
    @ObservationIgnored
    @AppStorage("useLightResearch") var useLightResearch = false
    
    @ObservationIgnored
    @AppStorage("useDeepResearch") var useDeepResearch = false
    
    // MARK: - Validation
    
    /// Validate and normalize server URL
    func validateServerURL(_ url: String) -> String? {
        var normalized = url.trimmingCharacters(in: .whitespacesAndNewlines)
        
        // Add http:// if no scheme
        if !normalized.contains("://") {
            normalized = "http://" + normalized
        }
        
        // Remove trailing slash
        while normalized.hasSuffix("/") {
            normalized.removeLast()
        }
        
        // Validate URL format
        guard URL(string: normalized) != nil else {
            return nil
        }
        
        return normalized
    }
    
    /// Update server URL with validation
    func setServerURL(_ url: String) -> Bool {
        guard let normalized = validateServerURL(url) else {
            return false
        }
        serverBaseURL = normalized
        return true
    }
}
```

### 4. Update MargotApp.swift
```swift
import SwiftUI

@main
struct MargotApp: App {
    @State private var appState = AppState()
    @State private var appSettings = AppSettings()
    @State private var chatViewModel = ChatViewModel()
    
    var body: some Scene {
        WindowGroup {
            ContentView()
                .environment(appState)
                .environment(appSettings)
                .environment(chatViewModel)
                .preferredColorScheme(.dark)
                .task {
                    // Bind settings to chat view model for dynamic reading
                    chatViewModel.bind(settings: appSettings)
                    
                    // Check backend connection
                    await appState.connectionMonitor.checkBackend()
                }
        }
    }
}
```

---

## State Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│                        User Action                           │
│                    (types message, presses send)             │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    ChatViewModel.sendMessage()               │
│  1. Create/use conversation ID                               │
│  2. Add user message to messages[] (optimistic)             │
│  3. Initialize StreamingState                                │
│  4. Read CURRENT settings (dynamic, not cached)             │
│  5. Build ChatRequest with current settings                  │
│  6. Start streaming task                                     │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    APIClient.streamChat()                    │
│  - Uses base URL from UserDefaults                          │
│  - POST to /api/chat/completions                            │
│  - Returns AsyncThrowingStream<SSEEvent>                    │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│               handleSSEEvent() (per event)                   │
│  .content      → streamingState.appendContent()             │
│  .status       → streamingState.setStatus()                 │
│  .searchImages → streamingState.addSearchImages()           │
│  .images       → streamingState.addImages()                 │
│  .video        → streamingState.setVideo()                  │
│  .titleUpdate  → conversationTitle + notification           │
│  .done         → streamingState.complete()                  │
│  .error        → streamingState.fail()                      │
└─────────────────────────────┬───────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                 finalizeStreamingMessage()                   │
│  - Create Message from StreamingState                       │
│  - Include metadata (images, video) if present              │
│  - Append to messages[]                                     │
│  - Clear streamingState                                     │
└─────────────────────────────────────────────────────────────┘
```

---

## Acceptance Criteria
- [ ] sendMessage() adds user message immediately (optimistic UI)
- [ ] Streaming content updates in real-time
- [ ] Status events are tracked and displayed
- [ ] Images and videos are collected during streaming
- [ ] Title updates are received, stored, and notified
- [ ] Stream can be cancelled mid-response
- [ ] Cancelled stream finalizes partial content
- [ ] loadConversation() fetches and displays history
- [ ] newConversation() clears all state
- [ ] **Settings are read dynamically on each send** (not cached)
- [ ] Settings are persisted across app launches

---

## Edge Cases to Handle
1. **Empty message** - sendMessage() should reject
2. **Double send** - Prevent sending while streaming
3. **Network drop during stream** - Show error, keep partial content
4. **App backgrounded during stream** - Should continue (iOS allows ~30s)
5. **Rapid conversation switching** - Cancel pending stream first
6. **Settings changed mid-conversation** - New settings apply to next message
