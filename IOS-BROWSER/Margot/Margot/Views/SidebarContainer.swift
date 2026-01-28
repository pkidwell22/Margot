import SwiftUI

struct SidebarContainer<Content: View>: View {
    @Environment(AppState.self) private var appState
    let content: Content

    @GestureState private var dragOffset: CGFloat = 0

    init(@ViewBuilder content: () -> Content) {
        self.content = content()
    }

    var body: some View {
        ZStack(alignment: .leading) {
            content.disabled(appState.isSidebarOpen)

            if appState.isSidebarOpen {
                Color.black.opacity(0.5).ignoresSafeArea()
                    .onTapGesture { appState.closeSidebar() }
                    .transition(.opacity)
            }

            ConversationSidebar()
                .offset(x: sidebarOffset)
                .gesture(dragGesture)
        }
        .animation(Constants.Animation.spring, value: appState.isSidebarOpen)
        .gesture(edgeSwipeGesture)
    }

    private var sidebarOffset: CGFloat {
        let baseOffset: CGFloat = appState.isSidebarOpen ? 0 : -280
        return baseOffset + dragOffset
    }

    private var dragGesture: some Gesture {
        DragGesture()
            .updating($dragOffset) { value, state, _ in
                if appState.isSidebarOpen && value.translation.width < 0 {
                    state = value.translation.width
                }
            }
            .onEnded { value in
                if value.translation.width < -100 { appState.closeSidebar() }
            }
    }

    private var edgeSwipeGesture: some Gesture {
        DragGesture()
            .onEnded { value in
                if value.startLocation.x < 30 && value.translation.width > 100 {
                    appState.openSidebar()
                }
            }
    }
}

extension View {
    func withSidebar() -> some View {
        SidebarContainer { self }
    }
}
