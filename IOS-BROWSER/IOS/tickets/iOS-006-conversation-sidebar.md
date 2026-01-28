# iOS-006: Conversation Sidebar

## Overview
Build the sliding sidebar for conversation history with title update handling.

## Priority
🟡 **High** - Essential for multi-conversation support

## Estimated Effort
~1.5 hours

## Dependencies
- iOS-001 (Project Setup)
- iOS-002 (Data Models)
- iOS-004 (Chat ViewModel)
- iOS-005 (Chat UI) - for ContentView integration

---

## Requirements

### 1. ViewModels/ConversationListViewModel.swift
```swift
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
    
    private let apiClient = APIClient.shared
    
    init() {
        // Listen for title updates to refresh list
        NotificationCenter.default.publisher(for: .conversationTitleUpdated)
            .receive(on: DispatchQueue.main)
            .sink { [weak self] notification in
                self?.handleTitleUpdate(notification)
            }
            .store(in: &cancellables)
    }
    
    /// Load first page of conversations
    func loadConversations() async {
        isLoading = true
        currentPage = 1
        errorMessage = nil
        
        do {
            let response = try await apiClient.listConversations(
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
    private func handleTitleUpdate(_ notification: Notification) {
        Task {
            await refresh()
        }
    }
}
```

### 2. Views/ConversationSidebar.swift
```swift
import SwiftUI

struct ConversationSidebar: View {
    @Environment(AppState.self) private var appState
    @Environment(ChatViewModel.self) private var chatViewModel
    @State private var listViewModel = ConversationListViewModel()
    
    var body: some View {
        VStack(spacing: 0) {
            SidebarHeader()
            
            Divider()
                .background(Color.white.opacity(0.1))
            
            if listViewModel.isLoading && listViewModel.conversations.isEmpty {
                LoadingView()
            } else if listViewModel.conversations.isEmpty {
                EmptySidebarView()
            } else {
                ConversationList(
                    conversations: listViewModel.conversations,
                    selectedId: chatViewModel.conversationId,
                    onSelect: selectConversation,
                    onLoadMore: { conversation in
                        Task { await listViewModel.loadMoreIfNeeded(currentItem: conversation) }
                    }
                )
                .refreshable { await listViewModel.refresh() }
            }
        }
        .frame(width: 280)
        .background(Color.black)
        .task { await listViewModel.loadConversations() }
    }
    
    private func selectConversation(_ conversation: Conversation) {
        Task {
            await chatViewModel.loadConversation(conversation)
            appState.currentConversationId = conversation.id
            appState.closeSidebar()
        }
    }
}

struct SidebarHeader: View {
    @Environment(AppState.self) private var appState
    @Environment(ChatViewModel.self) private var chatViewModel
    
    var body: some View {
        HStack {
            Text("Conversations")
                .font(.headline)
                .foregroundStyle(.white)
            Spacer()
            Button(action: {
                chatViewModel.newConversation()
                appState.closeSidebar()
            }) {
                Image(systemName: "plus")
                    .font(.system(size: 16, weight: .medium))
                    .foregroundStyle(.brandGreen)
            }
        }
        .padding()
    }
}

struct ConversationList: View {
    let conversations: [Conversation]
    let selectedId: String?
    let onSelect: (Conversation) -> Void
    let onLoadMore: (Conversation) -> Void
    
    var body: some View {
        List {
            ForEach(conversations) { conversation in
                ConversationRow(conversation: conversation, isSelected: conversation.id == selectedId)
                    .contentShape(Rectangle())
                    .onTapGesture { onSelect(conversation) }
                    .onAppear { onLoadMore(conversation) }
                    .listRowBackground(conversation.id == selectedId ? Color.brandGreen.opacity(0.15) : Color.clear)
                    .listRowInsets(EdgeInsets(top: 4, leading: 8, bottom: 4, trailing: 8))
            }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
    }
}

struct ConversationRow: View {
    let conversation: Conversation
    let isSelected: Bool
    
    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(conversation.title ?? "New Conversation")
                .font(.subheadline)
                .fontWeight(isSelected ? .semibold : .regular)
                .foregroundStyle(.white)
                .lineLimit(2)
            
            HStack {
                Text(relativeTime(from: conversation.updatedAt))
                    .font(.caption)
                    .foregroundStyle(.secondary)
                
                if conversation.messageCount > 0 {
                    Text("•").foregroundStyle(.secondary)
                    Text("\(conversation.messageCount) messages")
                        .font(.caption)
                        .foregroundStyle(.secondary)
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

struct LoadingView: View {
    var body: some View {
        VStack { Spacer(); ProgressView().tint(.brandGreen); Spacer() }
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
```

### 3. Views/SidebarContainer.swift
```swift
import SwiftUI

struct SidebarContainer<Content: View>: View {
    @Environment(AppState.self) private var appState
    let content: Content
    
    @GestureState private var dragOffset: CGFloat = 0
    
    init(@ViewBuilder content: () -> Content) {
        self.content = content()
    }
    
    var body: some View {
        ZStack(alignment: .leading) {
            content.disabled(appState.isSidebarOpen)
            
            if appState.isSidebarOpen {
                Color.black.opacity(0.5).ignoresSafeArea()
                    .onTapGesture { appState.closeSidebar() }
                    .transition(.opacity)
            }
            
            ConversationSidebar()
                .offset(x: sidebarOffset)
                .gesture(dragGesture)
        }
        .animation(Constants.Animation.spring, value: appState.isSidebarOpen)
        .gesture(edgeSwipeGesture)
    }
    
    private var sidebarOffset: CGFloat {
        let baseOffset: CGFloat = appState.isSidebarOpen ? 0 : -280
        return baseOffset + dragOffset
    }
    
    private var dragGesture: some Gesture {
        DragGesture()
            .updating($dragOffset) { value, state, _ in
                if appState.isSidebarOpen && value.translation.width < 0 {
                    state = value.translation.width
                }
            }
            .onEnded { value in
                if value.translation.width < -100 { appState.closeSidebar() }
            }
    }
    
    private var edgeSwipeGesture: some Gesture {
        DragGesture()
            .onEnded { value in
                if value.startLocation.x < 30 && value.translation.width > 100 {
                    appState.openSidebar()
                }
            }
    }
}

extension View {
    func withSidebar() -> some View {
        SidebarContainer { self }
    }
}
```

### 4. Update ContentView.swift
```swift
import SwiftUI

struct ContentView: View {
    var body: some View {
        ChatView()
            .withSidebar()
    }
}
```

---

## Acceptance Criteria
- [ ] Sidebar opens with edge swipe gesture
- [ ] Sidebar opens with menu button tap
- [ ] Sidebar closes with left swipe
- [ ] Sidebar closes when tapping overlay
- [ ] Conversations load on sidebar open
- [ ] Pull-to-refresh works
- [ ] Pagination loads more conversations
- [ ] Selected conversation is highlighted
- [ ] Selecting conversation loads messages
- [ ] New conversation button works
- [ ] **Sidebar refreshes when title_update received**
- [ ] Loading/empty states display correctly
