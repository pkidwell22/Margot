import UIKit
import UserNotifications
import BackgroundTasks

/// App delegate that handles notification delivery and user actions.
class NotificationDelegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {

    func application(
        _ application: UIApplication,
        didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
    ) -> Bool {
        UNUserNotificationCenter.current().delegate = self

        // Register background refresh task
        BGTaskScheduler.shared.register(
            forTaskWithIdentifier: "com.margot.notificationRefresh",
            using: nil
        ) { task in
            self.handleBackgroundRefresh(task as! BGAppRefreshTask)
        }

        return true
    }

    // MARK: - UNUserNotificationCenterDelegate

    /// Show notification banner even when app is in foreground.
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification
    ) async -> UNNotificationPresentationOptions {
        [.banner, .sound]
    }

    /// Handle notification actions: tap, reply, dismiss.
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse
    ) async {
        let userInfo = response.notification.request.content.userInfo
        let notificationId = userInfo["notification_id"] as? String
        let conversationId = userInfo["conversation_id"] as? String

        switch response.actionIdentifier {
        case NotificationManager.replyActionId:
            // Text input reply
            if let textResponse = response as? UNTextInputNotificationResponse {
                NotificationCenter.default.post(
                    name: .margotNotificationReply,
                    object: nil,
                    userInfo: [
                        "reply_text": textResponse.userText,
                        "notification_id": notificationId ?? "",
                        "conversation_id": conversationId ?? "",
                    ]
                )
            }

        case NotificationManager.dismissActionId:
            break // No action needed

        case UNNotificationDefaultActionIdentifier:
            // User tapped the notification
            NotificationCenter.default.post(
                name: .margotNotificationTapped,
                object: nil,
                userInfo: [
                    "notification_id": notificationId ?? "",
                    "conversation_id": conversationId ?? "",
                ]
            )

        default:
            break
        }
    }

    // MARK: - Background Refresh

    private func handleBackgroundRefresh(_ task: BGAppRefreshTask) {
        // Best-effort: try to reconnect WebSocket briefly
        task.expirationHandler = {
            task.setTaskCompleted(success: false)
        }

        Task { @MainActor in
            let ws = WebSocketManager.shared
            if !ws.isConnected {
                ws.connect()
                // Give it a few seconds to connect and flush
                try? await Task.sleep(for: .seconds(5))
            }
            task.setTaskCompleted(success: true)
        }
    }

    /// Schedule background refresh task (called when app enters background).
    static func scheduleBackgroundRefresh() {
        let request = BGAppRefreshTaskRequest(identifier: "com.margot.notificationRefresh")
        request.earliestBeginDate = Date(timeIntervalSinceNow: 15 * 60) // 15 minutes
        do {
            try BGTaskScheduler.shared.submit(request)
        } catch {
            print("[BG] Failed to schedule background refresh: \(error)")
        }
    }
}

// MARK: - Notification Names

extension Notification.Name {
    static let margotNotificationReply = Notification.Name("margotNotificationReply")
    static let margotNotificationTapped = Notification.Name("margotNotificationTapped")
}
