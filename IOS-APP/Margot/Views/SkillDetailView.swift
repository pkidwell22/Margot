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

    private var detailItems: [(String, String)] {
        var items: [(String, String)] = []
        if let archetype = skill.archetype {
            items.append(("Type", archetypeDisplayName(archetype)))
        }
        if let agents = skill.agentTypes, !agents.isEmpty {
            items.append(("Agents", agents.joined(separator: ", ")))
        }
        if let commands = skill.slashCommands, !commands.isEmpty {
            items.append(("Slash Commands", commands.map { "/\($0)" }.joined(separator: ", ")))
        }
        return items
    }

    private var activationItems: [(String, [String])] {
        var items: [(String, [String])] = []
        if let triggers = skill.triggers, !triggers.isEmpty {
            items.append(("Triggers", triggers))
        }
        if let domains = skill.domains, !domains.isEmpty {
            items.append(("Domains", domains))
        }
        if let tags = skill.tags, !tags.isEmpty {
            items.append(("Tags", tags))
        }
        return items
    }

    var body: some View {
        ScrollView {
            VStack(spacing: 0) {
                // Description card
                VStack(alignment: .leading, spacing: 0) {
                    Text(skill.description)
                        .font(.system(size: 14))
                        .foregroundStyle(.white.opacity(0.7))

                    let badges = buildBadges()
                    if !badges.isEmpty {
                        HStack(spacing: 6) {
                            ForEach(badges, id: \.self) { badge in
                                Text(badge)
                                    .font(.caption2)
                                    .foregroundStyle(.white.opacity(0.5))
                                    .padding(.horizontal, 8)
                                    .padding(.vertical, 3)
                                    .background(Color.white.opacity(0.06))
                                    .clipShape(Capsule())
                            }
                        }
                        .padding(.top, 10)
                    }
                }
                .cardStyle()
                .padding(.top, 16)

                // Use In Chat button
                Button {
                    chatViewModel.ensureSkillQueued(skill)
                    dismissToChat()
                } label: {
                    HStack {
                        Image(systemName: isQueued ? "checkmark.circle.fill" : "text.badge.plus")
                            .foregroundStyle(isQueued ? .green.opacity(0.8) : .blue)
                        Text(isQueued ? "Queued" : "Use In Chat")
                            .font(.custom("BricolageGrotesque-Medium", size: 15))
                            .foregroundStyle(isQueued ? .white.opacity(0.5) : .blue)
                        Spacer()
                    }
                }
                .disabled(isQueued)
                .cardStyle()
                .padding(.top, 12)

                // Details section
                if !detailItems.isEmpty {
                    sectionHeader("DETAILS")

                    VStack(alignment: .leading, spacing: 0) {
                        ForEach(Array(detailItems.enumerated()), id: \.offset) { index, item in
                            HStack {
                                Text(item.0)
                                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                Spacer()
                                Text(item.1)
                                    .font(.system(size: 13))
                                    .foregroundStyle(.white.opacity(0.35))
                            }

                            if index < detailItems.count - 1 {
                                settingsDivider
                            }
                        }
                    }
                    .cardStyle()
                }

                // Activation section
                if hasActivationData {
                    sectionHeader("ACTIVATION")

                    VStack(alignment: .leading, spacing: 0) {
                        ForEach(Array(activationItems.enumerated()), id: \.offset) { index, item in
                            VStack(alignment: .leading, spacing: 8) {
                                Text(item.0)
                                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))

                                FlowLayout(spacing: 6) {
                                    ForEach(item.1, id: \.self) { chip in
                                        Text(chip)
                                            .font(.caption)
                                            .foregroundStyle(.white.opacity(0.6))
                                            .padding(.horizontal, 10)
                                            .padding(.vertical, 4)
                                            .background(Color.white.opacity(0.06))
                                            .clipShape(Capsule())
                                    }
                                }
                            }

                            if index < activationItems.count - 1 {
                                settingsDivider
                            }
                        }
                    }
                    .cardStyle()
                }

                // Instructions section
                sectionHeader("INSTRUCTIONS")

                VStack(alignment: .leading, spacing: 0) {
                    if isLoadingDetail {
                        ProgressView()
                            .frame(maxWidth: .infinity, minHeight: 60)
                    } else if let detail {
                        Markdown(detail.content)
                            .markdownTextStyle {
                                ForegroundColor(.secondary)
                            }
                    } else if let detailError {
                        VStack(spacing: 8) {
                            Text(detailError)
                                .font(.system(size: 13))
                                .foregroundStyle(.red.opacity(0.8))
                            Button("Retry") {
                                Task { await loadDetail() }
                            }
                            .font(.system(size: 13, weight: .medium))
                            .foregroundStyle(.blue)
                        }
                        .frame(maxWidth: .infinity)
                    }
                }
                .cardStyle()

                // Resources section
                if skill.hasScripts || skill.hasReferences {
                    sectionHeader("RESOURCES")

                    VStack(alignment: .leading, spacing: 0) {
                        if skill.hasScripts {
                            HStack {
                                Text("Scripts")
                                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                Spacer()
                                Text("Attached")
                                    .font(.system(size: 13))
                                    .foregroundStyle(.white.opacity(0.35))
                            }
                        }
                        if skill.hasScripts && skill.hasReferences {
                            settingsDivider
                        }
                        if skill.hasReferences {
                            HStack {
                                Text("References")
                                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                Spacer()
                                Text("Attached")
                                    .font(.system(size: 13))
                                    .foregroundStyle(.white.opacity(0.35))
                            }
                        }
                    }
                    .cardStyle()
                }

                Spacer(minLength: 24)
            }
        }
        .background(Constants.UI.backgroundMain)
        .navigationTitle(skill.name)
        .navigationBarTitleDisplayMode(.inline)
        .toolbarBackground(Constants.UI.backgroundMain, for: .navigationBar)
        .toolbarBackground(.visible, for: .navigationBar)
        .toolbarColorScheme(.dark, for: .navigationBar)
        .task { await loadDetail() }
    }

    // MARK: - Reusable Components

    @ViewBuilder
    private func sectionHeader(_ title: String) -> some View {
        HStack {
            Text(title)
                .font(.system(size: 11, weight: .semibold))
                .tracking(0.88)
                .foregroundStyle(.white.opacity(0.35))
            Spacer()
        }
        .padding(.horizontal, 16)
        .padding(.top, 24)
        .padding(.bottom, 8)
    }

    private var settingsDivider: some View {
        Rectangle()
            .fill(Color.white.opacity(0.06))
            .frame(height: 1)
            .padding(.vertical, 12)
    }

    // MARK: - Helpers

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

// MARK: - Card Style Modifier

private extension View {
    func cardStyle() -> some View {
        self
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color.white.opacity(0.03))
            .clipShape(RoundedRectangle(cornerRadius: 12))
            .overlay(
                RoundedRectangle(cornerRadius: 12)
                    .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
            )
            .padding(.horizontal, 16)
    }
}

// MARK: - FlowLayout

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
