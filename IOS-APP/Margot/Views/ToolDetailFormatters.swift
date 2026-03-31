import SwiftUI
@preconcurrency import MarkdownUI

// MARK: - Router View

/// Category-specific detail view for expanded tool calls.
struct ToolDetailInputView: View {
    let call: DisplayToolCall

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            switch call.category {
            case "search":
                SearchDetailView(call: call)
            case "analytics":
                AnalyticsDetailView(call: call)
            case "email":
                EmailDetailView(call: call)
            default:
                GenericDetailView(call: call)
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
            }

            // Duration footer
            if let ms = call.durationMs {
                Text("Duration: \(formatDuration(ms))")
                    .font(.system(size: 10))
                    .foregroundStyle(.white.opacity(0.2))
                    .padding(.top, 6)
            }
        }
    }

    private func formatDuration(_ ms: Int) -> String {
        if ms < 1000 { return "\(ms)ms" }
        return String(format: "%.1fs", Double(ms) / 1000.0)
    }
}

// MARK: - Search Detail View

private struct SearchDetailView: View {
    let call: DisplayToolCall

    var body: some View {
        if !call.inputDetail.isEmpty {
            Text("Input")
                .font(.system(size: 9, weight: .medium))
                .foregroundStyle(.white.opacity(0.2))
                .padding(.top, 8)
                .padding(.bottom, 4)

            DetailKVList(details: call.inputDetail)
        }

        if let output = call.outputSummary, !output.isEmpty {
            Text("Results")
                .font(.system(size: 9, weight: .medium))
                .foregroundStyle(.white.opacity(0.2))
                .padding(.top, 8)
                .padding(.bottom, 4)

            Text(output)
                .font(.system(size: 12))
                .foregroundStyle(.white.opacity(0.82))
                .lineLimit(4)
        }
    }
}

// MARK: - Analytics Detail View

private struct AnalyticsDetailView: View {
    let call: DisplayToolCall

    private var dateRange: String? {
        let start = call.inputDetail["start_date"] ?? call.inputDetail["startDate"]
        let end = call.inputDetail["end_date"] ?? call.inputDetail["endDate"]
        guard let start, let end else { return nil }
        return formatDateRange(start: start, end: end)
    }

    private var metricCount: String? {
        if let metrics = call.inputDetail["metrics"] {
            let count = metrics.split(separator: ",").count
            return "\(count) metric\(count == 1 ? "" : "s")"
        }
        return nil
    }

    private var propertyId: String? {
        call.inputDetail["property_id"] ?? call.inputDetail["propertyId"]
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if let range = dateRange {
                HStack(spacing: 4) {
                    Image(systemName: "calendar")
                        .font(.system(size: 10))
                        .foregroundStyle(.white.opacity(0.35))
                    Text(range)
                        .font(.system(size: 12))
                        .foregroundStyle(.white.opacity(0.82))
                }
            }

            if let count = metricCount {
                HStack(spacing: 4) {
                    Image(systemName: "chart.bar")
                        .font(.system(size: 10))
                        .foregroundStyle(.white.opacity(0.35))
                    Text(count)
                        .font(.system(size: 12))
                        .foregroundStyle(.white.opacity(0.82))
                }
            }

            if let pid = propertyId {
                HStack(spacing: 4) {
                    Image(systemName: "number")
                        .font(.system(size: 10))
                        .foregroundStyle(.white.opacity(0.35))
                    Text("Property \(pid)")
                        .font(.system(size: 11))
                        .foregroundStyle(.white.opacity(0.5))
                }
            }
        }
        .padding(.top, 8)
    }

    private func formatDateRange(start: String, end: String) -> String {
        let formatter = DateFormatter()
        formatter.dateFormat = "yyyy-MM-dd"
        let displayFormatter = DateFormatter()
        displayFormatter.dateFormat = "MMM d"

        if let startDate = formatter.date(from: start),
           let endDate = formatter.date(from: end) {
            return "\(displayFormatter.string(from: startDate)) – \(displayFormatter.string(from: endDate))"
        }
        return "\(start) – \(end)"
    }
}

// MARK: - Email Detail View

private struct EmailDetailView: View {
    let call: DisplayToolCall

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            if let to = call.inputDetail["to"], !to.isEmpty {
                HStack(spacing: 4) {
                    Text("TO")
                        .font(.system(size: 9, weight: .medium))
                        .foregroundStyle(.white.opacity(0.42))
                    Text(to)
                        .font(.system(size: 12))
                        .foregroundStyle(.white.opacity(0.82))
                        .lineLimit(1)
                }
            }

            if let subject = call.inputDetail["subject"], !subject.isEmpty {
                HStack(spacing: 4) {
                    Text("SUBJ")
                        .font(.system(size: 9, weight: .medium))
                        .foregroundStyle(.white.opacity(0.42))
                    Text(subject)
                        .font(.system(size: 12))
                        .foregroundStyle(.white.opacity(0.82))
                        .lineLimit(2)
                }
            }

            if let body = call.inputDetail["body"], !body.isEmpty {
                Markdown(body)
                    .markdownTheme(.traceDetail)
                    .padding(.top, 4)
            }
        }
        .padding(.top, 8)
    }
}

// MARK: - Generic Detail View

struct GenericDetailView: View {
    let call: DisplayToolCall

    var body: some View {
        if !call.inputDetail.isEmpty {
            Text("Input")
                .font(.system(size: 9, weight: .medium))
                .foregroundStyle(.white.opacity(0.2))
                .padding(.top, 8)
                .padding(.bottom, 4)

            DetailKVList(details: call.inputDetail)
        }
    }
}

// MARK: - Shared KV List

private struct DetailKVList: View {
    let details: [String: String]

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            let sortedKeys = Array(details.keys.sorted().prefix(5))
            ForEach(Array(sortedKeys.enumerated()), id: \.offset) { index, key in
                HStack(alignment: .top, spacing: 0) {
                    Text(key.replacingOccurrences(of: "_", with: " ").uppercased())
                        .font(.system(size: 9, weight: .medium))
                        .foregroundStyle(.white.opacity(0.42))
                        .frame(width: 80, alignment: .leading)
                        .padding(.leading, 10)

                    Text(details[key] ?? "")
                        .font(.system(size: 12))
                        .foregroundStyle(.white.opacity(0.82))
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
    }
}

// MARK: - Trace Detail Markdown Theme

extension MarkdownUI.Theme {
    @MainActor
    static var traceDetail: Theme {
        Theme()
            .text {
                ForegroundColor(.white.opacity(0.64))
                FontSize(12)
            }
            .paragraph { config in
                config.label
                    .markdownMargin(top: 2, bottom: 2)
            }
            .strong {
                ForegroundColor(.white.opacity(0.72))
            }
            .link {
                ForegroundColor(.white.opacity(0.9))
            }
            .code {
                FontFamilyVariant(.monospaced)
                FontSize(11)
                ForegroundColor(.white.opacity(0.9))
            }
    }
}
