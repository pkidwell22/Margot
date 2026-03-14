import SwiftUI
@preconcurrency import MarkdownUI

struct SkillDetailView: View {
    let skill: SkillSummary
    var dismissToChat: () -> Void

    @Environment(ChatViewModel.self) private var chatViewModel
    @State private var detail: SkillDetail?
    @State private var isLoadingDetail = false
    @State private var detailError: String?

    private var isQueued: Bool {
        chatViewModel.queuedSkills.contains(where: { $0.name == skill.name })
    }

    private var hasActivationData: Bool {
        (skill.triggers?.isEmpty == false)
        || (skill.domains?.isEmpty == false)
        || (skill.tags?.isEmpty == false)
    }

    var body: some View {
        List {
            // Header
            Section {
                Text(skill.description)
                    .font(.body)
                badgeRow
            }

            // Use In Chat
            Section {
                Button {
                    chatViewModel.ensureSkillQueued(skill)
                    dismissToChat()
                } label: {
                    HStack {
                        Image(systemName: isQueued ? "checkmark.circle.fill" : "text.badge.plus")
                        Text(isQueued ? "Queued" : "Use In Chat")
                        Spacer()
                    }
                }
                .disabled(isQueued)
            }

            // Details
            Section("Details") {
                if let archetype = skill.archetype {
                    LabeledContent("Type", value: archetypeDisplayName(archetype))
                }
                if let agents = skill.agentTypes, !agents.isEmpty {
                    LabeledContent("Agents", value: agents.joined(separator: ", "))
                }
                if let commands = skill.slashCommands, !commands.isEmpty {
                    LabeledContent("Slash Commands", value: commands.map { "/\($0)" }.joined(separator: ", "))
                }
            }

            // Activation
            if hasActivationData {
                Section("Activation") {
                    if let triggers = skill.triggers, !triggers.isEmpty {
                        LabeledContent("Triggers") {
                            ChipFlow(items: triggers)
                        }
                    }
                    if let domains = skill.domains, !domains.isEmpty {
                        LabeledContent("Domains") {
                            ChipFlow(items: domains)
                        }
                    }
                    if let tags = skill.tags, !tags.isEmpty {
                        LabeledContent("Tags") {
                            ChipFlow(items: tags)
                        }
                    }
                }
            }

            // Instructions
            Section("Instructions") {
                if isLoadingDetail {
                    ProgressView()
                } else if let detail {
                    Markdown(detail.content)
                        .markdownTextStyle {
                            ForegroundColor(.secondary)
                        }
                } else if let detailError {
                    VStack(spacing: 8) {
                        Text(detailError)
                            .foregroundStyle(.red)
                        Button("Retry") {
                            Task { await loadDetail() }
                        }
                    }
                }
            }

            // Resources
            if skill.hasScripts || skill.hasReferences {
                Section("Resources") {
                    if skill.hasScripts {
                        LabeledContent("Scripts", value: "Attached")
                    }
                    if skill.hasReferences {
                        LabeledContent("References", value: "Attached")
                    }
                }
            }
        }
        .listStyle(.insetGrouped)
        .navigationTitle(skill.name)
        .navigationBarTitleDisplayMode(.inline)
        .task { await loadDetail() }
    }

    // MARK: - Subviews

    @ViewBuilder
    private var badgeRow: some View {
        let badges = buildBadges()
        if !badges.isEmpty {
            HStack(spacing: 6) {
                ForEach(badges, id: \.self) { badge in
                    Text(badge)
                        .font(.caption2)
                        .padding(.horizontal, 6)
                        .padding(.vertical, 2)
                        .background(.secondary.opacity(0.2))
                        .clipShape(Capsule())
                }
            }
        }
    }

    private func buildBadges() -> [String] {
        var badges: [String] = []
        if let archetype = skill.archetype {
            badges.append(archetypeDisplayName(archetype))
        }
        if skill.forceInject { badges.append("Force") }
        if skill.availableOnly { badges.append("Available") }
        if skill.slashCommands?.isEmpty == false { badges.append("Slash") }
        return badges
    }

    // MARK: - Loading

    private func loadDetail() async {
        isLoadingDetail = true
        detailError = nil
        do {
            detail = try await SkillsService.shared.fetchSkillDetail(name: skill.name)
        } catch {
            detailError = "Failed to load: \(error.localizedDescription)"
        }
        isLoadingDetail = false
    }

    private func archetypeDisplayName(_ archetype: String) -> String {
        switch archetype {
        case "regular": return "Regular"
        case "browser": return "Browser"
        case "marketing": return "Marketing"
        case "email_labels": return "Email Labels"
        default:
            return archetype
                .replacingOccurrences(of: "_", with: " ")
                .capitalized
        }
    }
}

// MARK: - ChipFlow

private struct ChipFlow: View {
    let items: [String]

    var body: some View {
        FlowLayout(spacing: 4) {
            ForEach(items, id: \.self) { item in
                Text(item)
                    .font(.caption)
                    .padding(.horizontal, 8)
                    .padding(.vertical, 3)
                    .background(.secondary.opacity(0.15))
                    .clipShape(Capsule())
            }
        }
    }
}

/// Simple horizontal wrapping layout for chips
private struct FlowLayout: Layout {
    var spacing: CGFloat = 4

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let result = arrange(proposal: proposal, subviews: subviews)
        return result.size
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        let result = arrange(proposal: proposal, subviews: subviews)
        for (index, position) in result.positions.enumerated() {
            subviews[index].place(
                at: CGPoint(x: bounds.minX + position.x, y: bounds.minY + position.y),
                proposal: .unspecified
            )
        }
    }

    private func arrange(proposal: ProposedViewSize, subviews: Subviews) -> (size: CGSize, positions: [CGPoint]) {
        let maxWidth = proposal.width ?? .infinity
        var positions: [CGPoint] = []
        var x: CGFloat = 0
        var y: CGFloat = 0
        var rowHeight: CGFloat = 0
        var totalHeight: CGFloat = 0

        for subview in subviews {
            let size = subview.sizeThatFits(.unspecified)
            if x + size.width > maxWidth && x > 0 {
                x = 0
                y += rowHeight + spacing
                rowHeight = 0
            }
            positions.append(CGPoint(x: x, y: y))
            rowHeight = max(rowHeight, size.height)
            x += size.width + spacing
            totalHeight = y + rowHeight
        }

        return (CGSize(width: maxWidth, height: totalHeight), positions)
    }
}

#Preview {
    NavigationStack {
        SkillDetailView(
            skill: SkillSummary(
                name: "deep-research",
                description: "Multi-agent deep research with cross-pollination",
                archetype: "regular",
                slashCommands: ["deep-research"],
                triggers: ["research", "investigate"],
                tags: ["research", "analysis"],
                forceInject: false
            ),
            dismissToChat: {}
        )
        .environment(ChatViewModel())
    }
}
