import Foundation

/// Handles notification reply actions and tap-to-navigate.
@MainActor
@Observable
final class NotificationReplyHandler {
    static let shared = NotificationReplyHandler()

    /// Set when a notification is tapped — observed by ConversationSidebar for navigation.
    var pendingNavigationConversationId: String?

    private var replyObserver: NSObjectProtocol?
    private var tapObserver: NSObjectProtocol?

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
            Task { @MainActor in
                self?.handleTap(
                    conversationId: conversationId,
                    notificationId: notificationId,
                    eventId: eventId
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
            let success = await sendReplyToBackend(
                text: replyText,
                conversationId: targetConversationId
            )

            if success {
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
        eventId: String?
    ) {

        // Clear badge
        NotificationManager.shared.clearBadge()

        // Mark as read via WebSocket (either ID suffices for backend)
        if (notificationId?.isEmpty == false) || eventId != nil {
            WebSocketManager.shared.sendRead(notificationId: notificationId ?? "", eventId: eventId)
        }

        // Navigate to conversation if we have an ID
        if let conversationId, !conversationId.isEmpty {
            pendingNavigationConversationId = conversationId
        }
    }

    // MARK: - Backend Communication

    private func sendReplyToBackend(text: String, conversationId: String) async -> Bool {
        let baseURLString = UserDefaults.standard.string(forKey: "serverBaseURL")
            ?? Constants.API.defaultBaseURL
        let userId = UserDefaults.standard.string(forKey: "userId")
            ?? AppSettings.primaryUserId

        guard let url = URL(string: baseURLString + Constants.API.chatEndpoint) else {
            return false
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
            let (_, response) = try await URLSession.shared.data(for: request)

            if let httpResponse = response as? HTTPURLResponse {
                return (200...299).contains(httpResponse.statusCode)
            }
            return false
        } catch {
            print("[REPLY] Failed to send reply: \(error)")
            return false
        }
    }
}
