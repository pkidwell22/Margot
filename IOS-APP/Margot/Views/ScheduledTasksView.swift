import SwiftUI

struct ScheduledTask: Identifiable {
    let id: String
    let name: String
    let description: String
    let schedule: String
    let status: TaskStatus
    let lastRun: String
    let nextRun: String

    enum TaskStatus: String {
        case active, paused, failed

        var color: Color {
            switch self {
            case .active: return Color(hex: "22c55e")
            case .paused: return Color(hex: "f59e0b")
            case .failed: return Color(hex: "dc2626")
            }
        }

        var label: String {
            rawValue.capitalized
        }
    }
}

private let dummyTasks: [ScheduledTask] = [
    .init(id: "1", name: "Daily Analytics Report", description: "Export GA4 metrics to Sheets", schedule: "Daily · 8:00 AM", status: .active, lastRun: "Today, 8:00 AM", nextRun: "Tomorrow, 8:00 AM"),
    .init(id: "2", name: "Weekly SEO Audit", description: "Crawl site and check rankings", schedule: "Mon · 6:00 AM", status: .active, lastRun: "Feb 24, 6:00 AM", nextRun: "Mar 3, 6:00 AM"),
    .init(id: "3", name: "Social Media Digest", description: "Summarize mentions", schedule: "Daily · 9:00 PM", status: .active, lastRun: "Today, 9:00 PM", nextRun: "Tomorrow, 9:00 PM"),
    .init(id: "4", name: "Product Inventory Sync", description: "Sync Merchant Center products", schedule: "Every 6h", status: .active, lastRun: "Today, 2:00 PM", nextRun: "Today, 8:00 PM"),
    .init(id: "5", name: "Email Campaign Follow-up", description: "Send reminder emails", schedule: "Wed · 10:00 AM", status: .paused, lastRun: "Feb 19, 10:00 AM", nextRun: "—"),
    .init(id: "6", name: "Competitor Price Monitor", description: "Scrape pricing pages", schedule: "Every 12h", status: .failed, lastRun: "Feb 24, 6:00 PM", nextRun: "Retry pending"),
]

struct ScheduledTasksView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var searchText = ""

    private var filteredTasks: [ScheduledTask] {
        if searchText.isEmpty { return dummyTasks }
        return dummyTasks.filter {
            $0.name.localizedCaseInsensitiveContains(searchText) ||
            $0.description.localizedCaseInsensitiveContains(searchText)
        }
    }

    private var counts: (active: Int, paused: Int, failed: Int) {
        (
            active: dummyTasks.filter { $0.status == .active }.count,
            paused: dummyTasks.filter { $0.status == .paused }.count,
            failed: dummyTasks.filter { $0.status == .failed }.count
        )
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 0) {
                    // Stats row
                    HStack(spacing: 20) {
                        StatPill(count: counts.active, label: "Active", color: Color(hex: "22c55e"))
                        StatPill(count: counts.paused, label: "Paused", color: Color(hex: "f59e0b"))
                        StatPill(count: counts.failed, label: "Failed", color: Color(hex: "dc2626"))
                        Spacer()
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 12)
                    .padding(.bottom, 16)

                    // Search
                    HStack(spacing: 8) {
                        Image(systemName: "magnifyingglass")
                            .font(.system(size: 14))
                            .foregroundStyle(.white.opacity(0.3))
                        TextField("Search tasks...", text: $searchText)
                            .font(.custom("BricolageGrotesque-Regular", size: 15))
                            .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                    }
                    .padding(.horizontal, 14)
                    .padding(.vertical, 10)
                    .background(Color.white.opacity(0.04))
                    .clipShape(RoundedRectangle(cornerRadius: 10))
                    .overlay(
                        RoundedRectangle(cornerRadius: 10)
                            .strokeBorder(Color.white.opacity(0.08), lineWidth: 1)
                    )
                    .padding(.horizontal, 16)
                    .padding(.bottom, 16)

                    // Task cards
                    LazyVStack(spacing: 10) {
                        ForEach(filteredTasks) { task in
                            TaskCard(task: task)
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.bottom, 24)
                }
            }
            .background(Constants.UI.backgroundMain)
            .navigationTitle("Scheduled Tasks")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button(action: { dismiss() }) {
                        Image(systemName: "chevron.left")
                            .font(.system(size: 16, weight: .medium))
                            .foregroundStyle(.white.opacity(0.7))
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button(action: {}) {
                        Image(systemName: "plus")
                            .font(.system(size: 16, weight: .medium))
                            .foregroundStyle(.white.opacity(0.7))
                    }
                }
            }
            .toolbarBackground(Constants.UI.backgroundMain, for: .navigationBar)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
        }
    }
}

// MARK: - Subviews

private struct StatPill: View {
    let count: Int
    let label: String
    let color: Color

    var body: some View {
        HStack(spacing: 4) {
            Text("\(count)")
                .font(.custom("BricolageGrotesque-SemiBold", size: 14))
                .foregroundStyle(color)
            Text(label)
                .font(.custom("BricolageGrotesque-Regular", size: 12))
                .foregroundStyle(.white.opacity(0.5))
        }
    }
}

private struct TaskCard: View {
    let task: ScheduledTask

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Top row: name + status
            HStack(alignment: .top) {
                Text(task.name)
                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                    .foregroundStyle(.white.opacity(0.9))
                    .lineLimit(1)
                Spacer()
                Text(task.status.label)
                    .font(.custom("BricolageGrotesque-Medium", size: 12))
                    .foregroundStyle(task.status.color)
            }

            // Description
            Text(task.description)
                .font(.custom("BricolageGrotesque-Regular", size: 13))
                .foregroundStyle(.white.opacity(0.4))
                .lineLimit(1)

            // Bottom row: schedule + last run
            HStack {
                Text(task.schedule)
                    .font(.custom("BricolageGrotesque-Regular", size: 12))
                    .foregroundStyle(.white.opacity(0.5))
                Spacer()
                Text(task.lastRun)
                    .font(.custom("BricolageGrotesque-Regular", size: 12))
                    .foregroundStyle(.white.opacity(0.35))
            }
        }
        .padding(16)
        .background(Color.white.opacity(0.03))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(
            RoundedRectangle(cornerRadius: 12)
                .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
        )
    }
}

// MARK: - Preview

#Preview {
    ScheduledTasksView()
        .preferredColorScheme(.dark)
}
