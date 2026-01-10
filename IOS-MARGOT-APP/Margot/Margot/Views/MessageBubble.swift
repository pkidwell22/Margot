import SwiftUI
import MarkdownUI

struct MessageBubble: View {
    let message: Message

    var body: some View {
        HStack {
            if message.role == .user {
                Spacer(minLength: 60)
            }

            VStack(alignment: .leading, spacing: 4) {
                // Tool calls section (if any)
                if let toolCalls = message.toolCalls, !toolCalls.isEmpty {
                    ToolCallsSection(toolCalls: toolCalls)
                        .padding(.bottom, 8)
                }

                // Message content with markdown rendering for assistant
                if !message.content.isEmpty {
                    if message.role == .assistant {
                        Markdown(message.content)
                            .markdownTheme(.margot)
                            .textSelection(.enabled)
                    } else {
                        // User messages: plain text
                        Text(message.content)
                            .font(.body)
                            .foregroundColor(.margotText)
                            .multilineTextAlignment(.leading)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }

                // Images
                if let images = message.images, !images.isEmpty {
                    ForEach(images) { image in
                        ChatImageView(image: image)
                    }
                }

                // Videos
                if let videos = message.videos, !videos.isEmpty {
                    ForEach(videos) { video in
                        ChatVideoView(video: video)
                    }
                }

                // Timestamp
                if !message.isStreaming {
                    Text(message.timestamp.formatted(date: .omitted, time: .shortened))
                        .font(.caption2)
                        .foregroundColor(.margotTextMuted)
                        .padding(.top, 2)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)

            if message.role == .assistant {
                Spacer(minLength: 60)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
    }
}

#Preview {
    ZStack {
        Color.margotBackground.ignoresSafeArea()

        VStack(spacing: 0) {
            MessageBubble(message: Message(
                role: .user,
                content: "What's the weather like today?"
            ))

            MessageBubble(message: Message(
                role: .assistant,
                content: "I'd be happy to help you with the weather! Let me search for current conditions."
            ))

            MessageBubble(message: Message(
                role: .assistant,
                content: "Streaming...",
                isStreaming: true
            ))
        }
    }
}
