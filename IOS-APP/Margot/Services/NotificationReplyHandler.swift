import Foundation
import os

/// Navigation destinations for notification taps.
enum NotificationNavigationDestination: Equatable {
    case conversation(id: String)
    case scheduledTasks(taskId: String?)
}

/// Handles notification reply actions and tap-to-navigate.
@MainActor
@Observable
final class NotificationReplyHandler {
    static let shared = NotificationReplyHandler()

    /// Set when a notification is tapped — observed by ConversationSidebar for navigation.
    var pendingNavigationConversationId: String?

    /// Set when a task notification is tapped — observed for scheduled tasks navigation.
    var pendingNavigationDestination: NotificationNavigationDestination?

    /// Set when a notification tap should auto-send a message in a new conversation.
    /// Observed by ConversationSidebar to trigger chatViewModel.sendMessage().
    var pendingAutoSendMessage: String?

    /// LOBSTER-13: Pending seed message for tap-to-conversation (watch alerts).
    private var pendingSeedMessage: String?

    /// Buffer for cold-launch tap — written synchronously from NotificationDelegate
    /// before the observer is registered. nonisolated(unsafe) because didReceive runs
    /// on the main thread but outside main-actor isolation; startListening() reads it
    /// on the main actor. Safe because both always execute on the main thread.
    nonisolated(unsafe) private static var pendingColdLaunchTap: [String: Any]?

    /// Dedupe: fingerprint of last-processed tap to prevent double navigation.
    private var lastProcessedTapKey: String?
    private var lastProcessedTapTime: Date?

    private var replyObserver: NSObjectProtocol?
    private var tapObserver: NSObjectProtocol?

    private struct BackendReplyResult {
        let success: Bool
        let conversationId: String?
    }

    private init() {}

    // MARK: - Cold Launch Buffer

    /// Called synchronously from NotificationDelegate to buffer a tap that arrives
    /// before startListening(). Must be nonisolated so it can be called directly
    /// from the non-isolated didReceive callback (which runs on the main thread).
    nonisolated static func bufferColdLaunchTap(_ info: [String: Any]) {
        pendingColdLaunchTap = info
        Logger.notifications.info("[TAP] Buffered cold-launch tap")
    }

    /// Build a stable fingerprint for deduplication.
    private func tapDedupeKey(
        eventId: String?,
        notificationId: String?,
        conversationId: String?,
        seedMessage: String?,
        notificationBody: String?
    ) -> String {
        if let eventId, !eventId.isEmpty { return "event:\(eventId)" }
        if let notificationId, !notificationId.isEmpty { return "notif:\(notificationId)" }
        if let conversationId, !conversationId.isEmpty { return "conv:\(conversationId)" }
        if let seedMessage, !seedMessage.isEmpty { return "seed:\(seedMessage)" }
        if let notificationBody, !notificationBody.isEmpty { return "body:\(notificationBody)" }
        return "unknown:\(UUID().uuidString)"
    }

    // MARK: - Lifecycle

    /// Start observing notification reply and tap events. Idempotent.
    func startListening() {
        guard replyObserver == nil, tapObserver == nil else { return }

        replyObserver = NotificationCenter.default.addObserver(
            forName: .margotNotificationReply,
            object: nil,
            queue: .main
        ) { [weak self] notification in
            let userInfo = notification.userInfo
            let replyText = userInfo?["reply_text"] as? String
            let notificationId = userInfo?["notification_id"] as? String
            let conversationId = userInfo?["conversation_id"] as? String
            let eventId = userInfo?["event_id"] as? String
            Task { @MainActor in
                self?.handleReply(
                    replyText: replyText,
                    notificationId: notificationId,
                    conversationId: conversationId,
                    eventId: eventId
                )
            }
        }

        tapObserver = NotificationCenter.default.addObserver(
            forName: .margotNotificationTapped,
            object: nil,
            queue: .main
        ) { [weak self] notification in
            let userInfo = notification.userInfo
            let conversationId = userInfo?["conversation_id"] as? String
            let notificationId = userInfo?["notification_id"] as? String
            let eventId = userInfo?["event_id"] as? String
            let seedMessage = userInfo?["seed_message"] as? String
            let notificationType = userInfo?["notification_type"] as? String
            let taskId = userInfo?["task_id"] as? String
            let notificationTitle = userInfo?["notification_title"] as? String
            let notificationBody = userInfo?["notification_body"] as? String
            Task { @MainActor in
                self?.handleTap(
                    conversationId: conversationId,
                    notificationId: notificationId,
                    eventId: eventId,
                    seedMessage: seedMessage,
                    notificationType: notificationType,
                    taskId: taskId,
                    notificationTitle: notificationTitle,
                    notificationBody: notificationBody
                )
            }
        }

        // Consume cold-launch buffer if a tap arrived before we started listening
        if let buffered = Self.pendingColdLaunchTap {
            Self.pendingColdLaunchTap = nil
            Logger.notifications.info("[TAP] Consuming cold-launch buffer")
            let conversationId = buffered["conversation_id"] as? String
            let notificationId = buffered["notification_id"] as? String
            let eventId = buffered["event_id"] as? String
            let seedMessage = buffered["seed_message"] as? String
            let notificationType = buffered["notification_type"] as? String
            let taskId = buffered["task_id"] as? String
            let notificationTitle = buffered["notification_title"] as? String
            let notificationBody = buffered["notification_body"] as? String
            handleTap(
                conversationId: conversationId,
                notificationId: notificationId,
                eventId: eventId,
                seedMessage: seedMessage,
                notificationType: notificationType,
                taskId: taskId,
                notificationTitle: notificationTitle,
                notificationBody: notificationBody
            )
        } else {
            Logger.notifications.debug("[TAP] No cold-launch buffer to consume")
        }
    }

    func stopListening() {
        if let replyObserver {
            NotificationCenter.default.removeObserver(replyObserver)
            self.replyObserver = nil
        }
        if let tapObserver {
            NotificationCenter.default.removeObserver(tapObserver)
            self.tapObserver = nil
        }
    }

    // MARK: - Handlers

    private func handleReply(
        replyText: String?,
        notificationId: String?,
        conversationId: String?,
        eventId: String?
    ) {
        guard let replyTextRaw = replyText
        else { return }

        let replyText = replyTextRaw.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !replyText.isEmpty else { return }

        let notificationId = notificationId ?? ""

        // Use existing conversation or generate new one
        let targetConversationId: String
        if let conversationId, !conversationId.isEmpty {
            targetConversationId = conversationId
        } else {
            targetConversationId = UUID().uuidString
        }

        Task {
            let result = await sendReplyToBackend(
                text: replyText,
                conversationId: targetConversationId
            )

            if result.success {
                NotificationManager.shared.showNotification(
                    id: UUID().uuidString,
                    title: "Reply Sent",
                    body: "Your reply has been sent to Margot.",
                    priority: "low"
                )
            } else {
                NotificationManager.shared.showNotification(
                    id: UUID().uuidString,
                    title: "Reply Failed",
                    body: "Could not send your reply. Try again from the app.",
                    priority: "high"
                )
            }

            // Mark the notification as read (either ID suffices for backend)
            if !notificationId.isEmpty || eventId != nil {
                WebSocketManager.shared.sendRead(notificationId: notificationId, eventId: eventId)
            }
        }
    }

    private func handleTap(
        conversationId: String?,
        notificationId: String?,
        eventId: String?,
        seedMessage: String? = nil,
        notificationType: String? = nil,
        taskId: String? = nil,
        notificationTitle: String? = nil,
        notificationBody: String? = nil
    ) {
        Logger.notifications.info("[TAP] handleTap called — convId=\(conversationId ?? "nil", privacy: .public), seed=\(seedMessage != nil), type=\(notificationType ?? "nil", privacy: .public), title=\(notificationTitle ?? "nil", privacy: .public), body=\(notificationBody?.prefix(40).description ?? "nil", privacy: .public)")

        // Dedupe guard — prevent double navigation from buffer + NotificationCenter post
        Self.pendingColdLaunchTap = nil
        let key = tapDedupeKey(
            eventId: eventId,
            notificationId: notificationId,
            conversationId: conversationId,
            seedMessage: seedMessage,
            notificationBody: notificationBody
        )
        if key == lastProcessedTapKey,
           let t = lastProcessedTapTime, Date().timeIntervalSince(t) < 2.0 {
            Logger.notifications.info("[TAP] Dedupe: skipping duplicate tap key=\(key, privacy: .public)")
            return
        }
        lastProcessedTapKey = key
        lastProcessedTapTime = Date()

        // Clear badge
        NotificationManager.shared.clearBadge()

        // Mark as read via WebSocket (either ID suffices for backend)
        if (notificationId?.isEmpty == false) || eventId != nil {
            WebSocketManager.shared.sendRead(notificationId: notificationId ?? "", eventId: eventId)
        }

        // Route task notifications to scheduled tasks view
        if let notificationType,
           (notificationType == "task_failure" || notificationType == "task_success") {
            Logger.notifications.info("[TAP] Routing to scheduled tasks view")
            pendingNavigationDestination = .scheduledTasks(taskId: taskId)
            return
        }

        // LOBSTER-13: If seed_message present and no conversation_id, create a new conversation
        if let seedMessage, !seedMessage.isEmpty,
           (conversationId == nil || conversationId?.isEmpty == true) {
            Logger.notifications.info("[TAP] Seed message path — auto-sending in new conversation")
            pendingAutoSendMessage = seedMessage
            return
        }

        // Navigate to conversation if we have an ID
        if let conversationId, !conversationId.isEmpty {
            Logger.notifications.info("[TAP] Navigating to existing conversation \(conversationId.prefix(8), privacy: .public)")
            pendingNavigationConversationId = conversationId
            return
        }

        // Fallback: use notification body as seed message to create a new conversation
        if let bodyText = notificationBody, !bodyText.isEmpty {
            let seed = notificationTitle.map { "\($0): \(bodyText)" } ?? bodyText
            Logger.notifications.info("[TAP] Body fallback — auto-sending: \(seed.prefix(40), privacy: .public)")
            pendingAutoSendMessage = seed
            return
        }

        Logger.notifications.warning("[TAP] No navigation target — nothing to do")
    }

    // MARK: - Backend Communication

    private func sendReplyToBackend(text: String, conversationId: String) async -> BackendReplyResult {
        let baseURLString = UserDefaults.standard.string(forKey: "serverBaseURL")
            ?? Constants.API.defaultBaseURL
        let userId = UserDefaults.standard.string(forKey: "userId")
            ?? AppSettings.primaryUserId

        guard let url = URL(string: baseURLString + Constants.API.chatEndpoint) else {
            return BackendReplyResult(success: false, conversationId: nil)
        }

        let chatRequest = ChatRequest(
            messages: [ChatMessage(role: "user", content: text)],
            stream: false,
            userId: userId,
            conversationId: conversationId
        )

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.timeoutInterval = 30

        do {
            request.httpBody = try JSONEncoder().encode(chatRequest)
            let (data, response) = try await URLSession.shared.data(for: request)

            if let httpResponse = response as? HTTPURLResponse {
                guard (200...299).contains(httpResponse.statusCode) else {
                    return BackendReplyResult(success: false, conversationId: nil)
                }

                var returnedConversationId: String?
                if let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
                   let conversationId = json["conversation_id"] as? String,
                   !conversationId.isEmpty {
                    returnedConversationId = conversationId
                }

                return BackendReplyResult(success: true, conversationId: returnedConversationId)
            }
            return BackendReplyResult(success: false, conversationId: nil)
        } catch {
            print("[REPLY] Failed to send reply: \(error)")
            return BackendReplyResult(success: false, conversationId: nil)
        }
    }
}
