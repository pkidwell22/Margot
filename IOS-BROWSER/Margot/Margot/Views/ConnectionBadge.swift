import SwiftUI

struct ConnectionBadge: View {
    @Environment(AppState.self) private var appState

    var body: some View {
        if !appState.connectionMonitor.isBackendReachable {
            HStack(spacing: 6) {
                Circle()
                    .fill(Color.red)
                    .frame(width: 8, height: 8)

                Text(badgeText)
                    .font(.caption)
                    .fontWeight(.medium)
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 6)
            .background(.ultraThinMaterial)
            .clipShape(Capsule())
            .transition(.move(edge: .top).combined(with: .opacity))
        }
    }

    private var badgeText: String {
        if !appState.connectionMonitor.isNetworkAvailable {
            return "No Network"
        } else {
            return "Offline"
        }
    }
}

#Preview {
    VStack {
        ConnectionBadge()
    }
    .frame(maxWidth: .infinity, maxHeight: .infinity)
    .background(Color.black)
    .environment(AppState())
}
