# IOS-002: Chat UI & Message Components

**Status**: 🔲 Not Started  
**Effort**: 4-6 hours  
**Priority**: P0 (Core Feature)  
**Dependencies**: IOS-001 (Project Setup)

---

## Objective

Build the main chat interface with message bubbles, input field, and styling that matches the desktop Margot app (dark theme, minimal UI, white text).

---

## Design Reference

### Desktop Styling (from index.css)

```css
/* Background */
html {
  background: radial-gradient(
    ellipse at 30% 20%,
    rgba(40, 45, 50, 1) 0%,
    rgba(15, 15, 18, 1) 50%,
    rgba(5, 5, 8, 1) 100%
  );
}

/* Messages - minimal, no bubble backgrounds */
.message-user { color: white; }
.message-assistant { color: white; }

/* Accent color for inline code */
color: #22c55e;  /* Green */

/* Font */
font-family: 'Bricolage Grotesque', -apple-system, ...
```

### iOS Equivalent

- Background: Near-black with subtle gradient
- Text: White throughout
- Accents: Green (#22c55e / Color.green)
- Font: SF Pro (system default - close to Bricolage Grotesque feel)
- No heavy bubble styling - clean and minimal

---

## Tasks

### 1. Message Model

Create `Models/Message.swift`:

```swift
import Foundation

struct Message: Identifiable, Codable, Equatable {
    let id: UUID
    let role: MessageRole
    var content: String
    let timestamp: Date
    var isStreaming: Bool
    var toolStatus: String?
    
    init(
        id: UUID = UUID(),
        role: MessageRole,
        content: String,
        timestamp: Date = Date(),
        isStreaming: Bool = false,
        toolStatus: String? = nil
    ) {
        self.id = id
        self.role = role
        self.content = content
        self.timestamp = timestamp
        self.isStreaming = isStreaming
        self.toolStatus = toolStatus
    }
}

enum MessageRole: String, Codable {
    case user
    case assistant
    case system
}
```

### 2. Chat Request Models

Create `Models/ChatRequest.swift`:

```swift
import Foundation

struct ChatMessage: Codable {
    let role: String
    let content: String
}

struct ChatRequest: Codable {
    let messages: [ChatMessage]
    let model: String?
    let temperature: Double
    let maxTokens: Int
    let stream: Bool
    let conversationId: String?
    let userId: String
    let enableReasoning: Bool
    let useNanoBanana: Bool
    let useDeepResearch: Bool
    let useVeo: Bool
    let useCodingMode: Bool
    
    enum CodingKeys: String, CodingKey {
        case messages
        case model
        case temperature
        case maxTokens = "max_tokens"
        case stream
        case conversationId = "conversation_id"
        case userId = "user_id"
        case enableReasoning = "enable_reasoning"
        case useNanoBanana = "use_nano_banana"
        case useDeepResearch = "use_deep_research"
        case useVeo = "use_veo"
        case useCodingMode = "use_coding_mode"
    }
}
```

### 3. Color Extensions

Create `Utilities/Colors.swift`:

```swift
import SwiftUI

extension Color {
    // Margot brand colors
    static let margotBackground = Color(red: 0.02, green: 0.02, blue: 0.03)
    static let margotBackgroundGradientStart = Color(red: 0.16, green: 0.18, blue: 0.20)
    static let margotBackgroundGradientMid = Color(red: 0.06, green: 0.06, blue: 0.07)
    static let margotBackgroundGradientEnd = Color(red: 0.02, green: 0.02, blue: 0.03)
    
    // Text colors
    static let margotText = Color.white
    static let margotTextSecondary = Color.white.opacity(0.7)
    static let margotTextMuted = Color.white.opacity(0.5)
    
    // Accent colors
    static let margotGreen = Color(red: 0.13, green: 0.77, blue: 0.37)  // #22c55e
    static let margotOrange = Color(red: 0.98, green: 0.45, blue: 0.09) // #f97316
    
    // UI elements
    static let margotInputBackground = Color.white.opacity(0.08)
    static let margotBorder = Color.white.opacity(0.1)
}
```

### 4. Message Bubble Component

Create `Views/MessageBubble.swift`:

```swift
import SwiftUI

struct MessageBubble: View {
    let message: Message
    
    var body: some View {
        HStack {
            if message.role == .user {
                Spacer(minLength: 60)
            }
            
            VStack(alignment: message.role == .user ? .trailing : .leading, spacing: 4) {
                // Tool status indicator
                if let toolStatus = message.toolStatus {
                    HStack(spacing: 6) {
                        ProgressView()
                            .scaleEffect(0.7)
                            .tint(.margotGreen)
                        
                        Text(toolStatus)
                            .font(.caption)
                            .foregroundColor(.margotTextSecondary)
                    }
                    .padding(.bottom, 4)
                }
                
                // Message content
                Text(message.content.isEmpty && message.isStreaming ? " " : message.content)
                    .font(.body)
                    .foregroundColor(.margotText)
                    .textSelection(.enabled)
                    .multilineTextAlignment(message.role == .user ? .trailing : .leading)
                
                // Streaming indicator
                if message.isStreaming && message.content.isEmpty {
                    HStack(spacing: 4) {
                        ForEach(0..<3) { i in
                            Circle()
                                .fill(Color.margotGreen)
                                .frame(width: 6, height: 6)
                                .opacity(0.6)
                        }
                    }
                    .padding(.top, 4)
                }
                
                // Timestamp
                if !message.isStreaming {
                    Text(message.timestamp.formatted(date: .omitted, time: .shortened))
                        .font(.caption2)
                        .foregroundColor(.margotTextMuted)
                        .padding(.top, 2)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            
            if message.role == .assistant {
                Spacer(minLength: 60)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
    }
}

#Preview {
    ZStack {
        Color.margotBackground.ignoresSafeArea()
        
        VStack(spacing: 0) {
            MessageBubble(message: Message(
                role: .user,
                content: "What's the weather like today?"
            ))
            
            MessageBubble(message: Message(
                role: .assistant,
                content: "I'd be happy to help you with the weather! Let me search for current conditions.",
                toolStatus: "Searching web..."
            ))
            
            MessageBubble(message: Message(
                role: .assistant,
                content: "",
                isStreaming: true
            ))
        }
    }
}
```

### 5. Chat Input Component

Create `Views/ChatInput.swift`:

```swift
import SwiftUI

struct ChatInput: View {
    @Binding var text: String
    @FocusState private var isFocused: Bool
    let onSend: () -> Void
    let isLoading: Bool
    
    var body: some View {
        HStack(spacing: 12) {
            // Text field
            TextField("Message Margot...", text: $text, axis: .vertical)
                .textFieldStyle(.plain)
                .font(.body)
                .foregroundColor(.margotText)
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
                .background(Color.margotInputBackground)
                .clipShape(RoundedRectangle(cornerRadius: 24))
                .overlay(
                    RoundedRectangle(cornerRadius: 24)
                        .stroke(Color.margotBorder, lineWidth: 1)
                )
                .focused($isFocused)
                .lineLimit(1...6)
                .submitLabel(.send)
                .onSubmit {
                    if !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !isLoading {
                        onSend()
                    }
                }
            
            // Send button
            Button(action: onSend) {
                Image(systemName: isLoading ? "stop.circle.fill" : "arrow.up.circle.fill")
                    .font(.system(size: 32))
                    .foregroundColor(canSend ? .margotGreen : .margotTextMuted)
            }
            .disabled(!canSend && !isLoading)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .background(Color.margotBackground)
    }
    
    private var canSend: Bool {
        !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !isLoading
    }
}

#Preview {
    ZStack {
        Color.margotBackground.ignoresSafeArea()
        
        VStack {
            Spacer()
            ChatInput(text: .constant("Hello Margot"), onSend: {}, isLoading: false)
        }
    }
}
```

### 6. Main Chat View

Create `Views/ChatView.swift`:

```swift
import SwiftUI

struct ChatView: View {
    @StateObject private var viewModel = ChatViewModel()
    @State private var inputText = ""
    
    var body: some View {
        ZStack {
            // Background gradient
            LinearGradient(
                colors: [
                    .margotBackgroundGradientStart,
                    .margotBackgroundGradientMid,
                    .margotBackgroundGradientEnd
                ],
                startPoint: .topLeading,
                endPoint: .bottomTrailing
            )
            .ignoresSafeArea()
            
            VStack(spacing: 0) {
                // Header
                header
                
                // Messages
                ScrollViewReader { proxy in
                    ScrollView {
                        LazyVStack(spacing: 0) {
                            ForEach(viewModel.messages) { message in
                                MessageBubble(message: message)
                                    .id(message.id)
                            }
                        }
                        .padding(.vertical, 16)
                    }
                    .onChange(of: viewModel.messages.count) { _, _ in
                        withAnimation {
                            if let lastMessage = viewModel.messages.last {
                                proxy.scrollTo(lastMessage.id, anchor: .bottom)
                            }
                        }
                    }
                }
                
                // Divider
                Rectangle()
                    .fill(Color.margotBorder)
                    .frame(height: 1)
                
                // Input
                ChatInput(
                    text: $inputText,
                    onSend: sendMessage,
                    isLoading: viewModel.isLoading
                )
            }
        }
    }
    
    private var header: some View {
        HStack {
            Text("Margot")
                .font(.headline)
                .foregroundColor(.margotText)
            
            Spacer()
            
            // Connection indicator
            Circle()
                .fill(viewModel.isConnected ? Color.margotGreen : Color.red)
                .frame(width: 8, height: 8)
            
            // Settings button
            Button(action: { /* TODO: Open settings */ }) {
                Image(systemName: "gearshape")
                    .foregroundColor(.margotTextSecondary)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .background(Color.margotBackground.opacity(0.8))
    }
    
    private func sendMessage() {
        let trimmed = inputText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }
        
        let message = trimmed
        inputText = ""
        
        Task {
            await viewModel.sendMessage(message)
        }
    }
}

#Preview {
    ChatView()
}
```

### 7. Chat View Model (Placeholder)

Create `ViewModels/ChatViewModel.swift`:

```swift
import Foundation
import SwiftUI

@MainActor
class ChatViewModel: ObservableObject {
    @Published var messages: [Message] = []
    @Published var isLoading = false
    @Published var isConnected = true
    @Published var currentToolStatus: String?
    
    // Settings (will be moved to SettingsView)
    @Published var enableReasoning = false
    @Published var useNanoBanana = false
    @Published var useDeepResearch = false
    @Published var useVeo = false
    @Published var useCodingMode = false
    
    private var conversationId: String?
    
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
        let assistantMessage = Message(
            role: .assistant,
            content: "",
            isStreaming: true
        )
        messages.append(assistantMessage)
        
        isLoading = true
        
        // TODO: Implement actual API call in IOS-003
        // For now, simulate a response
        try? await Task.sleep(nanoseconds: 1_000_000_000)
        
        if let index = messages.lastIndex(where: { $0.role == .assistant && $0.isStreaming }) {
            messages[index].content = "I received your message: \"\(content)\"\n\nAPI streaming will be implemented in IOS-003."
            messages[index].isStreaming = false
        }
        
        isLoading = false
    }
}
```

### 8. Update ContentView

Replace `ContentView.swift`:

```swift
import SwiftUI

struct ContentView: View {
    @EnvironmentObject var apiClient: APIClient
    
    var body: some View {
        Group {
            if apiClient.isConnected {
                ChatView()
            } else {
                ConnectionView()
            }
        }
        .preferredColorScheme(.dark)
    }
}

struct ConnectionView: View {
    @EnvironmentObject var apiClient: APIClient
    
    var body: some View {
        ZStack {
            Color.margotBackground.ignoresSafeArea()
            
            VStack(spacing: 20) {
                ProgressView()
                    .scaleEffect(1.5)
                    .tint(.margotGreen)
                
                Text("Connecting to Margot...")
                    .font(.headline)
                    .foregroundColor(.margotText)
                
                Text(Constants.baseURL)
                    .font(.caption)
                    .foregroundColor(.margotTextMuted)
                
                if let error = apiClient.connectionError {
                    Text(error)
                        .font(.caption)
                        .foregroundColor(.red)
                        .multilineTextAlignment(.center)
                        .padding()
                }
                
                Button("Retry") {
                    Task {
                        await apiClient.checkHealth()
                    }
                }
                .buttonStyle(.bordered)
                .tint(.margotGreen)
            }
            .padding()
        }
    }
}

#Preview {
    ContentView()
        .environmentObject(APIClient.shared)
}
```

---

## Verification

### Success Criteria

- [ ] App displays chat interface when connected
- [ ] Messages appear with correct styling (white text, no backgrounds)
- [ ] User messages align right, assistant messages align left
- [ ] Input field accepts text and clears on send
- [ ] Timestamps display correctly
- [ ] Scrolls to bottom on new messages
- [ ] Loading state shows correctly

### Visual Checklist

- [ ] Dark background gradient matches desktop
- [ ] Text is white and readable
- [ ] Green accent color used for active elements
- [ ] No heavy bubble styling - minimal look
- [ ] Input field has subtle border

---

## Notes

- This ticket creates placeholder API integration - actual streaming in IOS-003
- Markdown rendering will be enhanced later (basic text only for now)
- Settings/toggles UI will be in IOS-004

---

## Next Ticket

→ **IOS-003**: SSE Streaming Implementation
