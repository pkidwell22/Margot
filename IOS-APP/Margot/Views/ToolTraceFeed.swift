import SwiftUI

// MARK: - Shared Helpers

private func formatDuration(_ ms: Int) -> String {
    if ms < 1000 { return "\(ms)ms" }
    return String(format: "%.1fs", Double(ms) / 1000.0)
}

// MARK: - Timeline Connector

private struct TimelineConnector: View {
    var body: some View {
        Rectangle()
            .fill(Color.white.opacity(0.06))
            .frame(width: 1, height: 6)
            .padding(.leading, 6)
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// MARK: - Shimmer Modifier
//
// Matches desktop trace-shimmer: a text-color gradient sweeps across the label.
// Desktop gradient: 0.58 → 0.98 → 1.0 → 0.98 → 0.58 at stops 0/35/50/65/100%
// Background-size 220%, animates position from 100% to -120% over 1.8s linear.

private struct ShimmerModifier: ViewModifier {
    @State private var animating = false

    func body(content: Content) -> some View {
        content
            .overlay(
                GeometryReader { geo in
                    let width = geo.size.width
                    let gradientWidth = width * 2.2
                    let travel = width + gradientWidth  // full sweep distance

                    LinearGradient(
                        stops: [
                            .init(color: .white.opacity(0.58), location: 0),
                            .init(color: .white.opacity(0.98), location: 0.35),
                            .init(color: .white.opacity(1.0),  location: 0.5),
                            .init(color: .white.opacity(0.98), location: 0.65),
                            .init(color: .white.opacity(0.58), location: 1),
                        ],
                        startPoint: .leading,
                        endPoint: .trailing
                    )
                    .frame(width: gradientWidth)
                    .offset(x: animating ? width : -gradientWidth)
                }
                .mask(content)
            )
            .onAppear {
                withAnimation(.linear(duration: 1.8).repeatForever(autoreverses: false)) {
                    animating = true
                }
            }
    }
}

// MARK: - ToolTraceFeed (live, during streaming)

struct ToolTraceFeed: View {
    let toolCalls: [LiveToolCall]
    let reasoningSegments: [ReasoningSegment]
    var optimisticNextStep: Int? = nil

    /// A reasoning row is "running" if its step has running tools or no tools yet
    private func isReasoningRunning(step: Int) -> Bool {
        let stepTools = toolCalls.filter { $0.step == step }
        if stepTools.isEmpty { return true }  // reasoning arrived, tools haven't started
        return stepTools.contains { $0.status == .running }
    }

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

            if let seg = reasoningSegments.first(where: { $0.step == step }) {
                // Upgrade-in-place: prefer provider text when meaningful, else synthetic
                let displayText = seg.providerUnlocked && !seg.providerText.isEmpty
                    ? seg.providerText : seg.text
                let questionTitle = ReasoningHelpers.extractQuestion(from: seg.text.isEmpty ? seg.providerText : seg.text)

                if !displayText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    items.append(.reasoning(
                        id: seg.id, step: seg.step, text: displayText,
                        questionTitle: questionTitle, hasOpaque: seg.hasOpaque
                    ))
                } else if seg.hasOpaque {
                    items.append(.reasoning(
                        id: seg.id, step: seg.step, text: "",
                        questionTitle: nil, hasOpaque: true
                    ))
                }
            }
            for call in stepTools {
                items.append(.toolCall(call.asDisplay))
            }
        }

        // Optimistic next-step placeholder — shows a step header while waiting for the next step
        if let nextStep = optimisticNextStep, !stepNumbers.contains(nextStep) {
            items.append(.stepHeader(step: nextStep, toolCount: 0, durationMs: 0))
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
                    .padding(.leading, 10)
                    .padding(.bottom, 2)
            }

            ForEach(visibleItems, id: \.id) { item in
                Group {
                    switch item {
                    case .stepHeader(let step, let toolCount, let durationMs):
                        StepHeaderRow(step: step, toolCount: toolCount, durationMs: durationMs, isFirst: step == (visibleItems.compactMap { if case .stepHeader(let s, _, _) = $0 { return s } else { return nil } }.first ?? step))
                    case .reasoning(_, let step, let text, let questionTitle, let hasOpaque):
                        ReasoningRow(text: text, questionTitle: questionTitle, hasOpaque: hasOpaque, isRunning: isReasoningRunning(step: step))
                    case .toolCall(let call):
                        ToolTraceRow(call: call, isLive: true)
                    }
                }
                .transition(.asymmetric(
                    insertion: .opacity.combined(with: .move(edge: .bottom)),
                    removal: .opacity
                ))
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
        .animation(.easeOut(duration: 0.18), value: visibleItems.map(\.id))
    }
}

// MARK: - ToolTraceSummary (post-completion collapsed)

struct ToolTraceSummary: View {
    let displayItems: [DisplayTraceItem]
    @State private var isExpanded = false

    /// Legacy initializer: derive display items from MessageTrace.
    init(trace: MessageTrace) {
        self.displayItems = trace.displayItems
    }

    /// Parts-based initializer: use pre-computed display items (CONV-001).
    init(items: [DisplayTraceItem]) {
        self.displayItems = items
    }

    private var summaryText: String {
        let toolCalls = displayItems.compactMap { item -> DisplayToolCall? in
            if case .toolCall(let call) = item { return call }
            return nil
        }
        let toolCount = toolCalls.count
        let totalDurationMs = toolCalls.compactMap(\.durationMs).reduce(0, +)
        if toolCount > 0 {
            var text = "\(toolCount) tool\(toolCount == 1 ? "" : "s")"
            if totalDurationMs > 0 {
                text += " \u{00B7} \(formatDuration(totalDurationMs))"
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
            }
            .buttonStyle(.plain)

            // Expanded: step headers, reasoning + tool rows interleaved
            if isExpanded {
                VStack(alignment: .leading, spacing: 4) {
                    let items = displayItems
                    ForEach(Array(items.enumerated()), id: \.element.id) { _, item in
                        Group {
                            switch item {
                            case .stepHeader(let step, let toolCount, let durationMs):
                                StepHeaderRow(step: step, toolCount: toolCount, durationMs: durationMs, isFirst: item.id == items.first?.id)
                            case .reasoning(_, _, let text, let questionTitle, let hasOpaque):
                                ReasoningRow(text: text, questionTitle: questionTitle, hasOpaque: hasOpaque)
                            case .toolCall(let call):
                                ToolTraceRow(call: call, isLive: false)
                            }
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
                .foregroundStyle(.white.opacity(0.35))

            if toolCount > 0 || durationMs > 0 {
                let parts = [
                    toolCount > 0 ? "\(toolCount) tool\(toolCount == 1 ? "" : "s")" : nil,
                    durationMs > 0 ? formatDuration(durationMs) : nil
                ].compactMap { $0 }

                Text(parts.joined(separator: " \u{00B7} "))
                    .font(.system(size: 10))
                    .monospacedDigit()
                    .foregroundStyle(.white.opacity(0.25))
            }

            Spacer()
        }
        .padding(.leading, 2)
        .padding(.top, isFirst ? 4 : 6)
        .padding(.bottom, 2)
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// MARK: - Trace Row Container (shared wrapper for reasoning + tool rows)

/// Shared outer container providing full-width frame.
/// Both ReasoningRow and ToolTraceRow use this to guarantee identical structure.
private struct TraceRowContainer<Content: View>: View {
    @ViewBuilder let content: Content

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            content
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

// MARK: - ReasoningRow

struct ReasoningRow: View {
    let text: String
    var questionTitle: String? = nil
    var hasOpaque: Bool = false
    var isRunning: Bool = false
    @State private var isExpanded = false

    private var hasContent: Bool {
        !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
    }

    private var headerText: String {
        if let q = questionTitle {
            let truncated = q.count > 60 ? String(q.prefix(57)) + "..." : q
            return "Thinking \"\(truncated)\""
        }
        return "Reasoning"
    }

    var body: some View {
        TraceRowContainer {
            // Trigger row — always visible
            Button {
                guard hasContent || hasOpaque else { return }
                withAnimation(Constants.Animation.standard) {
                    isExpanded.toggle()
                }
            } label: {
                HStack(spacing: 6) {
                    // Reserve 14pt icon slot for alignment with tool rows
                    Color.clear
                        .frame(width: 14, height: 1)

                    if isRunning {
                        Text(headerText)
                            .font(.system(size: 9, weight: .medium))
                            .foregroundStyle(.white.opacity(0.88))
                            .lineLimit(1)
                            .modifier(ShimmerModifier())
                    } else {
                        Text(headerText)
                            .font(.system(size: 9, weight: .medium))
                            .foregroundStyle(.white.opacity(0.28))
                            .lineLimit(1)
                    }

                    Spacer(minLength: 4)

                    if hasContent || hasOpaque {
                        Image(systemName: "chevron.right")
                            .font(.system(size: 8, weight: .semibold))
                            .foregroundStyle(.white.opacity(0.2))
                            .rotationEffect(.degrees(isExpanded ? 90 : 0))
                    }
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
            }
            .buttonStyle(.plain)

            // Expanded content
            if isExpanded {
                VStack(alignment: .leading, spacing: 3) {
                    if hasContent {
                        Text(text)
                            .font(.system(size: 12))
                            .foregroundStyle(.white.opacity(0.5))
                    }

                    if hasOpaque && !hasContent {
                        Text("Model reasoning was redacted by the provider")
                            .font(.system(size: 11))
                            .italic()
                            .foregroundStyle(.white.opacity(0.35))
                    }
                }
                .padding(.horizontal, 10)
                .padding(.bottom, 6)
                .transition(.opacity)
            }
        }
    }
}

// MARK: - ToolTraceRow (single expandable tool call)

struct ToolTraceRow: View {
    let call: DisplayToolCall
    let isLive: Bool
    @State private var isExpanded = false

    private static let hiddenIconCategories: Set<String> = ["search", "analytics", "email", "file"]

    private var isCompleted: Bool {
        call.status != .running
    }

    var body: some View {
        TraceRowContainer {
            // Compact trigger row
            Button {
                guard isCompleted else { return }
                withAnimation(Constants.Animation.standard) {
                    isExpanded.toggle()
                }
            } label: {
                HStack(spacing: 6) {
                    // Always reserve 14pt for icon slot — prevents column shift
                    if Self.hiddenIconCategories.contains(call.category) {
                        Color.clear
                            .frame(width: 14, height: 1)
                    } else {
                        ToolCategoryIcon(category: call.category)
                            .frame(width: 14)
                    }

                    if call.status == .running {
                        Text(call.displayName)
                            .font(.system(size: 12, weight: .medium))
                            .foregroundStyle(.white.opacity(0.88))
                            .lineLimit(1)
                            .modifier(ShimmerModifier())
                    } else {
                        Text(call.displayName)
                            .font(.system(size: 12, weight: .medium))
                            .foregroundStyle(.white.opacity(0.72))
                            .lineLimit(1)
                    }

                    if !call.inputSummary.isEmpty {
                        Text("\u{00B7}")
                            .font(.system(size: 11))
                            .foregroundStyle(.white.opacity(0.2))

                        Text(call.inputSummary)
                            .font(.system(size: 11))
                            .foregroundStyle(.white.opacity(0.46))
                            .lineLimit(1)
                    }

                    Spacer(minLength: 4)

                    if let ms = call.durationMs {
                        Text(formatDuration(ms))
                            .font(.system(size: 11))
                            .monospacedDigit()
                            .foregroundStyle(.white.opacity(0.25))
                    }

                    // Status indicator — only shown for error/timeout (running conveyed by shimmer, success implied by duration)
                    if call.status == .error || call.status == .timeout {
                        Group {
                            switch call.status {
                            case .error:
                                Image(systemName: "xmark")
                                    .font(.system(size: 8, weight: .bold))
                                    .foregroundStyle(.red.opacity(0.65))
                            case .timeout:
                                Image(systemName: "clock")
                                    .font(.system(size: 8))
                                    .foregroundStyle(.orange.opacity(0.65))
                            default:
                                EmptyView()
                            }
                        }
                        .frame(width: 12)
                    }

                    if isCompleted {
                        Image(systemName: "chevron.right")
                            .font(.system(size: 8, weight: .semibold))
                            .foregroundStyle(.white.opacity(0.2))
                            .rotationEffect(.degrees(isExpanded ? 90 : 0))
                    }
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 6)
            }
            .buttonStyle(.plain)
            .disabled(!isCompleted)

            // Expanded detail
            if isExpanded && isCompleted {
                ToolDetailInputView(call: call)
                    .padding(.horizontal, 10)
                    .padding(.bottom, 8)
                    .padding(.top, 2)
                    .transition(.opacity)
            }
        }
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
