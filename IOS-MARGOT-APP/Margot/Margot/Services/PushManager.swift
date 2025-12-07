import Foundation
import UserNotifications
import UIKit
import Observation

/// Manages push notification registration and handling
@Observable
@MainActor
class PushManager: NSObject, UNUserNotificationCenterDelegate {
    static let shared = PushManager()

    var isRegistered = false
    var deviceToken: String?
    var lastNotification: NotificationPayload?

    private override init() {
        super.init()
        UNUserNotificationCenter.current().delegate = self
    }

    /// Request notification permissions and register for remote notifications
    func requestPermission() async -> Bool {
        do {
            let granted = try await UNUserNotificationCenter.current()
                .requestAuthorization(options: [.alert, .badge, .sound])

            if granted {
                await MainActor.run {
                    UIApplication.shared.registerForRemoteNotifications()
                }
            }

            return granted
        } catch {
            print("Push permission error: \(error)")
            return false
        }
    }

    /// Register device token with backend
    func registerToken(_ token: Data) async {
        let tokenString = token.map { String(format: "%02.2hhx", $0) }.joined()
        deviceToken = tokenString
        isRegistered = true

        print("Device token: \(tokenString)")

        // Send to backend
        await sendTokenToBackend(tokenString)
    }

    /// Send device token to backend for push notifications
    private func sendTokenToBackend(_ token: String) async {
        guard let url = URL(string: "\(Constants.baseURL)/api/devices/register") else {
            print("Invalid device registration URL")
            return
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")

        let payload = DeviceRegistration(
            deviceToken: token,
            userId: Constants.defaultUserId,
            platform: "ios",
            appVersion: Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "1.0"
        )

        do {
            request.httpBody = try JSONEncoder().encode(payload)
            let (_, response) = try await URLSession.shared.data(for: request)

            if let httpResponse = response as? HTTPURLResponse {
                if httpResponse.statusCode == 200 || httpResponse.statusCode == 201 {
                    print("Device token registered with backend")
                } else {
                    print("Device registration failed: \(httpResponse.statusCode)")
                }
            }
        } catch {
            print("Device registration error: \(error)")
        }
    }

    /// Handle registration failure
    func handleRegistrationError(_ error: Error) {
        print("Push registration failed: \(error.localizedDescription)")
        isRegistered = false
    }

    // MARK: - UNUserNotificationCenterDelegate

    /// Handle notification when app is in foreground
    nonisolated func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        willPresent notification: UNNotification,
        withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
    ) {
        // Show notification even when app is in foreground
        completionHandler([.banner, .sound, .badge])
    }

    /// Handle notification tap
    nonisolated func userNotificationCenter(
        _ center: UNUserNotificationCenter,
        didReceive response: UNNotificationResponse,
        withCompletionHandler completionHandler: @escaping () -> Void
    ) {
        let userInfo = response.notification.request.content.userInfo

        Task { @MainActor in
            self.handleNotificationPayload(userInfo)
        }

        completionHandler()
    }

    /// Process notification payload
    private func handleNotificationPayload(_ userInfo: [AnyHashable: Any]) {
        // Extract notification data
        if let conversationId = userInfo["conversation_id"] as? String {
            lastNotification = NotificationPayload(
                type: userInfo["type"] as? String ?? "message",
                conversationId: conversationId,
                title: userInfo["title"] as? String,
                body: userInfo["body"] as? String
            )
        }
    }
}

// MARK: - Models

struct DeviceRegistration: Codable {
    let deviceToken: String
    let userId: String
    let platform: String
    let appVersion: String

    enum CodingKeys: String, CodingKey {
        case deviceToken = "device_token"
        case userId = "user_id"
        case platform
        case appVersion = "app_version"
    }
}

struct NotificationPayload {
    let type: String
    let conversationId: String
    let title: String?
    let body: String?
}
