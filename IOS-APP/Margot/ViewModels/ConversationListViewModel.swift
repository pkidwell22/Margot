import Foundation
import Combine

@MainActor
@Observable
final class ConversationListViewModel {
    enum PaginationMode {
        case cursor
        case offset
    }

    private(set) var conversations: [Conversation] = []
    private(set) var isLoading = false
    private(set) var isLoadingMore = false
    private(set) var hasMore = false
    private(set) var errorMessage: String?

    private var currentPage = 1
    private var nextCursor: String?
    private var paginationMode: PaginationMode = .cursor
    private let pageSize = 20
    private var cancellables = Set<AnyCancellable>()
    private weak var settings: AppSettings?
    private let foregroundNotification = Notification.Name("UIApplicationWillEnterForegroundNotification")

    private let apiClient = APIClient.shared

    init() {
        // Listen for title updates to refresh list
        NotificationCenter.default.publisher(for: .conversationTitleUpdated)
            .receive(on: DispatchQueue.main)
            .sink { [weak self] _ in
                self?.handleTitleUpdate()
            }
            .store(in: &cancellables)

        // Refresh list when app comes back to foreground.
        NotificationCenter.default.publisher(for: foregroundNotification)
            .receive(on: DispatchQueue.main)
            .sink { [weak self] _ in
                guard let self else { return }
                self.handleAppForeground()
            }
            .store(in: &cancellables)
    }

    func bind(settings: AppSettings) {
        self.settings = settings
    }

    /// Load all conversations: first page shown immediately, then remaining pages fetched eagerly
    func loadConversations() async {
        isLoading = true
        currentPage = 1
        nextCursor = nil
        paginationMode = .cursor
        errorMessage = nil

        do {
            async let regularResponse = apiClient.listConversations(
                userId: settings?.userId ?? "default",
                page: 1,
                limit: pageSize,
                cursor: nil
            )
            async let pinnedItems = loadPinnedConversations()

            let response = try await regularResponse
            let pinned = await pinnedItems

            conversations = mergedUnique(existing: response.conversations, incoming: pinned)
            hasMore = response.hasMore
            nextCursor = response.nextCursor

            if hasMore && nextCursor == nil {
                paginationMode = .offset
            }

        } catch {
            errorMessage = error.localizedDescription
        }

        isLoading = false

        // Eagerly load all remaining history so every month section is available
        await loadAllRemainingPages()
    }

    /// Fetch all remaining pages until history is complete
    private func loadAllRemainingPages() async {
        while hasMore {
            await loadMore()
        }
    }

    private func loadMore() async {
        isLoadingMore = true

        do {
            switch paginationMode {
            case .cursor:
                if let cursor = nextCursor {
                    let response = try await apiClient.listConversations(
                        userId: settings?.userId ?? "default",
                        page: currentPage,
                        limit: pageSize,
                        cursor: cursor
                    )

                    currentPage += 1
                    conversations = mergedUnique(existing: conversations, incoming: response.conversations)
                    hasMore = response.hasMore
                    nextCursor = response.nextCursor

                    if hasMore && nextCursor == nil {
                        paginationMode = .offset
                    }
                } else {
                    // Missing cursor token while more data exists -> fallback to offset mode.
                    paginationMode = .offset
                    try await loadMoreOffset()
                }

            case .offset:
                try await loadMoreOffset()
            }

        } catch {
            errorMessage = error.localizedDescription
        }

        isLoadingMore = false
    }

    private func loadMoreOffset() async throws {
        let nextPage = currentPage + 1
        let response = try await apiClient.listConversations(
            userId: settings?.userId ?? "default",
            page: nextPage,
            limit: pageSize,
            cursor: nil
        )

        currentPage = nextPage
        conversations = mergedUnique(existing: conversations, incoming: response.conversations)
        hasMore = response.hasMore
        nextCursor = response.nextCursor
    }

    /// Refresh conversations (pull to refresh)
    func refresh() async {
        await loadConversations()
    }

    /// Reorder pinned conversations by explicit ID order.
    func reorderPinnedConversations(orderedIds: [String]) async {
        guard !orderedIds.isEmpty else { return }

        do {
            try await apiClient.reorderPinnedConversations(
                userId: settings?.userId ?? "default",
                orderedIds: orderedIds
            )
            await refresh()
        } catch {
            errorMessage = error.localizedDescription
        }
    }

    /// Bulk delete conversations and refresh list on success.
    @discardableResult
    func bulkDeleteConversations(ids: [String]) async -> Int {
        guard !ids.isEmpty else { return 0 }

        if ids.count > 50 {
            errorMessage = "Select at most 50 conversations"
            return 0
        }

        do {
            let result = try await apiClient.bulkDeleteConversations(
                userId: settings?.userId ?? "default",
                ids: ids
            )
            await refresh()
            return result.deletedCount
        } catch {
            errorMessage = error.localizedDescription
            return 0
        }
    }

    /// Bulk export conversations and return archive payload for UI handling.
    func bulkExportConversations(ids: [String], format: String = "json") async -> BulkExportArchive? {
        guard !ids.isEmpty else { return nil }

        if ids.count > 50 {
            errorMessage = "Select at most 50 conversations"
            return nil
        }

        do {
            return try await apiClient.bulkExportConversations(
                userId: settings?.userId ?? "default",
                ids: ids,
                format: format
            )
        } catch {
            errorMessage = error.localizedDescription
            return nil
        }
    }

    func clearError() {
        errorMessage = nil
    }

    /// Fetch all pinned conversations (non-fatal on failure)
    private func loadPinnedConversations() async -> [Conversation] {
        do {
            let response = try await apiClient.listConversations(
                userId: settings?.userId ?? "default",
                page: 1,
                limit: 100,
                cursor: nil,
                pinnedOnly: true
            )
            return response.conversations
        } catch {
            return []
        }
    }

    /// Handle title update notification - refresh to show new title
    private func handleTitleUpdate() {
        Task {
            await refresh()
        }
    }

    private func handleAppForeground() {
        guard !isLoading else { return }
        Task {
            await refresh()
        }
    }

    private func mergedUnique(existing: [Conversation], incoming: [Conversation]) -> [Conversation] {
        var seen = Set(existing.map { $0.id })
        var merged = existing

        for conversation in incoming where !seen.contains(conversation.id) {
            merged.append(conversation)
            seen.insert(conversation.id)
        }

        return merged
    }
}
