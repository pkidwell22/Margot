import SwiftUI
import UIKit

@main
struct MargotApp: App {
    @UIApplicationDelegateAdaptor(NotificationDelegate.self) var notificationDelegate
    @Environment(\.scenePhase) private var scenePhase
    @State private var appState = AppState()
    @State private var appSettings = AppSettings()
    @State private var chatViewModel = ChatViewModel()
    @State private var notificationManager = NotificationManager.shared
    @State private var webSocketManager = WebSocketManager.shared
    @State private var replyHandler = NotificationReplyHandler.shared
    @State private var modelCatalogService = ModelCatalogService()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environment(appState)
                .environment(appSettings)
                .environment(chatViewModel)
                .environment(notificationManager)
                .environment(webSocketManager)
                .environment(replyHandler)
                .environment(modelCatalogService)
                .preferredColorScheme(.dark)
                .task {
                    // Bind settings to chat view model for dynamic reading
                    chatViewModel.bind(settings: appSettings)

                    // Restore last active conversation selection (just sets ID, no network)
                    appState.restoreSelectionFromStorage()

                    // Check backend connection
                    await appState.connectionMonitor.checkBackend()

                    // Fetch model catalog
                    await modelCatalogService.fetchIfNeeded(baseURL: appSettings.serverBaseURL)

                    // Notifications: register categories every launch, check auth
                    notificationManager.registerCategories()
                    await notificationManager.checkAuthorizationStatus()
                    if notificationManager.authorizationStatus == .notDetermined {
                        await notificationManager.requestAuthorization()
                    }

                    // Register for APNs remote notifications if authorized
                    if notificationManager.authorizationStatus == .authorized {
                        UIApplication.shared.registerForRemoteNotifications()
                    }

                    // Connect WebSocket for notifications
                    webSocketManager.connect()

                    // Start listening for notification reply/tap events
                    replyHandler.startListening()
                }
                .onChange(of: scenePhase) { _, newPhase in
                    handleScenePhaseChange(newPhase)
                }
        }
    }

    private func handleScenePhaseChange(_ phase: ScenePhase) {
        switch phase {
        case .active:
            // Recheck connection when app becomes active
            Task { await appState.connectionMonitor.checkBackend() }

            // Clear badge
            notificationManager.clearBadge()

            // Reconnect WebSocket if needed
            if !webSocketManager.isConnected {
                webSocketManager.connect()
            }

        case .background:
            // Schedule background refresh for notifications
            NotificationDelegate.scheduleBackgroundRefresh()

        case .inactive:
            break
        @unknown default:
            break
        }
    }
}
