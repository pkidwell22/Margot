import SwiftUI

struct ChatInputBar: View {
    @Binding var text: String
    @Binding var pendingAttachments: [PendingAttachment]
    let isStreaming: Bool
    let onSend: () -> Void
    let onStop: () -> Void

    @FocusState private var isFocused: Bool

    private var canSend: Bool {
        !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || !pendingAttachments.isEmpty
    }

    var body: some View {
        VStack(spacing: 0) {
            // Attachment preview bar (when attachments pending)
            if !pendingAttachments.isEmpty {
                AttachmentPreviewBar(attachments: $pendingAttachments)
            }

            // Input row
            HStack(spacing: 12) {
                // Attachment button
                AttachmentButton(pendingAttachments: $pendingAttachments)
                    .disabled(isStreaming)

                // Text field
                TextField("Message Margot...", text: $text, axis: .vertical)
                    .textFieldStyle(.plain)
                    .lineLimit(1...6)
                    .padding(.horizontal, 16)
                    .padding(.vertical, 12)
                    .background(.regularMaterial)
                    .clipShape(RoundedRectangle(cornerRadius: 24))
                    .focused($isFocused)
                    .submitLabel(.send)
                    .onSubmit {
                        if canSend && !isStreaming {
                            Haptics.light()
                            onSend()
                        }
                    }
                    .accessibilityLabel("Message input")
                    .accessibilityHint("Type your message to Margot")

                // Send/Stop button
                Button(action: {
                    Haptics.light()
                    if isStreaming {
                        onStop()
                    } else if canSend {
                        onSend()
                    }
                }) {
                    Image(systemName: isStreaming ? "stop.fill" : "arrow.up")
                        .font(.system(size: 16, weight: .semibold))
                        .foregroundStyle(buttonForeground)
                        .frame(width: 44, height: 44)
                        .background(buttonBackground)
                        .clipShape(Circle())
                }
                .disabled(!isStreaming && !canSend)
                .animation(Constants.Animation.standard, value: isStreaming)
                .accessibilityLabel(isStreaming ? "Stop generating" : "Send message")
                .accessibilityHint(isStreaming ? "Double tap to stop Margot's response" : "Double tap to send your message")
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
        }
        .background(.ultraThinMaterial)
    }

    @ViewBuilder
    private var buttonBackground: some View {
        if isStreaming {
            Color.red
        } else if !canSend {
            Color.white.opacity(0.1)
        } else {
            Color.brandGreen
        }
    }

    private var buttonForeground: Color {
        if isStreaming || canSend {
            return .white
        }
        return .white.opacity(0.3)
    }
}

#Preview {
    VStack {
        Spacer()
        ChatInputBar(
            text: .constant(""),
            pendingAttachments: .constant([]),
            isStreaming: false,
            onSend: {},
            onStop: {}
        )
    }
    .background(Color.black)
}
