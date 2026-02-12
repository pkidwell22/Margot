import Foundation
import UIKit
import os

/// Manages APNs device token registration with the Margot backend.
///
/// Caches the last-registered token hex and registration timestamp in UserDefaults.
/// Re-registers if the token changes or if more than `refreshInterval` has passed,
/// so that `last_seen_at` stays fresh on the backend.
@MainActor
final class PushTokenManager {
    static let shared = PushTokenManager()

    private let cachedTokenKey = "margotApnsTokenHex"
    private let lastRegisteredAtKey = "margotApnsLastRegisteredAt"
    private let refreshInterval: TimeInterval = 24 * 60 * 60 // 24 hours
    private let log = Logger.notifications

    private init() {}

    /// Register (or re-register) the APNs device token with the backend.
    /// Skips the API call only if the token is unchanged AND less than
    /// `refreshInterval` has elapsed since last successful registration.
    func register(tokenHex: String) async {
        let cached = UserDefaults.standard.string(forKey: cachedTokenKey)
        let lastRegistered = UserDefaults.standard.double(forKey: lastRegisteredAtKey)
        let elapsed = Date().timeIntervalSince1970 - lastRegistered

        if cached == tokenHex && elapsed < refreshInterval {
            log.debug("APNs token unchanged and recently registered, skipping")
            return
        }

        let baseURLString = UserDefaults.standard.string(forKey: "serverBaseURL")
            ?? Constants.API.defaultBaseURL
        let userId = UserDefaults.standard.string(forKey: "userId")
            ?? AppSettings.primaryUserId

        guard let url = URL(string: "\(baseURLString)\(Constants.API.apnsTokenEndpoint)?user_id=\(userId)") else {
            log.error("Invalid APNs registration URL")
            return
        }

        let payload: [String: Any] = [
            "token": tokenHex,
            "platform": "ios",
            "bundle_id": Bundle.main.bundleIdentifier ?? "com.mountainmeadowsystems.margot",
            "apns_environment": apnsEnvironment(),
            "app_version": appVersion(),
            "os_version": UIDevice.current.systemVersion,
            "device_model": deviceModel(),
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
                UserDefaults.standard.set(tokenHex, forKey: cachedTokenKey)
                UserDefaults.standard.set(Date().timeIntervalSince1970, forKey: lastRegisteredAtKey)
                log.info("APNs token registered with backend")
            } else {
                log.error("APNs token registration failed with status \(status)")
            }
        } catch {
            log.error("APNs token registration error: \(error.localizedDescription)")
        }
    }

    /// Clear the cached token (e.g. on sign-out) so the next launch re-registers.
    func clearCache() {
        UserDefaults.standard.removeObject(forKey: cachedTokenKey)
        UserDefaults.standard.removeObject(forKey: lastRegisteredAtKey)
    }

    // MARK: - Helpers

    private func apnsEnvironment() -> String {
        #if DEBUG
        return "sandbox"
        #else
        return "production"
        #endif
    }

    private func appVersion() -> String {
        let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1.0"
        let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "1"
        return "\(version) (\(build))"
    }

    private func deviceModel() -> String {
        var systemInfo = utsname()
        uname(&systemInfo)
        return withUnsafePointer(to: &systemInfo.machine) {
            $0.withMemoryRebound(to: CChar.self, capacity: 1) {
                String(validatingUTF8: $0) ?? "Unknown"
            }
        }
    }
}
