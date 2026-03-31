import SwiftUI

struct SidebarContainer<Content: View>: View {
    @Environment(AppState.self) private var appState
    let content: Content

    @State private var dragOffset: CGFloat = 0

    private let sidebarWidth: CGFloat = 280

    init(@ViewBuilder content: () -> Content) {
        self.content = content()
    }

    var body: some View {
        let offset = sidebarOffset
        let progress = max(0, min(1, (sidebarWidth + offset) / sidebarWidth))

        ZStack(alignment: .leading) {
            content.disabled(appState.isSidebarOpen)

            // Dimmer — always present, opacity tracks sidebar position
            Color.black.opacity(0.5 * progress)
                .ignoresSafeArea()
                .allowsHitTesting(appState.isSidebarOpen)
                .onTapGesture { appState.closeSidebar() }
                .gesture(closeGesture)

            ConversationSidebar()
                .offset(x: offset)
        }
        .simultaneousGesture(openGesture)
    }

    private var sidebarOffset: CGFloat {
        let base: CGFloat = appState.isSidebarOpen ? 0 : -sidebarWidth
        return max(-sidebarWidth, min(0, base + dragOffset))
    }

    /// Drag from left edge to reveal sidebar — sidebar tracks finger.
    /// Uses simultaneousGesture so it doesn't steal from scroll views.
    /// Directional guard ensures vertical scrolls near the edge still work.
    private var openGesture: some Gesture {
        DragGesture(minimumDistance: 15)
            .onChanged { value in
                guard !appState.isSidebarOpen,
                      value.startLocation.x < 50,
                      value.translation.width > 10,
                      value.translation.width > abs(value.translation.height)
                else { return }
                dragOffset = min(value.translation.width, sidebarWidth)
            }
            .onEnded { value in
                guard dragOffset > 0 else { return }
                if dragOffset > sidebarWidth * 0.35 || value.velocity.width > 500 {
                    withAnimation(Constants.Animation.spring) {
                        appState.isSidebarOpen = true
                        dragOffset = 0
                    }
                } else {
                    withAnimation(Constants.Animation.spring) {
                        dragOffset = 0
                    }
                }
            }
    }

    /// Drag left on dimmer to close sidebar — sidebar tracks finger
    private var closeGesture: some Gesture {
        DragGesture(minimumDistance: 10)
            .onChanged { value in
                guard appState.isSidebarOpen,
                      value.translation.width < 0
                else { return }
                dragOffset = max(value.translation.width, -sidebarWidth)
            }
            .onEnded { value in
                if -dragOffset > sidebarWidth * 0.35 || value.velocity.width < -500 {
                    withAnimation(Constants.Animation.spring) {
                        appState.isSidebarOpen = false
                        dragOffset = 0
                    }
                } else {
                    withAnimation(Constants.Animation.spring) {
                        dragOffset = 0
                    }
                }
            }
    }
}

extension View {
    func withSidebar() -> some View {
        SidebarContainer { self }
    }
}
