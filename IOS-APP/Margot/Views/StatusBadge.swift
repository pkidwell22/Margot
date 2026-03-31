import SwiftUI

struct StatusBadge: View {
    let status: ToolStatus

    private var statusLabel: String {
        switch status.status {
        case .starting: return "Starting"
        case .searching: return "Searching"
        case .processing: return "Processing"
        case .thinking: return "Thinking"
        case .generating: return "Generating"
        case .running: return "Working"
        case .completed: return "Done"
        case .failed: return "Failed"
        }
    }

    var body: some View {
        HStack(spacing: 12) {
            // Spinning ring indicator
            SpinningRing()
                .frame(width: 20, height: 20)

            VStack(alignment: .leading, spacing: 2) {
                Text(statusLabel)
                    .font(.system(size: 14, weight: .semibold))
                    .foregroundStyle(.white.opacity(0.9))

                if let detail = status.detail, !detail.isEmpty {
                    Text(detail)
                        .font(.system(size: 13))
                        .foregroundStyle(.white.opacity(0.5))
                        .lineLimit(1)
                        .truncationMode(.tail)
                }
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .background(Color.white.opacity(0.05))
        .clipShape(RoundedRectangle(cornerRadius: 8))
        .overlay(
            RoundedRectangle(cornerRadius: 8)
                .strokeBorder(Color.white.opacity(0.08), lineWidth: 1)
        )
        .accessibilityLabel("Margot is \(status.displayText)")
        .accessibilityAddTraits(.updatesFrequently)
    }
}

// MARK: - Shimmer Text Modifier (matches desktop LoadingIndicator)

struct ShimmerTextModifier: ViewModifier {
    @State private var phase: CGFloat = 0

    func body(content: Content) -> some View {
        content
            .foregroundStyle(.clear)
            .overlay {
                LinearGradient(
                    stops: [
                        .init(color: .white.opacity(0.58), location: 0),
                        .init(color: .white.opacity(0.98), location: 0.35),
                        .init(color: .white, location: 0.5),
                        .init(color: .white.opacity(0.98), location: 0.65),
                        .init(color: .white.opacity(0.58), location: 1),
                    ],
                    startPoint: .leading,
                    endPoint: .trailing
                )
                .frame(width: 600)
                .offset(x: -300 + phase * 600)
                .mask { content }
            }
            .onAppear {
                withAnimation(
                    .linear(duration: 1.8)
                    .repeatForever(autoreverses: false)
                ) {
                    phase = 1
                }
            }
    }
}

extension View {
    func shimmerText() -> some View {
        modifier(ShimmerTextModifier())
    }
}

struct SpinningRing: View {
    @State private var rotation: Double = 0

    var body: some View {
        Circle()
            .trim(from: 0, to: 0.7)
            .stroke(
                Color.white.opacity(0.8),
                style: StrokeStyle(lineWidth: 2, lineCap: .round)
            )
            .background(
                Circle()
                    .stroke(Color.white.opacity(0.2), lineWidth: 2)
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
        StatusBadge(status: ToolStatus(tool: "thinking", status: .thinking, detail: "Understanding your request...", timestamp: Date()))
        StatusBadge(status: ToolStatus(tool: "generating", status: .generating, detail: nil, timestamp: Date()))
    }
    .padding()
    .background(Color.black)
}
