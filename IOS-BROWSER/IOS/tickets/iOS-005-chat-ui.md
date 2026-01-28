# iOS-005: Chat UI Components

## Overview
Build the chat interface views: message bubbles with image/video support, input bar, status indicator, and main chat view with auto-scroll.

## Priority
🟡 **High** - Core user-facing functionality

## Estimated Effort
~2.5 hours

## Dependencies
- iOS-001 (Project Setup)
- iOS-002 (Data Models)
- iOS-004 (Chat ViewModel)
- MarkdownUI package

---

## Requirements

### 1. Views/MessageBubble.swift
```swift
import SwiftUI
import MarkdownUI

struct MessageBubble: View {
    let message: Message
    
    private var isUser: Bool { message.isUser }
    
    var body: some View {
        HStack {
            if isUser { Spacer(minLength: 40) }
            
            VStack(alignment: isUser ? .trailing : .leading, spacing: 8) {
                // Text content
                if !message.content.isEmpty {
                    Markdown(message.content)
                        .markdownTheme(.margot)
                        .textSelection(.enabled)
                }
                
                // Images (if any)
                if message.hasImages {
                    ImageGrid(images: message.allImages)
                }
                
                // Video (if any)
                if let video = message.metadata?.video {
                    VideoThumbnail(video: video)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(bubbleBackground)
            .clipShape(RoundedRectangle(cornerRadius: Constants.UI.cornerRadius))
            
            if !isUser { Spacer(minLength: 40) }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
    }
    
    @ViewBuilder
    private var bubbleBackground: some View {
        if isUser {
            Color.brandGreen.opacity(0.15)
        } else {
            Color.white.opacity(0.05)
        }
    }
}

// MARK: - Streaming Message Bubble

struct StreamingMessageBubble: View {
    let state: StreamingState
    
    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 8) {
                // Status indicator
                if let status = state.currentStatus {
                    StatusBadge(status: status)
                }
                
                // Streaming content
                if !state.content.isEmpty {
                    Markdown(state.content)
                        .markdownTheme(.margot)
                        .textSelection(.enabled)
                }
                
                // Search images (as they arrive)
                if !state.searchImages.isEmpty {
                    SearchImageGrid(images: state.searchImages)
                }
                
                // Generated images
                if !state.images.isEmpty {
                    ImageGrid(images: state.images)
                }
                
                // Typing indicator when no content yet
                if state.content.isEmpty && state.currentStatus == nil {
                    TypingIndicator()
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(Color.white.opacity(0.05))
            .clipShape(RoundedRectangle(cornerRadius: Constants.UI.cornerRadius))
            
            Spacer(minLength: 40)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
    }
}

// MARK: - Image Grid

struct ImageGrid: View {
    let images: [ImageAttachment]
    
    private let columns = [
        GridItem(.flexible()),
        GridItem(.flexible())
    ]
    
    var body: some View {
        LazyVGrid(columns: columns, spacing: 8) {
            ForEach(images) { image in
                AsyncImage(url: URL(string: image.thumbnailUrl ?? image.url)) { phase in
                    switch phase {
                    case .success(let img):
                        img
                            .resizable()
                            .aspectRatio(contentMode: .fill)
                            .frame(height: 120)
                            .clipped()
                            .clipShape(RoundedRectangle(cornerRadius: 8))
                    case .failure:
                        ImagePlaceholder(failed: true)
                    case .empty:
                        ImagePlaceholder(failed: false)
                    @unknown default:
                        ImagePlaceholder(failed: false)
                    }
                }
            }
        }
    }
}

struct SearchImageGrid: View {
    let images: [SearchImage]
    
    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(images, id: \.url) { image in
                    AsyncImage(url: URL(string: image.thumbnailUrl ?? image.url)) { phase in
                        switch phase {
                        case .success(let img):
                            img
                                .resizable()
                                .aspectRatio(contentMode: .fill)
                                .frame(width: 80, height: 80)
                                .clipped()
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                        default:
                            RoundedRectangle(cornerRadius: 8)
                                .fill(Color.white.opacity(0.1))
                                .frame(width: 80, height: 80)
                        }
                    }
                }
            }
        }
    }
}

struct ImagePlaceholder: View {
    let failed: Bool
    
    var body: some View {
        RoundedRectangle(cornerRadius: 8)
            .fill(Color.white.opacity(0.1))
            .frame(height: 120)
            .overlay {
                if failed {
                    Image(systemName: "photo")
                        .foregroundStyle(.secondary)
                } else {
                    ProgressView()
                        .tint(.brandGreen)
                }
            }
    }
}

struct VideoThumbnail: View {
    let video: VideoAttachment
    
    var body: some View {
        AsyncImage(url: URL(string: video.thumbnailUrl ?? "")) { phase in
            ZStack {
                switch phase {
                case .success(let img):
                    img
                        .resizable()
                        .aspectRatio(16/9, contentMode: .fill)
                case .failure, .empty:
                    Rectangle()
                        .fill(Color.white.opacity(0.1))
                        .aspectRatio(16/9, contentMode: .fill)
                @unknown default:
                    Rectangle()
                        .fill(Color.white.opacity(0.1))
                        .aspectRatio(16/9, contentMode: .fill)
                }
                
                // Play button overlay
                Image(systemName: "play.circle.fill")
                    .font(.system(size: 44))
                    .foregroundStyle(.white.opacity(0.9))
            }
            .clipShape(RoundedRectangle(cornerRadius: 12))
        }
    }
}

// MARK: - Markdown Theme

extension MarkdownUI.Theme {
    static let margot = Theme()
        .text {
            ForegroundColor(.white)
            FontSize(16)
        }
        .code {
            FontFamilyVariant(.monospaced)
            FontSize(14)
            BackgroundColor(Color.white.opacity(0.1))
            ForegroundColor(.brandGreen)
        }
        .codeBlock { config in
            config.label
                .relativeLineSpacing(.em(0.2))
                .markdownTextStyle {
                    FontFamilyVariant(.monospaced)
                    FontSize(13)
                    ForegroundColor(.white.opacity(0.9))
                }
                .padding(12)
                .background(Color.white.opacity(0.05))
                .clipShape(RoundedRectangle(cornerRadius: 8))
        }
        .link {
            ForegroundColor(.brandGreen)
        }
        .strong {
            FontWeight(.semibold)
        }
}

#Preview {
    VStack {
        MessageBubble(message: Message(role: .user, content: "Hello!"))
        MessageBubble(message: Message(role: .assistant, content: "Hi! How can I help you today?"))
    }
    .background(Color.black)
}
```

### 2. Views/StatusBadge.swift
```swift
import SwiftUI

struct StatusBadge: View {
    let status: ToolStatus
    
    var body: some View {
        HStack(spacing: 8) {
            // Animated indicator
            Circle()
                .fill(Color.brandGreen)
                .frame(width: 8, height: 8)
                .modifier(PulseModifier())
            
            // Status text
            Text(status.displayText)
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .background(Color.white.opacity(0.05))
        .clipShape(Capsule())
    }
}

struct PulseModifier: ViewModifier {
    @State private var scale: CGFloat = 1.0
    
    func body(content: Content) -> some View {
        content
            .scaleEffect(scale)
            .animation(
                Animation.easeInOut(duration: 0.6).repeatForever(autoreverses: true),
                value: scale
            )
            .onAppear {
                scale = 1.3
            }
    }
}

#Preview {
    VStack(spacing: 16) {
        StatusBadge(status: ToolStatus(tool: "searching", status: .searching, detail: "Searching the web...", timestamp: Date()))
        StatusBadge(status: ToolStatus(tool: "generating", status: .generating, detail: nil, timestamp: Date()))
    }
    .padding()
    .background(Color.black)
}
```

### 3. Views/TypingIndicator.swift
```swift
import SwiftUI

struct TypingIndicator: View {
    @State private var animationPhase = 0
    
    let timer = Timer.publish(every: 0.3, on: .main, in: .common).autoconnect()
    
    var body: some View {
        HStack(spacing: 4) {
            ForEach(0..<3, id: \.self) { index in
                Circle()
                    .fill(Color.white.opacity(0.5))
                    .frame(width: 8, height: 8)
                    .offset(y: animationPhase == index ? -4 : 0)
                    .animation(.easeInOut(duration: 0.3), value: animationPhase)
            }
        }
        .onReceive(timer) { _ in
            animationPhase = (animationPhase + 1) % 3
        }
    }
}

#Preview {
    TypingIndicator()
        .padding()
        .background(Color.black)
}
```

### 4. Views/ChatInputBar.swift
```swift
import SwiftUI

struct ChatInputBar: View {
    @Binding var text: String
    let isStreaming: Bool
    let onSend: () -> Void
    let onStop: () -> Void
    
    @FocusState private var isFocused: Bool
    
    var body: some View {
        HStack(spacing: 12) {
            // Text field
            TextField("Message Margot...", text: $text, axis: .vertical)
                .textFieldStyle(.plain)
                .lineLimit(1...6)
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
                .background(.regularMaterial)
                .clipShape(RoundedRectangle(cornerRadius: 24))
                .focused($isFocused)
                .submitLabel(.send)
                .onSubmit {
                    if !text.isEmpty && !isStreaming {
                        onSend()
                    }
                }
            
            // Send/Stop button
            Button(action: {
                if isStreaming {
                    onStop()
                } else if !text.isEmpty {
                    onSend()
                }
            }) {
                Image(systemName: isStreaming ? "stop.fill" : "arrow.up")
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundStyle(buttonForeground)
                    .frame(width: 44, height: 44)
                    .background(buttonBackground)
                    .clipShape(Circle())
            }
            .disabled(!isStreaming && text.isEmpty)
            .animation(Constants.Animation.standard, value: isStreaming)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .background(.ultraThinMaterial)
    }
    
    private var buttonBackground: some View {
        Group {
            if isStreaming {
                Color.red
            } else if text.isEmpty {
                Color.white.opacity(0.1)
            } else {
                Color.brandGreen
            }
        }
    }
    
    private var buttonForeground: Color {
        if isStreaming || !text.isEmpty {
            return .white
        }
        return .white.opacity(0.3)
    }
}

#Preview {
    VStack {
        Spacer()
        ChatInputBar(
            text: .constant(""),
            isStreaming: false,
            onSend: {},
            onStop: {}
        )
    }
    .background(Color.black)
}
```

### 5. Views/ChatView.swift
```swift
import SwiftUI

struct ChatView: View {
    @Environment(ChatViewModel.self) private var viewModel
    @Environment(AppState.self) private var appState
    @Environment(AppSettings.self) private var settings
    
    @State private var inputText = ""
    @State private var scrollProxy: ScrollViewProxy?
    
    var body: some View {
        ZStack {
            // Background
            Color.black.ignoresSafeArea()
            
            // Content
            VStack(spacing: 0) {
                // Messages list
                ScrollViewReader { proxy in
                    ScrollView {
                        LazyVStack(spacing: 0) {
                            // Empty state
                            if viewModel.messages.isEmpty && viewModel.streamingState == nil {
                                EmptyStateView()
                            }
                            
                            // Messages
                            ForEach(viewModel.messages) { message in
                                MessageBubble(message: message)
                                    .id(message.id)
                            }
                            
                            // Streaming message
                            if let streamingState = viewModel.streamingState {
                                StreamingMessageBubble(state: streamingState)
                                    .id("streaming")
                            }
                            
                            // Scroll anchor
                            Color.clear
                                .frame(height: 1)
                                .id("bottom")
                        }
                        .padding(.top, 60) // Space for header
                        .padding(.bottom, 80) // Space for input bar
                    }
                    .scrollDismissesKeyboard(.interactively)
                    .onAppear {
                        scrollProxy = proxy
                    }
                    .onChange(of: viewModel.messages.count) { _, _ in
                        scrollToBottom()
                    }
                    .onChange(of: viewModel.streamingState?.content) { _, _ in
                        scrollToBottom()
                    }
                }
            }
            
            // Header overlay
            VStack {
                ChatHeaderView()
                Spacer()
            }
            
            // Input bar overlay
            VStack {
                Spacer()
                ChatInputBar(
                    text: $inputText,
                    isStreaming: viewModel.isStreaming,
                    onSend: sendMessage,
                    onStop: { viewModel.cancelStream() }
                )
            }
            
            // Error toast
            if let error = viewModel.errorMessage {
                VStack {
                    ErrorToast(message: error, onDismiss: {
                        viewModel.clearError()
                    })
                    Spacer()
                }
                .padding(.top, 100)
                .transition(.move(edge: .top).combined(with: .opacity))
            }
        }
        .animation(Constants.Animation.standard, value: viewModel.errorMessage != nil)
    }
    
    private func sendMessage() {
        let message = inputText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !message.isEmpty else { return }
        
        inputText = ""
        viewModel.sendMessage(message)
        
        // Scroll to bottom after slight delay
        Task {
            try? await Task.sleep(for: .milliseconds(100))
            scrollToBottom()
        }
    }
    
    private func scrollToBottom() {
        withAnimation(Constants.Animation.standard) {
            scrollProxy?.scrollTo("bottom", anchor: .bottom)
        }
    }
}

// MARK: - Supporting Views

struct EmptyStateView: View {
    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: "bubble.left.and.bubble.right")
                .font(.system(size: 48))
                .foregroundStyle(.brandGreen.opacity(0.5))
            
            Text("Start a conversation")
                .font(.title3)
                .foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .padding(.top, 100)
    }
}

struct ChatHeaderView: View {
    @Environment(ChatViewModel.self) private var viewModel
    @Environment(AppState.self) private var appState
    @State private var showSettings = false
    
    var body: some View {
        HStack {
            // Menu button
            Button(action: { appState.toggleSidebar() }) {
                Image(systemName: "line.3.horizontal")
                    .font(.system(size: 20, weight: .medium))
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(.ultraThinMaterial)
                    .clipShape(Circle())
            }
            
            Spacer()
            
            // Title
            if let title = viewModel.conversationTitle {
                Text(title)
                    .font(.headline)
                    .foregroundStyle(.white)
                    .lineLimit(1)
            }
            
            Spacer()
            
            // Settings button
            Button(action: { showSettings = true }) {
                Image(systemName: "gearshape")
                    .font(.system(size: 18, weight: .medium))
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(.ultraThinMaterial)
                    .clipShape(Circle())
            }
            
            // New chat button
            Button(action: { viewModel.newConversation() }) {
                Image(systemName: "square.and.pencil")
                    .font(.system(size: 18, weight: .medium))
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(.ultraThinMaterial)
                    .clipShape(Circle())
            }
        }
        .padding(.horizontal, 16)
        .padding(.top, 8)
        .sheet(isPresented: $showSettings) {
            SettingsView()
        }
    }
}

struct ErrorToast: View {
    let message: String
    let onDismiss: () -> Void
    
    var body: some View {
        HStack {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundStyle(.yellow)
            
            Text(message)
                .font(.subheadline)
                .foregroundStyle(.white)
            
            Spacer()
            
            Button(action: onDismiss) {
                Image(systemName: "xmark")
                    .foregroundStyle(.white.opacity(0.7))
            }
        }
        .padding()
        .background(Color.red.opacity(0.8))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .padding(.horizontal)
    }
}

#Preview {
    ChatView()
        .environment(ChatViewModel())
        .environment(AppState())
        .environment(AppSettings())
}
```

---

## Acceptance Criteria
- [ ] User messages appear right-aligned with green tint
- [ ] Assistant messages appear left-aligned
- [ ] Markdown renders correctly (code blocks, links, bold, etc.)
- [ ] Streaming content updates smoothly without flicker
- [ ] **Status badge shows status events (searching, thinking, etc.)**
- [ ] **Images display in grid layout**
- [ ] **Search images display in horizontal scroll**
- [ ] **Video thumbnails display with play button**
- [ ] Input bar expands for multi-line text (up to 6 lines)
- [ ] Send button changes to stop button during streaming
- [ ] Auto-scroll follows new content
- [ ] Keyboard dismisses on scroll
- [ ] Empty state shows when no messages
- [ ] Error toast displays and can be dismissed

---

## Visual Reference

```
┌────────────────────────────────────────┐
│ [≡]           Title         [⚙][📝] │  ← Header (floating)
├────────────────────────────────────────┤
│                                        │
│        ┌────────────────────┐          │
│        │ User message       │          │  ← Right-aligned, green tint
│        └────────────────────┘          │
│                                        │
│  ┌────────────────────┐                │
│  │ Assistant message  │                │  ← Left-aligned, dark bg
│  │ with **markdown**  │                │
│  │ ┌─────┐ ┌─────┐   │                │  ← Image grid
│  │ │ img │ │ img │   │                │
│  │ └─────┘ └─────┘   │                │
│  └────────────────────┘                │
│                                        │
│  ┌──────────────────────┐              │
│  │ 🟢 Searching web...  │              │  ← Status badge
│  │                      │              │
│  │ Partial streaming... │              │  ← Streaming content
│  └──────────────────────┘              │
│                                        │
├────────────────────────────────────────┤
│ ┌─────────────────────────┐  [↑]      │  ← Input bar (floating)
│ │ Message Margot...       │            │
│ └─────────────────────────┘            │
└────────────────────────────────────────┘
```
