import SwiftUI

struct ChatInputBar: View {
    @Binding var text: String
    @Binding var pendingAttachments: [PendingAttachment]
    let isStreaming: Bool
    let onSend: () -> Void
    let onStop: () -> Void
    let onFocusChange: (Bool) -> Void

    @FocusState private var isFocused: Bool
    @State private var showAttachmentOptions = false

    private let inputCornerRadius: CGFloat = 14

    init(
        text: Binding<String>,
        pendingAttachments: Binding<[PendingAttachment]>,
        isStreaming: Bool,
        onSend: @escaping () -> Void,
        onStop: @escaping () -> Void,
        onFocusChange: @escaping (Bool) -> Void = { _ in }
    ) {
        self._text = text
        self._pendingAttachments = pendingAttachments
        self.isStreaming = isStreaming
        self.onSend = onSend
        self.onStop = onStop
        self.onFocusChange = onFocusChange
    }

    private var canSend: Bool {
        !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || !pendingAttachments.isEmpty
    }

    private var remainingSlots: Int {
        Constants.Attachments.maxTotalAttachments - pendingAttachments.count
    }

    private var canAddMore: Bool {
        remainingSlots > 0
    }

    var body: some View {
        VStack(spacing: 0) {
            // Attachment preview bar (when attachments pending)
            if !pendingAttachments.isEmpty {
                AttachmentPreviewBar(attachments: $pendingAttachments)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }

            // Input row
            HStack(spacing: 12) {
                attachmentButton
                textFieldPill
                sendButton
            }
            .padding(.horizontal, 16)
            .padding(.top, 12)
            .padding(.bottom, 20) // Extra padding for home indicator
        }
        // Transparent background - sits on main #1a1a1a
        .background(Color.clear)
        .sheet(isPresented: $showAttachmentOptions) {
            AttachmentOptionsSheet(pendingAttachments: $pendingAttachments)
        }
        .animation(.easeInOut(duration: 0.15), value: pendingAttachments.isEmpty)
    }

    // MARK: - Attachment Button (Dark Glass Circle)

    private var attachmentButton: some View {
        Button(action: {
            Haptics.light()
            showAttachmentOptions = true
        }) {
            Image(systemName: "plus")
                .font(.system(size: 18, weight: .medium))
                .foregroundStyle(Color.white.opacity(canAddMore ? 0.9 : 0.4))
                .frame(width: 40, height: 40)
                .background(darkGlassBackground)
                .clipShape(Circle())
                .overlay(
                    Circle()
                        .strokeBorder(Color.white.opacity(0.1), lineWidth: 1)
                )
        }
        .disabled(isStreaming || !canAddMore)
        .accessibilityLabel("Add attachment")
        .accessibilityHint(canAddMore ? "Opens attachment options" : "Attachment limit reached")
    }

    // MARK: - Text Field Pill

    private var textFieldPill: some View {
        TextField("Message Margot...", text: $text, axis: .vertical)
            .textFieldStyle(.plain)
            .font(.system(size: 16))
            .lineLimit(1...6)
            .padding(.leading, 16)
            .padding(.trailing, 12)
            .padding(.vertical, 12)
            .background(
                ZStack {
                    // Base dark layer
                    Color(white: 0.12).opacity(0.9)
                    // Subtle blur overlay
                    RoundedRectangle(cornerRadius: inputCornerRadius, style: .continuous)
                        .fill(.ultraThinMaterial.opacity(0.2))
                }
            )
            .clipShape(RoundedRectangle(cornerRadius: inputCornerRadius, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: inputCornerRadius, style: .continuous)
                    .strokeBorder(
                        LinearGradient(
                            colors: [
                                Color.white.opacity(0.15),
                                Color.white.opacity(0.05)
                            ],
                            startPoint: .top,
                            endPoint: .bottom
                        ),
                        lineWidth: 1
                    )
            )
            .focused($isFocused)
            .submitLabel(.send)
            .autocorrectionDisabled(true)
            .onChange(of: isFocused) { _, focused in
                onFocusChange(focused)
            }
            .onSubmit {
                if canSend && !isStreaming {
                    Haptics.light()
                    onSend()
                }
            }
            .accessibilityLabel("Message input")
            .accessibilityHint("Type your message to Margot")
    }

    // MARK: - Send Button (3 States)

    private var sendButton: some View {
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
                .foregroundStyle(sendButtonForeground)
                .frame(width: 44, height: 44)
                .background(sendButtonBackground)
                .clipShape(Circle())
        }
        .disabled(!isStreaming && !canSend)
        .animation(.easeInOut(duration: 0.15), value: isStreaming)
        .animation(.easeInOut(duration: 0.15), value: canSend)
        .accessibilityLabel(isStreaming ? "Stop generating" : "Send message")
        .accessibilityHint(isStreaming ? "Double tap to stop Margot's response" : "Double tap to send your message")
    }

    @ViewBuilder
    private var sendButtonBackground: some View {
        if isStreaming {
            Color.red
        } else if canSend {
            Color.brandGreen
        } else {
            darkGlassBackground
        }
    }

    private var sendButtonForeground: Color {
        if isStreaming || canSend {
            return .white
        }
        return .white.opacity(0.4)
    }

    // MARK: - Shared Dark Glass Background

    @ViewBuilder
    private var darkGlassBackground: some View {
        ZStack {
            Color(white: 0.15).opacity(0.8)
            Circle()
                .fill(.ultraThinMaterial.opacity(0.3))
        }
    }
}

// MARK: - Previews

#Preview("Empty State") {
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
    .background(Constants.UI.backgroundMain)
}

#Preview("With Text") {
    VStack {
        Spacer()
        ChatInputBar(
            text: .constant("Hello, how are you today?"),
            pendingAttachments: .constant([]),
            isStreaming: false,
            onSend: {},
            onStop: {}
        )
    }
    .background(Constants.UI.backgroundMain)
}

#Preview("Streaming") {
    VStack {
        Spacer()
        ChatInputBar(
            text: .constant(""),
            pendingAttachments: .constant([]),
            isStreaming: true,
            onSend: {},
            onStop: {}
        )
    }
    .background(Constants.UI.backgroundMain)
}
