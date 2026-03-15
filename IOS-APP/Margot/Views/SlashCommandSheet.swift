import SwiftUI

struct SlashCommandPopup: View {
    let groups: [(archetype: String, skills: [SkillSummary])]
    let queuedSkillNames: Set<String>
    let slashLabel: (SkillSummary) -> String
    let onSelect: (SkillSummary) -> Void
    let onDismiss: () -> Void

    private var isEmpty: Bool {
        groups.allSatisfy { $0.skills.isEmpty }
    }

    var body: some View {
        ScrollView {
            VStack(spacing: 0) {
                if isEmpty {
                    HStack {
                        Text("No matching commands")
                            .font(.system(size: 14))
                            .foregroundStyle(.white.opacity(Constants.UI.textMuted))
                        Spacer()
                    }
                    .padding(.horizontal, 16)
                    .padding(.vertical, 12)
                } else {
                    ForEach(Array(groups.enumerated()), id: \.element.archetype) { groupIndex, group in
                        // Archetype header
                        HStack {
                            Text(archetypeDisplayName(group.archetype))
                                .font(.system(size: 11, weight: .semibold))
                                .foregroundStyle(.white.opacity(0.4))
                                .textCase(.uppercase)
                            Spacer()
                        }
                        .padding(.horizontal, 16)
                        .padding(.top, groupIndex == 0 ? 10 : 14)
                        .padding(.bottom, 4)

                        // Skills in group
                        ForEach(Array(group.skills.enumerated()), id: \.element.id) { skillIndex, skill in
                            Button(action: {
                                Haptics.light()
                                onSelect(skill)
                            }) {
                                HStack {
                                    Text("/\(slashLabel(skill).hasPrefix("/") ? String(slashLabel(skill).dropFirst()) : slashLabel(skill))")
                                        .font(.system(size: 14, weight: .medium))
                                        .foregroundStyle(.white.opacity(Constants.UI.textPrimary))

                                    Spacer()

                                    if queuedSkillNames.contains(skill.name) {
                                        Image(systemName: "checkmark")
                                            .font(.system(size: 12, weight: .semibold))
                                            .foregroundStyle(.white.opacity(0.82))
                                    }
                                }
                                .padding(.horizontal, 16)
                                .padding(.vertical, 10)
                            }
                        }

                        // Divider between groups
                        if groupIndex < groups.count - 1 {
                            Rectangle()
                                .fill(Color.white.opacity(0.06))
                                .frame(height: 1)
                                .padding(.top, 4)
                        }
                    }

                    Spacer()
                        .frame(height: 6)
                }
            }
        }
        .scrollIndicators(.hidden)
        .frame(maxHeight: 280)
        .background(Color(hex: "282828"))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(
            RoundedRectangle(cornerRadius: 12)
                .strokeBorder(Color.white.opacity(Constants.UI.borderProminent), lineWidth: 1)
        )
    }

    private func archetypeDisplayName(_ archetype: String) -> String {
        switch archetype {
        case "regular": return "Regular"
        case "browser": return "Browser"
        case "marketing": return "Marketing"
        case "email_labels": return "Email Labels"
        default: return archetype.replacingOccurrences(of: "_", with: " ").capitalized
        }
    }
}

#Preview {
    ZStack {
        Constants.UI.backgroundMain.ignoresSafeArea()
        VStack {
            Spacer()
            SlashCommandPopup(
                groups: [
                    (archetype: "regular", skills: [
                        SkillSummary(name: "coordinator-prompt", description: "View coordinator prompt", slashCommands: ["prompt"]),
                        SkillSummary(name: "memory-stats", description: "Show memory statistics", slashCommands: ["memory"]),
                    ]),
                    (archetype: "browser", skills: [
                        SkillSummary(name: "browser-control", description: "Automate the browser", slashCommands: ["browse"]),
                    ]),
                ],
                queuedSkillNames: ["coordinator-prompt"],
                slashLabel: { skill in
                    if let cmd = skill.slashCommands?.first { return "/\(cmd)" }
                    return "/\(skill.name)"
                },
                onSelect: { _ in },
                onDismiss: {}
            )
            .padding(.horizontal, 16)
        }
    }
}
