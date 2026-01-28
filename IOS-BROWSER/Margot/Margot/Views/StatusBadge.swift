import SwiftUI

struct StatusBadge: View {
    let status: ToolStatus

    var body: some View {
        HStack(spacing: 8) {
            // Animated indicator
            Circle()
                .fill(Color.brandGreen)
                .frame(width: 8, height: 8)
                .modifier(PulseModifier())

            // Status text
            Text(status.displayText)
                .font(.caption)
                .foregroundStyle(.secondary)
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .background(Color.white.opacity(0.05))
        .clipShape(Capsule())
        .accessibilityLabel("Margot is \(status.displayText)")
        .accessibilityAddTraits(.updatesFrequently)
    }
}

struct PulseModifier: ViewModifier {
    @State private var scale: CGFloat = 1.0

    func body(content: Content) -> some View {
        content
            .scaleEffect(scale)
            .animation(
                Animation.easeInOut(duration: 0.6).repeatForever(autoreverses: true),
                value: scale
            )
            .onAppear {
                scale = 1.3
            }
    }
}

#Preview {
    VStack(spacing: 16) {
        StatusBadge(status: ToolStatus(tool: "searching", status: .searching, detail: "Searching the web...", timestamp: Date()))
        StatusBadge(status: ToolStatus(tool: "generating", status: .generating, detail: nil, timestamp: Date()))
    }
    .padding()
    .background(Color.black)
}
