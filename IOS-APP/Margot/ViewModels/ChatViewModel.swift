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

    /// Pagination state for older messages
    private(set) var hasMoreMessages = false
    private(set) var isLoadingOlderMessages = false
    private(set) var nextMessageCursor: String?
    private(set) var scrollAnchorAfterPrepend: String?

    /// Whether we're uploading files
    private(set) var isUploading = false

    /// Last usage stats from completed response (for debug display)
    private(set) var lastUsageStats: UsageStats?

    /// Number of files currently uploading (for progress)
    private(set) var uploadProgress: (current: Int, total: Int)?

    /// Error message to display (auto-clears)
    private(set) var errorMessage: String?

    /// Skills queued for the next message
    var queuedSkills: [SkillSummary] = []

    /// Conversation-scoped internet provider (e.g. "brave", "firecrawl")
    var internetProvider: String = "brave"

    // MARK: - Dependencies

    private let apiClient = APIClient.shared
    private var streamTask: Task<Void, Never>?

    // MARK: - Background Task Protection

    /// Background task identifier for protecting initial stream request
    private var backgroundTaskID: UIBackgroundTaskIdentifier = .invalid

    // MARK: - Watchdog Timer

    private var watchdogTask: Task<Void, Never>?
    private var lastEventAt: Date = Date()
    private let watchdogTimeout: TimeInterval = 30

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
        isLoadingHistory = false
        queuedSkills = []
        internetProvider = settings?.defaultInternetProvider ?? "brave"
        hasMoreMessages = false
        isLoadingOlderMessages = false
        nextMessageCursor = nil
        scrollAnchorAfterPrepend = nil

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
        queuedSkills = []
        streamingState = nil
        hasMoreMessages = false
        isLoadingOlderMessages = false
        nextMessageCursor = nil
        scrollAnchorAfterPrepend = nil

        // Restore conversation-scoped provider from saved metadata
        if let savedProvider = conversation.metadata?.internetProvider,
           savedProvider == "brave" || savedProvider == "firecrawl" {
            internetProvider = savedProvider
        } else {
            internetProvider = settings?.defaultInternetProvider ?? "brave"
        }

        do {
            let response = try await apiClient.getConversationMessages(
                conversationId: conversation.id,
                userId: settings?.userId ?? "default"
            )

            messages = response.messages
            hasMoreMessages = response.hasMore
            nextMessageCursor = response.nextCursor
            prefetchMediaAssets(for: response.messages)

        } catch {
            errorMessage = "Failed to load conversation: \(error.localizedDescription)"
            // Reset state on failure
            conversationId = nil
            conversationTitle = nil
        }

        isLoadingHistory = false
    }

    /// Load older messages (pagination)
    func loadOlderMessages() async {
        guard let conversationId,
              hasMoreMessages,
              !isLoadingOlderMessages,
              let cursor = nextMessageCursor else { return }

        let anchorId = messages.first?.id

        isLoadingOlderMessages = true

        do {
            let response = try await apiClient.getConversationMessages(
                conversationId: conversationId,
                userId: settings?.userId ?? "default",
                limit: 50,
                before: cursor
            )

            messages = response.messages + messages
            hasMoreMessages = response.hasMore
            nextMessageCursor = response.nextCursor
            scrollAnchorAfterPrepend = anchorId
            prefetchMediaAssets(for: response.messages)
        } catch {
            errorMessage = "Failed to load older messages: \(error.localizedDescription)"
        }

        isLoadingOlderMessages = false
    }

    /// Clear scroll anchor after ChatView has scrolled to it
    func clearScrollAnchor() {
        scrollAnchorAfterPrepend = nil
    }

    /// Send a message with optional attachments and stream the response.
    /// Returns true if the send was accepted, false if rejected by guards.
    @discardableResult
    func sendMessage(_ content: String, attachments: [PendingAttachment] = [], manualSkillNames: [String] = []) -> Bool {
        let trimmed = content.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty || !attachments.isEmpty else { return false }
        guard !isStreaming && !isUploading else { return false }

        // Rate limiting
        if let lastSend = lastSendTime,
           Date().timeIntervalSince(lastSend) < minSendInterval {
            return false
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
            await performSendMessage(trimmed, attachments: attachments, manualSkillNames: manualSkillNames)
        }

        return true
    }

    /// Cancel the current streaming response (user-initiated)
    func cancelStream() {
        stopWatchdog()
        streamTask?.cancel()
        streamTask = nil
        apiClient.cancelStream()

        // End background task if active
        endBackgroundTaskIfNeeded()

        // If we were streaming, mark as interrupted and finalize
        if var state = streamingState, !state.isComplete {
            state.interrupt()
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

    // MARK: - Queued Skills

    /// Toggle a skill in the queue: adds if not present, removes if already queued
    func queueSkill(_ skill: SkillSummary) {
        if let index = queuedSkills.firstIndex(where: { $0.name == skill.name }) {
            queuedSkills.remove(at: index)
        } else {
            queuedSkills.append(skill)
        }
    }

    /// Idempotent: adds the skill if not already queued, no-op otherwise.
    func ensureSkillQueued(_ skill: SkillSummary) {
        guard !queuedSkills.contains(where: { $0.name == skill.name }) else { return }
        queuedSkills.append(skill)
    }

    /// Remove a specific skill from the queue by name
    func removeQueuedSkill(name: String) {
        queuedSkills.removeAll { $0.name == name }
    }

    /// Clear all queued skills
    func clearQueuedSkills() {
        queuedSkills = []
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

    // MARK: - Watchdog

    private func startWatchdog() {
        lastEventAt = Date()
        watchdogTask = Task { [weak self] in
            while !Task.isCancelled {
                try? await Task.sleep(for: .seconds(10))
                guard !Task.isCancelled, let self = self else { return }
                if Date().timeIntervalSince(self.lastEventAt) > self.watchdogTimeout {
                    self.handleStreamStall()
                    return
                }
            }
        }
    }

    private func resetWatchdog() {
        lastEventAt = Date()
    }

    private func stopWatchdog() {
        watchdogTask?.cancel()
        watchdogTask = nil
    }

    /// Handle a stalled stream (no events received within watchdog timeout)
    private func handleStreamStall() {
        streamingState?.fail(with: "The response stalled before it finished. Please retry.")
        streamingState?.interrupt()
        errorMessage = "The response stalled before it finished. Please retry."

        streamTask?.cancel()
        streamTask = nil
        apiClient.cancelStream()
        stopWatchdog()
        endBackgroundTaskIfNeeded()

        if let state = streamingState {
            finalizeStreamingMessage(state)
        }
        streamingState = nil
    }

    private func performSendMessage(_ content: String, attachments: [PendingAttachment], manualSkillNames: [String] = []) async {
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

        // Bail if cancelled (e.g. user tapped New Chat before we got here)
        guard !Task.isCancelled else {
            streamingState = nil
            endBackgroundTaskIfNeeded()
            return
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

        // Derive reasoning settings from reasoning level
        let level = settings?.selectedReasoningLevel ?? "none"
        let derivedEnableReasoning: Bool
        let derivedReasoningLevel: String?

        switch level {
        case "none":
            derivedEnableReasoning = false
            derivedReasoningLevel = nil
        case "default":
            derivedEnableReasoning = true
            derivedReasoningLevel = nil
        default:
            derivedEnableReasoning = true
            derivedReasoningLevel = level
        }

        let provider = internetProvider.isEmpty ? nil : internetProvider
        let request = ChatRequest(
            messages: chatMessages,
            model: settings?.selectedCoordinatorModel.isEmpty == false
                ? settings?.selectedCoordinatorModel : nil,
            temperature: settings?.temperature ?? 0.3,
            maxTokens: settings?.maxTokens ?? 4096,
            userId: userId,
            conversationId: conversationId,
            enableMemory: settings?.enableMemory ?? true,
            enableReasoning: derivedEnableReasoning,
            reasoningLevel: derivedReasoningLevel,
            useLightResearch: settings?.useLightResearch ?? false,
            useDeepResearchV2: settings?.useDeepResearch ?? false,
            useNanoBanana: settings?.useNanoBanana ?? false,
            useVeo: settings?.useVeo ?? false,
            useBrowserControl: settings?.useBrowserControl ?? false,
            manualSkillNames: manualSkillNames.isEmpty ? nil : manualSkillNames,
            internetProvider: provider
        )

        await streamResponse(request: request)
    }

    private func streamResponse(request: ChatRequest) async {
        let stream = apiClient.streamChat(request: request)
        startWatchdog()

        do {
            for try await event in stream {
                // Check for cancellation
                if Task.isCancelled { break }

                handleSSEEvent(event)
            }
        } catch {
            if !Task.isCancelled {
                // Handle unsupported coordinator model — parse error code specifically (Phase 3)
                if case SSEError.httpErrorWithBody(400, let body) = error,
                   Self.isUnsupportedModelError(body) {
                    settings?.selectedCoordinatorModel = ""
                    streamingState?.fail(with: "Selected model is no longer available. Reset to default.")
                    errorMessage = "Selected model is no longer available. Reset to default."
                } else {
                    streamingState?.fail(with: error.localizedDescription)
                    errorMessage = error.localizedDescription
                }
            }
        }

        stopWatchdog()

        // Ensure background task is ended when streaming completes
        endBackgroundTaskIfNeeded()

        // Don't finalize if cancelled — newConversation() already cleaned up
        guard !Task.isCancelled else { return }

        // Finalize the streaming message
        if let state = streamingState {
            finalizeStreamingMessage(state)
        }

        streamingState = nil
    }

    /// Check if a 400 response body contains the unsupported_coordinator_model error code.
    private static func isUnsupportedModelError(_ body: String) -> Bool {
        guard let data = body.data(using: .utf8),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let error = json["error"] as? [String: Any],
              let code = error["code"] as? String else {
            return false
        }
        return code == "unsupported_coordinator_model"
    }

    private func makeOptimisticStreamingState(hasAttachments: Bool) -> StreamingState {
        var state = StreamingState()

        if isUploading || hasAttachments {
            state.setLocalPending(detail: "Preparing attachments...")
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
        // Reset watchdog on every event
        resetWatchdog()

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

        case .done(let usage, let reason, let model):
            if let usage = usage {
                Logger.chat.info("Usage stats: prompt=\(usage.promptTokens ?? 0), completion=\(usage.completionTokens ?? 0)")
            }
            lastUsageStats = usage
            streamingState?.complete(with: usage, reason: reason, model: model)

            // Interpret the reason: completed or nil = success, anything else = abnormal
            if let reason = reason, reason != "completed" {
                streamingState?.interrupt()
                errorMessage = "Response ended unexpectedly (\(reason))"
            }

        case .error(let message):
            Haptics.error()
            streamingState?.fail(with: message)
            if let state = streamingState,
               !state.content.isEmpty || !state.images.isEmpty || !state.searchImages.isEmpty || state.video != nil {
                streamingState?.interrupt()
            }
            errorMessage = message

        case .heartbeat:
            break // Watchdog already reset above

        case .keepalive:
            break // Filtered by SSEClient, shouldn't reach here

        case .trace(let payload):
            switch payload {
            case .toolStart(let p): streamingState?.handleToolStart(p)
            case .toolComplete(let p): streamingState?.handleToolComplete(p)
            case .toolError(let p): streamingState?.handleToolError(p)
            case .stepComplete: streamingState?.handleStepComplete()
            case .reasoning(let p): streamingState?.handleReasoning(p)
            case .providerReasoning(let p): streamingState?.handleProviderReasoning(p)
            case .stepStart(let step): streamingState?.handleStepStart(step)
            case .unhandled: break
            }

        case .ignored:
            break // Filtered by SSEClient, shouldn't reach here

        case .unknown(let type, _):
            Logger.chat.warning("Unknown SSE event type: \(type)")
        }
    }

    private func finalizeStreamingMessage(_ state: StreamingState) {
        // Don't create empty messages — use fullContent to capture pre-trace + post-trace text
        let finalContent = state.fullContent
        guard !finalContent.isEmpty || !state.images.isEmpty || !state.searchImages.isEmpty || state.video != nil else {
            return
        }

        // Build metadata
        let hasMedia = !state.images.isEmpty || !state.searchImages.isEmpty || state.video != nil
        let hasInterruption = state.isInterrupted
        let hasTrace = !state.toolCalls.isEmpty || !state.reasoningSegments.isEmpty

        // Derive interruption reason from stream state:
        // - abnormal done.reason → use the backend's reason
        // - stall/local failure → "stream_timeout"
        // - user cancel → "client_cancelled"
        var interruptionReason: String? = nil
        if hasInterruption {
            if let doneReason = state.doneReason, doneReason != "completed" {
                interruptionReason = doneReason
            } else if state.error != nil {
                interruptionReason = "stream_timeout"
            } else {
                interruptionReason = "client_cancelled"
            }
        }

        // Build client-side trace from streaming tool calls + reasoning
        let clientTrace: MessageTrace? = hasTrace
            ? buildClientTrace(from: state.toolCalls, reasoning: state.reasoningSegments)
            : nil

        var metadata: MessageMetadata? = nil
        let hasModel = state.modelId != nil
        if hasMedia || hasInterruption || hasTrace || hasModel {
            metadata = MessageMetadata(
                images: state.images.isEmpty ? nil : state.images,
                searchImages: state.searchImages.isEmpty ? nil : state.searchImages,
                video: state.video,
                files: nil,
                streamInterrupted: hasInterruption ? true : nil,
                streamInterruptionReason: interruptionReason,
                trace: clientTrace,
                model: state.modelId
            )
        }

        let assistantMessage = Message(
            id: UUID().uuidString,
            role: .assistant,
            content: finalContent,
            createdAt: Date(),
            metadata: metadata
        )

        messages.append(assistantMessage)
        prefetchMediaAssets(for: [assistantMessage])

        // Haptic feedback on successful completion
        if state.error == nil && !state.isInterrupted {
            Haptics.success()
        }
    }

    private func buildClientTrace(from toolCalls: [LiveToolCall], reasoning: [ReasoningSegment]) -> MessageTrace {
        // Collect all step numbers from both tool calls and reasoning
        var stepNumbers = Set<Int>()
        for call in toolCalls { stepNumbers.insert(call.step) }
        for seg in reasoning { stepNumbers.insert(seg.step) }

        let sortedSteps = stepNumbers.sorted()

        let steps: [TraceStep] = sortedSteps.map { stepNum in
            let stepTools = toolCalls.filter { $0.step == stepNum }
            let persisted = stepTools.map { call -> PersistedToolCall in
                let inputFullWrapped: [String: AnyCodableValue]? = call.inputFull.isEmpty
                    ? nil
                    : call.inputFull.mapValues { .string($0) }
                return PersistedToolCall(
                    callId: call.id, toolName: call.toolName,
                    displayName: call.displayName, category: call.category,
                    status: call.status.rawValue, inputSummary: call.inputSummary,
                    inputFull: inputFullWrapped,
                    outputSummary: call.outputSummary, outputType: nil,
                    durationMs: call.durationMs, error: call.error, errorType: call.errorType
                )
            }

            let seg = reasoning.first(where: { $0.step == stepNum })
            let reasoningText = seg?.text
            let reasoningIsPartial = seg?.isPartial

            // Persist provider reasoning if it passed meaningful threshold
            let providerText: String? = seg?.providerUnlocked == true && !(seg?.providerText.isEmpty ?? true)
                ? seg?.providerText : nil
            let hasOpaque: Bool? = seg?.hasOpaque == true ? true : nil

            return TraceStep(
                step: stepNum,
                toolCalls: persisted.isEmpty ? nil : persisted,
                status: "complete",
                reasoning: reasoningText,
                reasoningPartial: reasoningIsPartial,
                providerReasoningText: providerText,
                hasOpaqueReasoning: hasOpaque
            )
        }

        return MessageTrace(
            traceId: nil,
            steps: steps.isEmpty ? nil : steps,
            status: "complete"
        )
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
