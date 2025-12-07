import Foundation
import UserNotifications

/// Manages push notification registration and handling
class PushManager: NSObject, ObservableObject {
    static let shared = PushManager()

    @Published var isRegistered = false
    @Published var deviceToken: String?

    private override init() {
        super.init()
    }

    /// Request notification permissions
    func requestPermission() async -> Bool {
        do {
            let granted = try await UNUserNotificationCenter.current()
                .requestAuthorization(options: [.alert, .badge, .sound])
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

        // TODO: Send to backend in IOS-005
        print("Device token: \(tokenString)")
    }
}
