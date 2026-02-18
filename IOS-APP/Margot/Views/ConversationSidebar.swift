import SwiftUI
import UniformTypeIdentifiers

struct ConversationSidebar: View {
    @Environment(AppState.self) private var appState
    @Environment(ChatViewModel.self) private var chatViewModel
    @Environment(AppSettings.self) private var appSettings
    @Environment(NotificationReplyHandler.self) private var replyHandler
    @State private var listViewModel = ConversationListViewModel()
    @State private var editMode: EditMode = .inactive
    @State private var isBulkSelectMode = false
    @State private var selectedConversationIds: Set<String> = []
    @State private var showBulkDeleteConfirmation = false
    @State private var showExportFileExporter = false
    @State private var exportArchiveDocument: BulkExportArchiveDocument?
    @State private var exportArchiveFilename = "conversations-export"
    @State private var sidebarAlertMessage: String?

    private let maxBulkSelection = 50

    var body: some View {
        VStack(spacing: 0) {
            SidebarHeader(
                pinnedCount: listViewModel.conversations.filter(\.isPinned).count,
                conversationCount: listViewModel.conversations.count,
                isBulkSelectMode: isBulkSelectMode,
                onToggleBulkSelectMode: toggleBulkSelectMode
            )

            Divider()
                .background(Color.white.opacity(0.1))

            if isBulkSelectMode {
                BulkSelectionToolbar(
                    selectedCount: selectedConversationIds.count,
                    selectedPinnedCount: selectedPinnedCount,
                    maxSelection: maxBulkSelection,
                    onExport: handleBulkExport,
                    onDelete: requestBulkDelete,
                    onClearSelection: clearBulkSelection
                )
                .padding(.horizontal, 10)
                .padding(.vertical, 8)
                .transition(.move(edge: .top).combined(with: .opacity))

                Divider()
                    .background(Color.white.opacity(0.08))
            }

            if listViewModel.isLoading && listViewModel.conversations.isEmpty {
                LoadingView()
            } else if listViewModel.conversations.isEmpty {
                EmptySidebarView()
            } else {
                ConversationList(
                    conversations: listViewModel.conversations,
                    selectedId: chatViewModel.conversationId,
                    isBulkSelectMode: isBulkSelectMode,
                    selectedConversationIds: selectedConversationIds,
                    onSelect: selectConversation,
                    onToggleBulkSelection: toggleBulkSelection,
                    onReorderPinned: { orderedIds in
                        Task {
                            await listViewModel.reorderPinnedConversations(orderedIds: orderedIds)
                        }
                    },
                    onLoadMore: { conversation in
                        Task { await listViewModel.loadMoreIfNeeded(currentItem: conversation) }
                    }
                )
                .refreshable { await listViewModel.refresh() }
            }
        }
        .environment(\.editMode, $editMode)
        .frame(width: 280)
        .background(Constants.UI.backgroundSidebar)
        .task {
            listViewModel.bind(settings: appSettings)
            await listViewModel.loadConversations()
        }
        .onChange(of: appSettings.userId) { _, _ in
            Task {
                await listViewModel.loadConversations()
            }
        }
        .onChange(of: listViewModel.errorMessage) { _, newValue in
            guard let newValue, !newValue.isEmpty else { return }
            sidebarAlertMessage = newValue
        }
        .onChange(of: listViewModel.conversations) { _, _ in
            let availableIds = Set(listViewModel.conversations.map(\.id))
            selectedConversationIds = selectedConversationIds.filter { availableIds.contains($0) }

            if listViewModel.conversations.isEmpty {
                isBulkSelectMode = false
                selectedConversationIds.removeAll()
                editMode = .inactive
            }
        }
        .onChange(of: isBulkSelectMode) { _, isEnabled in
            if isEnabled {
                editMode = .inactive
            }
        }
        .onChange(of: replyHandler.pendingNavigationConversationId) { _, conversationId in
            guard let conversationId else { return }
            Task {
                await navigateToConversationFromNotification(conversationId)
            }
        }
        .alert(
            "Conversation Action",
            isPresented: Binding(
                get: { sidebarAlertMessage != nil },
                set: { if !$0 { sidebarAlertMessage = nil; listViewModel.clearError() } }
            ),
            actions: {
                Button("OK", role: .cancel) {
                    sidebarAlertMessage = nil
                    listViewModel.clearError()
                }
            },
            message: {
                Text(sidebarAlertMessage ?? "Unknown error")
            }
        )
        .confirmationDialog(
            "Delete selected conversations?",
            isPresented: $showBulkDeleteConfirmation,
            titleVisibility: .visible
        ) {
            Button("Delete", role: .destructive) {
                handleBulkDelete()
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("This action cannot be undone.")
        }
        .fileExporter(
            isPresented: $showExportFileExporter,
            document: exportArchiveDocument,
            contentType: .zip,
            defaultFilename: exportArchiveFilename
        ) { result in
            switch result {
            case .success:
                Haptics.success()
            case .failure(let error):
                sidebarAlertMessage = "Export failed: \(error.localizedDescription)"
            }

            exportArchiveDocument = nil
        }
    }

    private var selectedConversations: [Conversation] {
        listViewModel.conversations.filter { selectedConversationIds.contains($0.id) }
    }

    private var selectedPinnedCount: Int {
        selectedConversations.filter(\.isPinned).count
    }

    private var isSelectionOverLimit: Bool {
        selectedConversationIds.count > maxBulkSelection
    }

    private func toggleBulkSelectMode() {
        withAnimation(Constants.Animation.standard) {
            isBulkSelectMode.toggle()
        }

        if !isBulkSelectMode {
            clearBulkSelection()
        }
    }

    private func clearBulkSelection() {
        selectedConversationIds.removeAll()
    }

    private func toggleBulkSelection(_ conversation: Conversation) {
        if selectedConversationIds.contains(conversation.id) {
            selectedConversationIds.remove(conversation.id)
        } else {
            selectedConversationIds.insert(conversation.id)
        }
    }

    private func handleBulkExport() {
        guard !selectedConversationIds.isEmpty else {
            sidebarAlertMessage = "Select at least one conversation to export"
            return
        }

        if isSelectionOverLimit {
            sidebarAlertMessage = "Select at most \(maxBulkSelection) conversations"
            return
        }

        let ids = Array(selectedConversationIds)
        Task {
            if let archive = await listViewModel.bulkExportConversations(ids: ids) {
                guard !archive.data.isEmpty else {
                    sidebarAlertMessage = "Export archive was empty"
                    return
                }

                exportArchiveDocument = BulkExportArchiveDocument(data: archive.data)
                exportArchiveFilename = archive.filename.replacingOccurrences(of: ".zip", with: "")
                showExportFileExporter = true
            }
        }
    }

    private func requestBulkDelete() {
        guard !selectedConversationIds.isEmpty else {
            sidebarAlertMessage = "Select at least one conversation to delete"
            return
        }

        if isSelectionOverLimit {
            sidebarAlertMessage = "Select at most \(maxBulkSelection) conversations"
            return
        }

        if selectedPinnedCount > 0 {
            sidebarAlertMessage = "Unpin selected conversations before bulk delete"
            return
        }

        showBulkDeleteConfirmation = true
    }

    private func handleBulkDelete() {
        let idsToDelete = Array(selectedConversationIds)
        guard !idsToDelete.isEmpty else { return }

        Task {
            let deletedCount = await listViewModel.bulkDeleteConversations(ids: idsToDelete)
            guard deletedCount > 0 else { return }

            if let currentConversationId = chatViewModel.conversationId,
               idsToDelete.contains(currentConversationId) {
                chatViewModel.newConversation()
                appState.currentConversationId = nil
            }

            Haptics.success()
            clearBulkSelection()

            if listViewModel.conversations.isEmpty {
                isBulkSelectMode = false
            }
        }
    }

    private func selectConversation(_ conversation: Conversation) {
        // Close sidebar immediately, then load conversation in background
        appState.currentConversationId = conversation.id
        appState.closeSidebar()
        Task {
            await chatViewModel.loadConversation(conversation)

            // Haptic feedback on error (toast already shows via ChatView)
            if chatViewModel.errorMessage != nil {
                Haptics.error()
            }
        }
    }

    @MainActor
    private func navigateToConversationFromNotification(_ conversationId: String) async {
        defer { replyHandler.pendingNavigationConversationId = nil }

        if let conversation = listViewModel.conversations.first(where: { $0.id == conversationId }) {
            selectConversation(conversation)
            return
        }

        await listViewModel.refresh()

        if let conversation = listViewModel.conversations.first(where: { $0.id == conversationId }) {
            selectConversation(conversation)
            return
        }

        // LOBSTER-13: For seed-message conversations, the backend may still be processing.
        // Retry once after a 2-second delay.
        try? await Task.sleep(nanoseconds: 2_000_000_000)
        await listViewModel.refresh()

        if let conversation = listViewModel.conversations.first(where: { $0.id == conversationId }) {
            selectConversation(conversation)
            return
        }

        sidebarAlertMessage = "Could not find conversation for this notification."
    }
}

struct SidebarHeader: View {
    @Environment(AppState.self) private var appState
    @Environment(ChatViewModel.self) private var chatViewModel
    let pinnedCount: Int
    let conversationCount: Int
    let isBulkSelectMode: Bool
    let onToggleBulkSelectMode: () -> Void

    var body: some View {
        HStack {
            Text("CHAT LIBRARY")
                .font(.caption)
                .fontWeight(.semibold)
                .foregroundStyle(.white.opacity(Constants.UI.textTertiary))
                .tracking(1.2)
            Spacer()
            if !isBulkSelectMode && pinnedCount > 1 {
                EditButton()
                    .font(.caption)
                    .tint(.brandGreen)
                    .accessibilityLabel("Reorder pinned conversations")
            }

            if conversationCount > 0 {
                Button(action: onToggleBulkSelectMode) {
                    Text(isBulkSelectMode ? "Done" : "Select")
                        .font(.caption)
                        .fontWeight(.semibold)
                        .foregroundStyle(.brandGreen)
                }
                .padding(.horizontal, 2)
                .accessibilityLabel(isBulkSelectMode ? "Exit selection mode" : "Enter selection mode")
            }

            Button(action: {
                Haptics.light()
                chatViewModel.newConversation()
                if isBulkSelectMode {
                    onToggleBulkSelectMode()
                }
                appState.closeSidebar()
            }) {
                Image(systemName: "plus")
                    .font(.system(size: 16, weight: .medium))
                    .foregroundStyle(.brandGreen)
            }
            .accessibilityLabel("New conversation")
            .accessibilityHint("Double tap to start a new conversation")
        }
        .padding()
    }
}

struct BulkSelectionToolbar: View {
    let selectedCount: Int
    let selectedPinnedCount: Int
    let maxSelection: Int
    let onExport: () -> Void
    let onDelete: () -> Void
    let onClearSelection: () -> Void

    private var isSelectionOverLimit: Bool {
        selectedCount > maxSelection
    }

    private var warningText: String? {
        if isSelectionOverLimit {
            return "Select at most \(maxSelection) conversations"
        }

        if selectedPinnedCount > 0 {
            return "Unpin \(selectedPinnedCount) selected before delete"
        }

        return nil
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text("\(selectedCount) selected")
                    .font(.caption)
                    .fontWeight(.semibold)
                    .foregroundStyle(.white.opacity(0.9))

                Spacer()

                Button("Clear") {
                    onClearSelection()
                }
                .font(.caption)
                .foregroundStyle(.white.opacity(0.75))
                .disabled(selectedCount == 0)
            }

            if let warningText {
                Text(warningText)
                    .font(.caption2)
                    .foregroundStyle(Color.yellow.opacity(0.9))
            }

            HStack(spacing: 8) {
                Button {
                    onExport()
                } label: {
                    Label("Export", systemImage: "square.and.arrow.up")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.bordered)
                .tint(.brandGreen)
                .disabled(selectedCount == 0 || isSelectionOverLimit)

                Button(role: .destructive) {
                    onDelete()
                } label: {
                    Label("Delete", systemImage: "trash")
                        .frame(maxWidth: .infinity)
                }
                .buttonStyle(.bordered)
                .disabled(selectedCount == 0 || isSelectionOverLimit || selectedPinnedCount > 0)
            }
            .font(.caption)
        }
    }
}

struct ConversationList: View {
    let conversations: [Conversation]
    let selectedId: String?
    let isBulkSelectMode: Bool
    let selectedConversationIds: Set<String>
    let onSelect: (Conversation) -> Void
    let onToggleBulkSelection: (Conversation) -> Void
    let onReorderPinned: ([String]) -> Void
    let onLoadMore: (Conversation) -> Void

    private var pinnedConversations: [Conversation] {
        conversations
            .filter(\.isPinned)
            .sorted {
                switch ($0.pinOrder, $1.pinOrder) {
                case let (lhs?, rhs?) where lhs != rhs:
                    return lhs < rhs
                case (.some, .none):
                    return true
                case (.none, .some):
                    return false
                default:
                    if $0.updatedAt != $1.updatedAt {
                        return $0.updatedAt > $1.updatedAt
                    }
                    return $0.id > $1.id
                }
            }
    }

    private var unpinnedConversations: [Conversation] {
        conversations
            .filter { !$0.isPinned }
            .sorted {
                if $0.updatedAt != $1.updatedAt {
                    return $0.updatedAt > $1.updatedAt
                }
                return $0.id > $1.id
            }
    }

    var body: some View {
        List {
            if !pinnedConversations.isEmpty {
                Section("Pinned") {
                    if isBulkSelectMode {
                        ForEach(pinnedConversations) { conversation in
                            conversationListRow(conversation)
                        }
                    } else {
                        ForEach(pinnedConversations) { conversation in
                            conversationListRow(conversation)
                        }
                        .onMove(perform: movePinned)
                    }
                }
            }

            if !unpinnedConversations.isEmpty {
                Section(pinnedConversations.isEmpty ? "All Conversations" : "Recent") {
                    ForEach(unpinnedConversations) { conversation in
                        conversationListRow(conversation)
                    }
                }
            }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
    }

    @ViewBuilder
    private func conversationListRow(_ conversation: Conversation) -> some View {
        ConversationRow(
            conversation: conversation,
            isSelected: conversation.id == selectedId,
            isBulkSelectMode: isBulkSelectMode,
            isBulkSelected: selectedConversationIds.contains(conversation.id)
        )
            .contentShape(Rectangle())
            .onTapGesture {
                Haptics.selection()
                if isBulkSelectMode {
                    onToggleBulkSelection(conversation)
                } else {
                    onSelect(conversation)
                }
            }
            .onAppear { onLoadMore(conversation) }
            .listRowBackground(
                isBulkSelectMode
                    ? (selectedConversationIds.contains(conversation.id)
                        ? Color.brandGreen.opacity(0.18)
                        : Color.clear)
                    : (conversation.id == selectedId ? Color.brandGreen.opacity(0.15) : Color.clear)
            )
            .listRowInsets(EdgeInsets(top: 4, leading: 8, bottom: 4, trailing: 8))
            .accessibilityElement(children: .combine)
            .accessibilityLabel("\(conversation.title ?? "New Conversation"), \(conversation.messageCount) messages")
            .accessibilityHint(
                isBulkSelectMode
                    ? (selectedConversationIds.contains(conversation.id)
                        ? "Double tap to deselect this conversation"
                        : "Double tap to select this conversation")
                    : "Double tap to open this conversation"
            )
    }

    private func movePinned(from source: IndexSet, to destination: Int) {
        var reorderedPinned = pinnedConversations
        reorderedPinned.move(fromOffsets: source, toOffset: destination)
        onReorderPinned(reorderedPinned.map(\.id))
    }
}

struct ConversationRow: View {
    let conversation: Conversation
    let isSelected: Bool
    let isBulkSelectMode: Bool
    let isBulkSelected: Bool

    /// Display title with common prefixes removed for cleaner sidebar
    private var displayTitle: String {
        guard let title = conversation.title else { return "New Conversation" }

        // Common greeting prefixes to strip
        let prefixes = [
            "Hey Margot, ",
            "Hey Margot ",
            "Hi Margot, ",
            "Hi Margot ",
            "Margot, ",
            "Margot "
        ]

        for prefix in prefixes {
            if title.lowercased().hasPrefix(prefix.lowercased()) {
                let stripped = String(title.dropFirst(prefix.count))
                // Capitalize first letter of remaining text
                return stripped.prefix(1).uppercased() + stripped.dropFirst()
            }
        }

        return title
    }

    private var displayPreview: String? {
        guard let preview = conversation.previewText?.trimmingCharacters(in: .whitespacesAndNewlines),
              !preview.isEmpty else {
            return nil
        }
        return preview
    }

    var body: some View {
        HStack(alignment: .top, spacing: 10) {
            if isBulkSelectMode {
                Image(systemName: isBulkSelected ? "checkmark.circle.fill" : "circle")
                    .font(.system(size: 18, weight: .medium))
                    .foregroundStyle(isBulkSelected ? .brandGreen : .white.opacity(0.45))
                    .padding(.top, 2)
            }

            VStack(alignment: .leading, spacing: 4) {
                Text(displayTitle)
                    .font(.subheadline)
                    .fontWeight(isSelected ? .semibold : .regular)
                    .foregroundStyle(.white)
                    .lineLimit(2)
                    .truncationMode(.tail)

                if let preview = displayPreview {
                    Text(preview)
                        .font(.caption)
                        .foregroundStyle(.white.opacity(0.65))
                        .lineLimit(1)
                        .truncationMode(.tail)
                }

                HStack {
                    Text(relativeTime(from: conversation.updatedAt))
                        .font(.caption)
                        .foregroundStyle(.secondary)

                    if conversation.messageCount > 0 {
                        Text("\u{2022}").foregroundStyle(.secondary)
                        Text("\(conversation.messageCount) messages")
                            .font(.caption)
                            .foregroundStyle(.secondary)
                    }
                }
            }
        }
        .padding(.vertical, 8)
        .padding(.horizontal, 12)
    }

    private func relativeTime(from date: Date) -> String {
        let formatter = RelativeDateTimeFormatter()
        formatter.unitsStyle = .abbreviated
        return formatter.localizedString(for: date, relativeTo: Date())
    }
}

struct BulkExportArchiveDocument: FileDocument {
    static var readableContentTypes: [UTType] { [.zip] }

    let data: Data

    init(data: Data) {
        self.data = data
    }

    init(configuration: ReadConfiguration) throws {
        self.data = configuration.file.regularFileContents ?? Data()
    }

    func fileWrapper(configuration: WriteConfiguration) throws -> FileWrapper {
        FileWrapper(regularFileWithContents: data)
    }
}

struct LoadingView: View {
    var body: some View {
        List {
            ForEach(0..<8, id: \.self) { _ in
                VStack(alignment: .leading, spacing: 6) {
                    Text("Conversation title")
                        .font(.subheadline)
                        .lineLimit(1)

                    Text("Preview text placeholder")
                        .font(.caption)
                        .lineLimit(1)

                    Text("2h ago • 4 messages")
                        .font(.caption)
                        .lineLimit(1)
                }
                .padding(.vertical, 8)
                .padding(.horizontal, 12)
                .redacted(reason: .placeholder)
                .listRowBackground(Color.clear)
                .listRowInsets(EdgeInsets(top: 4, leading: 8, bottom: 4, trailing: 8))
            }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
    }
}

struct EmptySidebarView: View {
    var body: some View {
        VStack(spacing: 12) {
            Spacer()
            Image(systemName: "tray").font(.system(size: 32)).foregroundStyle(.secondary)
            Text("No conversations yet").font(.subheadline).foregroundStyle(.secondary)
            Spacer()
        }
    }
}

#Preview {
    ConversationSidebar()
        .environment(AppState())
        .environment(ChatViewModel())
        .environment(AppSettings())
        .environment(NotificationReplyHandler.shared)
}
