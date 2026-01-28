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
