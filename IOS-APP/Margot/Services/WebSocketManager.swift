import Foundation
import UIKit

/// Manages WebSocket connection for real-time notification delivery.
@MainActor
@Observable
final class WebSocketManager {
    static let shared = WebSocketManager()

    // MARK: - State

    enum ConnectionState: Equatable {
        case disconnected
        case connecting
        case connected
        case reconnecting
    }

    private(set) var connectionState: ConnectionState = .disconnected
    var isConnected: Bool { connectionState == .connected }

    // MARK: - Private

    private var webSocketTask: URLSessionWebSocketTask?
    private var urlSession: URLSession?
    private var reconnectTask: Task<Void, Never>?
    private var reconnectDelay: TimeInterval = 2
    private static let maxReconnectDelay: TimeInterval = 120
    private let localDeviceTokenKey = "margotLocalDeviceToken"

    private init() {}

    // MARK: - Connection

    func connect() {
        // Don't reconnect if already connected or connecting
        guard connectionState == .disconnected || connectionState == .reconnecting else { return }

        connectionState = .connecting
        reconnectTask?.cancel()
        reconnectTask = nil

        let baseURLString = UserDefaults.standard.string(forKey: "serverBaseURL")
            ?? Constants.API.defaultBaseURL
        let userId = UserDefaults.standard.string(forKey: "userId")
            ?? AppSettings.primaryUserId

        // Keep backend device_registrations fresh (best-effort).
        Task {
            await registerCurrentDevice(baseURLString: baseURLString, userId: userId)
        }

        // Convert http(s) to ws(s)
        var wsURL = baseURLString
            .replacingOccurrences(of: "https://", with: "wss://")
            .replacingOccurrences(of: "http://", with: "ws://")
        wsURL += "/api/ws/notifications?user_id=\(userId)"

        guard let url = URL(string: wsURL) else {
            print("[WS] Invalid WebSocket URL: \(wsURL)")
            connectionState = .disconnected
            return
        }

        let config = URLSessionConfiguration.default
        config.shouldUseExtendedBackgroundIdleMode = true

        urlSession = URLSession(configuration: config)
        let task = urlSession!.webSocketTask(with: url)
        webSocketTask = task
        task.resume()

        // Start receiving messages
        receiveMessage()

        // Mark connected once the task is resumed
        // (URLSessionWebSocketTask doesn't have a connect callback,
        // but we'll update to connected on first successful receive)
        print("[WS] Connecting to \(wsURL)")
    }

    func disconnect() {
        reconnectTask?.cancel()
        reconnectTask = nil
        webSocketTask?.cancel(with: .goingAway, reason: nil)
        webSocketTask = nil
        urlSession?.invalidateAndCancel()
        urlSession = nil
        connectionState = .disconnected
        reconnectDelay = 2
        print("[WS] Disconnected")
    }

    // MARK: - Message Handling

    private func receiveMessage() {
        webSocketTask?.receive { [weak self] result in
            Task { @MainActor in
                guard let self else { return }

                switch result {
                case .success(let message):
                    // Mark connected on first successful receive
                    if self.connectionState != .connected {
                        self.connectionState = .connected
                        self.reconnectDelay = 2 // Reset backoff on successful connection
                        print("[WS] Connected successfully")
                    }

                    self.handleMessage(message)
                    self.receiveMessage() // Continue listening

                case .failure(let error):
                    print("[WS] Receive error: \(error.localizedDescription)")
                    self.handleDisconnect()
                }
            }
        }
    }

    private func handleMessage(_ message: URLSessionWebSocketTask.Message) {
        guard case .string(let text) = message,
              let data = text.data(using: .utf8),
              let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let type = json["type"] as? String
        else { return }

        switch type {
        case "heartbeat":
            sendPong()

        case "notification":
            let id = json["id"] as? String ?? ""
            let title = json["title"] as? String ?? ""
            let body = json["body"] as? String ?? ""
            let priority = json["priority"] as? String ?? "normal"
            let conversationId = json["conversation_id"] as? String
            let eventId = json["event_id"] as? String

            NotificationManager.shared.showNotification(
                id: id,
                title: title,
                body: body,
                priority: priority,
                conversationId: conversationId,
                eventId: eventId
            )

            // Acknowledge receipt
            sendAck(notificationId: id, eventId: eventId)

        case "flush_complete":
            let count = json["count"] as? Int ?? 0
            print("[WS] Flush complete: \(count) notifications delivered")

        default:
            break
        }
    }

    // MARK: - Send Messages

    private func sendPong() {
        let message = URLSessionWebSocketTask.Message.string("{\"type\":\"pong\"}")
        webSocketTask?.send(message) { error in
            if let error {
                print("[WS] Failed to send pong: \(error.localizedDescription)")
            }
        }
    }

    func sendAck(notificationId: String, eventId: String? = nil) {
        var dict: [String: Any] = ["type": "ack", "notification_id": notificationId]
        if let eventId { dict["event_id"] = eventId }
        guard let data = try? JSONSerialization.data(withJSONObject: dict),
              let payload = String(data: data, encoding: .utf8) else { return }
        let message = URLSessionWebSocketTask.Message.string(payload)
        webSocketTask?.send(message) { error in
            if let error {
                print("[WS] Failed to send ack: \(error.localizedDescription)")
            }
        }
    }

    func sendRead(notificationId: String, eventId: String? = nil) {
        var dict: [String: Any] = ["type": "read", "notification_id": notificationId]
        if let eventId { dict["event_id"] = eventId }
        guard let data = try? JSONSerialization.data(withJSONObject: dict),
              let payload = String(data: data, encoding: .utf8) else { return }
        let message = URLSessionWebSocketTask.Message.string(payload)
        webSocketTask?.send(message) { error in
            if let error {
                print("[WS] Failed to send read: \(error.localizedDescription)")
            }
        }
    }

    // MARK: - Reconnection

    private func handleDisconnect() {
        webSocketTask = nil
        urlSession?.invalidateAndCancel()
        urlSession = nil

        guard connectionState != .disconnected else { return }

        connectionState = .reconnecting
        scheduleReconnect()
    }

    private func scheduleReconnect() {
        let delay = reconnectDelay

        // Exponential backoff: 2s -> 4s -> 8s -> ... -> 120s max
        reconnectDelay = min(reconnectDelay * 2, Self.maxReconnectDelay)

        print("[WS] Scheduling reconnect in \(Int(delay))s")

        reconnectTask = Task {
            try? await Task.sleep(for: .seconds(delay))
            guard !Task.isCancelled else { return }
            self.connect()
        }
    }

    // MARK: - Device Registration

    private func registerCurrentDevice(baseURLString: String, userId: String) async {
        guard
            let encodedUserId = userId.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed),
            let url = URL(string: "\(baseURLString)\(Constants.API.deviceRegisterEndpoint)?user_id=\(encodedUserId)")
        else {
            return
        }

        let payload: [String: Any] = [
            "device_token": localDeviceToken(),
            "user_id": userId,
            "platform": "ios",
            "app_version": appVersion(),
        ]

        guard JSONSerialization.isValidJSONObject(payload) else {
            return
        }

        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue(userId, forHTTPHeaderField: "X-User-Id")

        do {
            request.httpBody = try JSONSerialization.data(withJSONObject: payload)
            let (_, response) = try await URLSession.shared.data(for: request)
            let status = (response as? HTTPURLResponse)?.statusCode ?? -1
            if (200...299).contains(status) {
                print("[WS] Device registration refreshed")
            } else {
                print("[WS] Device registration failed with status \(status)")
            }
        } catch {
            print("[WS] Device registration error: \(error.localizedDescription)")
        }
    }

    private func localDeviceToken() -> String {
        if let cached = UserDefaults.standard.string(forKey: localDeviceTokenKey), !cached.isEmpty {
            return cached
        }

        let identifier = UIDevice.current.identifierForVendor?.uuidString ?? UUID().uuidString
        let token = "ios-local-\(identifier)"
        UserDefaults.standard.set(token, forKey: localDeviceTokenKey)
        return token
    }

    private func appVersion() -> String {
        let version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1.0"
        let build = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "1"
        return "\(version) (\(build))"
    }
}
