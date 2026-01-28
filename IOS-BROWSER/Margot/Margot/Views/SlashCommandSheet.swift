import SwiftUI

struct SlashCommandSheet: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(AppSettings.self) private var settings

    let onAddFiles: () -> Void

    var body: some View {
        NavigationStack {
            List {
                Section {
                    CommandRow(
                        label: "Light Research",
                        subtitle: "Multi-source web research",
                        icon: "magnifyingglass",
                        isOn: settings.useLightResearch
                    ) {
                        settings.useLightResearch.toggle()
                        dismiss()
                    }

                    CommandRow(
                        label: "Deep Research",
                        subtitle: "Comprehensive multi-agent research",
                        icon: "sparkle.magnifyingglass",
                        isOn: settings.useDeepResearch
                    ) {
                        settings.useDeepResearch.toggle()
                        dismiss()
                    }

                    CommandRow(
                        label: "Extended Thinking",
                        subtitle: "Show chain-of-thought reasoning",
                        icon: "brain.head.profile",
                        isOn: settings.enableReasoning
                    ) {
                        settings.enableReasoning.toggle()
                        dismiss()
                    }
                } header: {
                    Text("Research & Reasoning")
                }

                Section {
                    CommandRow(
                        label: "Coding Agent",
                        subtitle: "Code generation with Freya",
                        icon: "chevron.left.forwardslash.chevron.right",
                        isOn: settings.useFreya
                    ) {
                        settings.useFreya.toggle()
                        dismiss()
                    }

                    CommandRow(
                        label: "Image Generation",
                        subtitle: "Create images with Nano Banana",
                        icon: "photo.artframe",
                        isOn: settings.useNanoBanana
                    ) {
                        settings.useNanoBanana.toggle()
                        dismiss()
                    }

                    CommandRow(
                        label: "Video Generation",
                        subtitle: "Create videos with Veo",
                        icon: "video.fill",
                        isOn: settings.useVeo
                    ) {
                        settings.useVeo.toggle()
                        dismiss()
                    }
                } header: {
                    Text("Generation")
                }

                Section {
                    CommandRow(
                        label: "Add Files",
                        subtitle: "Attach photos or documents",
                        icon: "paperclip",
                        isOn: false,
                        showToggle: false
                    ) {
                        dismiss()
                        // Delay to allow sheet to dismiss first
                        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
                            onAddFiles()
                        }
                    }
                } header: {
                    Text("Actions")
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Constants.UI.backgroundMain)
            .navigationTitle("Commands")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") {
                        Haptics.light()
                        dismiss()
                    }
                    .foregroundStyle(.brandGreen)
                }
            }
        }
        .presentationBackground(Constants.UI.backgroundMain)
        .presentationDetents([.medium])
        .presentationDragIndicator(.visible)
        .preferredColorScheme(.dark)
    }
}

struct CommandRow: View {
    let label: String
    let subtitle: String
    let icon: String
    let isOn: Bool
    var showToggle: Bool = true
    let action: () -> Void

    var body: some View {
        Button(action: {
            Haptics.light()
            action()
        }) {
            HStack(spacing: 12) {
                Image(systemName: icon)
                    .font(.system(size: 20))
                    .foregroundStyle(.brandGreen)
                    .frame(width: 28)

                VStack(alignment: .leading, spacing: 2) {
                    Text(label)
                        .font(.body)
                        .foregroundStyle(.white)

                    Text(subtitle)
                        .font(.caption)
                        .foregroundStyle(.secondary)
                }

                Spacer()

                if showToggle {
                    Image(systemName: isOn ? "checkmark.circle.fill" : "circle")
                        .font(.system(size: 22))
                        .foregroundStyle(isOn ? .brandGreen : .secondary)
                }
            }
        }
        .listRowBackground(Color.white.opacity(0.05))
    }
}

#Preview {
    SlashCommandSheet(onAddFiles: {})
        .environment(AppSettings())
}
