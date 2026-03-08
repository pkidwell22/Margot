import SwiftUI

struct SlashCommand: Identifiable, Equatable {
    let id: String
    let command: String
    let description: String
    let settingsKeyPath: String

    func matches(_ filter: String) -> Bool {
        guard !filter.isEmpty else { return true }
        let lowered = filter.lowercased()
        return command.lowercased().contains(lowered)
            || description.lowercased().contains(lowered)
    }
}

let allSlashCommands: [SlashCommand] = [
    SlashCommand(id: "video", command: "video", description: "Generate a video", settingsKeyPath: "useVeo"),
    SlashCommand(id: "image", command: "image", description: "Generate an image", settingsKeyPath: "useNanoBanana"),
    SlashCommand(id: "reason", command: "reason", description: "Enable reasoning", settingsKeyPath: "enableReasoning"),
    SlashCommand(id: "research", command: "research", description: "Deep web research", settingsKeyPath: "useDeepResearch"),
    SlashCommand(id: "light", command: "light", description: "Light research", settingsKeyPath: "useLightResearch"),
    SlashCommand(id: "code", command: "code", description: "Coding agent", settingsKeyPath: "useFreya"),
    SlashCommand(id: "files", command: "files", description: "Attach files", settingsKeyPath: ""),
]

struct SlashCommandPopup: View {
    let filter: String
    let onSelect: (SlashCommand) -> Void
    let onDismiss: () -> Void

    @Environment(AppSettings.self) private var settings

    private var filteredCommands: [SlashCommand] {
        allSlashCommands.filter { $0.matches(filter) }
    }

    private func isActive(_ command: SlashCommand) -> Bool {
        switch command.id {
        case "research": return settings.useDeepResearch
        case "light": return settings.useLightResearch
        case "reason": return settings.enableReasoning
        case "image": return settings.useNanoBanana
        case "video": return settings.useVeo
        case "code": return settings.useFreya
        default: return false
        }
    }

    var body: some View {
        VStack(spacing: 0) {
            if filteredCommands.isEmpty {
                HStack {
                    Text("No matching commands")
                        .font(.system(size: 14))
                        .foregroundStyle(.white.opacity(Constants.UI.textMuted))
                    Spacer()
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
            } else {
                ForEach(Array(filteredCommands.enumerated()), id: \.element.id) { index, command in
                    Button(action: {
                        Haptics.light()
                        onSelect(command)
                    }) {
                        HStack {
                            Text(command.description)
                                .font(.system(size: 14))
                                .foregroundStyle(.white.opacity(Constants.UI.textPrimary))

                            Spacer()

                            if isActive(command) {
                                Image(systemName: "checkmark")
                                    .font(.system(size: 12, weight: .semibold))
                                    .foregroundStyle(.white.opacity(0.82))
                                    .padding(.trailing, 4)
                            }

                            Text("/\(command.command)")
                                .font(.system(size: 13))
                                .foregroundStyle(.white.opacity(Constants.UI.textMuted))
                        }
                        .padding(.horizontal, 16)
                        .padding(.vertical, 12)
                        .background(
                            index == 0
                                ? Color.white.opacity(0.08)
                                : Color.clear
                        )
                    }

                    if index < filteredCommands.count - 1 {
                        Divider()
                            .background(Color.white.opacity(Constants.UI.borderSubtle))
                    }
                }
            }
        }
        .background(Color(hex: "282828").opacity(0.95))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(
            RoundedRectangle(cornerRadius: 12)
                .strokeBorder(Color.white.opacity(Constants.UI.borderProminent), lineWidth: 1)
        )
    }
}

#Preview {
    ZStack {
        Constants.UI.backgroundMain.ignoresSafeArea()
        VStack {
            Spacer()
            SlashCommandPopup(
                filter: "",
                onSelect: { _ in },
                onDismiss: {}
            )
            .padding(.horizontal, 16)
        }
    }
    .environment(AppSettings())
}
