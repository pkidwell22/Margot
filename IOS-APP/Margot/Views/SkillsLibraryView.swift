import SwiftUI

struct SkillsLibraryView: View {
    var dismissToChat: () -> Void

    @Environment(ChatViewModel.self) private var chatViewModel
    @State private var viewModel = SkillsViewModel()
    @State private var searchText = ""
    @State private var archetypeFilter: String? = nil

    var body: some View {
        Group {
            if viewModel.isLoading && viewModel.skills.isEmpty {
                ProgressView("Loading skills...")
            } else if let error = viewModel.loadError, viewModel.skills.isEmpty {
                ContentUnavailableView {
                    Label("Unable to Load", systemImage: "exclamationmark.triangle")
                } description: {
                    Text(error)
                } actions: {
                    Button("Retry") { Task { await viewModel.loadSkills() } }
                }
            } else if viewModel.skills.isEmpty {
                ContentUnavailableView(
                    "No Skills Available",
                    systemImage: "sparkles",
                    description: Text("Skills will appear here once configured on the server.")
                )
            } else {
                skillsList
            }
        }
        .navigationTitle("Skills Library")
        .searchable(text: $searchText, prompt: "Search skills...")
        .task { await viewModel.loadSkills() }
        .refreshable { await viewModel.loadSkills() }
    }

    /// Inline banner shown when a refresh fails but stale data is still displayed.
    @ViewBuilder
    private var refreshErrorBanner: some View {
        if let error = viewModel.loadError, !viewModel.skills.isEmpty {
            HStack(spacing: 8) {
                Image(systemName: "exclamationmark.triangle")
                    .font(.caption)
                Text("Refresh failed: \(error)")
                    .font(.caption)
                    .lineLimit(2)
                Spacer()
                Button("Retry") {
                    Task { await viewModel.loadSkills() }
                }
                .font(.caption)
                .buttonStyle(.bordered)
                .controlSize(.mini)
            }
            .foregroundStyle(.secondary)
            .padding(.horizontal)
            .padding(.vertical, 8)
        }
    }

    /// Derive available archetypes from FULL library (unfiltered)
    private var availableArchetypes: [String] {
        viewModel.groupedSkills.map(\.archetype)
    }

    /// Apply both search AND archetype filter
    private var filteredGroups: [(archetype: String, skills: [SkillSummary])] {
        viewModel.filteredSkills(filter: searchText)
            .filter { archetypeFilter == nil || $0.archetype == archetypeFilter }
    }

    @ViewBuilder
    private var skillsList: some View {
        let groups = filteredGroups
        if groups.isEmpty {
            ContentUnavailableView.search(text: searchText)
        } else {
            List {
                refreshErrorBanner
                    .listRowInsets(EdgeInsets())
                    .listRowBackground(Color.clear)

                // Filter chips row
                if availableArchetypes.count > 1 {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 8) {
                            FilterChip(label: "All", isSelected: archetypeFilter == nil) {
                                archetypeFilter = nil
                            }
                            ForEach(availableArchetypes, id: \.self) { archetype in
                                FilterChip(
                                    label: archetypeDisplayName(archetype),
                                    isSelected: archetypeFilter == archetype
                                ) {
                                    archetypeFilter = archetype
                                }
                            }
                        }
                        .padding(.horizontal, 16)
                    }
                    .listRowInsets(EdgeInsets())
                    .listRowBackground(Color.clear)
                }

                ForEach(groups, id: \.archetype) { group in
                    Section(archetypeDisplayName(group.archetype)) {
                        ForEach(group.skills) { skill in
                            NavigationLink(value: skill) {
                                SkillLibraryRow(
                                    skill: skill,
                                    slashLabel: realSlashLabel(for: skill),
                                    isQueued: chatViewModel.queuedSkills.contains(where: { $0.name == skill.name })
                                )
                            }
                            .swipeActions(edge: .trailing) {
                                if !chatViewModel.queuedSkills.contains(where: { $0.name == skill.name }) {
                                    Button {
                                        chatViewModel.ensureSkillQueued(skill)
                                    } label: {
                                        Label("Use In Chat", systemImage: "text.badge.plus")
                                    }
                                    .tint(.blue)
                                }
                            }
                        }
                    }
                }
            }
            .listStyle(.insetGrouped)
            .navigationDestination(for: SkillSummary.self) { skill in
                SkillDetailView(skill: skill, dismissToChat: dismissToChat)
            }
        }
    }

    /// Returns the first real slash command, or nil if the skill has none.
    /// Does NOT fabricate a fallback from the skill name.
    private func realSlashLabel(for skill: SkillSummary) -> String? {
        guard let first = skill.slashCommands?.first?.trimmingCharacters(in: .whitespaces),
              !first.isEmpty else { return nil }
        let command = first.hasPrefix("/") ? String(first.dropFirst()) : first
        return "/\(command)"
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

// MARK: - SkillLibraryRow

private struct SkillLibraryRow: View {
    let skill: SkillSummary
    let slashLabel: String?
    let isQueued: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(skill.name)
                    .font(.body)
                Spacer()
                if isQueued {
                    Image(systemName: "checkmark.circle.fill")
                        .foregroundStyle(.green)
                        .font(.subheadline)
                }
            }
            Text(skill.description)
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .lineLimit(2)
            HStack(spacing: 8) {
                if let archetype = skill.archetype {
                    Text(archetype)
                        .font(.caption2)
                        .foregroundStyle(archetypeTint(archetype))
                }
                Spacer()
                if let slashLabel {
                    Text(slashLabel)
                        .font(.caption)
                        .foregroundStyle(.tertiary)
                        .monospaced()
                }
            }
        }
        .padding(.vertical, 2)
    }

    private func archetypeTint(_ archetype: String) -> Color {
        switch archetype {
        case "browser": return .purple
        case "marketing": return .orange
        case "email_labels": return .green
        default: return .secondary
        }
    }
}

// MARK: - FilterChip

private struct FilterChip: View {
    let label: String
    let isSelected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(label)
                .font(.caption)
                .fontWeight(.medium)
                .foregroundStyle(.white.opacity(isSelected ? 0.9 : 0.45))
                .padding(.horizontal, 12)
                .padding(.vertical, 6)
                .background(isSelected ? Color.blue.opacity(0.2) : Color.white.opacity(0.05))
                .clipShape(Capsule())
                .overlay(
                    Capsule()
                        .strokeBorder(isSelected ? Color.blue.opacity(0.3) : Color.white.opacity(0.08), lineWidth: 1)
                )
        }
        .buttonStyle(.plain)
    }
}

#Preview {
    NavigationStack {
        SkillsLibraryView(dismissToChat: {})
            .environment(ChatViewModel())
    }
}
