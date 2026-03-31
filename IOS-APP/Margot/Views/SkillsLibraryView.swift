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
                    .foregroundStyle(.white.opacity(0.5))
                    .frame(maxWidth: .infinity, maxHeight: .infinity)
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
        .background(Constants.UI.backgroundMain)
        .navigationTitle("Skills Library")
        .navigationBarTitleDisplayMode(.inline)
        .searchable(text: $searchText, prompt: "Search skills...")
        .task { await viewModel.loadSkills() }
        .refreshable { await viewModel.loadSkills() }
        .toolbarBackground(Constants.UI.backgroundMain, for: .navigationBar)
        .toolbarBackground(.visible, for: .navigationBar)
        .toolbarColorScheme(.dark, for: .navigationBar)
    }

    // MARK: - Computed Properties

    private var availableArchetypes: [String] {
        viewModel.groupedSkills.map(\.archetype)
    }

    private var filteredGroups: [(archetype: String, skills: [SkillSummary])] {
        viewModel.filteredSkills(filter: searchText)
            .filter { archetypeFilter == nil || $0.archetype == archetypeFilter }
    }

    // MARK: - Skills List

    @ViewBuilder
    private var skillsList: some View {
        let groups = filteredGroups
        if groups.isEmpty {
            ContentUnavailableView.search(text: searchText)
        } else {
            ScrollView {
                VStack(spacing: 0) {
                    refreshErrorBanner

                    // Filter chips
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
                        .padding(.top, 16)
                    }

                    // Skill groups
                    ForEach(groups, id: \.archetype) { group in
                        // Section header
                        HStack {
                            Text(archetypeDisplayName(group.archetype).uppercased())
                                .font(.system(size: 11, weight: .semibold))
                                .tracking(0.88)
                                .foregroundStyle(.white.opacity(0.35))
                            Spacer()
                        }
                        .padding(.horizontal, 16)
                        .padding(.top, 24)
                        .padding(.bottom, 8)

                        // Card with all skills in this group
                        VStack(alignment: .leading, spacing: 0) {
                            ForEach(Array(group.skills.enumerated()), id: \.element.id) { index, skill in
                                NavigationLink {
                                    SkillDetailView(skill: skill, dismissToChat: dismissToChat)
                                } label: {
                                    HStack {
                                        VStack(alignment: .leading, spacing: 2) {
                                            Text(skill.name)
                                                .font(.custom("BricolageGrotesque-Medium", size: 15))
                                                .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                                            Text(skill.description)
                                                .font(.system(size: 12))
                                                .foregroundStyle(.white.opacity(0.35))
                                                .lineLimit(2)
                                                .multilineTextAlignment(.leading)
                                        }
                                        Spacer()
                                        if chatViewModel.queuedSkills.contains(where: { $0.name == skill.name }) {
                                            Image(systemName: "checkmark.circle.fill")
                                                .foregroundStyle(.green.opacity(0.8))
                                                .font(.system(size: 14))
                                        }
                                        Image(systemName: "chevron.right")
                                            .font(.system(size: 12, weight: .medium))
                                            .foregroundStyle(.white.opacity(0.3))
                                    }
                                }

                                if index < group.skills.count - 1 {
                                    Rectangle()
                                        .fill(Color.white.opacity(0.06))
                                        .frame(height: 1)
                                        .padding(.vertical, 12)
                                }
                            }
                        }
                        .padding(16)
                        .background(Color.white.opacity(0.03))
                        .clipShape(RoundedRectangle(cornerRadius: 12))
                        .overlay(
                            RoundedRectangle(cornerRadius: 12)
                                .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
                        )
                        .padding(.horizontal, 16)
                    }

                    Spacer(minLength: 24)
                }
            }
        }
    }

    // MARK: - Refresh Error Banner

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
            .foregroundStyle(.white.opacity(0.5))
            .padding(.horizontal, 16)
            .padding(.vertical, 8)
        }
    }

    // MARK: - Helpers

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
