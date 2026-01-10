import SwiftUI

struct ConversationListView: View {
    @Bindable var viewModel: ConversationListViewModel
    @Binding var selectedConversationId: String?
    @Binding var isPresented: Bool

    let onNewChat: () -> Void
    let onSelectConversation: (Conversation) -> Void

    @FocusState private var isSearchFocused: Bool

    var body: some View {
        NavigationStack {
            ZStack {
                // Background
                Color.margotBackground.ignoresSafeArea()

                if viewModel.isLoading && viewModel.conversations.isEmpty {
                    ProgressView()
                        .tint(.margotGreen)
                } else if viewModel.conversations.isEmpty {
                    emptyState
                } else {
                    conversationList
                }
            }
            .navigationTitle("Conversations")
            .navigationBarTitleDisplayMode(.inline)
            .toolbarBackground(.visible, for: .navigationBar)
            .toolbarBackground(Color.margotBackground, for: .navigationBar)
            .toolbarColorScheme(.dark, for: .navigationBar)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button(action: {
                        onNewChat()
                        isPresented = false
                    }) {
                        Image(systemName: "square.and.pencil")
                            .foregroundColor(.margotGreen)
                    }
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") {
                        isPresented = false
                    }
                    .foregroundColor(.margotGreen)
                }
            }
        }
        .task {
            if viewModel.conversations.isEmpty {
                await viewModel.loadConversations()
            }
        }
    }

    private var emptyState: some View {
        VStack(spacing: 16) {
            Image(systemName: "bubble.left.and.bubble.right")
                .font(.system(size: 48))
                .foregroundColor(.margotTextMuted)

            Text("No Conversations")
                .font(.headline)
                .foregroundColor(.margotText)

            Text("Start a new chat to begin")
                .font(.subheadline)
                .foregroundColor(.margotTextSecondary)

            Button(action: {
                onNewChat()
                isPresented = false
            }) {
                HStack {
                    Image(systemName: "plus.circle.fill")
                    Text("New Chat")
                }
                .padding(.horizontal, 24)
                .padding(.vertical, 12)
                .background(Color.margotGreen)
                .foregroundColor(.white)
                .clipShape(Capsule())
            }
            .padding(.top, 8)
        }
    }

    private var conversationList: some View {
        VStack(spacing: 0) {
            // Search bar
            searchBar

            // List
            List {
                // No results state
                if viewModel.isSearching && viewModel.filteredConversations.isEmpty {
                    Section {
                        noSearchResultsView
                    }
                    .listRowBackground(Color.margotBackground)
                } else {
                    // Pinned Section
                    if !displayedPinnedConversations.isEmpty {
                        Section {
                            ForEach(displayedPinnedConversations) { conversation in
                                conversationRow(for: conversation)
                            }
                        } header: {
                            Text("Pinned")
                                .foregroundColor(.margotTextSecondary)
                                .listRowBackground(Color.margotBackground)
                        }
                    }

                    // Grouped by Date
                    ForEach(displayedGroupedConversations, id: \.0) { dateGroup, conversations in
                        Section {
                            ForEach(conversations) { conversation in
                                conversationRow(for: conversation)
                            }
                        } header: {
                            Text(dateGroup)
                                .foregroundColor(.margotTextSecondary)
                                .listRowBackground(Color.margotBackground)
                        }
                    }
                }
            }
            .listStyle(.plain)
            .scrollContentBackground(.hidden)
            .background(Color.margotBackground)
            .refreshable {
                await viewModel.refresh()
            }
        }
    }

    private var searchBar: some View {
        HStack(spacing: 8) {
            HStack(spacing: 8) {
                Image(systemName: "magnifyingglass")
                    .foregroundColor(.margotTextMuted)
                    .font(.system(size: 16))

                TextField("Search conversations...", text: $viewModel.searchQuery)
                    .foregroundColor(.margotText)
                    .autocorrectionDisabled()
                    .focused($isSearchFocused)

                if !viewModel.searchQuery.isEmpty {
                    Button(action: {
                        viewModel.clearSearch()
                    }) {
                        Image(systemName: "xmark.circle.fill")
                            .foregroundColor(.margotTextMuted)
                            .font(.system(size: 16))
                    }
                }
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
            .background(Color.white.opacity(0.08))
            .cornerRadius(10)

            if isSearchFocused {
                Button("Cancel") {
                    viewModel.clearSearch()
                    isSearchFocused = false
                }
                .foregroundColor(.margotGreen)
                .font(.system(size: 16))
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 8)
        .background(Color.margotBackground)
    }

    private var noSearchResultsView: some View {
        VStack(spacing: 12) {
            Image(systemName: "magnifyingglass")
                .font(.system(size: 32))
                .foregroundColor(.margotTextMuted)

            Text("No results found")
                .font(.system(size: 16, weight: .medium))
                .foregroundColor(.margotTextSecondary)

            Text("Try different keywords")
                .font(.system(size: 14))
                .foregroundColor(.margotTextMuted)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 40)
    }

    // Use filtered or unfiltered conversations based on search state
    private var displayedPinnedConversations: [Conversation] {
        viewModel.isSearching ? viewModel.filteredPinnedConversations : viewModel.pinnedConversations
    }

    private var displayedGroupedConversations: [(String, [Conversation])] {
        viewModel.isSearching ? viewModel.filteredGroupedConversations : viewModel.groupedConversations
    }

    @ViewBuilder
    private func conversationRow(for conversation: Conversation) -> some View {
        ConversationRow(
            conversation: conversation,
            isSelected: selectedConversationId == conversation.id,
            highlightQuery: viewModel.isSearching ? viewModel.searchQuery : nil
        )
        .contentShape(Rectangle())
        .onTapGesture {
            onSelectConversation(conversation)
            isPresented = false
        }
        .swipeActions(edge: .trailing, allowsFullSwipe: true) {
            Button(role: .destructive) {
                Task { await viewModel.deleteConversation(conversation) }
            } label: {
                Label("Delete", systemImage: "trash")
            }
        }
        .listRowBackground(
            selectedConversationId == conversation.id
                ? Color.margotGreen.opacity(0.15)
                : Color.margotBackground
        )
        .listRowSeparator(.hidden)
    }
}

struct ConversationRow: View {
    let conversation: Conversation
    let isSelected: Bool
    var highlightQuery: String? = nil

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 4) {
                HStack(spacing: 6) {
                    highlightedText(conversation.displayTitle, isTitle: true)
                        .lineLimit(1)

                    if conversation.isPinned {
                        Image(systemName: "pin.fill")
                            .font(.system(size: 10))
                            .foregroundColor(.margotGreen)
                    }
                }

                if let preview = conversation.previewText, !preview.isEmpty {
                    highlightedText(preview, isTitle: false)
                        .lineLimit(2)
                }
            }

            Spacer()

            VStack(alignment: .trailing, spacing: 4) {
                Text(conversation.relativeDate)
                    .font(.system(size: 12))
                    .foregroundColor(.margotTextMuted)

                if conversation.messageCount > 0 {
                    Text("\(conversation.messageCount) msgs")
                        .font(.system(size: 11))
                        .foregroundColor(.margotTextMuted)
                }
            }
        }
        .padding(.vertical, 4)
    }

    @ViewBuilder
    private func highlightedText(_ text: String, isTitle: Bool) -> some View {
        if let query = highlightQuery, !query.isEmpty {
            HighlightedText(
                text: text,
                query: query,
                baseColor: isTitle ? .margotText : .margotTextSecondary,
                highlightColor: .margotGreen,
                font: isTitle
                    ? .system(size: 16, weight: .medium)
                    : .system(size: 14)
            )
        } else {
            Text(text)
                .font(isTitle ? .system(size: 16, weight: .medium) : .system(size: 14))
                .foregroundColor(isTitle ? .margotText : .margotTextSecondary)
        }
    }
}

// MARK: - Highlighted Text Component

struct HighlightedText: View {
    let text: String
    let query: String
    var baseColor: Color = .primary
    var highlightColor: Color = .margotGreen
    var font: Font = .body

    var body: some View {
        buildHighlightedText()
            .font(font)
    }

    private func buildHighlightedText() -> Text {
        guard !query.isEmpty else {
            return Text(text).foregroundColor(baseColor)
        }

        var result = Text("")
        var remaining = text
        let lowercasedQuery = query.lowercased()

        while let range = remaining.lowercased().range(of: lowercasedQuery) {
            // Text before match
            let prefix = String(remaining[..<range.lowerBound])
            result = result + Text(prefix).foregroundColor(baseColor)

            // Highlighted match (preserve original casing)
            let match = String(remaining[range])
            result = result + Text(match)
                .foregroundColor(highlightColor)
                .fontWeight(.semibold)

            // Continue with remaining
            remaining = String(remaining[range.upperBound...])
        }

        // Add remaining text
        result = result + Text(remaining).foregroundColor(baseColor)

        return result
    }
}

#Preview {
    let viewModel = ConversationListViewModel()

    return ConversationListView(
        viewModel: viewModel,
        selectedConversationId: .constant(nil),
        isPresented: .constant(true),
        onNewChat: {},
        onSelectConversation: { _ in }
    )
}
