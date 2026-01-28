# iOS-001: Project Setup & Basic Structure

## Overview
Create the Xcode project with proper configuration, folder structure, ATS exception for Tailscale, and single dependency (MarkdownUI).

## Priority
🔴 **Critical** - Foundation for all other tickets

## Estimated Effort
~1 hour

---

## Requirements

### 1. Xcode Project Creation
- **Product Name**: Margot
- **Bundle Identifier**: com.mountainmeadowsystems.margot
- **Deployment Target**: iOS 17.0
- **Interface**: SwiftUI
- **Language**: Swift
- **Include Tests**: Yes (Unit Tests only for now)

### 2. Project Settings
- Enable Swift 6 language mode (strict concurrency)
- Set development team for physical device testing
- Configure app icon placeholder (green #00D26A on black)
- Set launch screen to solid black

### 3. Info.plist - ATS Exception for Tailscale
**CRITICAL:** iOS blocks HTTP by default. Add App Transport Security exception:

```xml
<key>NSAppTransportSecurity</key>
<dict>
    <key>NSExceptionDomains</key>
    <dict>
        <!-- Tailscale IP range - covers 100.x.x.x -->
        <key>100.109.119.79</key>
        <dict>
            <key>NSExceptionAllowsInsecureHTTPLoads</key>
            <true/>
            <key>NSIncludesSubdomains</key>
            <true/>
        </dict>
    </dict>
    <!-- Allow arbitrary loads for any Tailscale IP (fallback) -->
    <key>NSAllowsLocalNetworking</key>
    <true/>
</dict>
```

### 4. Folder Structure
Create this directory layout:
```
Margot/
├── MargotApp.swift
├── ContentView.swift
├── Info.plist
├── Assets.xcassets/
├── Models/
│   └── .gitkeep
├── Services/
│   └── .gitkeep
├── ViewModels/
│   └── .gitkeep
├── Views/
│   └── .gitkeep
└── Utilities/
    └── .gitkeep
```

### 5. Dependencies (Swift Package Manager)
Add single dependency:
```
Package: https://github.com/gonzalezreal/swift-markdown-ui
Version: 2.0.0+
```

### 6. Utilities/Constants.swift
**Note:** Base URL is now configurable via AppSettings, not hardcoded.

```swift
import SwiftUI

enum Constants {
    enum API {
        // Default Tailscale IP - can be changed in Settings
        static let defaultBaseURL = "http://100.109.119.79:8000"
        static let chatEndpoint = "/api/chat/completions"
        static let conversationsEndpoint = "/api/conversations"
        static let filesEndpoint = "/api/files"
        static let healthEndpoint = "/health"
    }
    
    enum UI {
        static let brandGreen = Color(hex: "00D26A")
        static let inputBarHeight: CGFloat = 56
        static let messageMaxWidth: CGFloat = 0.85 // 85% of screen width
        static let cornerRadius: CGFloat = 20
    }
    
    enum Animation {
        static let standard = SwiftUI.Animation.easeInOut(duration: 0.2)
        static let spring = SwiftUI.Animation.spring(response: 0.3, dampingFraction: 0.7)
    }
    
    enum Timeouts {
        static let healthCheck: TimeInterval = 5
        static let sseRequest: TimeInterval = 300 // 5 min for long responses
        static let sseResource: TimeInterval = 600 // 10 min total
    }
}
```

### 7. Utilities/Colors.swift
```swift
import SwiftUI

extension Color {
    init(hex: String) {
        let hex = hex.trimmingCharacters(in: CharacterSet.alphanumerics.inverted)
        var int: UInt64 = 0
        Scanner(string: hex).scanHexInt64(&int)
        let a, r, g, b: UInt64
        switch hex.count {
        case 3: // RGB (12-bit)
            (a, r, g, b) = (255, (int >> 8) * 17, (int >> 4 & 0xF) * 17, (int & 0xF) * 17)
        case 6: // RGB (24-bit)
            (a, r, g, b) = (255, int >> 16, int >> 8 & 0xFF, int & 0xFF)
        case 8: // ARGB (32-bit)
            (a, r, g, b) = (int >> 24, int >> 16 & 0xFF, int >> 8 & 0xFF, int & 0xFF)
        default:
            (a, r, g, b) = (255, 0, 0, 0)
        }
        self.init(
            .sRGB,
            red: Double(r) / 255,
            green: Double(g) / 255,
            blue: Double(b) / 255,
            opacity: Double(a) / 255
        )
    }
}

extension ShapeStyle where Self == Color {
    static var brandGreen: Color { Constants.UI.brandGreen }
}
```

### 8. Basic ContentView.swift
```swift
import SwiftUI

struct ContentView: View {
    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()
            
            VStack {
                Text("Margot")
                    .font(.largeTitle)
                    .fontWeight(.bold)
                    .foregroundStyle(.brandGreen)
                
                Text("iOS App")
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
            }
        }
        .preferredColorScheme(.dark)
    }
}

#Preview {
    ContentView()
}
```

---

## Acceptance Criteria
- [ ] Project builds without errors on Xcode 16+
- [ ] App runs on iOS 17+ simulator
- [ ] App runs on physical iPhone via Tailscale network
- [ ] **ATS exception allows HTTP to Tailscale IP**
- [ ] MarkdownUI package resolves and compiles
- [ ] Folder structure matches spec
- [ ] Constants and Colors utilities compile
- [ ] Dark theme displays correctly (black background, green accent)

---

## Notes
- Tailscale must be installed on both Mac and iPhone for physical testing
- Backend must be running at the configured IP:8000
- ATS exception is required because Tailscale uses HTTP by default
- Base URL is configurable in Settings (iOS-007) to handle IP changes
