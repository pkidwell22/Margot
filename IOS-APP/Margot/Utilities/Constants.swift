import SwiftUI

enum Constants {
    enum API {
        /// Default Tailscale IP - can be changed in Settings
        ///
        /// Security Note: HTTP is used for Tailscale connections because:
        /// - Tailscale provides WireGuard-based encryption at the network layer
        /// - All traffic between devices is encrypted with Curve25519, ChaCha20, and Poly1305
        /// - This is equivalent to or better than TLS encryption
        /// - Using HTTPS would add redundant encryption overhead
        ///
        /// ATS exceptions are configured in Info.plist for:
        /// - 100.109.119.79 (Tailscale backend)
        /// - localhost (simulator testing)
        static let defaultBaseURL = "http://100.109.119.79:8000"
        static let chatEndpoint = "/api/chat/completions"
        static let conversationsEndpoint = "/api/conversations"
        static let filesEndpoint = "/api/files"
        static let filesUploadEndpoint = "/api/files/upload"
        static let healthEndpoint = "/api/health"
        static let deviceRegisterEndpoint = "/api/devices/register"
        static let apnsTokenEndpoint = "/api/devices/apns-token"
        static let scheduledTasksEndpoint = "/api/scheduled-tasks"
    }

    enum UI {
        // Brand colors
        static let brandGreen = Color(hex: "22c55e")

        // Background colors
        static let backgroundMain = Color(hex: "1a1a1a")
        static let backgroundSidebar = Color(hex: "171717")

        // Text opacity levels
        static let textPrimary: Double = 0.9
        static let textSecondary: Double = 0.7
        static let textTertiary: Double = 0.5
        static let textMuted: Double = 0.5
        static let textFaint: Double = 0.4

        // Border opacity levels
        static let borderSubtle: Double = 0.08
        static let borderDefault: Double = 0.1
        static let borderProminent: Double = 0.15

        // Input bar
        static let inputBackground = Color(hex: "1e1e1e")
        static let inputBackgroundOpacity: Double = 0.72
        static let inputCornerRadius: CGFloat = 12

        // Glass effect
        static let glassBackground = Color(red: 40/255, green: 40/255, blue: 40/255).opacity(0.3)
        static let glassBorderOpacity: Double = 0.2

        // Layout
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

    enum Attachments {
        static let maxTotalAttachments = 10
        static let maxFileSizeBytes = 10_485_760  // 10 MB (matches backend)
        static let maxImageDimension: CGFloat = 2048
        static let jpegCompressionQuality: CGFloat = 0.8
    }
}
