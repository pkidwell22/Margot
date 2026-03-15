import SwiftUI

struct ChatInputBar: View {
    @Binding var text: String
    @Binding var pendingAttachments: [PendingAttachment]
    let isStreaming: Bool
    let reasoningEnabled: Bool
    let lightResearchEnabled: Bool
    let deepResearchEnabled: Bool
    var currentStatus: ToolStatus? = nil
    let onSetReasoning: (Bool) -> Void
    let onSetLightResearch: (Bool) -> Void
    let onSetDeepResearch: (Bool) -> Void
    let queuedSkills: [SkillSummary]
    let onRemoveQueuedSkill: (String) -> Void
    let onClearQueue: () -> Void
    let onSend: () -> Void
    let onStop: () -> Void
    let onFocusChange: (Bool) -> Void

    @FocusState private var isFocused: Bool
    @State private var showAttachmentOptions = false

    init(
        text: Binding<String>,
        pendingAttachments: Binding<[PendingAttachment]>,
        isStreaming: Bool,
        reasoningEnabled: Bool = false,
        lightResearchEnabled: Bool = false,
        deepResearchEnabled: Bool = false,
        currentStatus: ToolStatus? = nil,
        queuedSkills: [SkillSummary] = [],
        onRemoveQueuedSkill: @escaping (String) -> Void = { _ in },
        onClearQueue: @escaping () -> Void = {},
        onSetReasoning: @escaping (Bool) -> Void = { _ in },
        onSetLightResearch: @escaping (Bool) -> Void = { _ in },
        onSetDeepResearch: @escaping (Bool) -> Void = { _ in },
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
        self.currentStatus = currentStatus
        self.queuedSkills = queuedSkills
        self.onRemoveQueuedSkill = onRemoveQueuedSkill
        self.onClearQueue = onClearQueue
        self.onSetReasoning = onSetReasoning
        self.onSetLightResearch = onSetLightResearch
        self.onSetDeepResearch = onSetDeepResearch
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
                    HStack(spacing: 10) {
                        SpinningRing()
                            .frame(width: 16, height: 16)

                        Text(statusLabel)
                            .font(.system(size: 13, weight: .semibold))
                            .foregroundStyle(.white.opacity(0.9))

                        if let detail = status.detail, !detail.isEmpty {
                            Text(detail)
                                .font(.system(size: 12))
                                .foregroundStyle(.white.opacity(0.45))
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
            }
            .background(
                RoundedRectangle(cornerRadius: Constants.UI.inputCornerRadius, style: .continuous)
                    .fill(Constants.UI.inputBackground)
            )
            .overlay(
                RoundedRectangle(cornerRadius: Constants.UI.inputCornerRadius, style: .continuous)
                    .strokeBorder(Color(hex: "343434"), lineWidth: 1)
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
                    get: { reasoningEnabled },
                    set: { newValue in onSetReasoning(newValue) }
                ),
                lightResearchEnabled: Binding(
                    get: { lightResearchEnabled },
                    set: { newValue in onSetLightResearch(newValue) }
                ),
                deepResearchEnabled: Binding(
                    get: { deepResearchEnabled },
                    set: { newValue in onSetDeepResearch(newValue) }
                )
            )
        }
        .animation(.easeInOut(duration: 0.15), value: pendingAttachments.isEmpty)
        .animation(.easeInOut(duration: 0.15), value: queuedSkills.count)
        .animation(.easeInOut(duration: 0.15), value: canSend)
        .animation(.easeInOut(duration: 0.15), value: isStreaming)
        .animation(.easeInOut(duration: 0.15), value: reasoningEnabled)
        .animation(.easeInOut(duration: 0.15), value: currentStatus != nil)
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
}
