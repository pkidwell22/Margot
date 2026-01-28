import SwiftUI

struct StatusBadge: View {
    let status: ToolStatus

    var body: some View {
        HStack(spacing: 8) {
            // Spinning ring indicator
            SpinningRing()
                .frame(width: 14, height: 14)

            // Status text
            Text(status.displayText)
                .font(.caption)
                .foregroundStyle(.white.opacity(Constants.UI.textSecondary))
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .background(Color.white.opacity(0.05))
        .clipShape(Capsule())
        .accessibilityLabel("Margot is \(status.displayText)")
        .accessibilityAddTraits(.updatesFrequently)
    }
}

struct SpinningRing: View {
    @State private var rotation: Double = 0

    var body: some View {
        Circle()
            .trim(from: 0, to: 0.7)
            .stroke(
                Color.brandGreen,
                style: StrokeStyle(lineWidth: 2, lineCap: .round)
            )
            .rotationEffect(.degrees(rotation))
            .onAppear {
                withAnimation(
                    .linear(duration: 0.8)
                    .repeatForever(autoreverses: false)
                ) {
                    rotation = 360
                }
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
