import Foundation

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

    /// LOBSTER-13: Pending seed message for tap-to-conversation (watch alerts).
    private var pendingSeedMessage: String?

    private var replyObserver: NSObjectProtocol?
    private var tapObserver: NSObjectProtocol?

    private struct BackendReplyResult {
        let success: Bool
        let conversationId: String?
    }

    private init() {}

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
            Task { @MainActor in
                self?.handleTap(
                    conversationId: conversationId,
                    notificationId: notificationId,
                    eventId: eventId,
                    seedMessage: seedMessage,
                    notificationType: notificationType,
                    taskId: taskId
                )
            }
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
        taskId: String? = nil
    ) {

        // Clear badge
        NotificationManager.shared.clearBadge()

        // Mark as read via WebSocket (either ID suffices for backend)
        if (notificationId?.isEmpty == false) || eventId != nil {
            WebSocketManager.shared.sendRead(notificationId: notificationId ?? "", eventId: eventId)
        }

        // Route task notifications to scheduled tasks view
        if let notificationType,
           (notificationType == "task_failure" || notificationType == "task_success") {
            pendingNavigationDestination = .scheduledTasks(taskId: taskId)
            return
        }

        // LOBSTER-13: If seed_message present and no conversation_id, create a new conversation
        if let seedMessage, !seedMessage.isEmpty,
           (conversationId == nil || conversationId?.isEmpty == true) {
            let provisionalConversationId = UUID().uuidString
            pendingSeedMessage = seedMessage
            Task {
                let result = await sendSeedToBackend(
                    text: seedMessage,
                    conversationId: provisionalConversationId
                )

                guard result.success else { return }

                let resolvedConversationId = result.conversationId ?? provisionalConversationId
                pendingSeedMessage = nil
                if !resolvedConversationId.isEmpty {
                    pendingNavigationConversationId = resolvedConversationId
                }
            }
            return
        }

        // Navigate to conversation if we have an ID
        if let conversationId, !conversationId.isEmpty {
            pendingNavigationConversationId = conversationId
        }
    }

    /// LOBSTER-13: Send a seed message to the backend to start a new conversation.
    private func sendSeedToBackend(text: String, conversationId: String) async -> BackendReplyResult {
        // Reuse the same pattern as sendReplyToBackend
        return await sendReplyToBackend(text: text, conversationId: conversationId)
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
