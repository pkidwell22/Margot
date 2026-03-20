import SwiftUI

struct ContentView: View {
    var body: some View {
        ChatView()
            .withSidebar()
    }
}

#Preview {
    ContentView()
        .environment(ChatViewModel())
        .environment(AppState())
        .environment(AppSettings())
        .environment(ModelCatalogService())
}
