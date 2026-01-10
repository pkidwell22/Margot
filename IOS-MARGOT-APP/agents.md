# Margot iOS App

Native iOS client for the Margot AI Assistant, built with SwiftUI for iOS 17+.

## Architecture

```
Margot/
├── MargotApp.swift              # @main entry, AppDelegate adaptor
├── AppDelegate.swift            # Push notification device token handling
├── ContentView.swift            # Root view - routes between connection/chat
├── Models/
│   ├── Message.swift            # Chat message with streaming state
│   ├── ChatRequest.swift        # API request/response models
│   ├── SSEEvent.swift           # Server-Sent Events models
│   ├── Conversation.swift       # Conversation metadata
│   ├── ImageAttachment.swift    # Image attachment model
│   ├── VideoAttachment.swift    # Video attachment model
│   ├── ToolCall.swift           # Tool call model
│   └── SearchResult.swift       # Search result model
├── Views/
│   ├── ChatView.swift           # Main chat interface with floating buttons
│   ├── ChatInput.swift          # Glass-effect input with attachments menu
│   ├── MessageBubble.swift      # Message display with markdown
│   ├── SidebarOverlay.swift     # Sliding conversation list
│   ├── SettingsView.swift       # Feature toggles and settings
│   ├── StatusIndicatorView.swift # SSE status display
│   ├── CodeBlockView.swift      # Syntax-highlighted code blocks
│   ├── ChatImageView.swift      # Image attachment display
│   ├── ChatVideoView.swift      # Video attachment display
│   └── ToolCallView.swift       # Tool call visualization
├── ViewModels/
│   ├── ChatViewModel.swift      # @Observable chat state management
│   └── ConversationListViewModel.swift # Conversation list state
├── Services/
│   ├── APIClient.swift          # URLSession streaming with delegate
│   ├── SSEParser.swift          # Parses SSE data chunks
│   ├── ConversationService.swift # Conversation API calls
│   ├── SyntaxHighlighter.swift  # Code syntax highlighting
│   └── PushManager.swift        # Push notification registration
└── Utilities/
    ├── Constants.swift          # API endpoints (Tailscale IP)
    ├── Colors.swift             # Margot brand colors
    ├── MargotMarkdownTheme.swift # Custom MarkdownUI theme
    └── KeychainHelper.swift     # Secure storage
```

## UI Design

### Glass/Frosted Material Effect
The app uses Apple's `.ultraThinMaterial` for a modern glass aesthetic:
- Chat input bar with frosted background
- Floating header buttons (sidebar, new chat)
- Send/cancel button with conditional green fill
- Attachment menu button

### Layout
- **Black background** (`Color.black`) with white text
- **Floating buttons** in top corners (hamburger menu left, new chat right)
- **User messages** right-aligned with left-aligned text
- **Assistant messages** left-aligned
- **Status indicator** fixed 24pt height above chat input (no layout shift)
- **Swipe gesture** to open sidebar (swipe right)

### Components

#### ChatInput
- Glass-effect text field with rounded corners (24pt radius)
- Attachment menu (+ button) with Photo Library, Camera, File options
- Send button (green when active) / Stop button (red when loading)
- Multi-line support (1-6 lines)

#### Floating Header Buttons
- 40x40pt circular buttons with glass material
- Left: Hamburger menu (☰) opens conversation sidebar
- Right: New chat button (square.and.pencil)

#### Status Indicator
- Fixed 24pt height container (prevents layout jumping)
- Fades in/out with opacity animation
- Shows tool status during assistant processing

## Key Patterns

### Swift 6 / iOS 17 Compatibility
- Uses `@Observable` macro instead of `ObservableObject`
- Uses `@MainActor` for UI-bound classes
- Uses `nonisolated` for delegate methods with `Task { @MainActor in }` for UI updates
- Uses `@Bindable` for bindings to `@Observable` objects

### SSE Streaming
The app uses `URLSessionDataDelegate` for real-time streaming:
1. `APIClient` creates streaming request with `Accept: text/event-stream`
2. `urlSession(_:dataTask:didReceive:)` receives data chunks
3. `SSEParser` buffers and parses SSE events
4. Callbacks update `ChatViewModel` which updates UI

### Backend Connection
- Connects to Margot backend via Tailscale VPN
- Base URL: `http://100.109.119.79:8000`
- Main endpoint: `/api/chat/completions` (streaming)
- Device registration: `/api/devices/register`
- Conversations: `/api/conversations`

## Feature Toggles

Settings view controls these ChatRequest flags:
- `enableReasoning` - Extended thinking mode
- `useDeepResearch` - Deep research feature
- `useVeo` - Video generation
- `useCodingMode` - Coding-focused responses
- `useNanoBanana` - Lightweight model

## Dependencies

- **MarkdownUI** - Markdown rendering in messages
- **PhotosUI** - Photo picker for attachments

## Building

```bash
# Build for simulator
xcodebuild -scheme Margot -sdk iphonesimulator \
  -destination 'platform=iOS Simulator,name=iPhone 17' clean build

# Install to simulator
xcrun simctl install "iPhone 17" \
  ~/Library/Developer/Xcode/DerivedData/Margot-*/Build/Products/Debug-iphonesimulator/Margot.app

# Launch
xcrun simctl launch "iPhone 17" AI.Margot.Margot
```

## Development Notes

- Dark theme only (`.preferredColorScheme(.dark)`)
- Brand colors defined in `Colors.swift` (green: #00D26A)
- App Transport Security configured for HTTP in Info.plist
- Push notifications require real device (simulator gets fake token)
- Bundle ID: `AI.Margot.Margot`

## Recent Updates (2025-12-07)

### Glass UI & Floating Buttons
- Added `.ultraThinMaterial` glass effect to all input elements
- Floating circular buttons in header (sidebar, new chat)
- Status indicator with fixed height (no layout shift)
- Swipe-right gesture to open sidebar

### Conversation Sidebar
- Sliding overlay with search
- Pinned conversations section
- Grouped by date (Today, Yesterday, This Week, etc.)
- Highlighted search results
