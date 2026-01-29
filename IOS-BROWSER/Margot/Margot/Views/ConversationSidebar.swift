import SwiftUI
import UIKit

struct ConversationSidebar: View {
    @Environment(AppState.self) private var appState
    @Environment(ChatViewModel.self) private var chatViewModel
    @Environment(AppSettings.self) private var appSettings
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
    }

    private func selectConversation(_ conversation: Conversation) {
        // Close sidebar immediately, then load conversation in background
        appState.currentConversationId = conversation.id
        appState.closeSidebar()
        Task {
            await chatViewModel.loadConversation(conversation)

            // Haptic feedback on error (toast already shows via ChatView)
            if chatViewModel.errorMessage != nil {
                let generator = UINotificationFeedbackGenerator()
                generator.notificationOccurred(.error)
            }
        }
    }
}

struct SidebarHeader: View {
    @Environment(AppState.self) private var appState
    @Environment(ChatViewModel.self) private var chatViewModel

    var body: some View {
        HStack {
            Text("CHAT LIBRARY")
                .font(.caption)
                .fontWeight(.semibold)
                .foregroundStyle(.white.opacity(Constants.UI.textTertiary))
                .tracking(1.2)
            Spacer()
            Button(action: {
                Haptics.light()
                chatViewModel.newConversation()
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
                    .onTapGesture {
                        Haptics.selection()
                        onSelect(conversation)
                    }
                    .onAppear { onLoadMore(conversation) }
                    .listRowBackground(conversation.id == selectedId ? Color.brandGreen.opacity(0.15) : Color.clear)
                    .listRowInsets(EdgeInsets(top: 4, leading: 8, bottom: 4, trailing: 8))
                    .accessibilityElement(children: .combine)
                    .accessibilityLabel("\(conversation.title ?? "New Conversation"), \(conversation.messageCount) messages")
                    .accessibilityHint("Double tap to open this conversation")
            }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
    }
}

struct ConversationRow: View {
    let conversation: Conversation
    let isSelected: Bool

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

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            Text(displayTitle)
                .font(.subheadline)
                .fontWeight(isSelected ? .semibold : .regular)
                .foregroundStyle(.white)
                .lineLimit(2)
                .truncationMode(.tail)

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

#Preview {
    ConversationSidebar()
        .environment(AppState())
        .environment(ChatViewModel())
        .environment(AppSettings())
}
