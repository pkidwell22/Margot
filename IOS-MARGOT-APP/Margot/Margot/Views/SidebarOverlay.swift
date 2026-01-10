import SwiftUI

struct SidebarOverlay: View {
    @Binding var isPresented: Bool
    @Bindable var conversationListVM: ConversationListViewModel
    @Binding var currentConversationId: String?
    let onNewChat: () -> Void
    let onSelectConversation: (Conversation) -> Void
    var onOpenSettings: (() -> Void)? = nil

    @State private var dragOffset: CGFloat = 0
    @State private var appeared = false

    private let sidebarWidth: CGFloat = 320

    var body: some View {
        GeometryReader { geometry in
            ZStack(alignment: .leading) {
                // Dimmed background with subtle blur
                Color.black
                    .opacity(appeared ? 0.5 : 0)
                    .background(.ultraThinMaterial.opacity(appeared ? 0.3 : 0))
                    .ignoresSafeArea()
                    .onTapGesture {
                        closeSidebar()
                    }

                // Sidebar
                HStack(spacing: 0) {
                    sidebarContent
                        .frame(width: min(sidebarWidth, geometry.size.width * 0.85))
                        .background(.ultraThinMaterial)
                        .background(
                            LinearGradient(
                                colors: [
                                    Color.white.opacity(0.08),
                                    Color.clear
                                ],
                                startPoint: .top,
                                endPoint: .bottom
                            )
                        )
                        .overlay(
                            Rectangle()
                                .stroke(Color.white.opacity(0.1), lineWidth: 0.5)
                                .padding(.leading, -0.5)
                        )
                        .offset(x: appeared ? dragOffset : -sidebarWidth)

                    Spacer()
                }
                .gesture(
                    DragGesture()
                        .onChanged { value in
                            if value.translation.width < 0 {
                                dragOffset = value.translation.width
                            }
                        }
                        .onEnded { value in
                            if value.translation.width < -100 || value.predictedEndTranslation.width < -200 {
                                closeSidebar()
                            } else {
                                withAnimation(.spring(response: 0.3, dampingFraction: 0.8)) {
                                    dragOffset = 0
                                }
                            }
                        }
                )
            }
        }
        .onAppear {
            withAnimation(.spring(response: 0.35, dampingFraction: 0.8)) {
                appeared = true
            }
        }
    }

    private var sidebarContent: some View {
        VStack(spacing: 0) {
            // Header
            HStack {
                Text("Conversations")
                    .font(.system(size: 20, weight: .semibold))
                    .foregroundColor(.margotText)

                Spacer()

                Button(action: {
                    onNewChat()
                    closeSidebar()
                }) {
                    Image(systemName: "square.and.pencil")
                        .font(.system(size: 18))
                        .foregroundColor(.margotGreen)
                }

                Button(action: {
                    closeSidebar()
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.35) {
                        onOpenSettings?()
                    }
                }) {
                    Image(systemName: "gearshape")
                        .font(.system(size: 18))
                        .foregroundColor(.margotTextSecondary)
                        .padding(8)
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 60)
            .padding(.bottom, 12)

            // Search bar
            searchBar

            Divider()
                .background(Color.margotBorder)

            // Conversation list
            if conversationListVM.isLoading && conversationListVM.conversations.isEmpty {
                Spacer()
                ProgressView()
                    .tint(.margotGreen)
                Spacer()
            } else if conversationListVM.conversations.isEmpty {
                emptyState
            } else {
                conversationList
            }
        }
        .task {
            if conversationListVM.conversations.isEmpty {
                await conversationListVM.loadConversations()
            }
        }
    }

    private var searchBar: some View {
        HStack(spacing: 8) {
            Image(systemName: "magnifyingglass")
                .foregroundColor(.margotTextMuted)
                .font(.system(size: 14))

            TextField("Search...", text: $conversationListVM.searchQuery)
                .foregroundColor(.margotText)
                .font(.system(size: 15))
                .autocorrectionDisabled()

            if !conversationListVM.searchQuery.isEmpty {
                Button(action: { conversationListVM.clearSearch() }) {
                    Image(systemName: "xmark.circle.fill")
                        .foregroundColor(.margotTextMuted)
                        .font(.system(size: 14))
                }
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 8)
        .background(Color.white.opacity(0.06))
        .cornerRadius(8)
        .padding(.horizontal, 16)
        .padding(.bottom, 12)
    }

    private var emptyState: some View {
        VStack(spacing: 16) {
            Spacer()

            Image(systemName: "bubble.left.and.bubble.right")
                .font(.system(size: 40))
                .foregroundColor(.margotTextMuted)

            Text("No Conversations")
                .font(.system(size: 16, weight: .medium))
                .foregroundColor(.margotTextSecondary)

            Button(action: {
                onNewChat()
                closeSidebar()
            }) {
                HStack(spacing: 6) {
                    Image(systemName: "plus")
                    Text("New Chat")
                }
                .font(.system(size: 14, weight: .medium))
                .foregroundColor(.white)
                .padding(.horizontal, 20)
                .padding(.vertical, 10)
                .background(Color.margotGreen)
                .cornerRadius(20)
            }

            Spacer()
        }
    }

    private var conversationList: some View {
        ScrollView {
            LazyVStack(spacing: 0) {
                // No results
                if conversationListVM.isSearching && conversationListVM.filteredConversations.isEmpty {
                    VStack(spacing: 8) {
                        Image(systemName: "magnifyingglass")
                            .font(.system(size: 24))
                            .foregroundColor(.margotTextMuted)
                        Text("No results")
                            .font(.system(size: 14))
                            .foregroundColor(.margotTextSecondary)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(.vertical, 40)
                } else {
                    // Pinned
                    if !displayedPinned.isEmpty {
                        sectionHeader("Pinned")
                        ForEach(displayedPinned) { conversation in
                            conversationRow(conversation)
                        }
                    }

                    // Grouped by date
                    ForEach(displayedGrouped, id: \.0) { dateGroup, conversations in
                        sectionHeader(dateGroup)
                        ForEach(conversations) { conversation in
                            conversationRow(conversation)
                        }
                    }
                }
            }
            .padding(.bottom, 20)
        }
        .refreshable {
            await conversationListVM.refresh()
        }
    }

    private var displayedPinned: [Conversation] {
        conversationListVM.isSearching
            ? conversationListVM.filteredPinnedConversations
            : conversationListVM.pinnedConversations
    }

    private var displayedGrouped: [(String, [Conversation])] {
        conversationListVM.isSearching
            ? conversationListVM.filteredGroupedConversations
            : conversationListVM.groupedConversations
    }

    private func sectionHeader(_ title: String) -> some View {
        Text(title)
            .font(.system(size: 12, weight: .medium))
            .foregroundColor(.margotTextMuted)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 16)
            .padding(.top, 16)
            .padding(.bottom, 6)
    }

    private func conversationRow(_ conversation: Conversation) -> some View {
        Button(action: {
            onSelectConversation(conversation)
            closeSidebar()
        }) {
            HStack(spacing: 12) {
                VStack(alignment: .leading, spacing: 3) {
                    HStack(spacing: 6) {
                        if conversationListVM.isSearching {
                            HighlightedText(
                                text: conversation.displayTitle,
                                query: conversationListVM.searchQuery,
                                baseColor: .margotText,
                                highlightColor: .margotGreen,
                                font: .system(size: 15, weight: .medium)
                            )
                        } else {
                            Text(conversation.displayTitle)
                                .font(.system(size: 15, weight: .medium))
                                .foregroundColor(.margotText)
                        }

                        if conversation.isPinned {
                            Image(systemName: "pin.fill")
                                .font(.system(size: 9))
                                .foregroundColor(.margotGreen)
                        }
                    }
                    .lineLimit(1)

                    if let preview = conversation.previewText, !preview.isEmpty {
                        if conversationListVM.isSearching {
                            HighlightedText(
                                text: preview,
                                query: conversationListVM.searchQuery,
                                baseColor: .margotTextSecondary,
                                highlightColor: .margotGreen,
                                font: .system(size: 13)
                            )
                            .lineLimit(1)
                        } else {
                            Text(preview)
                                .font(.system(size: 13))
                                .foregroundColor(.margotTextSecondary)
                                .lineLimit(1)
                        }
                    }
                }

                Spacer()

                Text(conversation.relativeDate)
                    .font(.system(size: 11))
                    .foregroundColor(.margotTextMuted)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 10)
            .background(
                currentConversationId == conversation.id
                    ? Color.margotGreen.opacity(0.12)
                    : Color.clear
            )
        }
        .buttonStyle(.plain)
    }

    private func closeSidebar() {
        withAnimation(.spring(response: 0.3, dampingFraction: 0.85)) {
            appeared = false
            dragOffset = -sidebarWidth
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.3) {
            isPresented = false
        }
    }
}

#Preview {
    ZStack {
        Color.black
        SidebarOverlay(
            isPresented: .constant(true),
            conversationListVM: ConversationListViewModel(),
            currentConversationId: .constant(nil),
            onNewChat: {},
            onSelectConversation: { _ in }
        )
    }
}
