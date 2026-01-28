import SwiftUI

enum Constants {
    enum API {
        // Default Tailscale IP - can be changed in Settings
        static let defaultBaseURL = "http://100.109.119.79:8000"
        static let chatEndpoint = "/api/chat/completions"
        static let conversationsEndpoint = "/api/conversations"
        static let filesEndpoint = "/api/files"
        static let filesUploadEndpoint = "/api/files/upload"
        static let healthEndpoint = "/api/health"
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

    enum Attachments {
        static let maxTotalAttachments = 10
        static let maxFileSizeBytes = 10_485_760  // 10 MB (matches backend)
        static let maxImageDimension: CGFloat = 2048
        static let jpegCompressionQuality: CGFloat = 0.8
    }
}
