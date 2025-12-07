# Margot iOS App

Native iOS client for the Margot AI Assistant, built with SwiftUI for iOS 26+.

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
│   └── Conversation.swift       # Conversation metadata
├── Views/
│   ├── ChatView.swift           # Main chat interface with ScrollView
│   ├── ChatInput.swift          # Text input with send/cancel button
│   ├── MessageBubble.swift      # Message display component
│   └── SettingsView.swift       # Feature toggles and settings
├── ViewModels/
│   └── ChatViewModel.swift      # @Observable chat state management
├── Services/
│   ├── APIClient.swift          # URLSession streaming with delegate
│   ├── SSEParser.swift          # Parses SSE data chunks
│   └── PushManager.swift        # Push notification registration
└── Utilities/
    ├── Constants.swift          # API endpoints (Tailscale IP)
    ├── Colors.swift             # Margot brand colors
    └── KeychainHelper.swift     # Secure storage
```

## Key Patterns

### Swift 6 / iOS 26 Compatibility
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

## Feature Toggles

Settings view controls these ChatRequest flags:
- `enableReasoning` - Extended thinking mode
- `useDeepResearch` - Deep research feature
- `useVeo` - Video generation
- `useCodingMode` - Coding-focused responses
- `useNanoBanana` - Lightweight model

## Building

```bash
# Build for simulator
xcodebuild -scheme Margot -sdk iphonesimulator \
  -destination 'platform=iOS Simulator,name=iPhone 17' build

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
