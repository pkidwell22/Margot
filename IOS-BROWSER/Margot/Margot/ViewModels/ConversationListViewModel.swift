import Foundation
import Combine

@MainActor
@Observable
final class ConversationListViewModel {
    private(set) var conversations: [Conversation] = []
    private(set) var isLoading = false
    private(set) var hasMore = false
    private(set) var errorMessage: String?

    private var currentPage = 1
    private let pageSize = 20
    private var cancellables = Set<AnyCancellable>()
    private weak var settings: AppSettings?

    private let apiClient = APIClient.shared

    init() {
        // Listen for title updates to refresh list
        NotificationCenter.default.publisher(for: .conversationTitleUpdated)
            .receive(on: DispatchQueue.main)
            .sink { [weak self] _ in
                self?.handleTitleUpdate()
            }
            .store(in: &cancellables)
    }

    func bind(settings: AppSettings) {
        self.settings = settings
    }

    /// Load first page of conversations
    func loadConversations() async {
        isLoading = true
        currentPage = 1
        errorMessage = nil

        do {
            let response = try await apiClient.listConversations(
                userId: settings?.userId ?? "default",
                page: currentPage,
                limit: pageSize
            )

            conversations = response.conversations
            hasMore = response.hasMore

        } catch {
            errorMessage = error.localizedDescription
        }

        isLoading = false
    }

    /// Load more conversations (pagination)
    func loadMoreIfNeeded(currentItem: Conversation?) async {
        guard let item = currentItem,
              hasMore,
              !isLoading else { return }

        // Load more when reaching last 3 items
        let thresholdIndex = max(0, conversations.count - 3)
        if let itemIndex = conversations.firstIndex(where: { $0.id == item.id }),
           itemIndex >= thresholdIndex {
            await loadMore()
        }
    }

    private func loadMore() async {
        isLoading = true
        currentPage += 1

        do {
            let response = try await apiClient.listConversations(
                userId: settings?.userId ?? "default",
                page: currentPage,
                limit: pageSize
            )

            conversations.append(contentsOf: response.conversations)
            hasMore = response.hasMore

        } catch {
            currentPage -= 1
        }

        isLoading = false
    }

    /// Refresh conversations (pull to refresh)
    func refresh() async {
        await loadConversations()
    }

    /// Handle title update notification - refresh to show new title
    private func handleTitleUpdate() {
        Task {
            await refresh()
        }
    }
}
