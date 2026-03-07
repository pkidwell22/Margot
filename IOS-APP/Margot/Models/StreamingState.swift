import Foundation

/// Represents the current state of a streaming response
struct StreamingState: Equatable, Sendable {
    var content: String = ""
    var currentStatus: ToolStatus? = nil
    var images: [ImageAttachment] = []
    var searchImages: [SearchImage] = []
    var video: VideoAttachment? = nil
    var isComplete: Bool = false
    var error: String? = nil
    var usageStats: UsageStats? = nil

    /// True until first content or status event received from backend
    /// Used for background task protection - don't cancel stream during initialization
    var isInitializing: Bool = true

    mutating func setLocalPending(detail: String) {
        currentStatus = ToolStatus(
            tool: "starting",
            status: .starting,
            detail: detail,
            timestamp: Date()
        )
    }

    mutating func appendContent(_ text: String) {
        isInitializing = false  // Backend is responding
        if currentStatus?.status == .starting {
            currentStatus = ToolStatus(
                tool: "generating",
                status: .generating,
                detail: "Writing response...",
                timestamp: Date()
            )
        }
        content += text
    }

    mutating func setStatus(_ status: String, detail: String?) {
        isInitializing = false  // Backend acknowledged
        let statusType: ToolStatus.ToolStatusType
        switch status {
        case "searching": statusType = .searching
        case "processing": statusType = .processing
        case "thinking": statusType = .thinking
        case "generating": statusType = .generating
        case "starting": statusType = .starting
        default: statusType = .running
        }

        currentStatus = ToolStatus(
            tool: status,
            status: statusType,
            detail: detail,
            timestamp: Date()
        )
    }

    mutating func clearStatus() {
        currentStatus = nil
    }

    mutating func addImages(_ newImages: [ImageAttachment]) {
        images.append(contentsOf: newImages)
    }

    mutating func addSearchImages(_ newImages: [SearchImage]) {
        searchImages.append(contentsOf: newImages)
    }

    mutating func setVideo(_ newVideo: VideoAttachment) {
        video = newVideo
    }

    mutating func complete(with usage: UsageStats? = nil) {
        usageStats = usage
        isComplete = true
        currentStatus = nil
    }

    mutating func fail(with message: String) {
        error = message
        isComplete = true
        currentStatus = nil
    }
}
