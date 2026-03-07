import Foundation
import SwiftUI
import UIKit
import os

@MainActor
@Observable
final class ChatViewModel {
    // MARK: - Published State

    /// All messages in the current conversation
    private(set) var messages: [Message] = []

    /// Current streaming state (nil when not streaming)
    private(set) var streamingState: StreamingState?

    /// Current conversation ID
    private(set) var conversationId: String?

    /// Current conversation title
    private(set) var conversationTitle: String?

    /// Whether we're currently streaming a response
    var isStreaming: Bool { streamingState != nil && !streamingState!.isComplete }

    /// Whether we're loading conversation history
    private(set) var isLoadingHistory = false

    /// Whether we're uploading files
    private(set) var isUploading = false

    /// Last usage stats from completed response (for debug display)
    private(set) var lastUsageStats: UsageStats?

    /// Number of files currently uploading (for progress)
    private(set) var uploadProgress: (current: Int, total: Int)?

    /// Error message to display (auto-clears)
    private(set) var errorMessage: String?

    // MARK: - Dependencies

    private let apiClient = APIClient.shared
    private var streamTask: Task<Void, Never>?

    // MARK: - Background Task Protection

    /// Background task identifier for protecting initial stream request
    private var backgroundTaskID: UIBackgroundTaskIdentifier = .invalid

    // MARK: - Settings Reference (read dynamically on each send)

    private weak var settings: AppSettings?

    // MARK: - Rate Limiting

    private var lastSendTime: Date?
    private let minSendInterval: TimeInterval = 0.5

    // MARK: - Initialization

    init() {}

    /// Bind settings for dynamic reading (call from app setup)
    func bind(settings: AppSettings) {
        self.settings = settings
    }

    // MARK: - Public Methods

    /// Start a new conversation
    func newConversation() {
        cancelStream()
        messages = []
        conversationId = nil
        conversationTitle = nil
        streamingState = nil
        errorMessage = nil
        isUploading = false
        uploadProgress = nil

        // Clear video cache when starting new conversation
        VideoCacheManager.shared.clearCache()
    }

    /// Load an existing conversation
    func loadConversation(_ conversation: Conversation) async {
        // Cancel any existing stream first
        cancelStream()

        // Clear video cache when switching conversations
        VideoCacheManager.shared.clearCache()

        isLoadingHistory = true
        errorMessage = nil

        // Clear current state before loading
        messages = []
        conversationId = conversation.id
        conversationTitle = conversation.title
        streamingState = nil

        do {
            let loadedMessages = try await apiClient.getConversationMessages(
                conversationId: conversation.id,
                userId: settings?.userId ?? "default"
            )

            messages = loadedMessages
            prefetchMediaAssets(for: loadedMessages)

        } catch {
            errorMessage = "Failed to load conversation: \(error.localizedDescription)"
            // Reset state on failure
            conversationId = nil
            conversationTitle = nil
        }

        isLoadingHistory = false
    }

    /// Send a message with optional attachments and stream the response
    func sendMessage(_ content: String, attachments: [PendingAttachment] = []) {
        let trimmed = content.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty || !attachments.isEmpty else { return }
        guard !isStreaming && !isUploading else { return }

        // Rate limiting
        if let lastSend = lastSendTime,
           Date().timeIntervalSince(lastSend) < minSendInterval {
            return
        }
        lastSendTime = Date()

        // Create conversation ID if new
        if conversationId == nil {
            conversationId = UUID().uuidString
        }

        streamingState = makeOptimisticStreamingState(hasAttachments: !attachments.isEmpty)
        errorMessage = nil

        // Start the send task
        streamTask = Task {
            await performSendMessage(trimmed, attachments: attachments)
        }
    }

    /// Cancel the current streaming response
    func cancelStream() {
        streamTask?.cancel()
        streamTask = nil
        apiClient.cancelStream()

        // End background task if active
        endBackgroundTaskIfNeeded()

        // If we were streaming, finalize the partial message
        if var state = streamingState, !state.isComplete {
            state.complete()
            finalizeStreamingMessage(state)
        }

        streamingState = nil
        isUploading = false
        uploadProgress = nil
    }

    /// Check if the stream is still initializing (backend hasn't acknowledged yet)
    /// Used by MargotApp to decide whether to cancel on background
    var isStreamInitializing: Bool {
        streamingState?.isInitializing ?? false
    }

    /// Clear error message
    func clearError() {
        errorMessage = nil
    }

    /// Update title (called when sidebar refreshes)
    func updateTitle(_ newTitle: String) {
        conversationTitle = newTitle
    }

    // MARK: - Private Methods

    /// End the background task if one is active
    private func endBackgroundTaskIfNeeded() {
        guard backgroundTaskID != .invalid else { return }
        UIApplication.shared.endBackgroundTask(backgroundTaskID)
        backgroundTaskID = .invalid
    }

    private func performSendMessage(_ content: String, attachments: [PendingAttachment]) async {
        // Begin background task to protect the initial request until backend acknowledges
        // This prevents data loss when user backgrounds app immediately after sending
        backgroundTaskID = UIApplication.shared.beginBackgroundTask(withName: "MargotSendMessage") { [weak self] in
            // Expiration handler - called if we run out of background time
            Task { @MainActor in
                self?.cancelStream()
            }
        }

        var attachmentIds: [String] = []
        let userId = settings?.userId ?? "default"

        // Upload attachments first (if any)
        if !attachments.isEmpty {
            isUploading = true
            uploadProgress = (0, attachments.count)

            do {
                for (index, attachment) in attachments.enumerated() {
                    guard !Task.isCancelled else {
                        isUploading = false
                        uploadProgress = nil
                        streamingState = nil
                        endBackgroundTaskIfNeeded()
                        return
                    }

                    uploadProgress = (index, attachments.count)
                    let response = try await apiClient.uploadFile(attachment, userId: userId)
                    attachmentIds.append(response.id)
                }
                uploadProgress = (attachments.count, attachments.count)
            } catch is CancellationError {
                // Intentional cancellation - silent exit
                isUploading = false
                uploadProgress = nil
                streamingState = nil
                endBackgroundTaskIfNeeded()
                return
            } catch {
                // Actual error - show message
                isUploading = false
                uploadProgress = nil
                streamingState = nil
                errorMessage = "Upload failed: \(error.localizedDescription)"
                endBackgroundTaskIfNeeded()
                Haptics.error()
                return
            }

            isUploading = false
            uploadProgress = nil
        }

        // Add user message immediately (optimistic UI)
        // Include display-friendly content with attachment info if present
        var displayContent = content
        if !attachments.isEmpty && content.isEmpty {
            displayContent = "[Attached \(attachments.count) file\(attachments.count == 1 ? "" : "s")]"
        }

        let userMessage = Message(
            id: UUID().uuidString,
            role: .user,
            content: displayContent,
            createdAt: Date()
        )
        messages.append(userMessage)

        // Build request with CURRENT settings (read dynamically)
        // Only the last message gets attachment IDs
        var chatMessages: [ChatMessage] = []
        for (index, msg) in messages.enumerated() {
            let isLastMessage = index == messages.count - 1
            let msgAttachmentIds = isLastMessage ? (attachmentIds.isEmpty ? nil : attachmentIds) : nil
            chatMessages.append(ChatMessage(
                role: msg.role.rawValue,
                content: msg.content,
                attachmentIds: msgAttachmentIds
            ))
        }

        let request = ChatRequest(
            messages: chatMessages,
            temperature: settings?.temperature ?? 0.3,
            maxTokens: settings?.maxTokens ?? 4096,
            userId: userId,
            conversationId: conversationId,
            enableMemory: settings?.enableMemory ?? true,
            enableReasoning: settings?.enableReasoning ?? false,
            useLightResearch: settings?.useLightResearch ?? false,
            useDeepResearchV2: settings?.useDeepResearch ?? false,
            useFreya: settings?.useFreya ?? false,
            useNanoBanana: settings?.useNanoBanana ?? false,
            useVeo: settings?.useVeo ?? false,
            useBrowserControl: settings?.useBrowserControl ?? false
        )

        await streamResponse(request: request)
    }

    private func streamResponse(request: ChatRequest) async {
        let stream = apiClient.streamChat(request: request)

        do {
            for try await event in stream {
                // Check for cancellation
                if Task.isCancelled { break }

                handleSSEEvent(event)
            }
        } catch {
            if !Task.isCancelled {
                streamingState?.fail(with: error.localizedDescription)
                errorMessage = error.localizedDescription
            }
        }

        // Ensure background task is ended when streaming completes
        endBackgroundTaskIfNeeded()

        // Finalize the streaming message
        if let state = streamingState {
            finalizeStreamingMessage(state)
        }

        streamingState = nil
    }

    private func makeOptimisticStreamingState(hasAttachments: Bool) -> StreamingState {
        var state = StreamingState()

        if isUploading || hasAttachments {
            state.setLocalPending(detail: "Preparing attachments...")
        } else if settings?.useFreya == true {
            state.setLocalPending(detail: "Starting Freya...")
        } else if settings?.useDeepResearch == true {
            state.setLocalPending(detail: "Starting deep research...")
        } else if settings?.useLightResearch == true {
            state.setLocalPending(detail: "Starting research...")
        } else if settings?.useNanoBanana == true {
            state.setLocalPending(detail: "Starting image generation...")
        } else if settings?.useVeo == true {
            state.setLocalPending(detail: "Starting video generation...")
        } else {
            state.currentStatus = ToolStatus(
                tool: "working",
                status: .running,
                detail: nil,
                timestamp: Date()
            )
        }

        return state
    }

    private func handleSSEEvent(_ event: SSEEvent) {
        // Keep background task active for the full stream lifecycle.
        // This allows in-flight requests to continue when the app moves to background,
        // until iOS background execution time expires or the stream completes.

        switch event {
        case .content(let text):
            streamingState?.appendContent(text)

        case .status(let status, let detail):
            streamingState?.setStatus(status, detail: detail)

        case .searchImages(let images):
            Logger.chat.debug("Received \(images.count) search images")
            streamingState?.addSearchImages(images)

        case .images(let images):
            streamingState?.addImages(images)

        case .video(let video):
            streamingState?.setVideo(video)

        case .titleUpdate(_, let title):
            conversationTitle = title
            // Post notification for sidebar to refresh
            NotificationCenter.default.post(
                name: .conversationTitleUpdated,
                object: nil,
                userInfo: ["conversationId": conversationId ?? "", "title": title]
            )

        case .done(let usage):
            if let usage = usage {
                Logger.chat.info("Usage stats: prompt=\(usage.promptTokens ?? 0), completion=\(usage.completionTokens ?? 0)")
            } else {
                Logger.chat.debug("Done event received with no usage stats")
            }
            lastUsageStats = usage
            streamingState?.complete(with: usage)

        case .error(let message):
            Haptics.error()
            streamingState?.fail(with: message)
            errorMessage = message

        case .keepalive:
            break // Handled by SSEClient, shouldn't reach here

        case .unknown(let type, _):
            Logger.chat.warning("Unknown SSE event type: \(type)")
        }
    }

    private func finalizeStreamingMessage(_ state: StreamingState) {
        // Don't create empty messages
        guard !state.content.isEmpty || !state.images.isEmpty || !state.searchImages.isEmpty || state.video != nil else {
            return
        }

        // Build metadata if we have attachments
        var metadata: MessageMetadata? = nil
        if !state.images.isEmpty || !state.searchImages.isEmpty || state.video != nil {
            metadata = MessageMetadata(
                images: state.images.isEmpty ? nil : state.images,
                searchImages: state.searchImages.isEmpty ? nil : state.searchImages,
                video: state.video,
                files: nil
            )
        }

        let assistantMessage = Message(
            id: UUID().uuidString,
            role: .assistant,
            content: state.content,
            createdAt: Date(),
            metadata: metadata
        )

        messages.append(assistantMessage)
        prefetchMediaAssets(for: [assistantMessage])

        // Haptic feedback on successful completion
        if state.error == nil {
            Haptics.success()
        }
    }

    private func prefetchMediaAssets(for messages: [Message]) {
        let urls = messages.flatMap { message in
            var collected: [String] = []

            if let images = message.metadata?.images {
                collected.append(contentsOf: images.map { $0.thumbnailUrl ?? $0.url })
            }

            if let searchImages = message.metadata?.searchImages {
                collected.append(contentsOf: searchImages.map { $0.thumbnailUrl ?? $0.url })
            }

            if let videoThumbnail = message.metadata?.video?.thumbnailUrl {
                collected.append(videoThumbnail)
            }

            return collected
        }

        guard !urls.isEmpty else { return }

        Task.detached(priority: .background) {
            await MediaPrefetcher.shared.prefetch(urlStrings: urls)
        }
    }
}

// MARK: - Notifications

extension Notification.Name {
    static let conversationTitleUpdated = Notification.Name("conversationTitleUpdated")
}

actor MediaPrefetcher {
    static let shared = MediaPrefetcher()

    private var prefetched = Set<String>()
    private var inFlight = Set<String>()

    private let maxConcurrentFetches = 4
    private let maxURLsPerPass = 24

    func prefetch(urlStrings: [String]) async {
        var urls: [URL] = []

        for raw in urlStrings {
            guard let url = URL(string: raw) else { continue }
            let key = url.absoluteString
            guard !prefetched.contains(key), !inFlight.contains(key) else { continue }

            inFlight.insert(key)
            urls.append(url)

            if urls.count >= maxURLsPerPass {
                break
            }
        }

        guard !urls.isEmpty else { return }

        var nextIndex = 0
        await withTaskGroup(of: URL?.self) { group in
            let initialCount = min(maxConcurrentFetches, urls.count)
            for _ in 0..<initialCount {
                let url = urls[nextIndex]
                nextIndex += 1
                group.addTask {
                    await Self.prefetchURL(url) ? url : nil
                }
            }

            while let completedURL = await group.next() {
                if let completedURL {
                    prefetched.insert(completedURL.absoluteString)
                }

                if nextIndex < urls.count {
                    let url = urls[nextIndex]
                    nextIndex += 1
                    group.addTask {
                        await Self.prefetchURL(url) ? url : nil
                    }
                }
            }
        }

        for url in urls {
            inFlight.remove(url.absoluteString)
        }
    }

    private static func prefetchURL(_ url: URL) async -> Bool {
        var request = URLRequest(url: url)
        request.timeoutInterval = 10
        request.cachePolicy = .returnCacheDataElseLoad

        do {
            let (_, response) = try await URLSession.shared.data(for: request)
            if let httpResponse = response as? HTTPURLResponse {
                return (200...299).contains(httpResponse.statusCode)
            }
            return true
        } catch {
            return false
        }
    }
}
