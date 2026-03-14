import SwiftUI

// MARK: - Shared Helpers

private func formatDuration(_ ms: Int) -> String {
    if ms < 1000 { return "\(ms)ms" }
    return String(format: "%.1fs", Double(ms) / 1000.0)
}

private struct TraceCardStyle: ViewModifier {
    func body(content: Content) -> some View {
        content
            .background(Color.white.opacity(0.025))
            .clipShape(RoundedRectangle(cornerRadius: 8, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 8, style: .continuous)
                    .strokeBorder(Color.white.opacity(0.055), lineWidth: 0.5)
            )
    }
}

// MARK: - ToolTraceFeed (live, during streaming)

struct ToolTraceFeed: View {
    let toolCalls: [LiveToolCall]
    let reasoningSegments: [ReasoningSegment]

    /// Build unified display items: step header, reasoning, then tool calls per step
    private var allItems: [DisplayTraceItem] {
        var stepNumbers = Set<Int>()
        for call in toolCalls { stepNumbers.insert(call.step) }
        for seg in reasoningSegments { stepNumbers.insert(seg.step) }

        var items: [DisplayTraceItem] = []
        for step in stepNumbers.sorted() {
            let stepTools = toolCalls.filter { $0.step == step }
            let durationMs = stepTools.compactMap(\.durationMs).reduce(0, +)
            items.append(.stepHeader(step: step, toolCount: stepTools.count, durationMs: durationMs))

            if let seg = reasoningSegments.first(where: { $0.step == step }),
               !seg.text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                items.append(.reasoning(id: seg.id, step: seg.step, text: seg.text))
            }
            for call in stepTools {
                items.append(.toolCall(call.asDisplay))
            }
        }
        return items
    }

    /// Show up to 7 most recent items; older ones collapsed
    private var visibleItems: [DisplayTraceItem] {
        let all = allItems
        if all.count <= 7 { return all }
        return Array(all.suffix(7))
    }

    private var hiddenCount: Int {
        max(0, allItems.count - 7)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            if hiddenCount > 0 {
                Text("+\(hiddenCount) more")
                    .font(.caption2)
                    .foregroundStyle(.white.opacity(0.3))
                    .padding(.leading, 16)
                    .padding(.bottom, 2)
            }

            ForEach(visibleItems) { item in
                switch item {
                case .stepHeader(let step, let toolCount, let durationMs):
                    StepHeaderRow(step: step, toolCount: toolCount, durationMs: durationMs, isFirst: step == (visibleItems.compactMap { if case .stepHeader(let s, _, _) = $0 { return s } else { return nil } }.first ?? step))
                case .reasoning(_, _, let text):
                    ReasoningRow(text: text)
                case .toolCall(let call):
                    ToolTraceRow(call: call, isLive: true)
                }
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
    }
}

// MARK: - ToolTraceSummary (post-completion collapsed)

struct ToolTraceSummary: View {
    let trace: MessageTrace
    @State private var isExpanded = false

    private var summaryText: String {
        let toolCount = trace.toolCallCount
        let stepCount = trace.stepCount
        if toolCount > 0 {
            var text = "\(toolCount) tool\(toolCount == 1 ? "" : "s")"
            if stepCount >= 2 {
                text += ", \(stepCount) steps"
            }
            if trace.totalDurationMs > 0 {
                text += " \u{00B7} \(formatDuration(trace.totalDurationMs))"
            }
            return text
        }
        return "Reasoning trace"
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 2) {
            // Summary line — always visible
            Button {
                withAnimation(Constants.Animation.standard) {
                    isExpanded.toggle()
                }
            } label: {
                HStack(spacing: 6) {
                    Image(systemName: trace.toolCallCount > 0 ? "bolt.fill" : "brain.head.profile")
                        .font(.system(size: 9))
                        .foregroundStyle(.white.opacity(0.35))

                    Text(summaryText)
                        .font(.caption)
                        .foregroundStyle(.white.opacity(0.4))

                    Spacer()

                    Image(systemName: "chevron.right")
                        .font(.system(size: 8, weight: .semibold))
                        .foregroundStyle(.white.opacity(0.25))
                        .rotationEffect(.degrees(isExpanded ? 90 : 0))
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
                .modifier(TraceCardStyle())
            }
            .buttonStyle(.plain)

            // Expanded: step headers, reasoning + tool rows interleaved
            if isExpanded {
                VStack(alignment: .leading, spacing: 4) {
                    let items = trace.displayItems
                    ForEach(items) { item in
                        switch item {
                        case .stepHeader(let step, let toolCount, let durationMs):
                            StepHeaderRow(step: step, toolCount: toolCount, durationMs: durationMs, isFirst: item.id == items.first?.id)
                        case .reasoning(_, _, let text):
                            ReasoningRow(text: text)
                        case .toolCall(let call):
                            ToolTraceRow(call: call, isLive: false)
                        }
                    }
                }
                .transition(.opacity)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 2)
    }
}

// MARK: - StepHeaderRow

struct StepHeaderRow: View {
    let step: Int
    let toolCount: Int
    let durationMs: Int
    var isFirst: Bool = false

    var body: some View {
        HStack(spacing: 6) {
            Text("STEP \(step)")
                .font(.system(size: 10, weight: .medium))
                .tracking(0.4)
                .foregroundStyle(.white.opacity(0.3))

            if toolCount > 0 || durationMs > 0 {
                let parts = [
                    toolCount > 0 ? "\(toolCount) tool\(toolCount == 1 ? "" : "s")" : nil,
                    durationMs > 0 ? formatDuration(durationMs) : nil
                ].compactMap { $0 }

                Text(parts.joined(separator: " \u{00B7} "))
                    .font(.system(size: 10))
                    .monospacedDigit()
                    .foregroundStyle(.white.opacity(0.22))
            }

            Spacer()
        }
        .padding(.leading, 2)
        .padding(.top, isFirst ? 4 : 6)
        .padding(.bottom, 2)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// MARK: - ReasoningRow

struct ReasoningRow: View {
    let text: String

    var body: some View {
        VStack(alignment: .leading, spacing: 3) {
            Text("Reasoning")
                .font(.system(size: 9, weight: .medium))
                .foregroundStyle(.white.opacity(0.2))

            Text(text)
                .font(.system(size: 12))
                .foregroundStyle(.white.opacity(0.5))
                .lineLimit(3)
                .truncationMode(.head)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 8)
        .frame(maxWidth: .infinity, alignment: .leading)
        .modifier(TraceCardStyle())
    }
}

// MARK: - ToolTraceRow (single expandable tool call)

struct ToolTraceRow: View {
    let call: DisplayToolCall
    let isLive: Bool
    @State private var isExpanded = false

    private var isCompleted: Bool {
        call.status != .running
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Compact trigger row
            Button {
                guard isCompleted else { return }
                withAnimation(Constants.Animation.standard) {
                    isExpanded.toggle()
                }
            } label: {
                HStack(spacing: 6) {
                    ToolCategoryIcon(category: call.category)
                        .frame(width: 14)

                    Text(call.displayName)
                        .font(.system(size: 12, weight: .medium))
                        .foregroundStyle(.white.opacity(0.65))
                        .lineLimit(1)

                    if !call.inputSummary.isEmpty {
                        Text("\u{00B7}")
                            .font(.system(size: 11))
                            .foregroundStyle(.white.opacity(0.2))

                        Text(call.inputSummary)
                            .font(.system(size: 11))
                            .foregroundStyle(.white.opacity(0.35))
                            .lineLimit(1)
                    }

                    Spacer(minLength: 4)

                    if let ms = call.durationMs {
                        Text(formatDuration(ms))
                            .font(.system(size: 11))
                            .monospacedDigit()
                            .foregroundStyle(.white.opacity(0.25))
                    }

                    // Status indicator
                    Group {
                        switch call.status {
                        case .running:
                            SpinningRing()
                                .frame(width: 10, height: 10)
                        case .success:
                            Image(systemName: "checkmark")
                                .font(.system(size: 8, weight: .bold))
                                .foregroundStyle(.green.opacity(0.65))
                        case .error:
                            Image(systemName: "xmark")
                                .font(.system(size: 8, weight: .bold))
                                .foregroundStyle(.red.opacity(0.65))
                        case .timeout:
                            Image(systemName: "clock")
                                .font(.system(size: 8))
                                .foregroundStyle(.orange.opacity(0.65))
                        }
                    }
                    .frame(width: 12)

                    if isCompleted {
                        Image(systemName: "chevron.right")
                            .font(.system(size: 8, weight: .semibold))
                            .foregroundStyle(.white.opacity(0.2))
                            .rotationEffect(.degrees(isExpanded ? 90 : 0))
                    }
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 7)
            }
            .buttonStyle(.plain)
            .disabled(!isCompleted)

            // Expanded detail
            if isExpanded && isCompleted {
                VStack(alignment: .leading, spacing: 0) {
                    // Input section — KV pairs inside a contained box
                    if !call.inputDetail.isEmpty {
                        Text("Input")
                            .font(.system(size: 9, weight: .medium))
                            .foregroundStyle(.white.opacity(0.2))
                            .padding(.top, 8)
                            .padding(.bottom, 4)

                        VStack(alignment: .leading, spacing: 0) {
                            let sortedKeys = Array(call.inputDetail.keys.sorted().prefix(5))
                            ForEach(Array(sortedKeys.enumerated()), id: \.offset) { index, key in
                                HStack(alignment: .top, spacing: 0) {
                                    Text(key.replacingOccurrences(of: "_", with: " ").uppercased())
                                        .font(.system(size: 9, weight: .medium))
                                        .foregroundStyle(.white.opacity(0.3))
                                        .frame(width: 80, alignment: .leading)
                                        .padding(.leading, 10)

                                    Text(call.inputDetail[key] ?? "")
                                        .font(.system(size: 12))
                                        .foregroundStyle(.white.opacity(0.6))
                                        .lineLimit(3)
                                        .frame(maxWidth: .infinity, alignment: .leading)
                                        .padding(.trailing, 10)
                                }
                                .padding(.vertical, 7)

                                if index < sortedKeys.count - 1 {
                                    Divider()
                                        .overlay(Color.white.opacity(0.04))
                                }
                            }
                        }
                        .background(Color.white.opacity(0.025))
                        .clipShape(RoundedRectangle(cornerRadius: 6, style: .continuous))
                        .overlay(
                            RoundedRectangle(cornerRadius: 6, style: .continuous)
                                .strokeBorder(Color.white.opacity(0.04), lineWidth: 0.5)
                        )
                    }

                    // Error section — only shown for errors
                    if let error = call.error, !error.isEmpty {
                        Text("Error")
                            .font(.system(size: 9, weight: .medium))
                            .foregroundStyle(.red.opacity(0.35))
                            .padding(.top, 8)
                            .padding(.bottom, 4)

                        VStack(alignment: .leading, spacing: 4) {
                            if let errorType = call.errorType, !errorType.isEmpty {
                                Text(errorType)
                                    .font(.system(size: 12, weight: .semibold))
                                    .foregroundStyle(.red.opacity(0.6))
                            }
                            Text(error)
                                .font(.system(size: 12))
                                .foregroundStyle(.red.opacity(0.5))
                                .lineLimit(4)
                        }
                        .padding(.horizontal, 10)
                        .padding(.vertical, 8)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(Color.red.opacity(0.03))
                        .clipShape(RoundedRectangle(cornerRadius: 6, style: .continuous))
                    }

                    // Duration footer
                    if let ms = call.durationMs {
                        Text("Duration: \(formatDuration(ms))")
                            .font(.system(size: 10))
                            .foregroundStyle(.white.opacity(0.2))
                            .padding(.top, 6)
                    }
                }
                .padding(.horizontal, 10)
                .padding(.bottom, 8)
                .padding(.top, 2)
                .transition(.opacity)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .modifier(TraceCardStyle())
    }
}

// MARK: - ToolCategoryIcon

struct ToolCategoryIcon: View {
    let category: String

    private var systemName: String {
        switch category {
        case "search": return "magnifyingglass"
        case "file": return "doc.text"
        case "github": return "arrow.triangle.branch"
        case "analytics": return "chart.bar.xaxis"
        case "email": return "envelope"
        case "drive": return "externaldrive"
        case "browser": return "globe"
        case "calendar": return "calendar"
        case "sheets": return "tablecells"
        case "voice": return "waveform"
        case "image": return "photo"
        case "video": return "film"
        case "coding": return "chevron.left.forwardslash.chevron.right"
        case "research": return "book"
        default: return "wrench"
        }
    }

    var body: some View {
        Image(systemName: systemName)
            .font(.system(size: 10))
            .foregroundStyle(.white.opacity(0.45))
    }
}
