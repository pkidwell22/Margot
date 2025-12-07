import Foundation
import SwiftUI
import Observation

@Observable
@MainActor
class ChatViewModel {
    var messages: [Message] = []
    var isLoading = false
    var isConnected = true
    var currentToolStatus: String?
    var currentStatusDetail: String?

    // Conversation state
    var currentConversationId: String?
    var currentConversationTitle: String = "New Chat"

    // Settings
    var enableReasoning = false
    var useNanoBanana = false
    var useDeepResearch = false
    var useVeo = false
    var useCodingMode = false

    private var conversationId: String?
    private let apiClient = APIClient.shared
    private let conversationService = ConversationService()

    init() {
        // Start with empty messages - welcome shown in ChatView
    }

    // Load an existing conversation
    nonisolated func loadConversation(_ id: String) async {
        await MainActor.run {
            isLoading = true
        }

        do {
            let (conversation, loadedMessages) = try await conversationService.fetchConversation(id: id)

            await MainActor.run {
                currentConversationId = conversation.id
                conversationId = conversation.id
                currentConversationTitle = conversation.displayTitle
                messages = loadedMessages
                isLoading = false
            }
        } catch {
            await MainActor.run {
                isLoading = false
            }
        }
    }

    // Start a new conversation
    func startNewConversation() {
        currentConversationId = nil
        conversationId = nil
        currentConversationTitle = "New Chat"
        messages = []
    }

    func sendMessage(_ content: String) {
        // Add user message
        let userMessage = Message(role: .user, content: content)
        messages.append(userMessage)

        // Add placeholder for assistant response
        let assistantMessageId = UUID()
        let assistantMessage = Message(
            id: assistantMessageId,
            role: .assistant,
            content: "",
            isStreaming: true
        )
        messages.append(assistantMessage)

        isLoading = true
        currentToolStatus = nil
        currentStatusDetail = nil

        // Build chat messages for API
        let chatMessages = messages.dropLast().map { msg in
            ChatMessage(role: msg.role.rawValue, content: msg.content)
        }

        let request = ChatRequest(
            messages: Array(chatMessages),
            model: nil,
            temperature: 0.7,
            maxTokens: 4096,
            stream: true,
            conversationId: conversationId,
            userId: Constants.defaultUserId,
            enableReasoning: enableReasoning,
            useNanoBanana: useNanoBanana,
            useDeepResearch: useDeepResearch,
            useVeo: useVeo,
            useCodingMode: useCodingMode
        )

        // Send streaming request
        apiClient.sendStreamingMessage(
            request: request,
            onContent: { [weak self] text in
                Task { @MainActor in
                    self?.appendContent(text, to: assistantMessageId)
                }
            },
            onStatus: { [weak self] status, detail in
                Task { @MainActor in
                    self?.updateStatus(status: status, detail: detail, messageId: assistantMessageId)
                }
            },
            onConversationId: { [weak self] id in
                Task { @MainActor in
                    self?.conversationId = id
                    self?.currentConversationId = id
                }
            },
            onComplete: { [weak self] in
                Task { @MainActor in
                    self?.completeMessage(assistantMessageId)
                }
            },
            onError: { [weak self] error in
                Task { @MainActor in
                    self?.handleError(error, messageId: assistantMessageId)
                }
            }
        )
    }

    private func appendContent(_ text: String, to messageId: UUID) {
        guard let index = messages.firstIndex(where: { $0.id == messageId }) else { return }
        messages[index].content += text
    }

    private func updateStatus(status: String, detail: String?, messageId: UUID) {
        currentToolStatus = status
        currentStatusDetail = detail

        // Update message tool status
        if let index = messages.firstIndex(where: { $0.id == messageId }) {
            messages[index].toolStatus = detail ?? status
        }
    }

    private func completeMessage(_ messageId: UUID) {
        isLoading = false
        currentToolStatus = nil
        currentStatusDetail = nil

        if let index = messages.firstIndex(where: { $0.id == messageId }) {
            messages[index].isStreaming = false
            messages[index].toolStatus = nil
        }
    }

    private func handleError(_ error: Error, messageId: UUID) {
        isLoading = false
        currentToolStatus = nil

        if let index = messages.firstIndex(where: { $0.id == messageId }) {
            messages[index].content = "Error: \(error.localizedDescription)"
            messages[index].isStreaming = false
            messages[index].toolStatus = nil
        }
    }

    func cancelCurrentRequest() {
        apiClient.cancelStream()
        isLoading = false

        // Mark any streaming message as complete
        if let index = messages.lastIndex(where: { $0.isStreaming }) {
            messages[index].isStreaming = false
            messages[index].toolStatus = nil
            if messages[index].content.isEmpty {
                messages[index].content = "(Cancelled)"
            }
        }
    }

    func clearConversation() {
        messages = []
        conversationId = nil
        currentConversationId = nil
        currentConversationTitle = "New Chat"
    }
}
