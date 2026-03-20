import SwiftUI

struct ChatInputBar: View {
    @Binding var text: String
    @Binding var pendingAttachments: [PendingAttachment]
    let isStreaming: Bool
    let reasoningEnabled: Bool
    let lightResearchEnabled: Bool
    let deepResearchEnabled: Bool
    let internetProvider: String
    var currentStatus: ToolStatus? = nil
    let onSetReasoning: (Bool) -> Void
    let onSetLightResearch: (Bool) -> Void
    let onSetDeepResearch: (Bool) -> Void
    let onSetInternetProvider: (String) -> Void
    let queuedSkills: [SkillSummary]
    let onRemoveQueuedSkill: (String) -> Void
    let onClearQueue: () -> Void
    let onSend: () -> Void
    let onStop: () -> Void
    let onFocusChange: (Bool) -> Void

    // Model & reasoning parity
    let models: [CoordinatorModelEntry]
    let selectedModelId: String
    let defaultModelId: String
    let selectedReasoningLevel: String
    let reasoningLevelsSupported: Bool
    let reasoningSupported: Bool
    let onSelectModel: (String) -> Void
    let onSelectReasoningLevel: (String) -> Void

    @Environment(AppSettings.self) private var appSettings
    @Environment(ModelCatalogService.self) private var modelCatalog
    @FocusState private var isFocused: Bool
    @State private var showAttachmentOptions = false
    @State private var showModelPicker = false
    @State private var currentModelId = ""
    @State private var currentReasoningLevel = "none"
    @State private var currentReasoningEnabled = false

    init(
        text: Binding<String>,
        pendingAttachments: Binding<[PendingAttachment]>,
        isStreaming: Bool,
        reasoningEnabled: Bool = false,
        lightResearchEnabled: Bool = false,
        deepResearchEnabled: Bool = false,
        internetProvider: String = "brave",
        currentStatus: ToolStatus? = nil,
        queuedSkills: [SkillSummary] = [],
        onRemoveQueuedSkill: @escaping (String) -> Void = { _ in },
        onClearQueue: @escaping () -> Void = {},
        onSetReasoning: @escaping (Bool) -> Void = { _ in },
        onSetLightResearch: @escaping (Bool) -> Void = { _ in },
        onSetDeepResearch: @escaping (Bool) -> Void = { _ in },
        onSetInternetProvider: @escaping (String) -> Void = { _ in },
        models: [CoordinatorModelEntry] = [],
        selectedModelId: String = "",
        defaultModelId: String = "",
        selectedReasoningLevel: String = "none",
        reasoningLevelsSupported: Bool = false,
        reasoningSupported: Bool = true,
        onSelectModel: @escaping (String) -> Void = { _ in },
        onSelectReasoningLevel: @escaping (String) -> Void = { _ in },
        onSend: @escaping () -> Void,
        onStop: @escaping () -> Void,
        onFocusChange: @escaping (Bool) -> Void = { _ in }
    ) {
        self._text = text
        self._pendingAttachments = pendingAttachments
        self.isStreaming = isStreaming
        self.reasoningEnabled = reasoningEnabled
        self.lightResearchEnabled = lightResearchEnabled
        self.deepResearchEnabled = deepResearchEnabled
        self.internetProvider = internetProvider
        self.currentStatus = currentStatus
        self.queuedSkills = queuedSkills
        self.onRemoveQueuedSkill = onRemoveQueuedSkill
        self.onClearQueue = onClearQueue
        self.onSetReasoning = onSetReasoning
        self.onSetLightResearch = onSetLightResearch
        self.onSetDeepResearch = onSetDeepResearch
        self.onSetInternetProvider = onSetInternetProvider
        self.models = models
        self.selectedModelId = selectedModelId
        self.defaultModelId = defaultModelId
        self.selectedReasoningLevel = selectedReasoningLevel
        self.reasoningLevelsSupported = reasoningLevelsSupported
        self.reasoningSupported = reasoningSupported
        self.onSelectModel = onSelectModel
        self.onSelectReasoningLevel = onSelectReasoningLevel
        self.onSend = onSend
        self.onStop = onStop
        self.onFocusChange = onFocusChange
    }

    private var canSend: Bool {
        !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || !pendingAttachments.isEmpty
    }

    private var remainingSlots: Int {
        Constants.Attachments.maxTotalAttachments - pendingAttachments.count
    }

    private var canAddMore: Bool {
        remainingSlots > 0
    }

    private var statusLabel: String {
        guard let status = currentStatus else { return "" }
        switch status.status {
        case .starting: return "Starting"
        case .searching: return "Searching"
        case .processing: return "Processing"
        case .thinking: return "Thinking"
        case .generating: return "Generating"
        case .running: return "Working"
        case .completed: return "Done"
        case .failed: return "Failed"
        }
    }

    private var modelDisplayName: String {
        if currentModelId.isEmpty { return "Auto" }
        // Prefer shorter ModelDisplayNames for the compact bottom bar
        return ModelDisplayNames.format(currentModelId)
    }

    /// Computed from catalog + current model — updates reactively when model changes
    private var effectiveReasoningLevelsSupported: Bool {
        modelCatalog.supportsReasoningLevels(for: currentModelId)
    }

    private var effectiveReasoningSupported: Bool {
        modelCatalog.supportsReasoning(for: currentModelId)
    }

    var body: some View {
        VStack(spacing: 6) {
            // Attachment preview bar (when attachments pending)
            if !pendingAttachments.isEmpty {
                AttachmentPreviewBar(attachments: $pendingAttachments)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }

            // Queued skill chips
            if !queuedSkills.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    if queuedSkills.count > 1 {
                        HStack {
                            Text("Queued for next message")
                                .font(.system(size: 12))
                                .foregroundStyle(.white.opacity(0.5))
                            Spacer()
                            Button {
                                Haptics.light()
                                onClearQueue()
                            } label: {
                                Text("Clear all")
                                    .font(.system(size: 12))
                                    .foregroundStyle(.white.opacity(0.5))
                            }
                        }
                        .padding(.horizontal, 4)
                    }

                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 6) {
                            ForEach(queuedSkills) { skill in
                                HStack(spacing: 4) {
                                    if queuedSkills.count == 1 {
                                        Text("Skill Ready")
                                            .font(.system(size: 12, weight: .medium))
                                            .foregroundStyle(.white.opacity(0.5))
                                        Text("\u{00B7}")
                                            .foregroundStyle(.white.opacity(0.3))
                                    }
                                    Text(skill.name)
                                        .font(.system(size: 12, weight: .medium))
                                        .foregroundStyle(.white.opacity(0.8))
                                    Button {
                                        Haptics.light()
                                        onRemoveQueuedSkill(skill.name)
                                    } label: {
                                        Image(systemName: "xmark")
                                            .font(.system(size: 8, weight: .bold))
                                            .foregroundStyle(.white.opacity(0.5))
                                    }
                                }
                                .padding(.horizontal, 10)
                                .padding(.vertical, 6)
                                .background(Color.white.opacity(0.08))
                                .clipShape(Capsule())
                            }
                        }
                    }
                }
                .padding(.horizontal, 16)
                .transition(.move(edge: .bottom).combined(with: .opacity))
            }

            // Input container
            VStack(spacing: 0) {
                // SSE status row — inside the container, above the input row
                if let status = currentStatus {
                    HStack(spacing: 6) {
                        Text(statusLabel)
                            .font(.system(size: 13, weight: .semibold))
                            .shimmerText()

                        if let detail = status.detail, !detail.isEmpty {
                            Text(detail)
                                .font(.system(size: 12))
                                .foregroundStyle(.white.opacity(0.35))
                                .lineLimit(1)
                                .truncationMode(.tail)
                        }

                        Spacer()
                    }
                    .padding(.horizontal, 12)
                    .padding(.top, 10)
                    .padding(.bottom, 6)
                    .transition(.opacity)
                }

                // Main input row
                HStack(spacing: 11) {
                    // Plus button
                    Button(action: {
                        Haptics.light()
                        showAttachmentOptions = true
                    }) {
                        Image(systemName: "plus")
                            .font(.system(size: 14, weight: .medium))
                            .foregroundStyle(.white.opacity(isStreaming ? 0.3 : 0.7))
                            .frame(width: 40, height: 40)
                            .background(Color(hex: "252525"))
                            .clipShape(Circle())
                    }
                    .disabled(isStreaming)
                    .accessibilityLabel("Add to chat")
                    .accessibilityHint("Opens attachment and chat options")

                    // Text field
                    TextField("Message Margot...", text: $text, axis: .vertical)
                        .textFieldStyle(.plain)
                        .font(.custom("BricolageGrotesque-Regular", size: 16))
                        .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                        .tint(.white.opacity(0.82))
                        .lineLimit(1...6)
                        .focused($isFocused)
                        .submitLabel(.send)
                        .onChange(of: isFocused) { _, focused in
                            onFocusChange(focused)
                        }
                        .onSubmit {
                            if canSend && !isStreaming {
                                Haptics.light()
                                onSend()
                            }
                        }
                        .accessibilityLabel("Message input")
                        .accessibilityHint("Type your message to Margot")

                    // Send / Stop button
                    if isStreaming {
                        Button(action: {
                            Haptics.light()
                            onStop()
                        }) {
                            Image(systemName: "stop.fill")
                                .font(.system(size: 14))
                                .foregroundStyle(.white)
                                .frame(width: 40, height: 40)
                                .background(Color.red)
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                        }
                        .accessibilityLabel("Stop generating")
                    } else {
                        Button(action: {
                            Haptics.light()
                            onSend()
                        }) {
                            Text("Send")
                                .font(.custom("BricolageGrotesque-Medium", size: 15))
                                .foregroundStyle(.white.opacity(canSend ? Constants.UI.textPrimary : 0.3))
                                .frame(minWidth: 56, minHeight: 40)
                                .background(canSend ? Color(hex: "262626") : Color(hex: "1f1f1f"))
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                        }
                        .disabled(!canSend)
                        .accessibilityLabel("Send message")
                    }
                }
                .padding(.horizontal, 12)
                .padding(.vertical, 8)

                composerBottomBar
                    .padding(.horizontal, 12)
                    .padding(.vertical, 6)
            }
            .background(
                RoundedRectangle(cornerRadius: Constants.UI.inputCornerRadius, style: .continuous)
                    .fill(Constants.UI.inputBackground)
            )
            .padding(.horizontal, 16)
        }
        .padding(.top, 8)
        .padding(.bottom, 16)
        .contentShape(Rectangle())
        .onTapGesture { isFocused = true }
        .background(Color.clear)
        .sheet(isPresented: $showAttachmentOptions) {
            AttachmentOptionsSheet(
                pendingAttachments: $pendingAttachments,
                reasoningEnabled: Binding(
                    get: { currentReasoningEnabled },
                    set: { newValue in
                        currentReasoningEnabled = newValue
                        onSetReasoning(newValue)
                    }
                ),
                lightResearchEnabled: Binding(
                    get: { lightResearchEnabled },
                    set: { newValue in onSetLightResearch(newValue) }
                ),
                deepResearchEnabled: Binding(
                    get: { deepResearchEnabled },
                    set: { newValue in onSetDeepResearch(newValue) }
                ),
                internetProvider: Binding(
                    get: { internetProvider },
                    set: { newValue in onSetInternetProvider(newValue) }
                )
            )
        }
        .sheet(isPresented: $showModelPicker) {
            ModelPickerSheet(
                models: models,
                selectedModelId: currentModelId,
                defaultModelId: defaultModelId,
                onSelect: { modelId in
                    currentModelId = modelId
                    onSelectModel(modelId)
                }
            )
        }
        .onAppear {
            currentModelId = selectedModelId
            currentReasoningLevel = selectedReasoningLevel
            currentReasoningEnabled = selectedReasoningLevel != "none"
        }
        .onChange(of: showAttachmentOptions) { _, isPresented in
            if !isPresented {
                currentReasoningLevel = appSettings.selectedReasoningLevel
                currentReasoningEnabled = appSettings.selectedReasoningLevel != "none"
            }
        }
        .onChange(of: showModelPicker) { _, isPresented in
            if !isPresented {
                currentModelId = appSettings.selectedCoordinatorModel
            }
        }
        .animation(.easeInOut(duration: 0.15), value: pendingAttachments.isEmpty)
        .animation(.easeInOut(duration: 0.15), value: queuedSkills.count)
        .animation(.easeInOut(duration: 0.15), value: canSend)
        .animation(.easeInOut(duration: 0.15), value: isStreaming)
        .animation(.easeInOut(duration: 0.15), value: currentReasoningEnabled)
        .animation(.easeInOut(duration: 0.15), value: currentStatus != nil)
    }

    private func searchProviderName(_ id: String) -> String {
        switch id {
        case "brave": return "Brave"
        case "firecrawl": return "Firecrawl"
        default: return id.capitalized
        }
    }

    // MARK: - Composer Bottom Bar

    @ViewBuilder
    private var composerBottomBar: some View {
        HStack(spacing: 0) {
            // Model
            Button {
                Haptics.light()
                showModelPicker = true
            } label: {
                HStack(spacing: 3) {
                    Text(modelDisplayName)
                        .lineLimit(1)
                    Image(systemName: "chevron.up.chevron.down")
                        .font(.system(size: 7, weight: .semibold))
                }
                .font(.system(size: 11))
                .foregroundStyle(.white.opacity(0.4))
            }
            .disabled(isStreaming)

            if effectiveReasoningSupported {
                Text("  \u{00B7}  ")
                    .font(.system(size: 11))
                    .foregroundStyle(.white.opacity(0.15))

                if effectiveReasoningLevelsSupported {
                    // Level picker menu
                    Menu {
                        ForEach(ReasoningLevelConfig.allLevels, id: \.self) { level in
                            Button {
                                Haptics.light()
                                currentReasoningLevel = level
                                currentReasoningEnabled = level != "none"
                                onSelectReasoningLevel(level)
                                onSetReasoning(level != "none")
                            } label: {
                                if level == currentReasoningLevel {
                                    Label(
                                        ReasoningLevelConfig.displayName(for: level),
                                        systemImage: "checkmark"
                                    )
                                } else {
                                    Text(ReasoningLevelConfig.displayName(for: level))
                                }
                            }
                        }
                    } label: {
                        Text(ReasoningLevelConfig.displayName(for: currentReasoningLevel))
                            .font(.system(size: 11))
                            .foregroundStyle(.white.opacity(
                                currentReasoningLevel == "none" ? 0.25 : 0.4
                            ))
                    }
                    .disabled(isStreaming)
                } else {
                    // Simple on/off toggle for models without level support
                    Menu {
                        Button {
                            Haptics.light()
                            currentReasoningEnabled = true
                            currentReasoningLevel = "default"
                            onSetReasoning(true)
                            onSelectReasoningLevel("default")
                        } label: {
                            if currentReasoningEnabled {
                                Label("On", systemImage: "checkmark")
                            } else {
                                Text("On")
                            }
                        }
                        Button {
                            Haptics.light()
                            currentReasoningEnabled = false
                            currentReasoningLevel = "none"
                            onSetReasoning(false)
                            onSelectReasoningLevel("none")
                        } label: {
                            if !currentReasoningEnabled {
                                Label("Off", systemImage: "checkmark")
                            } else {
                                Text("Off")
                            }
                        }
                    } label: {
                        Text(currentReasoningEnabled ? "Reasoning" : "No Reasoning")
                            .font(.system(size: 11))
                            .foregroundStyle(.white.opacity(
                                currentReasoningEnabled ? 0.4 : 0.25
                            ))
                    }
                    .disabled(isStreaming)
                }
            }

            Text("  \u{00B7}  ")
                .font(.system(size: 11))
                .foregroundStyle(.white.opacity(0.15))

            // Web provider
            Menu {
                ForEach(["brave", "firecrawl"], id: \.self) { provider in
                    Button {
                        Haptics.light()
                        onSetInternetProvider(provider)
                    } label: {
                        if provider == internetProvider {
                            Label(searchProviderName(provider), systemImage: "checkmark")
                        } else {
                            Text(searchProviderName(provider))
                        }
                    }
                }
            } label: {
                Text(searchProviderName(internetProvider))
                    .font(.system(size: 11))
                    .foregroundStyle(.white.opacity(0.4))
            }
            .disabled(isStreaming)

            Spacer()
        }
    }
}

// MARK: - Model Picker Sheet

struct ModelPickerSheet: View {
    let models: [CoordinatorModelEntry]
    let selectedModelId: String
    let defaultModelId: String
    let onSelect: (String) -> Void
    @Environment(\.dismiss) private var dismiss

    private var certifiedModels: [CoordinatorModelEntry] {
        models.filter { $0.tier == "certified" }
    }

    private var fallbackModels: [CoordinatorModelEntry] {
        models.filter { $0.tier != "certified" }
    }

    var body: some View {
        VStack(spacing: 0) {
            RoundedRectangle(cornerRadius: 3, style: .continuous)
                .fill(Color.white.opacity(0.22))
                .frame(width: 42, height: 5)
                .padding(.top, 10)
                .padding(.bottom, 14)

            HStack(alignment: .center, spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    Text("Model")
                        .font(.custom("BricolageGrotesque-SemiBold", size: 26))
                        .foregroundStyle(.white.opacity(0.92))
                    Text("Choose which AI model to use")
                        .font(.custom("BricolageGrotesque-Regular", size: 12))
                        .foregroundStyle(.white.opacity(0.45))
                }
                Spacer(minLength: 8)
                Button("Done") {
                    Haptics.light()
                    dismiss()
                }
                .font(.custom("BricolageGrotesque-Medium", size: 13))
                .foregroundStyle(.white.opacity(0.9))
                .padding(.horizontal, 16)
                .padding(.vertical, 9)
                .background(Color(hex: "252525"))
                .clipShape(Capsule())
                .overlay(Capsule().strokeBorder(Color(hex: "373737"), lineWidth: 1))
            }
            .padding(.horizontal, 20)
            .padding(.bottom, 14)

            ScrollView {
                VStack(spacing: 8) {
                    // Default (Auto) option
                    modelRow(
                        name: "Auto",
                        subtitle: "Use the backend default model",
                        badges: [],
                        isSelected: selectedModelId.isEmpty
                    ) {
                        onSelect("")
                        dismiss()
                    }

                    if !certifiedModels.isEmpty {
                        modelSectionHeader("CERTIFIED")
                        ForEach(certifiedModels) { model in
                            modelRow(
                                name: model.displayName,
                                subtitle: model.subtitle,
                                badges: model.badges,
                                isSelected: model.id == selectedModelId
                            ) {
                                onSelect(model.id)
                                dismiss()
                            }
                        }
                    }

                    if !fallbackModels.isEmpty {
                        modelSectionHeader("FALLBACK")
                        ForEach(fallbackModels) { model in
                            modelRow(
                                name: model.displayName,
                                subtitle: model.subtitle,
                                badges: model.badges,
                                isSelected: model.id == selectedModelId
                            ) {
                                onSelect(model.id)
                                dismiss()
                            }
                        }
                    }
                }
                .padding(.horizontal, 20)
                .padding(.bottom, 24)
            }
        }
        .background(Color(hex: "151515"))
        .presentationBackground(Constants.UI.backgroundMain)
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.hidden)
        .preferredColorScheme(.dark)
    }

    private func modelSectionHeader(_ title: String) -> some View {
        HStack {
            Text(title)
                .font(.system(size: 11, weight: .semibold))
                .tracking(0.88)
                .foregroundStyle(.white.opacity(0.35))
            Spacer()
        }
        .padding(.top, 8)
    }

    private func modelRow(
        name: String,
        subtitle: String?,
        badges: [String],
        isSelected: Bool,
        action: @escaping () -> Void
    ) -> some View {
        Button {
            Haptics.light()
            action()
        } label: {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 6) {
                        Text(name)
                            .font(.custom("BricolageGrotesque-Medium", size: 16))
                            .foregroundStyle(.white.opacity(0.92))

                        ForEach(badges, id: \.self) { badge in
                            Text(badge)
                                .font(.system(size: 10, weight: .medium))
                                .foregroundStyle(.white.opacity(0.5))
                                .padding(.horizontal, 6)
                                .padding(.vertical, 2)
                                .background(Color.white.opacity(0.06))
                                .clipShape(Capsule())
                        }
                    }

                    if let subtitle, !subtitle.isEmpty {
                        Text(subtitle)
                            .font(.custom("BricolageGrotesque-Regular", size: 12))
                            .foregroundStyle(.white.opacity(0.42))
                    }
                }

                Spacer()

                if isSelected {
                    Image(systemName: "checkmark")
                        .font(.system(size: 14, weight: .semibold))
                        .foregroundStyle(.white.opacity(0.7))
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 14)
            .background(isSelected ? Color.white.opacity(0.06) : Color.white.opacity(0.03))
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .strokeBorder(Color.white.opacity(isSelected ? 0.1 : 0.06), lineWidth: 1)
            )
        }
        .buttonStyle(.plain)
    }
}

// MARK: - Previews

#Preview("Empty State") {
    VStack {
        Spacer()
        ChatInputBar(
            text: .constant(""),
            pendingAttachments: .constant([]),
            isStreaming: false,
            reasoningEnabled: true,
            lightResearchEnabled: false,
            deepResearchEnabled: false,
            onSetReasoning: { _ in },
            onSetLightResearch: { _ in },
            onSetDeepResearch: { _ in },
            onSend: {},
            onStop: {}
        )
    }
    .background(Constants.UI.backgroundMain)
    .environment(AppSettings())
    .environment(ModelCatalogService())
}

#Preview("With Text") {
    VStack {
        Spacer()
        ChatInputBar(
            text: .constant("Hello, how are you today?"),
            pendingAttachments: .constant([]),
            isStreaming: false,
            reasoningEnabled: false,
            lightResearchEnabled: true,
            deepResearchEnabled: false,
            onSetReasoning: { _ in },
            onSetLightResearch: { _ in },
            onSetDeepResearch: { _ in },
            onSend: {},
            onStop: {}
        )
    }
    .background(Constants.UI.backgroundMain)
    .environment(AppSettings())
    .environment(ModelCatalogService())
}

#Preview("Streaming") {
    VStack {
        Spacer()
        ChatInputBar(
            text: .constant(""),
            pendingAttachments: .constant([]),
            isStreaming: true,
            reasoningEnabled: true,
            lightResearchEnabled: false,
            deepResearchEnabled: true,
            currentStatus: ToolStatus(tool: "thinking", status: .thinking, detail: "Understanding your request...", timestamp: Date()),
            onSetReasoning: { _ in },
            onSetLightResearch: { _ in },
            onSetDeepResearch: { _ in },
            onSend: {},
            onStop: {}
        )
    }
    .background(Constants.UI.backgroundMain)
    .environment(AppSettings())
    .environment(ModelCatalogService())
}
