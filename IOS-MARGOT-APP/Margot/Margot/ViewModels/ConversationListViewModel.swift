import Foundation

@Observable
@MainActor
class ConversationListViewModel {
    var conversations: [Conversation] = []
    var isLoading = false
    var error: String?
    var searchQuery: String = ""

    private let service: ConversationService

    init(service: ConversationService = ConversationService()) {
        self.service = service
    }

    var pinnedConversations: [Conversation] {
        conversations.filter { $0.isPinned }
    }

    var unpinnedConversations: [Conversation] {
        conversations.filter { !$0.isPinned }
    }

    // MARK: - Search

    var isSearching: Bool {
        !searchQuery.trimmingCharacters(in: .whitespaces).isEmpty
    }

    var filteredConversations: [Conversation] {
        guard isSearching else { return conversations }

        let query = searchQuery.lowercased().trimmingCharacters(in: .whitespaces)
        return conversations.filter { conversation in
            // Match title
            if conversation.displayTitle.lowercased().contains(query) {
                return true
            }
            // Match preview text
            if let preview = conversation.previewText,
               preview.lowercased().contains(query) {
                return true
            }
            return false
        }
    }

    var filteredPinnedConversations: [Conversation] {
        filteredConversations.filter { $0.isPinned }
    }

    var filteredUnpinnedConversations: [Conversation] {
        filteredConversations.filter { !$0.isPinned }
    }

    var filteredGroupedConversations: [(String, [Conversation])] {
        let grouped = Dictionary(grouping: filteredUnpinnedConversations) { $0.formattedDate }
        let order = ["Today", "Yesterday"]

        return grouped.sorted { first, second in
            let firstIndex = order.firstIndex(of: first.key) ?? Int.max
            let secondIndex = order.firstIndex(of: second.key) ?? Int.max

            if firstIndex != secondIndex {
                return firstIndex < secondIndex
            }

            let firstDate = first.value.first?.lastMessageAt ?? first.value.first?.createdAt ?? Date.distantPast
            let secondDate = second.value.first?.lastMessageAt ?? second.value.first?.createdAt ?? Date.distantPast
            return firstDate > secondDate
        }
    }

    func clearSearch() {
        searchQuery = ""
    }

    // Group conversations by formatted date
    var groupedConversations: [(String, [Conversation])] {
        let grouped = Dictionary(grouping: unpinnedConversations) { $0.formattedDate }
        let order = ["Today", "Yesterday"]

        return grouped.sorted { first, second in
            let firstIndex = order.firstIndex(of: first.key) ?? Int.max
            let secondIndex = order.firstIndex(of: second.key) ?? Int.max

            if firstIndex != secondIndex {
                return firstIndex < secondIndex
            }

            // Sort by actual date for non-special dates
            let firstDate = first.value.first?.lastMessageAt ?? first.value.first?.createdAt ?? Date.distantPast
            let secondDate = second.value.first?.lastMessageAt ?? second.value.first?.createdAt ?? Date.distantPast
            return firstDate > secondDate
        }
    }

    nonisolated func loadConversations() async {
        await MainActor.run {
            isLoading = true
            error = nil
        }

        do {
            let fetchedConversations = try await service.fetchConversations()
            await MainActor.run {
                conversations = fetchedConversations
                isLoading = false
            }
        } catch {
            await MainActor.run {
                self.error = "Failed to load conversations"
                isLoading = false
            }
        }
    }

    nonisolated func deleteConversation(_ conversation: Conversation) async {
        do {
            try await service.deleteConversation(id: conversation.id)
            await MainActor.run {
                conversations.removeAll { $0.id == conversation.id }
            }
        } catch {
            await MainActor.run {
                self.error = "Failed to delete conversation"
            }
        }
    }

    func refresh() async {
        await loadConversations()
    }
}
