import SwiftUI

@main
struct MargotApp: App {
    @StateObject private var apiClient = APIClient.shared

    var body: some Scene {
        WindowGroup {
            ContentView()
                .environmentObject(apiClient)
                .preferredColorScheme(.dark)
                .task {
                    await apiClient.checkHealth()
                }
        }
    }
}
