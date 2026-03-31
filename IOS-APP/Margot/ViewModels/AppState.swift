import Foundation
import SwiftUI

/// Global app state shared across views
@MainActor
@Observable
final class AppState {
    /// Current conversation ID (for sidebar highlighting)
    var currentConversationId: String?

    /// Whether sidebar is visible
    var isSidebarOpen = false

    /// Connection monitor
    let connectionMonitor = ConnectionMonitor()

    /// Last active conversation ID (persisted to UserDefaults)
    var lastActiveConversationId: String? {
        get { UserDefaults.standard.string(forKey: "lastActiveConversationId") }
        set { UserDefaults.standard.set(newValue, forKey: "lastActiveConversationId") }
    }

    /// Set current conversation and persist to UserDefaults
    func setCurrentConversation(_ id: String?) {
        currentConversationId = id
        lastActiveConversationId = id
    }

    /// Restore selection from storage on launch (just sets the ID, doesn't load messages)
    func restoreSelectionFromStorage() {
        if let storedId = lastActiveConversationId {
            currentConversationId = storedId
        }
    }

    /// Toggle sidebar visibility
    func toggleSidebar() {
        withAnimation(Constants.Animation.standard) {
            isSidebarOpen.toggle()
        }
    }

    func closeSidebar() {
        withAnimation(Constants.Animation.standard) {
            isSidebarOpen = false
        }
    }

    func openSidebar() {
        withAnimation(Constants.Animation.standard) {
            isSidebarOpen = true
        }
    }
}
