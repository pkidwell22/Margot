import SwiftUI

@main
struct MargotApp: App {
    @UIApplicationDelegateAdaptor(AppDelegate.self) var appDelegate
    @State private var apiClient = APIClient.shared
    @State private var pushManager = PushManager.shared

    var body: some Scene {
        WindowGroup {
            ContentView(apiClient: apiClient)
                .preferredColorScheme(.dark)
                .task {
                    // Check backend health
                    _ = await apiClient.checkHealth()

                    // Request push notification permission
                    _ = await pushManager.requestPermission()
                }
        }
    }
}
