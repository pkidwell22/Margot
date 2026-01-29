import SwiftUI

@main
struct MargotApp: App {
    @Environment(\.scenePhase) private var scenePhase
    @State private var appState = AppState()
    @State private var appSettings = AppSettings()
    @State private var chatViewModel = ChatViewModel()

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environment(appState)
                .environment(appSettings)
                .environment(chatViewModel)
                .preferredColorScheme(.dark)
                .task {
                    // Bind settings to chat view model for dynamic reading
                    chatViewModel.bind(settings: appSettings)

                    // Check backend connection
                    await appState.connectionMonitor.checkBackend()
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
        case .background:
            // Only cancel stream if past initialization phase
            // During initialization, the background task protection keeps it alive
            // until the backend has acknowledged and created the conversation
            if !chatViewModel.isStreamInitializing {
                chatViewModel.cancelStream()
            }
        case .inactive:
            break
        @unknown default:
            break
        }
    }
}
