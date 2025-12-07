import SwiftUI

struct ChatView: View {
    @EnvironmentObject var apiClient: APIClient
    @State private var messages: [Message] = []
    @State private var inputText = ""

    var body: some View {
        VStack(spacing: 0) {
            // Messages list
            ScrollView {
                LazyVStack(spacing: 12) {
                    ForEach(messages) { message in
                        MessageBubble(message: message)
                    }
                }
                .padding()
            }

            // Input area
            ChatInputView(text: $inputText, onSend: sendMessage)
        }
        .background(Color.black)
    }

    private func sendMessage() {
        guard !inputText.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { return }
        // TODO: Implement in IOS-003
        inputText = ""
    }
}

#Preview {
    ChatView()
        .environmentObject(APIClient.shared)
}
