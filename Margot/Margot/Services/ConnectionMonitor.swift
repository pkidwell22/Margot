import Foundation
import Network

/// Monitors network connectivity and backend availability
@MainActor
@Observable
final class ConnectionMonitor {
    private let monitor = NWPathMonitor()
    private let queue = DispatchQueue(label: "ConnectionMonitor")

    var isNetworkAvailable = false
    var isBackendReachable = false
    var isCheckingBackend = false

    /// Last successful connection time
    private(set) var lastConnectedAt: Date?

    /// Retry count for exponential backoff
    private var retryCount = 0
    private let maxRetries = 5
    private var lastBackendCheckAt = Date.distantPast
    private let minBackendCheckInterval: TimeInterval = 1.5

    init() {
        startMonitoring()
    }

    private func startMonitoring() {
        monitor.pathUpdateHandler = { [weak self] path in
            Task { @MainActor in
                let wasAvailable = self?.isNetworkAvailable ?? false
                self?.isNetworkAvailable = path.status == .satisfied

                // Check backend when network becomes available
                if path.status == .satisfied {
                    // Reset retry count on network restore
                    if !wasAvailable {
                        self?.retryCount = 0
                    }
                    await self?.checkBackend()
                } else {
                    self?.isBackendReachable = false
                }
            }
        }
        monitor.start(queue: queue)
    }

    func checkBackend(force: Bool = false) async {
        guard !isCheckingBackend else { return }
        let now = Date()
        if !force, now.timeIntervalSince(lastBackendCheckAt) < minBackendCheckInterval {
            return
        }

        lastBackendCheckAt = now
        isCheckingBackend = true
        defer { isCheckingBackend = false }

        let wasReachable = isBackendReachable
        await APIClient.shared.checkConnection()
        isBackendReachable = APIClient.shared.connectionState == .connected

        // Post notification on state change
        if wasReachable != isBackendReachable {
            NotificationCenter.default.post(
                name: .connectionStateChanged,
                object: nil,
                userInfo: ["isConnected": isBackendReachable]
            )
        }

        if isBackendReachable {
            lastConnectedAt = Date()
            retryCount = 0
        } else if !wasReachable {
            // Schedule retry with exponential backoff
            scheduleRetry()
        }
    }

    private func scheduleRetry() {
        guard retryCount < maxRetries else { return }

        retryCount += 1
        let delay = pow(2.0, Double(retryCount)) // 2, 4, 8, 16, 32 seconds

        Task {
            try? await Task.sleep(for: .seconds(delay))
            if isNetworkAvailable && !isBackendReachable {
                await checkBackend()
            }
        }
    }

    deinit {
        monitor.cancel()
    }
}

// MARK: - Notifications

extension Notification.Name {
    static let connectionStateChanged = Notification.Name("connectionStateChanged")
}
