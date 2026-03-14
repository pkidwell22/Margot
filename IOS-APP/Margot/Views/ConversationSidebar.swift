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
    @State private var showScheduledTasks = false
    @State private var scheduledTaskHighlightId: String?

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

            // Auto-restore: if we have a stored selection but haven't loaded it yet
            // (covers late-connect scenario where .task list load failed initially)
            if let restoredId = appState.currentConversationId,
               chatViewModel.conversationId != restoredId,
               let conversation = listViewModel.conversations.first(where: { $0.id == restoredId }) {
                Task { await chatViewModel.loadConversation(conversation) }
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
        .onChange(of: replyHandler.pendingNavigationDestination) { _, destination in
            guard let destination else { return }
            switch destination {
            case .scheduledTasks(let taskId):
                scheduledTaskHighlightId = taskId
                showScheduledTasks = true
                replyHandler.pendingNavigationDestination = nil
            case .conversation(let id):
                Task {
                    await navigateToConversationFromNotification(id)
                }
                replyHandler.pendingNavigationDestination = nil
            }
        }
        .onChange(of: replyHandler.pendingAutoSendMessage) { _, message in
            guard let message else { return }
            replyHandler.pendingAutoSendMessage = nil
            // Start a new conversation and auto-send the notification content
            chatViewModel.newConversation()
            appState.setCurrentConversation(nil)
            appState.closeSidebar()
            chatViewModel.sendMessage(message)
        }
        .sheet(isPresented: $showScheduledTasks) {
            ScheduledTasksView(highlightTaskId: scheduledTaskHighlightId)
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

            // Clean up drafts for all deleted conversations
            for deletedId in idsToDelete {
                DraftManager.shared.clearDraftForConversation(deletedId)
            }

            if let currentConversationId = chatViewModel.conversationId,
               idsToDelete.contains(currentConversationId) {
                chatViewModel.newConversation()
                appState.setCurrentConversation(nil)
            }

            Haptics.success()
            clearBulkSelection()

            if listViewModel.conversations.isEmpty {
                isBulkSelectMode = false
            }
        }
    }

    private func selectConversation(_ conversation: Conversation) {
        appState.setCurrentConversation(conversation.id)
        appState.closeSidebar()
        Task {
            await chatViewModel.loadConversation(conversation)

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

        try? await Task.sleep(nanoseconds: 2_000_000_000)
        await listViewModel.refresh()

        if let conversation = listViewModel.conversations.first(where: { $0.id == conversationId }) {
            selectConversation(conversation)
            return
        }

        sidebarAlertMessage = "Could not find conversation for this notification."
    }
}

// MARK: - Sidebar Header

struct SidebarHeader: View {
    @Environment(AppState.self) private var appState
    @Environment(ChatViewModel.self) private var chatViewModel
    let pinnedCount: Int
    let conversationCount: Int
    let isBulkSelectMode: Bool
    let onToggleBulkSelectMode: () -> Void

    var body: some View {
        VStack(spacing: 12) {
            Image("MountainLogo")
                .resizable()
                .aspectRatio(contentMode: .fit)
                .frame(width: 52, height: 52)
                .frame(maxWidth: .infinity)

            HStack {
                Text("CHAT LIBRARY")
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundStyle(.white.opacity(Constants.UI.textTertiary))
                    .tracking(0.88)
                Spacer()
                if !isBulkSelectMode && pinnedCount > 1 {
                    EditButton()
                        .font(.caption)
                        .tint(.white.opacity(0.78))
                        .accessibilityLabel("Reorder pinned conversations")
                }

                if conversationCount > 0 {
                    Button(action: onToggleBulkSelectMode) {
                        Text(isBulkSelectMode ? "Done" : "Select")
                            .font(.caption)
                            .fontWeight(.semibold)
                            .foregroundStyle(.white.opacity(0.7))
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
                        .foregroundStyle(.white.opacity(0.7))
                }
                .accessibilityLabel("New conversation")
                .accessibilityHint("Double tap to start a new conversation")
            }
        }
        .padding()
    }
}

// MARK: - Bulk Selection Toolbar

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
                .tint(.white.opacity(0.82))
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

// MARK: - Time-Based Section Grouping

enum ConversationTimeGroup: Hashable, Comparable {
    case pinned
    case last7Days
    case last30Days
    case month(year: Int, month: Int)

    var title: String {
        switch self {
        case .pinned:
            return "PINNED"
        case .last7Days:
            return "LAST 7 DAYS"
        case .last30Days:
            return "LAST 30 DAYS"
        case .month(let year, let month):
            let dateComponents = DateComponents(year: year, month: month)
            let date = Calendar.current.date(from: dateComponents) ?? Date()
            let formatter = DateFormatter()
            formatter.dateFormat = "MMMM yyyy"
            return formatter.string(from: date).uppercased()
        }
    }

    static func < (lhs: ConversationTimeGroup, rhs: ConversationTimeGroup) -> Bool {
        func sortOrder(_ group: ConversationTimeGroup) -> Int {
            switch group {
            case .pinned: return 0
            case .last7Days: return 1
            case .last30Days: return 2
            case .month: return 3
            }
        }

        let lhsOrder = sortOrder(lhs)
        let rhsOrder = sortOrder(rhs)

        if lhsOrder != rhsOrder { return lhsOrder < rhsOrder }

        // For month groups, sort newest first
        if case .month(let ly, let lm) = lhs, case .month(let ry, let rm) = rhs {
            if ly != ry { return ly > ry }
            return lm > rm
        }

        return false
    }

    static func group(for date: Date) -> ConversationTimeGroup {
        let calendar = Calendar.current
        let now = Date()

        if let sevenDaysAgo = calendar.date(byAdding: .day, value: -7, to: now),
           date >= sevenDaysAgo {
            return .last7Days
        }

        if let thirtyDaysAgo = calendar.date(byAdding: .day, value: -30, to: now),
           date >= thirtyDaysAgo {
            return .last30Days
        }

        let components = calendar.dateComponents([.year, .month], from: date)
        return .month(year: components.year ?? 2025, month: components.month ?? 1)
    }
}

// MARK: - Collapsible Section Header

struct SectionHeaderView: View {
    let title: String
    let count: Int
    let isExpanded: Bool
    let onToggle: () -> Void

    var body: some View {
        Button(action: {
            withAnimation(Constants.Animation.standard) {
                onToggle()
            }
        }) {
            HStack(spacing: 8) {
                Image(systemName: "chevron.right")
                    .rotationEffect(isExpanded ? .degrees(90) : .zero)
                    .font(.system(size: 10, weight: .semibold))
                    .foregroundStyle(.white.opacity(Constants.UI.textMuted))

                Text(title)
                    .font(.system(size: 11, weight: .semibold))
                    .foregroundStyle(.white.opacity(Constants.UI.textMuted))
                    .tracking(0.88)

                Spacer()

                Text("\(count)")
                    .font(.system(size: 11, weight: .medium))
                    .foregroundStyle(.white.opacity(Constants.UI.textMuted))
            }
            .padding(.vertical, 6)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }
}

// MARK: - Conversation List

struct ConversationList: View {
    let conversations: [Conversation]
    let selectedId: String?
    let isBulkSelectMode: Bool
    let selectedConversationIds: Set<String>
    let onSelect: (Conversation) -> Void
    let onToggleBulkSelection: (Conversation) -> Void
    let onReorderPinned: ([String]) -> Void
    let onLoadMore: (Conversation) -> Void

    @State private var expandedSections: Set<ConversationTimeGroup> = [.pinned, .last7Days]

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

    private var groupedUnpinned: [(group: ConversationTimeGroup, conversations: [Conversation])] {
        var groups: [ConversationTimeGroup: [Conversation]] = [:]

        for conversation in unpinnedConversations {
            let group = ConversationTimeGroup.group(for: conversation.updatedAt)
            groups[group, default: []].append(conversation)
        }

        return groups
            .sorted { $0.key < $1.key }
            .map { (group: $0.key, conversations: $0.value) }
    }

    var body: some View {
        List {
            if !pinnedConversations.isEmpty {
                Section {
                    SectionHeaderView(
                        title: "PINNED",
                        count: pinnedConversations.count,
                        isExpanded: expandedSections.contains(.pinned),
                        onToggle: { toggleSection(.pinned) }
                    )
                    .listRowBackground(Color.clear)
                    .listRowInsets(EdgeInsets(top: 0, leading: 12, bottom: 0, trailing: 12))

                    if expandedSections.contains(.pinned) {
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
            }

            ForEach(groupedUnpinned, id: \.group) { section in
                Section {
                    SectionHeaderView(
                        title: section.group.title,
                        count: section.conversations.count,
                        isExpanded: expandedSections.contains(section.group),
                        onToggle: { toggleSection(section.group) }
                    )
                    .listRowBackground(Color.clear)
                    .listRowInsets(EdgeInsets(top: 0, leading: 12, bottom: 0, trailing: 12))

                    if expandedSections.contains(section.group) {
                        ForEach(section.conversations) { conversation in
                            conversationListRow(conversation)
                        }
                    }
                }
            }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
    }

    private func toggleSection(_ group: ConversationTimeGroup) {
        if expandedSections.contains(group) {
            expandedSections.remove(group)
        } else {
            expandedSections.insert(group)
        }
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
                        ? Color.white.opacity(0.1)
                        : Color.clear)
                    : (conversation.id == selectedId ? Color.white.opacity(0.08) : Color.clear)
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

// MARK: - Conversation Row

struct ConversationRow: View {
    let conversation: Conversation
    let isSelected: Bool
    let isBulkSelectMode: Bool
    let isBulkSelected: Bool

    private var isBrowserControl: Bool {
        conversation.title?.contains("[BROWSER CONTROL MODE]") == true
            || conversation.conversationType == "browser_control"
    }

    private var displayTitle: String {
        guard let title = conversation.title else { return "New Conversation" }

        // Strip [BROWSER CONTROL MODE] prefix
        var cleaned = title
            .replacingOccurrences(of: "[BROWSER CONTROL MODE]", with: "")
            .trimmingCharacters(in: .whitespacesAndNewlines)

        // If nothing left after stripping, show "Browser Session"
        if cleaned.isEmpty {
            return "Browser Session"
        }

        // Strip common greeting prefixes
        let prefixes = [
            "Hey Margot, ",
            "Hey Margot ",
            "Hi Margot, ",
            "Hi Margot ",
            "Margot, ",
            "Margot "
        ]

        for prefix in prefixes {
            if cleaned.lowercased().hasPrefix(prefix.lowercased()) {
                let stripped = String(cleaned.dropFirst(prefix.count))
                cleaned = stripped.prefix(1).uppercased() + stripped.dropFirst()
                break
            }
        }

        return cleaned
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
                HStack(spacing: 6) {
                    if isBrowserControl {
                        Image(systemName: "globe")
                            .font(.system(size: 12, weight: .medium))
                            .foregroundStyle(.white.opacity(0.5))
                    }
                    Text(displayTitle)
                        .font(.system(size: 14, weight: isSelected ? .semibold : .medium))
                        .foregroundStyle(.white)
                        .lineLimit(2)
                        .truncationMode(.tail)
                }

                HStack(spacing: 4) {
                    Text(formatTime(conversation.updatedAt))
                        .font(.system(size: 11))
                        .foregroundStyle(.white.opacity(Constants.UI.textMuted))

                    if conversation.messageCount > 0 {
                        Text("\u{00B7}")
                            .foregroundStyle(.white.opacity(Constants.UI.textMuted))
                        Text("\(conversation.messageCount) messages")
                            .font(.system(size: 11))
                            .foregroundStyle(.white.opacity(Constants.UI.textMuted))
                    }
                }
            }
        }
        .padding(.vertical, 8)
        .padding(.horizontal, 12)
    }

    private func formatTime(_ date: Date) -> String {
        let calendar = Calendar.current
        if calendar.isDateInToday(date) {
            let formatter = DateFormatter()
            formatter.dateFormat = "h:mm a"
            return formatter.string(from: date)
        } else {
            let formatter = RelativeDateTimeFormatter()
            formatter.unitsStyle = .abbreviated
            return formatter.localizedString(for: date, relativeTo: Date())
        }
    }
}

// MARK: - Supporting Views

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
                        .font(.system(size: 14, weight: .medium))
                        .lineLimit(1)

                    Text("2h ago \u{00B7} 4 messages")
                        .font(.system(size: 11))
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
