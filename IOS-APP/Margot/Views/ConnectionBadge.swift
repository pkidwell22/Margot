import SwiftUI

struct ConnectionBadge: View {
    @Environment(AppState.self) private var appState

    var body: some View {
        if appState.connectionMonitor.isCheckingBackend || !appState.connectionMonitor.isBackendReachable {
            HStack(spacing: 8) {
                Circle()
                    .fill(Color.white.opacity(0.4))
                    .frame(width: 8, height: 8)

                Text(badgeText)
                    .font(.system(size: 13, weight: .medium))
                    .foregroundStyle(.white.opacity(0.6))
            }
            .padding(.horizontal, 14)
            .padding(.vertical, 8)
            .background(Color(hex: "1e1e1e").opacity(0.92))
            .clipShape(Capsule())
            .overlay(
                Capsule()
                    .strokeBorder(Color.white.opacity(0.08), lineWidth: 1)
            )
            .transition(.move(edge: .top).combined(with: .opacity))
        }
    }

    private var badgeText: String {
        if appState.connectionMonitor.isCheckingBackend {
            return "Connecting"
        } else if !appState.connectionMonitor.isNetworkAvailable {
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
