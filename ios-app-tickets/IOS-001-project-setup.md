# IOS-001: Project Setup & Tailscale Networking

**Status**: 🔲 Not Started  
**Effort**: 2-3 hours  
**Priority**: P0 (Foundation)  
**Dependencies**: Apple Developer Program enrollment (✅ Complete)

---

## Objective

Set up the Xcode project, configure Tailscale networking on both Mac and iPhone, and establish basic connectivity to the Margot backend.

---

## Prerequisites

- [x] Apple Developer Program enrollment
- [x] Tailscale account (free tier) - Connected
- [x] Mac Tailscale IP: `100.109.119.79`
- [x] iPhone Tailscale: Connected
- [ ] Xcode 15+ installed
- [ ] iPhone with iOS 17+

---

## Tasks

### 1. Tailscale Setup (Mac)

```bash
# Install via Homebrew
brew install tailscale

# Or download from https://tailscale.com/download/mac
```

1. Open Tailscale app
2. Sign in with Google/Apple/GitHub
3. Note your Mac's Tailscale IP (e.g., `100.64.x.x`)
4. Verify it's connected (green icon in menu bar)

### 2. Tailscale Setup (iPhone)

1. Download Tailscale from App Store
2. Sign in with same account as Mac
3. Enable VPN when prompted
4. Verify connection in Tailscale app

### 3. Test Connectivity

From iPhone (with Tailscale connected):

```bash
# In terminal app or via Safari
http://100.x.x.x:8000/health
```

Should return health check response from FastAPI.

### 4. Create Xcode Project

1. Open Xcode → New Project
2. Select **App** (iOS)
3. Configure:
   - Product Name: `Margot`
   - Team: Your Apple Developer account
   - Organization Identifier: `com.mountainmeadowsystems`
   - Bundle Identifier: `com.mountainmeadowsystems.margot`
   - Interface: **SwiftUI**
   - Language: **Swift**
   - Storage: None (we use backend)
   - Include Tests: Yes

4. Save to `/Users/user/Desktop/Margot/ios-app/Margot`

### 5. Project Structure

Create the following folder structure:

```
Margot/
├── MargotApp.swift           # App entry point
├── ContentView.swift         # Main view (will become ChatView)
├── Info.plist               # App configuration
│
├── Models/
│   ├── Message.swift        # Chat message model
│   ├── Conversation.swift   # Conversation model
│   └── ChatRequest.swift    # API request models
│
├── Views/
│   ├── ChatView.swift       # Main chat interface
│   ├── MessageBubble.swift  # Individual message component
│   ├── ChatInput.swift      # Text input + send button
│   └── SettingsView.swift   # Configuration screen
│
├── Services/
│   ├── APIClient.swift      # HTTP + SSE client
│   ├── StreamingParser.swift # SSE event parsing
│   └── PushManager.swift    # APNs registration
│
├── Utilities/
│   ├── Constants.swift      # App constants, URLs
│   └── KeychainHelper.swift # Secure storage
│
└── Resources/
    └── Assets.xcassets      # App icons, colors
```

### 6. Configure Constants

Create `Utilities/Constants.swift`:

```swift
import Foundation

enum Constants {
    // Patrick's Mac Tailscale IP (verified working)
    static let baseURL = "http://100.109.119.79:8000"
    
    // API Endpoints (verified working 2025-12-06)
    static let chatEndpoint = "\(baseURL)/api/chat/completions"
    static let healthEndpoint = "\(baseURL)/api/health"
    static let conversationsEndpoint = "\(baseURL)/api/conversations"
    static let rootEndpoint = baseURL  // Returns {"app":"Margot AI Assistant"...}
    
    // App Configuration
    static let appName = "Margot"
    static let defaultUserId = "patrick"  // Match desktop
}
```

### 7. Basic API Client Shell

Create `Services/APIClient.swift`:

```swift
import Foundation

class APIClient: ObservableObject {
    static let shared = APIClient()
    
    @Published var isConnected = false
    @Published var connectionError: String?
    
    private init() {}
    
    /// Check backend connectivity
    func checkHealth() async -> Bool {
        guard let url = URL(string: Constants.healthEndpoint) else {
            return false
        }
        
        do {
            let (_, response) = try await URLSession.shared.data(from: url)
            if let httpResponse = response as? HTTPURLResponse {
                isConnected = httpResponse.statusCode == 200
                return isConnected
            }
        } catch {
            connectionError = error.localizedDescription
            isConnected = false
        }
        
        return false
    }
}
```

### 8. App Entry Point

Update `MargotApp.swift`:

```swift
import SwiftUI

@main
struct MargotApp: App {
    @StateObject private var apiClient = APIClient.shared
    
    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(apiClient)
                .preferredColorScheme(.dark)  // Force dark mode
                .task {
                    // Check backend connection on launch
                    await apiClient.checkHealth()
                }
        }
    }
}
```

### 9. Initial ContentView

Update `ContentView.swift`:

```swift
import SwiftUI

struct ContentView: View {
    @EnvironmentObject var apiClient: APIClient
    
    var body: some View {
        ZStack {
            // Dark background matching desktop
            Color.black.ignoresSafeArea()
            
            if apiClient.isConnected {
                // Will be replaced with ChatView
                VStack {
                    Image(systemName: "checkmark.circle.fill")
                        .font(.system(size: 60))
                        .foregroundColor(.green)
                    
                    Text("Connected to Margot")
                        .font(.title2)
                        .foregroundColor(.white)
                        .padding(.top)
                    
                    Text(Constants.baseURL)
                        .font(.caption)
                        .foregroundColor(.gray)
                }
            } else {
                VStack(spacing: 16) {
                    ProgressView()
                        .tint(.white)
                    
                    Text("Connecting...")
                        .foregroundColor(.white)
                    
                    if let error = apiClient.connectionError {
                        Text(error)
                            .font(.caption)
                            .foregroundColor(.red)
                            .multilineTextAlignment(.center)
                            .padding()
                    }
                }
            }
        }
    }
}

#Preview {
    ContentView()
        .environmentObject(APIClient.shared)
}
```

### 10. Configure Info.plist

Add these keys for network access:

```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSAllowsArbitraryLoads</key>
    <true/>
</dict>
```

Note: This allows HTTP for Tailscale IPs. For production, you'd configure specific exceptions.

---

## Verification

### Success Criteria

- [x] Tailscale installed and connected on Mac
- [x] Tailscale installed and connected on iPhone
- [x] Can reach Mac's Tailscale IP from iPhone (verified 2025-12-06)
- [ ] Xcode project builds without errors
- [ ] App launches and shows "Connected to Margot"
- [ ] Health check returns successfully

### Verified Working Endpoints

Tested from iPhone Safari on 2025-12-06:

```
http://100.109.119.79:8000/           → {"app":"Margot AI Assistant"...}
http://100.109.119.79:8000/api/health → Health check
http://100.109.119.79:8000/docs       → Swagger UI
```

### Backend Startup Command

**IMPORTANT**: Must use `--host 0.0.0.0` to accept Tailscale connections:

```bash
cd /Users/user/Desktop/Margot/margot-backend
./venv/bin/python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Using `--host 127.0.0.1` will reject connections from Tailscale.

---

## Notes

- Tailscale IP is stable and won't change unless you reset the device
- Free tier allows 100 devices - more than enough
- VPN must be active on iPhone for connectivity
- Consider adding a "connection status" indicator to the UI later

---

## Next Ticket

→ **IOS-002**: Chat UI & Message Components
