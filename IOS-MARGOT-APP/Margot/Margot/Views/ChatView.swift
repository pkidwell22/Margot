import SwiftUI

struct ChatView: View {
    var apiClient: APIClient
    @State private var viewModel = ChatViewModel()
    @State private var inputText = ""
    @State private var showingSettings = false
    @State private var showingConversationList = false
    @State private var conversationListVM = ConversationListViewModel()

    var body: some View {
        ZStack {
            // Dynamic glass background
            GlassBackground()

            VStack(spacing: 0) {
                // Messages or Welcome
                if viewModel.messages.isEmpty {
                    // Centered welcome message
                    Spacer()
                    Text("Hi! I'm Margot.")
                        .font(.system(size: 24, weight: .semibold))
                        .foregroundColor(.white)
                        .tracking(-0.48)
                    Spacer()
                } else {
                    ScrollViewReader { proxy in
                        ScrollView {
                            LazyVStack(spacing: 0) {
                                ForEach(viewModel.messages) { message in
                                    MessageBubble(message: message)
                                        .id(message.id)
                                }
                            }
                            .padding(.vertical, 16)
                        }
                        .onChange(of: viewModel.messages.count) { _, _ in
                            withAnimation {
                                if let lastMessage = viewModel.messages.last {
                                    proxy.scrollTo(lastMessage.id, anchor: .bottom)
                                }
                            }
                        }
                    }
                }

                // Input at very bottom with status overlay
                VStack(spacing: 0) {
                    // Status indicator (fixed height container, fades in/out)
                    StatusIndicatorView(toolStatus: viewModel.currentToolStatus)
                        .padding(.horizontal, 16)
                        .frame(height: 24)
                        .opacity(viewModel.currentToolStatus != nil ? 1 : 0)
                        .animation(.easeInOut(duration: 0.2), value: viewModel.currentToolStatus)

                    ChatInput(
                        text: $inputText,
                        onSend: sendMessage,
                        onCancel: { viewModel.cancelCurrentRequest() },
                        isLoading: viewModel.isLoading
                    )
                }
            }
            .gesture(
                DragGesture()
                    .onEnded { value in
                        // Swipe right to show sidebar
                        if value.translation.width > 100 {
                            showingConversationList = true
                        }
                    }
            )

            // Floating header buttons
            VStack {
                HStack {
                    // Menu button (open sidebar)
                    Button(action: { showingConversationList = true }) {
                        Image(systemName: "line.3.horizontal")
                            .font(.system(size: 18, weight: .medium))
                            .foregroundColor(.white.opacity(0.9))
                            .frame(width: 44, height: 44)
                            .background(.thinMaterial)
                            .clipShape(Circle())
                            .overlay(
                                Circle()
                                    .stroke(Color.white.opacity(0.15), lineWidth: 0.5)
                            )
                            .shadow(color: .black.opacity(0.25), radius: 8, y: 4)
                    }

                    Spacer()

                    // New chat button
                    Button(action: { viewModel.startNewConversation() }) {
                        Image(systemName: "square.and.pencil")
                            .font(.system(size: 16, weight: .medium))
                            .foregroundColor(.white.opacity(0.9))
                            .frame(width: 44, height: 44)
                            .background(.thinMaterial)
                            .clipShape(Circle())
                            .overlay(
                                Circle()
                                    .stroke(Color.white.opacity(0.15), lineWidth: 0.5)
                            )
                            .shadow(color: .black.opacity(0.25), radius: 8, y: 4)
                    }
                }
                .padding(.horizontal, 16)
                .padding(.top, 8)

                Spacer()
            }

            // Sliding sidebar overlay
            if showingConversationList {
                SidebarOverlay(
                    isPresented: $showingConversationList,
                    conversationListVM: conversationListVM,
                    currentConversationId: $viewModel.currentConversationId,
                    onNewChat: {
                        viewModel.startNewConversation()
                    },
                    onSelectConversation: { conversation in
                        Task {
                            await viewModel.loadConversation(conversation.id)
                        }
                    },
                    onOpenSettings: {
                        showingSettings = true
                    }
                )
            }
        }
        .sheet(isPresented: $showingSettings) {
            SettingsView(apiClient: apiClient, viewModel: viewModel)
        }
    }

    private func sendMessage() {
        let trimmed = inputText.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return }

        let message = trimmed
        inputText = ""

        viewModel.sendMessage(message)
    }
}

#Preview {
    ChatView(apiClient: APIClient.shared)
}
