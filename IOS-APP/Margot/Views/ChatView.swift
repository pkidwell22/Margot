import SwiftUI
import PhotosUI
import UniformTypeIdentifiers

struct ChatView: View {
    @Environment(ChatViewModel.self) private var viewModel
    @Environment(AppState.self) private var appState
    @Environment(AppSettings.self) private var settings
    @Environment(ModelCatalogService.self) private var modelCatalog

    @State private var inputText = ""
    @State private var pendingAttachments: [PendingAttachment] = []
    @State private var scrollProxy: ScrollViewProxy?
    @State private var showReconnectedToast = false
    @State private var showSlashCommands = false
    @State private var slashFilter = ""
    @State private var skillsViewModel = SkillsViewModel()
    @State private var showingAttachmentOptions = false
    @State private var isKeyboardVisible = false
    @State private var pendingAutoScrollTask: Task<Void, Never>?
    @State private var lastStreamingAutoScrollAt = Date.distantPast
    @State private var draftSaveTask: Task<Void, Never>?
    /// True when the user manually scrolls up during streaming — suppresses autoscroll
    @State private var userScrolledAway = false

    var body: some View {
        ZStack {
            // Background
            Constants.UI.backgroundMain.ignoresSafeArea()

            // Content
            VStack(spacing: 0) {
                // Empty state (non-scrollable) or no connection
                if viewModel.messages.isEmpty && viewModel.streamingState == nil {
                    if !appState.connectionMonitor.isBackendReachable && !appState.connectionMonitor.isCheckingBackend {
                        NoConnectionView(onRetry: {
                            Haptics.light()
                            Task { await appState.connectionMonitor.checkBackend(force: true) }
                        })
                        .frame(maxHeight: .infinity)
                    } else {
                        EmptyStateView()
                    }
                }

                // Messages list
                if !viewModel.messages.isEmpty || viewModel.streamingState != nil {
                ScrollViewReader { proxy in
                    ScrollView {
                        LazyVStack(spacing: 0) {
                            Color.clear
                                .frame(height: 1)
                                .id("top")

                            // Load older messages button
                            if viewModel.hasMoreMessages {
                                Button {
                                    Task { await viewModel.loadOlderMessages() }
                                } label: {
                                    HStack(spacing: 8) {
                                        if viewModel.isLoadingOlderMessages {
                                            ProgressView()
                                                .tint(.white.opacity(0.5))
                                            Text("Loading...")
                                                .font(.system(size: 13, weight: .medium))
                                                .foregroundStyle(.white.opacity(0.5))
                                        } else {
                                            Image(systemName: "arrow.up")
                                                .font(.system(size: 12, weight: .semibold))
                                                .foregroundStyle(.white.opacity(0.5))
                                            Text("Load older messages")
                                                .font(.system(size: 13, weight: .medium))
                                                .foregroundStyle(.white.opacity(0.5))
                                        }
                                    }
                                    .frame(maxWidth: .infinity)
                                    .padding(.vertical, 10)
                                    .background(Color.white.opacity(0.04))
                                    .clipShape(RoundedRectangle(cornerRadius: 10))
                                    .overlay(
                                        RoundedRectangle(cornerRadius: 10)
                                            .strokeBorder(Color.white.opacity(0.06), lineWidth: 1)
                                    )
                                }
                                .buttonStyle(.plain)
                                .disabled(viewModel.isLoadingOlderMessages)
                                .padding(.horizontal, 16)
                                .padding(.vertical, 8)
                            }

                            // Messages
                            ForEach(viewModel.messages) { message in
                                // Trace summary above the answer (thinking -> doing -> answer)
                                // Prefers parts (CONV-001) with trace fallback for historical messages
                                if message.hasTraceContent {
                                    ToolTraceSummary(items: message.traceDisplayItems)
                                        .id("trace-\(message.id)")
                                }

                                MessageBubble(message: message)
                                    .id(message.id)
                            }

                            // Streaming message
                            if let streamingState = viewModel.streamingState {
                                // Preamble text (content that arrived before any tools)
                                if !streamingState.preTraceContent.isEmpty {
                                    StreamingPreambleBubble(text: streamingState.preTraceContent)
                                        .id("preamble")
                                }

                                // Live trace feed (thinking -> doing -> answer)
                                if !streamingState.toolCalls.isEmpty || !streamingState.reasoningSegments.isEmpty {
                                    ToolTraceFeed(
                                        toolCalls: streamingState.toolCalls,
                                        reasoningSegments: streamingState.reasoningSegments,
                                        optimisticNextStep: streamingState.optimisticNextStep
                                    )
                                    .id("trace-live")
                                }

                                // Post-trace response text
                                StreamingMessageBubble(state: streamingState)
                                    .id("streaming")
                            }

                            // Upload progress indicator
                            if viewModel.isUploading {
                                UploadProgressView(progress: viewModel.uploadProgress)
                                    .id("uploading")
                            }

                            // Scroll anchor
                            Color.clear
                                .frame(height: hasContent ? bottomPadding : 1)
                                .id("bottom")
                        }
                        .padding(.top, 60) // Space for header
                    }
                    .scrollIndicators(.hidden) // Native iOS feel - no scroll indicators
                    .scrollDismissesKeyboard(.interactively)
                    .simultaneousGesture(
                        DragGesture(minimumDistance: 12).onChanged { gesture in
                            dismissKeyboard()
                            // Detect scroll-away during streaming: negative translation.height
                            // means finger moved upward, scrolling content toward the top
                            // (away from the bottom where new content appears)
                            if viewModel.isStreaming && gesture.translation.height < -20 {
                                userScrolledAway = true
                            }
                        }
                    )
                    .onAppear {
                        scrollProxy = proxy
                    }
                    .onChange(of: viewModel.messages.count) { _, newCount in
                        if newCount == 0 {
                            // Defer to next run loop so layout settles before scrolling
                            Task { @MainActor in
                                scrollToTop()
                            }
                        } else if !viewModel.isLoadingOlderMessages {
                            scrollToBottom()
                        }
                    }
                    .onChange(of: viewModel.scrollAnchorAfterPrepend) { _, anchorId in
                        if let anchorId {
                            scrollProxy?.scrollTo(anchorId, anchor: .top)
                            viewModel.clearScrollAnchor()
                        }
                    }
                    .onChange(of: viewModel.streamingState?.content) { _, _ in
                        handleStreamingScrollUpdate()
                    }
                    .onChange(of: viewModel.streamingState?.toolCalls.count) { _, _ in
                        handleStreamingScrollUpdate()
                    }
                    .onChange(of: viewModel.streamingState?.reasoningSegments.count) { _, _ in
                        handleStreamingScrollUpdate()
                    }
                    .onChange(of: viewModel.isStreaming) { _, isStreaming in
                        if !isStreaming {
                            userScrolledAway = false
                        }
                    }
                    .onChange(of: viewModel.isUploading) { _, _ in
                        scrollToBottom(animated: false, ensure: false)
                    }
                }
            }
            }

            // Header background + buttons
            VStack(spacing: 0) {
                ChatHeaderView()
                    .padding(.top, 8)
                    .padding(.horizontal, 16)
                    .background(
                        Constants.UI.backgroundMain
                            .ignoresSafeArea(edges: .top)
                    )

                // Gradient fade below header
                LinearGradient(
                    colors: [
                        Constants.UI.backgroundMain,
                        Constants.UI.backgroundMain.opacity(0)
                    ],
                    startPoint: .top,
                    endPoint: .bottom
                )
                .frame(height: 20)
                .allowsHitTesting(false)

                Spacer()
            }

            // Connection status badge
            VStack {
                HStack {
                    Spacer()
                    ConnectionBadge()
                    Spacer()
                }
                .padding(.top, 60)
                Spacer()
            }
            .animation(Constants.Animation.standard, value: appState.connectionMonitor.isBackendReachable)

            // Error toast
            if let error = viewModel.errorMessage {
                VStack {
                    ErrorToast(message: error, onDismiss: {
                        viewModel.clearError()
                    })
                    Spacer()
                }
                .padding(.top, 100)
                .transition(.move(edge: .top).combined(with: .opacity))
            }

            // Reconnected toast
            if showReconnectedToast {
                VStack {
                    ReconnectedToast()
                    Spacer()
                }
                .padding(.top, 100)
                .transition(.move(edge: .top).combined(with: .opacity))
                .onAppear {
                    Task {
                        try? await Task.sleep(for: .seconds(2))
                        showReconnectedToast = false
                    }
                }
            }

            // Debug overlay for usage stats
            if settings.showDebugInfo, let stats = viewModel.lastUsageStats {
                VStack(alignment: .leading, spacing: 4) {
                    if let prompt = stats.promptTokens {
                        Text("Prompt: \(prompt)")
                    }
                    if let completion = stats.completionTokens {
                        Text("Completion: \(completion)")
                    }
                    if let prompt = stats.promptTokens, let completion = stats.completionTokens {
                        Text("Total: \(prompt + completion)")
                    }
                }
                .font(.caption.monospaced())
                .foregroundStyle(.secondary)
                .padding(8)
                .background(.ultraThinMaterial)
                .clipShape(RoundedRectangle(cornerRadius: 8))
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topTrailing)
                .padding(.top, 100)
                .padding(.trailing, 16)
            }
        }
        .overlay {
            if showSlashCommands {
                Color.black.opacity(0.01)
                    .ignoresSafeArea()
                    .onTapGesture { showSlashCommands = false }
            }
        }
        .safeAreaInset(edge: .bottom, spacing: 0) {
            VStack(spacing: 0) {
                if showSlashCommands {
                    SlashCommandPopup(
                        groups: skillsViewModel.filteredSkills(filter: slashFilter),
                        queuedSkillNames: Set(viewModel.queuedSkills.map { $0.name }),
                        slashLabel: { skillsViewModel.slashLabel(for: $0) },
                        onSelect: { skill in
                            handleSlashCommand(skill)
                            showSlashCommands = false
                        },
                        onDismiss: {
                            showSlashCommands = false
                        }
                    )
                    .transition(.move(edge: .bottom).combined(with: .opacity))
                    .padding(.horizontal, 16)
                    .padding(.bottom, 8)
                }

                ChatInputBar(
                    text: $inputText,
                    pendingAttachments: $pendingAttachments,
                    isStreaming: viewModel.isStreaming || viewModel.isUploading,
                    reasoningEnabled: settings.selectedReasoningLevel != "none",
                    lightResearchEnabled: settings.useLightResearch,
                    deepResearchEnabled: settings.useDeepResearch,
                    internetProvider: viewModel.internetProvider,
                    currentStatus: viewModel.streamingState?.currentStatus,
                    queuedSkills: viewModel.queuedSkills,
                    onRemoveQueuedSkill: { viewModel.removeQueuedSkill(name: $0) },
                    onClearQueue: { viewModel.clearQueuedSkills() },
                    onSetReasoning: { enabled in
                        settings.enableReasoning = enabled
                        settings.selectedReasoningLevel = enabled ? "default" : "none"
                    },
                    onSetLightResearch: setLightResearch,
                    onSetDeepResearch: setDeepResearch,
                    onSetInternetProvider: { viewModel.internetProvider = $0 },
                    models: modelCatalog.models,
                    selectedModelId: settings.selectedCoordinatorModel,
                    defaultModelId: modelCatalog.defaultModelId,
                    selectedReasoningLevel: settings.selectedReasoningLevel,
                    reasoningLevelsSupported: modelCatalog.supportsReasoningLevels(for: settings.selectedCoordinatorModel),
                    reasoningSupported: modelCatalog.supportsReasoning(for: settings.selectedCoordinatorModel),
                    onSelectModel: { settings.selectedCoordinatorModel = $0 },
                    onSelectReasoningLevel: { level in
                        settings.selectedReasoningLevel = level
                        settings.enableReasoning = level != "none"
                    },
                    onSend: sendMessage,
                    onStop: { viewModel.cancelStream() },
                    onFocusChange: { isFocused in
                        if isFocused {
                            scheduleAutoScroll(delay: 0.22, ensure: true)
                        }
                    }
                )
            }
            .animation(Constants.Animation.standard, value: showSlashCommands)
        }
        .animation(Constants.Animation.standard, value: viewModel.errorMessage != nil)
        .animation(Constants.Animation.standard, value: showReconnectedToast)
        .animation(Constants.Animation.standard, value: pendingAttachments.count)
        .onChange(of: inputText) { oldValue, newValue in
            if oldValue.isEmpty && !newValue.isEmpty && !isKeyboardVisible {
                scheduleAutoScroll(delay: 0, ensure: false)
            }

            // Debounced draft save
            draftSaveTask?.cancel()
            draftSaveTask = Task {
                try? await Task.sleep(for: .seconds(0.5))
                guard !Task.isCancelled else { return }
                DraftManager.shared.saveDraft(newValue, for: viewModel.conversationId)
            }

            // Detect "/" typed at start or after space/newline
            if newValue.hasSuffix("/") {
                let beforeSlash = newValue.dropLast()
                if beforeSlash.isEmpty || beforeSlash.last == " " || beforeSlash.last == "\n" {
                    showSlashCommands = true
                    slashFilter = ""
                    return
                }
            }

            // While slash menu is open, track slash context
            if showSlashCommands {
                if let slashRange = newValue.range(of: "/", options: .backwards) {
                    let beforeSlash = newValue[newValue.startIndex..<slashRange.lowerBound]
                    // Slash must be at start or after whitespace
                    if beforeSlash.isEmpty || beforeSlash.last == " " || beforeSlash.last == "\n" {
                        slashFilter = String(newValue[slashRange.upperBound...])
                        // Close if filter contains whitespace (user moved past slash context)
                        if slashFilter.contains(" ") || slashFilter.contains("\n") {
                            showSlashCommands = false
                        }
                    } else {
                        // Slash is mid-word, not a command trigger
                        showSlashCommands = false
                    }
                } else {
                    // No slash in input at all — user deleted it
                    showSlashCommands = false
                }
            }
        }
        .sheet(isPresented: $showingAttachmentOptions) {
            AttachmentOptionsSheet(
                pendingAttachments: $pendingAttachments,
                reasoningEnabled: Binding(
                    get: { settings.enableReasoning },
                    set: { settings.enableReasoning = $0 }
                ),
                lightResearchEnabled: Binding(
                    get: { settings.useLightResearch },
                    set: { setLightResearch($0) }
                ),
                deepResearchEnabled: Binding(
                    get: { settings.useDeepResearch },
                    set: { setDeepResearch($0) }
                ),
                internetProvider: Binding(
                    get: { viewModel.internetProvider },
                    set: { viewModel.internetProvider = $0 }
                )
            )
        }
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillChangeFrameNotification)) { notification in
            updateKeyboardHeight(notification)
        }
        .onReceive(NotificationCenter.default.publisher(for: UIResponder.keyboardWillHideNotification)) { _ in
            isKeyboardVisible = false
        }
        .onChange(of: isKeyboardVisible) { oldValue, newValue in
            if !oldValue && newValue {
                scheduleAutoScroll(delay: 0.32, ensure: true)
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: .connectionStateChanged)) { notification in
            if let isConnected = notification.userInfo?["isConnected"] as? Bool, isConnected {
                showReconnectedToast = true
                Haptics.success()
            }
        }
        .onChange(of: viewModel.conversationId) { oldId, newId in
            guard oldId != newId else { return }

            // Cancel pending debounce and save immediately for old conversation
            draftSaveTask?.cancel()
            DraftManager.shared.saveDraft(inputText, for: oldId)

            // Migrate draft if transitioning from new -> real conversation
            if oldId == nil, let newId {
                DraftManager.shared.migrateDraft(to: newId)
            }

            // Load draft for the conversation we're entering
            inputText = DraftManager.shared.loadDraft(for: newId)
        }
        .task {
            await skillsViewModel.loadSkills()
        }
        .onDisappear {
            // Save draft immediately on disappear
            draftSaveTask?.cancel()
            draftSaveTask = nil
            DraftManager.shared.saveDraft(inputText, for: viewModel.conversationId)

            pendingAutoScrollTask?.cancel()
            pendingAutoScrollTask = nil
        }
    }

    private func handleSlashCommand(_ skill: SkillSummary) {
        // Remove the "/" and any filter text from input
        if let slashRange = inputText.range(of: "/", options: .backwards) {
            inputText = String(inputText[inputText.startIndex..<slashRange.lowerBound])
        }

        viewModel.queueSkill(skill)
    }

    private func setLightResearch(_ enabled: Bool) {
        settings.useLightResearch = enabled
        if enabled {
            settings.useDeepResearch = false
        }
    }

    private func setDeepResearch(_ enabled: Bool) {
        settings.useDeepResearch = enabled
        if enabled {
            settings.useLightResearch = false
        }
    }

    private func sendMessage() {
        let message = inputText.trimmingCharacters(in: .whitespacesAndNewlines)
        let attachments = pendingAttachments
        let skillNames = viewModel.queuedSkills.map { $0.name }

        // Capture BEFORE sendMessage() — it may create a new conversationId
        let previousConversationId = viewModel.conversationId

        // Only clear input/queue after send is confirmed accepted
        let accepted = viewModel.sendMessage(message, attachments: attachments, manualSkillNames: skillNames)
        guard accepted else { return }

        inputText = ""
        pendingAttachments = []
        viewModel.clearQueuedSkills()
        draftSaveTask?.cancel()
        DraftManager.shared.clearDraft(for: previousConversationId)
        userScrolledAway = false

        // Scroll to bottom after slight delay
        scheduleAutoScroll(delay: 0.1, ensure: true)
    }

    private func handleStreamingScrollUpdate() {
        guard !userScrolledAway else { return }
        let now = Date()
        guard now.timeIntervalSince(lastStreamingAutoScrollAt) >= 0.12 else {
            return
        }

        lastStreamingAutoScrollAt = now

        // During trace-only phase, keep trace feed in view
        // Once response text starts, scroll to bottom to follow it
        let hasResponseContent = !(viewModel.streamingState?.content.isEmpty ?? true)
        let target = hasResponseContent ? "bottom" : "trace-live"
        scrollProxy?.scrollTo(target, anchor: .bottom)
    }

    private func dismissKeyboard() {
        UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
    }

    private func scheduleAutoScroll(delay: TimeInterval, ensure: Bool) {
        pendingAutoScrollTask?.cancel()
        pendingAutoScrollTask = Task { @MainActor in
            if delay > 0 {
                try? await Task.sleep(for: .seconds(delay))
            }

            guard !Task.isCancelled else { return }
            scrollToBottom(animated: false, ensure: ensure)
        }
    }

    private func scrollToBottom(animated: Bool = true, ensure: Bool = true) {
        guard hasContent else { return }
        if animated {
            withAnimation(Constants.Animation.standard) {
                scrollProxy?.scrollTo("bottom", anchor: .bottom)
            }
        } else {
            scrollProxy?.scrollTo("bottom", anchor: .bottom)
        }
        guard ensure else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.1) {
            scrollProxy?.scrollTo("bottom", anchor: .bottom)
        }
    }

    private func scrollToTop() {
        scrollProxy?.scrollTo("top", anchor: .top)
    }

    private var bottomPadding: CGFloat {
        pendingAttachments.isEmpty ? 12 : 20
    }

    private var hasContent: Bool {
        !viewModel.messages.isEmpty || viewModel.streamingState != nil || viewModel.isUploading
    }

    private func updateKeyboardHeight(_ notification: Notification) {
        guard let frame = notification.userInfo?[UIResponder.keyboardFrameEndUserInfoKey] as? CGRect else {
            return
        }

        let screenHeight = UIScreen.main.bounds.height
        let overlap = max(0, screenHeight - frame.minY)
        let keyboardIsVisible = overlap > 0
        guard keyboardIsVisible != isKeyboardVisible else { return }
        isKeyboardVisible = keyboardIsVisible
    }
}

// MARK: - Upload Progress View

struct UploadProgressView: View {
    let progress: (current: Int, total: Int)?

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    ProgressView()
                        .tint(.white.opacity(0.72))

                    if let progress = progress {
                        Text("Uploading \(progress.current + 1) of \(progress.total)...")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    } else {
                        Text("Uploading...")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(Color.white.opacity(0.05))
            .clipShape(RoundedRectangle(cornerRadius: Constants.UI.cornerRadius))

            Spacer(minLength: 40)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
    }
}

// MARK: - Supporting Views

struct EmptyStateView: View {
    var body: some View {
        VStack(spacing: 16) {
            Spacer(minLength: 0)
            Image("MountainLogo")
                .resizable()
                .aspectRatio(contentMode: .fit)
                .frame(width: 80, height: 80)
            Text("Hi! I'm Margot.")
                .font(.custom("BricolageGrotesque-Regular", size: 28))
                .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
            Spacer(minLength: 0)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .contentShape(Rectangle())
        .onTapGesture {
            UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
        }
        .gesture(
            DragGesture(minimumDistance: 20)
                .onChanged { _ in
                    UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
                }
        )
    }
}

struct ChatHeaderView: View {
    @Environment(ChatViewModel.self) private var viewModel
    @Environment(AppState.self) private var appState

    var body: some View {
        HStack {
            // Menu button
            Button(action: { appState.toggleSidebar() }) {
                Image(systemName: "line.3.horizontal")
                    .font(.system(size: 20, weight: .medium))
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
            }

            Spacer()

            // Title
            if let title = viewModel.conversationTitle {
                Text(title)
                    .font(.custom("BricolageGrotesque-Medium", size: 16))
                    .foregroundStyle(.white)
                    .lineLimit(1)
            }

            Spacer()

            // New chat button
            Button(action: {
                viewModel.newConversation()
                appState.setCurrentConversation(nil)
            }) {
                Text("New Chat")
                    .font(.custom("BricolageGrotesque-Medium", size: 15))
                    .foregroundStyle(.white.opacity(0.7))
            }
        }
    }
}

struct ErrorToast: View {
    let message: String
    let onDismiss: () -> Void

    var body: some View {
        HStack(spacing: 10) {
            Image(systemName: "exclamationmark.triangle")
                .font(.system(size: 14))
                .foregroundStyle(.white.opacity(0.5))

            Text(message)
                .font(.system(size: 13, weight: .medium))
                .foregroundStyle(.white.opacity(0.6))

            Spacer()

            Button(action: onDismiss) {
                Image(systemName: "xmark")
                    .font(.system(size: 12, weight: .medium))
                    .foregroundStyle(.white.opacity(0.3))
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .background(Color(hex: "1e1e1e").opacity(0.92))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .overlay(
            RoundedRectangle(cornerRadius: 12)
                .strokeBorder(Color.white.opacity(0.08), lineWidth: 1)
        )
        .padding(.horizontal, 16)
    }
}

struct ReconnectedToast: View {
    var body: some View {
        HStack(spacing: 8) {
            Image(systemName: "checkmark")
                .font(.system(size: 12, weight: .semibold))
                .foregroundStyle(.white.opacity(0.6))
            Text("Reconnected")
                .font(.system(size: 13, weight: .medium))
                .foregroundStyle(.white.opacity(0.6))
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 10)
        .background(Color(hex: "1e1e1e").opacity(0.92))
        .clipShape(Capsule())
        .overlay(
            Capsule()
                .strokeBorder(Color.white.opacity(0.08), lineWidth: 1)
        )
    }
}

struct NoConnectionView: View {
    let onRetry: () -> Void

    var body: some View {
        VStack(spacing: 20) {
            Image(systemName: "wifi.slash")
                .font(.system(size: 56))
                .foregroundStyle(.secondary)

            Text("Can't Connect to Margot")
                .font(.title2)
                .fontWeight(.semibold)
                .foregroundStyle(.white)

            Text("Make sure Tailscale is connected and your backend is running.")
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 40)

            Button(action: onRetry) {
                Label("Retry", systemImage: "arrow.clockwise")
                    .font(.headline)
                    .foregroundStyle(.white)
                    .padding(.horizontal, 24)
                    .padding(.vertical, 12)
                    .background(Color.white.opacity(0.08))
                    .clipShape(Capsule())
                    .overlay(
                        Capsule()
                            .strokeBorder(Color.white.opacity(0.1), lineWidth: 1)
                    )
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .padding(.top, 100)
    }
}

// MARK: - Attachment Options Sheet

struct AttachmentOptionsSheet: View {
    @Environment(\.dismiss) private var dismiss
    @Environment(AppSettings.self) private var appSettings
    @Environment(ModelCatalogService.self) private var modelCatalog
    @Binding var pendingAttachments: [PendingAttachment]
    @Binding var reasoningEnabled: Bool
    @Binding var lightResearchEnabled: Bool
    @Binding var deepResearchEnabled: Bool
    @Binding var internetProvider: String

    @State private var showPhotoPicker = false
    @State private var showDocumentPicker = false
    @State private var selectedPhotoItems: [PhotosPickerItem] = []
    @State private var showAlert = false
    @State private var alertMessage = ""
    @State private var localReasoningEnabled = false
    @State private var localReasoningLevel = "none"
    @State private var localLightResearchEnabled = false
    @State private var localDeepResearchEnabled = false

    private var remainingSlots: Int {
        Constants.Attachments.maxTotalAttachments - pendingAttachments.count
    }

    private var canAddMore: Bool {
        remainingSlots > 0
    }

    private var subtitleText: String {
        canAddMore
            ? "Attach files and choose how Margot should approach the next message"
            : "Attachment limit reached (\(Constants.Attachments.maxTotalAttachments) max)"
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
                    Text("Add to Chat")
                        .font(.custom("BricolageGrotesque-SemiBold", size: 26))
                        .foregroundStyle(.white.opacity(0.92))

                    Text(subtitleText)
                        .font(.custom("BricolageGrotesque-Regular", size: 12))
                        .foregroundStyle(.white.opacity(0.45))
                        .lineLimit(2)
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
                .overlay(
                    Capsule().strokeBorder(Color(hex: "373737"), lineWidth: 1)
                )
            }
            .padding(.horizontal, 20)
            .padding(.bottom, 14)

            VStack(spacing: 16) {
                HStack(spacing: 14) {
                    AttachmentActionTile(
                        iconName: "photo.on.rectangle",
                        title: "Photos",
                        enabled: canAddMore,
                        action: { showPhotoPicker = true }
                    )

                    AttachmentActionTile(
                        iconName: "doc",
                        title: "Files",
                        enabled: canAddMore,
                        action: { showDocumentPicker = true }
                    )
                }

                VStack(spacing: 0) {
                    if modelCatalog.supportsReasoning(for: appSettings.selectedCoordinatorModel) {
                        if modelCatalog.supportsReasoningLevels(for: appSettings.selectedCoordinatorModel) {
                            ReasoningLevelPickerRow(
                                selectedLevel: $localReasoningLevel,
                                onChange: { newLevel in
                                    appSettings.selectedReasoningLevel = newLevel
                                    let enabled = newLevel != "none"
                                    localReasoningEnabled = enabled
                                    reasoningEnabled = enabled
                                }
                            )
                        } else {
                            AttachmentToggleRow(
                                title: "Reasoning",
                                subtitle: "Give Margot more time to think",
                                isOn: reasoningToggleBinding
                            )
                        }

                        AttachmentToggleDivider()
                    }

                    AttachmentToggleRow(
                        title: "Light Research",
                        subtitle: "Quicker research across the web",
                        isOn: lightResearchToggleBinding
                    )

                    AttachmentToggleDivider()

                    AttachmentToggleRow(
                        title: "Deep Research",
                        subtitle: "Slower, more thorough investigation",
                        isOn: deepResearchToggleBinding
                    )
                }
                .background(Color(hex: "1f1f1f"))
                .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 18, style: .continuous)
                        .strokeBorder(Color(hex: "303030"), lineWidth: 1)
                )

                // Web search provider picker
                VStack(spacing: 0) {
                    HStack(spacing: 12) {
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Web Search")
                                .font(.custom("BricolageGrotesque-Medium", size: 16))
                                .foregroundStyle(.white.opacity(0.92))

                            Text("Provider for web searches")
                                .font(.custom("BricolageGrotesque-Regular", size: 12))
                                .foregroundStyle(.white.opacity(0.42))
                        }

                        Spacer()

                        Picker("", selection: $internetProvider) {
                            Text("Brave").tag("brave")
                            Text("Firecrawl").tag("firecrawl")
                        }
                        .pickerStyle(.segmented)
                        .frame(width: 180)
                    }
                    .padding(.horizontal, 16)
                    .padding(.vertical, 18)
                }
                .background(Color(hex: "1f1f1f"))
                .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 18, style: .continuous)
                        .strokeBorder(Color(hex: "303030"), lineWidth: 1)
                )

                // Sub-agents section header
                HStack {
                    Text("SUB-AGENTS")
                        .font(.system(size: 11, weight: .semibold))
                        .tracking(0.88)
                        .foregroundStyle(.white.opacity(0.35))
                    Spacer()
                }
                .padding(.top, 4)

                VStack(spacing: 0) {
                    AttachmentToggleRow(
                        title: "Image Generation",
                        subtitle: "Create images with FLUX",
                        isOn: Binding(
                            get: { appSettings.useNanoBanana },
                            set: { appSettings.useNanoBanana = $0 }
                        )
                    )

                    AttachmentToggleDivider()

                    AttachmentToggleRow(
                        title: "Video Generation",
                        subtitle: "Create videos with Veo",
                        isOn: Binding(
                            get: { appSettings.useVeo },
                            set: { appSettings.useVeo = $0 }
                        )
                    )

                    AttachmentToggleDivider()

                    AttachmentToggleRow(
                        title: "Browser Control",
                        subtitle: "Automated web browsing",
                        isOn: Binding(
                            get: { appSettings.useBrowserControl },
                            set: { appSettings.useBrowserControl = $0 }
                        )
                    )
                }
                .background(Color(hex: "1f1f1f"))
                .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
                .overlay(
                    RoundedRectangle(cornerRadius: 18, style: .continuous)
                        .strokeBorder(Color(hex: "303030"), lineWidth: 1)
                )
            }
            .padding(.horizontal, 20)

            Spacer(minLength: 0)
        }
        .background(Color(hex: "151515"))
        .onAppear {
            localReasoningEnabled = reasoningEnabled
            localReasoningLevel = appSettings.selectedReasoningLevel
            localLightResearchEnabled = lightResearchEnabled
            localDeepResearchEnabled = deepResearchEnabled
        }
        .presentationBackground(Constants.UI.backgroundMain)
        .photosPicker(
            isPresented: $showPhotoPicker,
            selection: $selectedPhotoItems,
            maxSelectionCount: min(5, remainingSlots),
            matching: .any(of: [.images, .videos])
        )
        .onChange(of: selectedPhotoItems) { _, newItems in
            Task {
                await processSelectedPhotos(newItems)
                selectedPhotoItems = []
                if !showAlert {
                    dismiss()
                }
            }
        }
        .fileImporter(
            isPresented: $showDocumentPicker,
            allowedContentTypes: supportedContentTypes,
            allowsMultipleSelection: true
        ) { result in
            handleFileImportResult(result)
            if !showAlert {
                dismiss()
            }
        }
        .alert("Attachment Limit", isPresented: $showAlert) {
            Button("OK", role: .cancel) {
                dismiss()
            }
        } message: {
            Text(alertMessage)
        }
        .presentationDetents([.height(780)])
        .presentationDragIndicator(.hidden)
        .preferredColorScheme(.dark)
    }

    private var reasoningToggleBinding: Binding<Bool> {
        Binding(
            get: { localReasoningEnabled },
            set: { newValue in
                localReasoningEnabled = newValue
                reasoningEnabled = newValue
                let level = newValue ? "default" : "none"
                localReasoningLevel = level
                appSettings.selectedReasoningLevel = level
            }
        )
    }

    private var lightResearchToggleBinding: Binding<Bool> {
        Binding(
            get: { localLightResearchEnabled },
            set: { newValue in
                localLightResearchEnabled = newValue
                lightResearchEnabled = newValue
                if newValue {
                    localDeepResearchEnabled = false
                    deepResearchEnabled = false
                }
            }
        )
    }

    private var deepResearchToggleBinding: Binding<Bool> {
        Binding(
            get: { localDeepResearchEnabled },
            set: { newValue in
                localDeepResearchEnabled = newValue
                deepResearchEnabled = newValue
                if newValue {
                    localLightResearchEnabled = false
                    lightResearchEnabled = false
                }
            }
        )
    }

    private var supportedContentTypes: [UTType] {
        [
            .pdf,
            .plainText,
            .rtf,
            .html,
            .json,
            .xml,
            .spreadsheet,
            .presentation,
            .image,
            .movie,
            .audio,
            .data
        ]
    }

    @MainActor
    private func processSelectedPhotos(_ items: [PhotosPickerItem]) async {
        let processor = AttachmentProcessor.shared
        let result = await processor.processPhotos(items, remainingSlots: remainingSlots)

        pendingAttachments.append(contentsOf: result.attachments)

        if !result.skippedFiles.isEmpty {
            alertMessage = processor.formatFileTooLargeMessage(filenames: result.skippedFiles)
            showAlert = true
        }
    }

    private func handleFileImportResult(_ result: Result<[URL], Error>) {
        switch result {
        case .success(let urls):
            let processor = AttachmentProcessor.shared
            let processingResult = processor.processFiles(urls, remainingSlots: remainingSlots)

            pendingAttachments.append(contentsOf: processingResult.attachments)

            if !processingResult.skippedFiles.isEmpty {
                alertMessage = processor.formatFileTooLargeMessage(filenames: processingResult.skippedFiles)
                showAlert = true
            } else if processingResult.slotLimitReached {
                alertMessage = processor.formatSlotLimitMessage(added: processingResult.attachments.count)
                showAlert = true
            }

        case .failure(let error):
            print("[AttachmentOptionsSheet] File import failed: \(error)")
        }
    }
}

struct AttachmentActionTile: View {
    let iconName: String
    let title: String
    let enabled: Bool
    let action: () -> Void

    var body: some View {
        Button(action: {
            Haptics.light()
            action()
        }) {
            VStack(spacing: 14) {
                Image(systemName: iconName)
                    .font(.system(size: 26, weight: .regular))
                    .foregroundStyle(.white.opacity(enabled ? 0.72 : 0.28))
                    .frame(height: 28)

                Text(title)
                    .font(.custom("BricolageGrotesque-Medium", size: 16))
                    .foregroundStyle(.white.opacity(enabled ? 0.9 : 0.4))
            }
            .frame(maxWidth: .infinity)
            .frame(height: 128)
            .background(Color.black.opacity(0.42))
            .clipShape(RoundedRectangle(cornerRadius: 18, style: .continuous))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(!enabled)
    }
}

struct AttachmentToggleRow: View {
    var iconName: String? = nil
    let title: String
    let subtitle: String
    @Binding var isOn: Bool

    private var toggleBinding: Binding<Bool> {
        Binding(
            get: { isOn },
            set: { newValue in
                isOn = newValue
                Haptics.light()
            }
        )
    }

    var body: some View {
        HStack(spacing: 12) {
            if let iconName {
                Image(systemName: iconName)
                    .font(.system(size: 22, weight: .regular))
                    .foregroundStyle(.white.opacity(0.82))
                    .frame(width: 28)
            }

            VStack(alignment: .leading, spacing: 2) {
                Text(title)
                    .font(.custom("BricolageGrotesque-Medium", size: 16))
                    .foregroundStyle(.white.opacity(0.92))

                Text(subtitle)
                    .font(.custom("BricolageGrotesque-Regular", size: 12))
                    .foregroundStyle(.white.opacity(0.42))
            }

            Spacer()

            Toggle("", isOn: toggleBinding)
                .labelsHidden()
                .tint(.blue)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 18)
        .contentShape(Rectangle())
    }
}

struct AttachmentToggleDivider: View {
    var body: some View {
        Rectangle()
            .fill(Color.white.opacity(0.07))
            .frame(height: 1)
            .padding(.horizontal, 16)
    }
}

struct ReasoningLevelPickerRow: View {
    @Binding var selectedLevel: String
    let onChange: (String) -> Void

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 2) {
                Text("Reasoning Level")
                    .font(.custom("BricolageGrotesque-Medium", size: 16))
                    .foregroundStyle(.white.opacity(0.92))
                Text("Control depth of AI thinking")
                    .font(.custom("BricolageGrotesque-Regular", size: 12))
                    .foregroundStyle(.white.opacity(0.42))
            }

            Spacer()

            Menu {
                ForEach(ReasoningLevelConfig.allLevels, id: \.self) { level in
                    Button {
                        Haptics.light()
                        selectedLevel = level
                        onChange(level)
                    } label: {
                        if level == selectedLevel {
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
                HStack(spacing: 4) {
                    Text(ReasoningLevelConfig.displayName(for: selectedLevel))
                    Image(systemName: "chevron.up.chevron.down")
                        .font(.system(size: 10))
                }
                .font(.custom("BricolageGrotesque-Medium", size: 14))
                .foregroundStyle(.white.opacity(0.7))
                .padding(.horizontal, 12)
                .padding(.vertical, 6)
                .background(Color.white.opacity(0.08))
                .clipShape(Capsule())
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 18)
        .contentShape(Rectangle())
    }
}

#Preview {
    ChatView()
        .environment(ChatViewModel())
        .environment(AppState())
        .environment(AppSettings())
        .environment(ModelCatalogService())
}
