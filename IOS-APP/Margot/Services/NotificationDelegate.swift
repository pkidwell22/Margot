import UIKit
import UserNotifications
import BackgroundTasks
import os

/// App delegate that handles notification delivery, user actions, and APNs registration.
class NotificationDelegate: NSObject, UIApplicationDelegate, UNUserNotificationCenterDelegate {
    private let apnsTokenCacheKey = "margotApnsTokenHex"
    private let apnsLastRegisteredAtKey = "margotApnsLastRegisteredAt"
    private let apnsRefreshInterval: TimeInterval = 24 * 60 * 60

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

    // MARK: - APNs Registration

    func application(
        _ application: UIApplication,
        didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data
    ) {
        let hex = deviceToken.map { String(format: "%02x", $0) }.joined()
        Logger.notifications.info("APNs device token received (\(hex.prefix(12))...)")
        Task {
            await registerPushTokenIfNeeded(tokenHex: hex)
        }
    }

    func application(
        _ application: UIApplication,
        didFailToRegisterForRemoteNotificationsWithError error: Error
    ) {
        Logger.notifications.error("APNs registration failed: \(error.localizedDescription)")
    }

    /// Handle incoming APNs push when app is running (foreground or background).
    /// System automatically presents the alert for background/terminated state —
    /// do NOT create a local notification here to avoid double-display.
    func application(
        _ application: UIApplication,
        didReceiveRemoteNotification userInfo: [AnyHashable: Any],
        fetchCompletionHandler completionHandler: @escaping (UIBackgroundFetchResult) -> Void
    ) {
        let eventId = userInfo["event_id"] as? String
        let notificationId = userInfo["notification_id"] as? String

        // Mark event as seen so the WS flush won't create a duplicate local notification
        if let eventId {
            Task { @MainActor in
                NotificationManager.shared.markEventSeen(eventId)
            }
        }

        // Send ack via WS if connected (best-effort).
        if eventId != nil || notificationId != nil {
            Task { @MainActor in
                WebSocketManager.shared.sendAck(
                    notificationId: notificationId ?? "",
                    eventId: eventId
                )
            }
        }
        completionHandler(.newData)
    }

    // MARK: - UNUserNotificationCenterDelegate

    /// Show notification banner even when app is in foreground.
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification,
        withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
    ) {
        // Mark event as seen to prevent duplicate from WS
        let userInfo = notification.request.content.userInfo
        if let eventId = userInfo["event_id"] as? String {
            Task { @MainActor in
                NotificationManager.shared.markEventSeen(eventId)
            }
        }
        completionHandler([.banner, .sound])
    }

    /// Handle notification actions: tap, reply, dismiss.
    func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse,
        withCompletionHandler completionHandler: @escaping () -> Void
    ) {
        defer { completionHandler() }

        let userInfo = response.notification.request.content.userInfo
        let notificationId = userInfo["notification_id"] as? String
        let conversationId = userInfo["conversation_id"] as? String
        let eventId = userInfo["event_id"] as? String
        let actionIdentifier = response.actionIdentifier
        let replyText = (response as? UNTextInputNotificationResponse)?.userText

        switch actionIdentifier {
        case NotificationManager.replyActionId:
            // Text input reply
            if let replyText {
                var info: [String: Any] = [
                    "reply_text": replyText,
                    "notification_id": notificationId ?? "",
                    "conversation_id": conversationId ?? "",
                ]
                if let eventId { info["event_id"] = eventId }
                DispatchQueue.main.async {
                    NotificationCenter.default.post(
                        name: .margotNotificationReply,
                        object: nil,
                        userInfo: info
                    )
                }
            }

        case NotificationManager.dismissActionId:
            break // No action needed

        case UNNotificationDefaultActionIdentifier:
            // User tapped the notification
            let content = response.notification.request.content
            let notificationTitle = content.title.isEmpty ? nil : content.title
            let notificationBody = content.body.isEmpty ? nil : content.body
            let seedMessage = userInfo["seed_message"] as? String
            let notificationType = userInfo["notification_type"] as? String
            let watchId = userInfo["watch_id"] as? String
            let taskId = userInfo["task_id"] as? String
            let taskName = userInfo["task_name"] as? String
            var info: [String: Any] = [
                "notification_id": notificationId ?? "",
                "conversation_id": conversationId ?? "",
            ]
            if let eventId { info["event_id"] = eventId }
            if let seedMessage { info["seed_message"] = seedMessage }
            if let notificationType { info["notification_type"] = notificationType }
            if let watchId { info["watch_id"] = watchId }
            if let taskId { info["task_id"] = taskId }
            if let taskName { info["task_name"] = taskName }
            if let notificationTitle { info["notification_title"] = notificationTitle }
            if let notificationBody { info["notification_body"] = notificationBody }

            // Buffer for cold launch — observer may not be registered yet.
            // Called synchronously (nonisolated) so the buffer is guaranteed to be
            // set before startListening() checks it.
            NotificationReplyHandler.bufferColdLaunchTap(info)

            DispatchQueue.main.async {
                NotificationCenter.default.post(
                    name: .margotNotificationTapped,
                    object: nil,
                    userInfo: info
                )
            }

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

    private func registerPushTokenIfNeeded(tokenHex: String) async {
        let cached = UserDefaults.standard.string(forKey: apnsTokenCacheKey)
        let lastRegistered = UserDefaults.standard.double(forKey: apnsLastRegisteredAtKey)
        let elapsed = Date().timeIntervalSince1970 - lastRegistered

        if cached == tokenHex && elapsed < apnsRefreshInterval {
            Logger.notifications.debug("APNs token unchanged and recently registered, skipping")
            return
        }

        let baseURLString = UserDefaults.standard.string(forKey: "serverBaseURL")
            ?? Constants.API.defaultBaseURL
        let userId = UserDefaults.standard.string(forKey: "userId")
            ?? AppSettings.primaryUserId

        guard
            let encodedUserId = userId.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed),
            let url = URL(string: "\(baseURLString)\(Constants.API.apnsTokenEndpoint)?user_id=\(encodedUserId)")
        else {
            Logger.notifications.error("Invalid APNs registration URL")
            return
        }

        let payload: [String: Any] = [
            "token": tokenHex,
            "platform": "ios",
            "bundle_id": Bundle.main.bundleIdentifier ?? "com.mountainmeadowsystems.margot",
            "apns_environment": {
                #if DEBUG
                return "sandbox"
                #else
                return "production"
                #endif
            }(),
            "app_version": {
                let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1.0"
                let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "1"
                return "\(version) (\(build))"
            }(),
            "os_version": UIDevice.current.systemVersion,
            "device_model": {
                var systemInfo = utsname()
                uname(&systemInfo)
                return withUnsafePointer(to: &systemInfo.machine) {
                    $0.withMemoryRebound(to: CChar.self, capacity: 1) {
                        String(validatingUTF8: $0) ?? "Unknown"
                    }
                }
            }(),
        ]

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(userId, forHTTPHeaderField: "X-User-Id")
        request.timeoutInterval = 15

        do {
            request.httpBody = try JSONSerialization.data(withJSONObject: payload)
            let (_, response) = try await URLSession.shared.data(for: request)
            let status = (response as? HTTPURLResponse)?.statusCode ?? -1

            if (200...299).contains(status) {
                UserDefaults.standard.set(tokenHex, forKey: apnsTokenCacheKey)
                UserDefaults.standard.set(Date().timeIntervalSince1970, forKey: apnsLastRegisteredAtKey)
                Logger.notifications.info("APNs token registered with backend")
            } else {
                Logger.notifications.error("APNs token registration failed with status \(status)")
            }
        } catch {
            Logger.notifications.error("APNs token registration error: \(error.localizedDescription)")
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
