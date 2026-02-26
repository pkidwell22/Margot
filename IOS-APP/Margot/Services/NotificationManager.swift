import Foundation
import UserNotifications
import UIKit
import os

/// Manages local notification permissions, categories, and display.
@MainActor
@Observable
final class NotificationManager {
    static let shared = NotificationManager()

    // MARK: - State

    private(set) var authorizationStatus: UNAuthorizationStatus = .notDetermined
    private(set) var badgeCount: Int = 0

    // MARK: - Deduplication

    /// Tracks recently shown event IDs to prevent duplicate notifications
    /// (e.g., APNs push followed by WS flush of the same event).
    private var recentEventIds: Set<String> = []
    private let maxRecentEvents = 50

    // MARK: - Category Identifiers

    static let messageCategory = "MARGOT_MESSAGE"
    static let alertCategory = "MARGOT_ALERT"
    static let replyActionId = "REPLY_ACTION"
    static let dismissActionId = "DISMISS_ACTION"

    private let log = Logger.notifications

    private init() {}

    // MARK: - Authorization

    /// Request notification permissions (alert, sound, badge).
    func requestAuthorization() async {
        do {
            let granted = try await UNUserNotificationCenter.current()
                .requestAuthorization(options: [.alert, .sound, .badge])

            await checkAuthorizationStatus()

            if granted {
                log.info("Notification permission granted")
            } else {
                log.info("Notification permission denied")
            }
        } catch {
            log.error("Authorization request failed: \(error.localizedDescription)")
        }
    }

    /// Refresh current authorization status. Call on every launch.
    func checkAuthorizationStatus() async {
        let settings = await UNUserNotificationCenter.current().notificationSettings()
        authorizationStatus = settings.authorizationStatus
    }

    // MARK: - Categories

    /// Register notification categories with reply and dismiss actions.
    /// Must be called on every launch (categories need re-registration after app updates).
    func registerCategories() {
        let replyAction = UNTextInputNotificationAction(
            identifier: Self.replyActionId,
            title: "Reply",
            options: [],
            textInputButtonTitle: "Send",
            textInputPlaceholder: "Type your reply..."
        )

        let dismissAction = UNNotificationAction(
            identifier: Self.dismissActionId,
            title: "Dismiss",
            options: .destructive
        )

        let messageCategory = UNNotificationCategory(
            identifier: Self.messageCategory,
            actions: [replyAction, dismissAction],
            intentIdentifiers: [],
            options: []
        )

        let alertCategory = UNNotificationCategory(
            identifier: Self.alertCategory,
            actions: [replyAction, dismissAction],
            intentIdentifiers: [],
            options: []
        )

        UNUserNotificationCenter.current().setNotificationCategories([messageCategory, alertCategory])
    }

    // MARK: - Display

    /// Mark an event ID as already displayed (e.g., via APNs push).
    /// Prevents the WS flush from showing a duplicate local notification.
    func markEventSeen(_ eventId: String) {
        recentEventIds.insert(eventId)
        pruneRecentEventsIfNeeded()
    }

    /// Show a local notification immediately, with deduplication.
    func showNotification(
        id: String,
        title: String,
        body: String,
        priority: String = "normal",
        conversationId: String? = nil,
        eventId: String? = nil
    ) {
        // Dedup: skip if this event was already shown (e.g., via APNs push)
        if let eventId, recentEventIds.contains(eventId) {
            log.info("Skipping duplicate notification for event \(eventId)")
            return
        }

        // Track this event to prevent future duplicates
        if let eventId {
            recentEventIds.insert(eventId)
            pruneRecentEventsIfNeeded()
        }

        let content = UNMutableNotificationContent()
        content.title = title
        content.body = body
        content.categoryIdentifier = Self.messageCategory

        // Sound based on priority
        switch priority {
        case "critical":
            // Critical alerts entitlement is not enabled in v1, so do not use .defaultCritical.
            content.sound = .default
        case "high":
            content.sound = .default
        case "low":
            content.sound = .none
        default:
            content.sound = .default
        }

        // Store IDs in userInfo for action handling
        var userInfo: [String: String] = ["notification_id": id]
        if let conversationId {
            userInfo["conversation_id"] = conversationId
        }
        if let eventId {
            userInfo["event_id"] = eventId
        }
        content.userInfo = userInfo

        // Use event_id as the request identifier when available so iOS
        // automatically replaces any existing notification for the same event
        let requestId = eventId ?? id

        let request = UNNotificationRequest(
            identifier: requestId,
            content: content,
            trigger: nil
        )

        UNUserNotificationCenter.current().add(request) { error in
            if let error {
                Logger.notifications.error("Failed to schedule notification: \(error.localizedDescription)")
            }
        }

        incrementBadge()
    }

    private func pruneRecentEventsIfNeeded() {
        if recentEventIds.count > maxRecentEvents {
            // Remove oldest entries (Set has no order, just trim to size)
            let excess = recentEventIds.count - maxRecentEvents
            for _ in 0..<excess {
                recentEventIds.remove(recentEventIds.first!)
            }
        }
    }

    // MARK: - Badge

    func incrementBadge() {
        badgeCount += 1
        UNUserNotificationCenter.current().setBadgeCount(badgeCount) { _ in }
    }

    func clearBadge() {
        badgeCount = 0
        UNUserNotificationCenter.current().setBadgeCount(0) { _ in }
    }

    // MARK: - Settings

    /// Open iOS System Settings for this app (for users who denied permissions).
    func openSystemSettings() {
        guard let url = URL(string: UIApplication.openSettingsURLString) else { return }
        UIApplication.shared.open(url)
    }
}

// MARK: - Logger Extension

extension Logger {
    static let notifications = Logger(subsystem: Bundle.main.bundleIdentifier ?? "com.mountainmeadowsystems.margot", category: "Notifications")
}
