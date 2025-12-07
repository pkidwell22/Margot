import SwiftUI

struct ToolCallView: View {
    let toolCall: ToolCall
    @State private var isExpanded = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Header - always visible
            Button(action: { withAnimation { isExpanded.toggle() } }) {
                HStack(spacing: 10) {
                    // Tool icon
                    Image(systemName: toolCall.icon)
                        .font(.system(size: 14, weight: .medium))
                        .foregroundColor(statusColor)
                        .frame(width: 24, height: 24)
                        .background(statusColor.opacity(0.15))
                        .cornerRadius(6)

                    // Tool name
                    Text(toolCall.displayName)
                        .font(.system(size: 14, weight: .medium))
                        .foregroundColor(.white)

                    // Status indicator
                    if toolCall.status == .running {
                        ProgressView()
                            .scaleEffect(0.7)
                            .tint(.margotGreen)
                    }

                    Spacer()

                    // Duration
                    if let duration = toolCall.formattedDuration {
                        Text(duration)
                            .font(.system(size: 12, design: .monospaced))
                            .foregroundColor(.white.opacity(0.4))
                    }

                    // Expand/collapse chevron
                    Image(systemName: isExpanded ? "chevron.up" : "chevron.down")
                        .font(.system(size: 12, weight: .medium))
                        .foregroundColor(.white.opacity(0.4))
                }
                .padding(.horizontal, 12)
                .padding(.vertical, 10)
            }
            .buttonStyle(.plain)

            // Expandable content
            if isExpanded {
                VStack(alignment: .leading, spacing: 12) {
                    Divider()
                        .background(Color.white.opacity(0.1))

                    // Input section
                    if !toolCall.arguments.isEmpty {
                        VStack(alignment: .leading, spacing: 6) {
                            Text("INPUT")
                                .font(.system(size: 10, weight: .bold))
                                .foregroundColor(.white.opacity(0.4))

                            Text(formatJSON(toolCall.arguments))
                                .font(.system(size: 12, design: .monospaced))
                                .foregroundColor(.white.opacity(0.7))
                                .textSelection(.enabled)
                        }
                    }

                    // Output section
                    if let result = toolCall.result {
                        VStack(alignment: .leading, spacing: 6) {
                            Text("OUTPUT")
                                .font(.system(size: 10, weight: .bold))
                                .foregroundColor(.white.opacity(0.4))

                            Text(formatJSON(result))
                                .font(.system(size: 12, design: .monospaced))
                                .foregroundColor(.white.opacity(0.7))
                                .lineLimit(10)
                                .textSelection(.enabled)
                        }
                    }

                    // Error message if failed
                    if toolCall.status == .failed {
                        HStack(spacing: 6) {
                            Image(systemName: "exclamationmark.triangle.fill")
                                .foregroundColor(.red)
                            Text("Tool call failed")
                                .font(.system(size: 12))
                                .foregroundColor(.red)
                        }
                    }
                }
                .padding(.horizontal, 12)
                .padding(.bottom, 10)
                .transition(.opacity.combined(with: .move(edge: .top)))
            }
        }
        .background(Color.white.opacity(0.03))
        .cornerRadius(10)
        .overlay(
            RoundedRectangle(cornerRadius: 10)
                .stroke(statusColor.opacity(0.2), lineWidth: 1)
        )
    }

    private var statusColor: Color {
        switch toolCall.status {
        case .pending, .running:
            return .margotGreen
        case .completed:
            return .margotGreen
        case .failed:
            return .red
        }
    }

    private func formatJSON(_ dict: [String: AnyCodable]) -> String {
        // Simple formatting for display
        var lines: [String] = []
        for (key, value) in dict.sorted(by: { $0.key < $1.key }) {
            let valueStr = formatValue(value.value)
            lines.append("\(key): \(valueStr)")
        }
        return lines.joined(separator: "\n")
    }

    private func formatValue(_ value: Any) -> String {
        switch value {
        case let string as String:
            return string.count > 100 ? String(string.prefix(100)) + "..." : string
        case let array as [Any]:
            return "[\(array.count) items]"
        case let dict as [String: Any]:
            return "{\(dict.count) fields}"
        default:
            return String(describing: value)
        }
    }
}

struct ToolCallsSection: View {
    let toolCalls: [ToolCall]
    @State private var isCollapsed = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Section header
            Button(action: { withAnimation { isCollapsed.toggle() } }) {
                HStack {
                    Image(systemName: "wrench.and.screwdriver")
                        .font(.system(size: 12))
                        .foregroundColor(.white.opacity(0.5))

                    Text("\(toolCalls.count) tool\(toolCalls.count == 1 ? "" : "s") used")
                        .font(.system(size: 12, weight: .medium))
                        .foregroundColor(.white.opacity(0.5))

                    Spacer()

                    Image(systemName: isCollapsed ? "chevron.right" : "chevron.down")
                        .font(.system(size: 10))
                        .foregroundColor(.white.opacity(0.4))
                }
                .padding(.horizontal, 4)
                .padding(.vertical, 6)
            }
            .buttonStyle(.plain)

            // Tool calls list
            if !isCollapsed {
                ForEach(toolCalls) { toolCall in
                    ToolCallView(toolCall: toolCall)
                }
            }
        }
    }
}

#Preview {
    ScrollView {
        VStack(spacing: 16) {
            ToolCallView(toolCall: ToolCall(
                id: "1",
                name: "web_search",
                arguments: ["query": AnyCodable("latest AI news 2024")],
                result: ["results": AnyCodable("Found 5 articles...")],
                status: .completed,
                durationMs: 1234,
                startedAt: Date(),
                completedAt: Date()
            ))

            ToolCallView(toolCall: ToolCall(
                id: "2",
                name: "gmail_send",
                arguments: [
                    "to": AnyCodable("user@example.com"),
                    "subject": AnyCodable("Meeting Follow-up")
                ],
                result: nil,
                status: .running,
                durationMs: nil,
                startedAt: Date(),
                completedAt: nil
            ))

            ToolCallView(toolCall: ToolCall(
                id: "3",
                name: "nano_banana",
                arguments: ["prompt": AnyCodable("A sunset over mountains")],
                result: nil,
                status: .failed,
                durationMs: 5000,
                startedAt: Date(),
                completedAt: Date()
            ))

            ToolCallsSection(toolCalls: [
                ToolCall(
                    id: "4",
                    name: "web_search",
                    arguments: ["query": AnyCodable("AI news")],
                    result: ["count": AnyCodable(5)],
                    status: .completed,
                    durationMs: 800,
                    startedAt: Date(),
                    completedAt: Date()
                ),
                ToolCall(
                    id: "5",
                    name: "gmail_list",
                    arguments: ["limit": AnyCodable(10)],
                    result: ["emails": AnyCodable(10)],
                    status: .completed,
                    durationMs: 1200,
                    startedAt: Date(),
                    completedAt: Date()
                )
            ])
        }
        .padding()
    }
    .background(Color.black)
}
