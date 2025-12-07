import SwiftUI
import Combine

struct StatusIndicatorView: View {
    let toolStatus: String?

    var body: some View {
        if let status = toolStatus, !status.isEmpty {
            HStack(spacing: 10) {
                // Animated dots
                ThinkingDotsView()

                // Status text
                Text(formatStatus(status))
                    .font(.system(size: 14, weight: .medium))
                    .foregroundColor(.white.opacity(0.8))

                Spacer()
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(
                RoundedRectangle(cornerRadius: 12)
                    .fill(Color.white.opacity(0.06))
                    .overlay(
                        RoundedRectangle(cornerRadius: 12)
                            .stroke(Color.margotGreen.opacity(0.2), lineWidth: 1)
                    )
            )
            .transition(.opacity.combined(with: .move(edge: .bottom)))
        }
    }

    private func formatStatus(_ status: String) -> String {
        // Convert tool_name style to user-friendly text
        let mappings: [String: String] = [
            "web_search": "Searching the web...",
            "firecrawl_search": "Searching the web...",
            "firecrawl_scrape": "Reading webpage...",
            "read_file": "Reading file...",
            "write_file": "Writing file...",
            "list_directory": "Browsing files...",
            "gmail_send_message": "Sending email...",
            "gmail_search": "Searching emails...",
            "gmail_get_message": "Reading email...",
            "calendar_list_events": "Checking calendar...",
            "ga4_run_report": "Pulling analytics...",
            "github_search_code": "Searching GitHub...",
            "nano_banana": "Generating image...",
            "veo_generate": "Creating video...",
            "deep_research": "Deep researching...",
            "thinking": "Thinking...",
            "generating": "Writing response...",
            "processing": "Processing...",
            "tool_call": "Running tool...",
            "tool_result": "Processing results..."
        ]

        // Check if status matches a known pattern
        if let friendly = mappings[status.lowercased()] {
            return friendly
        }

        // Check if it's already a descriptive status (contains spaces or ends with ...)
        if status.contains(" ") || status.hasSuffix("...") {
            return status
        }

        // Convert snake_case to Title Case and add "..."
        let words = status.replacingOccurrences(of: "_", with: " ")
            .capitalized
        return "\(words)..."
    }
}

struct ThinkingDotsView: View {
    @State private var animationPhase: Int = 0

    let timer = Timer.publish(every: 0.35, on: .main, in: .common).autoconnect()

    var body: some View {
        HStack(spacing: 4) {
            ForEach(0..<3, id: \.self) { index in
                Circle()
                    .fill(Color.margotGreen)
                    .frame(width: 6, height: 6)
                    .scaleEffect(animationPhase == index ? 1.2 : 0.8)
                    .opacity(animationPhase == index ? 1.0 : 0.4)
            }
        }
        .onReceive(timer) { _ in
            withAnimation(.easeInOut(duration: 0.25)) {
                animationPhase = (animationPhase + 1) % 3
            }
        }
    }
}

#Preview {
    ZStack {
        Color.margotBackground.ignoresSafeArea()

        VStack(spacing: 16) {
            StatusIndicatorView(toolStatus: "web_search")
            StatusIndicatorView(toolStatus: "Searching the web...")
            StatusIndicatorView(toolStatus: "gmail_send_message")
            StatusIndicatorView(toolStatus: "thinking")
            StatusIndicatorView(toolStatus: nil)
        }
        .padding()
    }
}
