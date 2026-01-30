import Foundation
import os

extension Logger {
    private static let subsystem = Bundle.main.bundleIdentifier ?? "com.mountainmeadowsystems.margot"

    /// API and network operations
    static let api = Logger(subsystem: subsystem, category: "API")

    /// Server-Sent Events parsing and streaming
    static let sse = Logger(subsystem: subsystem, category: "SSE")

    /// Attachment processing (photos, files, compression)
    static let attachments = Logger(subsystem: subsystem, category: "Attachments")

    /// Chat and conversation management
    static let chat = Logger(subsystem: subsystem, category: "Chat")

    /// Media operations (video playback, thumbnails)
    static let media = Logger(subsystem: subsystem, category: "Media")
}
