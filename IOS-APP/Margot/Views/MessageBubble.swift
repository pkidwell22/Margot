import SwiftUI
import AVKit
import UIKit
@preconcurrency import MarkdownUI

// MARK: - Message Content View

/// Renders message content with support for inline Vega-Lite charts
struct MessageContentView: View {
    let content: String

    @State private var segments: [ContentSegment]

    init(content: String) {
        self.content = content
        _segments = State(initialValue: MessageContentView.segmentsForContent(content))
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            ForEach(segments.indices, id: \.self) { index in
                switch segments[index] {
                case .markdown(let text):
                    Markdown(text)
                        .markdownTheme(.margot)
                        .markdownImageProvider(MargotImageProvider())
                        .textSelection(.enabled)

                case .vegaLiteChart(let spec):
                    VegaLiteChartView(spec: spec)
                }
            }
        }
        .onChange(of: content) { _, newValue in
            segments = MessageContentView.segmentsForContent(newValue)
        }
    }

    private static func segmentsForContent(_ content: String) -> [ContentSegment] {
        VegaLiteDetector.shouldAttemptChartParsing(content)
            ? VegaLiteDetector.splitContentByCharts(content)
            : [.markdown(content)]
    }
}

// MARK: - Message Bubble

struct MessageBubble: View {
    let message: Message

    @State private var selectedImageIndex: Int?
    @State private var shouldRenderMedia = false

    private var isUser: Bool { message.isUser }

    var body: some View {
        VStack(alignment: isUser ? .trailing : .leading, spacing: 8) {
            // Images FIRST (search results, generated images) - tappable for gallery
            if shouldRenderMedia && message.hasImages {
                TappableImageGrid(
                    images: message.allImages,
                    selectedIndex: $selectedImageIndex
                )
            }

            // Text content (with Vega-Lite chart support for assistant messages)
            if !message.content.isEmpty {
                if isUser {
                    // User messages: plain markdown (no chart detection needed)
                    Markdown(message.content)
                        .markdownTheme(.margot)
                        .markdownImageProvider(MargotImageProvider())
                        .textSelection(.enabled)
                } else {
                    // Assistant messages: support inline charts
                    MessageContentView(content: message.content)
                }
            }

            // File attachments (if any)
            if shouldRenderMedia, let files = message.metadata?.files, !files.isEmpty {
                FileAttachmentsGrid(files: files)
            }

            // Video (if any)
            if shouldRenderMedia, let video = message.metadata?.video {
                InlineVideoPlayer(video: video)
            }

            // Interrupted note (assistant messages only)
            if !isUser && message.isInterrupted {
                Text("Response interrupted before completion.")
                    .font(.system(size: 12))
                    .foregroundStyle(.white.opacity(0.58))
                    .padding(.top, 10)
            }

            // Assistant message footer: timestamp + model label
            if !isUser {
                HStack(spacing: 6) {
                    if let date = message.createdAt {
                        Text(date.relativeFormatted)
                            .font(.system(size: 11))
                            .foregroundStyle(.white.opacity(0.3))
                    }
                    if let modelId = message.modelId {
                        Text(ModelDisplayNames.format(modelId))
                            .font(.system(size: 11))
                            .foregroundStyle(.white.opacity(0.25))
                    }
                }
                .padding(.top, 4)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .background(bubbleBackground)
        .clipShape(RoundedRectangle(cornerRadius: bubbleCornerRadius, style: .continuous))
        .frame(maxWidth: isUser ? UIScreen.main.bounds.width * 0.85 : .infinity, alignment: isUser ? .trailing : .leading)
        .frame(maxWidth: .infinity, alignment: isUser ? .trailing : .leading)
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
        .accessibilityLabel(accessibilityLabel)
        .task(id: message.id) {
            guard !shouldRenderMedia else { return }
            await Task.yield()
            shouldRenderMedia = true
        }
        .fullScreenCover(item: Binding(
            get: { selectedImageIndex.map { ImageGalleryItem(index: $0) } },
            set: { selectedImageIndex = $0?.index }
        )) { item in
            ImageGalleryView(
                images: message.allImages,
                selectedIndex: $selectedImageIndex
            )
        }
    }

    private var accessibilityLabel: String {
        let speaker = isUser ? "You said" : "Margot said"
        var label = "\(speaker): \(message.content)"
        if let files = message.metadata?.files, !files.isEmpty {
            label += ". \(files.count) files attached"
        }
        if message.hasImages {
            label += ". \(message.allImages.count) images attached"
        }
        if message.metadata?.video != nil {
            label += ". Video attached"
        }
        return label
    }

    private var bubbleCornerRadius: CGFloat {
        isUser ? 8 : Constants.UI.cornerRadius
    }

    @ViewBuilder
    private var bubbleBackground: some View {
        if isUser {
            Color.white.opacity(0.06)
        } else {
            Color.clear
        }
    }
}

// Helper for fullScreenCover binding
private struct ImageGalleryItem: Identifiable {
    let index: Int
    var id: Int { index }
}

// MARK: - Streaming Message Bubble

struct StreamingMessageBubble: View {
    let state: StreamingState

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Search images FIRST (as they arrive) - display at top for visual context
            if !state.searchImages.isEmpty {
                SearchImageGrid(images: state.searchImages)
            }

            // Generated images (also at top)
            if !state.images.isEmpty {
                ImageGrid(images: state.images)
            }

            // Streaming content (with Vega-Lite chart support)
            if !state.content.isEmpty {
                MessageContentView(content: state.content)
            }

            // Typing indicator when no content yet (and no preamble showing above)
            if state.content.isEmpty && state.preTraceContent.isEmpty && state.currentStatus == nil {
                TypingIndicator()
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
        .accessibilityElement(children: .combine)
        .accessibilityLabel(accessibilityLabel)
        .accessibilityAddTraits(.updatesFrequently)
    }

    private var accessibilityLabel: String {
        if let status = state.currentStatus {
            return "Margot is \(status.displayText)"
        } else if !state.content.isEmpty {
            return "Margot is responding: \(state.content)"
        } else {
            return "Margot is thinking"
        }
    }
}

// MARK: - Streaming Preamble Bubble (content before tools)

/// Lightweight bubble for assistant text that arrived before any tool calls.
/// Rendered above the trace feed so preamble stays visually above tools.
struct StreamingPreambleBubble: View {
    let text: String

    var body: some View {
        MessageContentView(content: text)
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 16)
            .padding(.vertical, 4)
    }
}

// MARK: - Code Block View

struct CodeBlockView<Content: View>: View {
    let language: String?
    let code: String
    let content: Content

    @State private var copied = false

    init(language: String?, code: String, @ViewBuilder content: () -> Content) {
        self.language = language
        self.code = code
        self.content = content()
    }

    private var isShell: Bool {
        guard let lang = language?.lowercased() else { return false }
        return ["bash", "shell", "sh", "zsh"].contains(lang)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if isShell {
                shellCodeContent
            } else {
                ScrollView(.horizontal, showsIndicators: true) {
                    content
                        .textSelection(.enabled)
                        .padding(16)
                        .fixedSize(horizontal: true, vertical: false)
                }
            }

            HStack(spacing: 8) {
                CodeBlockCopyButton(code: code, copied: $copied)

                Spacer()

                if let language, !language.isEmpty {
                    Text(language.lowercased())
                        .font(.system(size: 11, weight: .medium, design: .monospaced))
                        .foregroundStyle(Color.white.opacity(0.45))
                }
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 8)
        }
        .background(Color.clear)
    }

    /// Renders shell code with # comments as bold white section headers
    private var shellCodeContent: some View {
        let sections = Self.parseShellSections(code)
        return VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(sections.enumerated()), id: \.offset) { index, section in
                if let header = section.header {
                    Text(header)
                        .font(.system(size: 13, weight: .semibold, design: .monospaced))
                        .foregroundStyle(.white)
                        .padding(.top, index == 0 ? 16 : 12)
                        .padding(.horizontal, 16)
                }
                if !section.code.isEmpty {
                    ScrollView(.horizontal, showsIndicators: true) {
                        Text(section.code)
                            .font(.system(size: 13, design: .monospaced))
                            .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                            .lineSpacing(3)
                            .fixedSize(horizontal: true, vertical: false)
                            .textSelection(.enabled)
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, section.header != nil ? 4 : 16)
                }
            }
            .padding(.bottom, 8)
        }
    }

    private struct ShellSection {
        let header: String?
        let code: String
    }

    private static func parseShellSections(_ code: String) -> [ShellSection] {
        let lines = code.split(separator: "\n", omittingEmptySubsequences: false).map(String.init)
        var sections: [ShellSection] = []
        var currentLines: [String] = []
        var currentHeader: String? = nil

        for line in lines {
            if let range = line.range(of: #"^#\s+(.+)"#, options: .regularExpression) {
                // Save previous section
                if currentHeader != nil || !currentLines.isEmpty {
                    sections.append(ShellSection(
                        header: currentHeader,
                        code: currentLines.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
                    ))
                }
                // Extract header text without #
                let fullMatch = String(line[range])
                currentHeader = String(fullMatch.drop(while: { $0 == "#" || $0 == " " }))
                // Take only after first "# "
                if let hashSpace = line.range(of: "# ") {
                    currentHeader = String(line[hashSpace.upperBound...])
                }
                currentLines = []
            } else {
                currentLines.append(line)
            }
        }

        // Save last section
        if currentHeader != nil || !currentLines.isEmpty {
            sections.append(ShellSection(
                header: currentHeader,
                code: currentLines.joined(separator: "\n").trimmingCharacters(in: .whitespacesAndNewlines)
            ))
        }

        return sections
    }
}

private struct CodeBlockCopyButton: View {
    let code: String
    @Binding var copied: Bool

    var body: some View {
        Button {
            copyToClipboard()
        } label: {
            HStack(spacing: 4) {
                Image(systemName: copied ? "checkmark" : "doc.on.doc")
                    .font(.system(size: 11, weight: .semibold))

                if copied {
                    Text("Copied")
                        .font(.system(size: 11, weight: .semibold))
                }
            }
            .foregroundStyle(copied ? Color.brandGreen : Color.white.opacity(0.35))
        }
        .buttonStyle(.plain)
    }

    private func copyToClipboard() {
        UIPasteboard.general.string = code
        Haptics.light()

        withAnimation(Constants.Animation.standard) {
            copied = true
        }

        DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
            withAnimation(Constants.Animation.standard) {
                copied = false
            }
        }
    }
}

// MARK: - Tappable Image Grid (for gallery)

struct TappableImageGrid: View {
    let images: [ImageAttachment]
    @Binding var selectedIndex: Int?

    private let columns = [
        GridItem(.flexible()),
        GridItem(.flexible())
    ]

    var body: some View {
        LazyVGrid(columns: columns, spacing: 6) {
            ForEach(Array(images.enumerated()), id: \.offset) { index, image in
                AsyncImage(url: URL(string: image.thumbnailUrl ?? image.url)) { phase in
                    switch phase {
                    case .success(let img):
                        img
                            .resizable()
                            .aspectRatio(contentMode: .fill)
                            .frame(height: 80)
                            .clipped()
                            .clipShape(RoundedRectangle(cornerRadius: 8))
                            .onTapGesture {
                                Haptics.light()
                                selectedIndex = index
                            }
                    case .failure:
                        ImagePlaceholder(failed: true)
                    case .empty:
                        ImagePlaceholder(failed: false)
                    @unknown default:
                        ImagePlaceholder(failed: false)
                    }
                }
                .accessibilityLabel("Image \(index + 1) of \(images.count)")
                .accessibilityHint("Double tap to view full screen")
            }
        }
    }
}

// MARK: - Image Grid (non-tappable, for streaming)

struct ImageGrid: View {
    let images: [ImageAttachment]

    private let columns = [
        GridItem(.flexible()),
        GridItem(.flexible())
    ]

    var body: some View {
        LazyVGrid(columns: columns, spacing: 6) {
            ForEach(Array(images.prefix(4).enumerated()), id: \.offset) { _, image in
                AsyncImage(url: URL(string: image.thumbnailUrl ?? image.url)) { phase in
                    switch phase {
                    case .success(let img):
                        img
                            .resizable()
                            .aspectRatio(contentMode: .fill)
                            .frame(height: 80)
                            .clipped()
                            .clipShape(RoundedRectangle(cornerRadius: 8))
                    case .failure:
                        ImagePlaceholder(failed: true)
                    case .empty:
                        ImagePlaceholder(failed: false)
                    @unknown default:
                        ImagePlaceholder(failed: false)
                    }
                }
            }
        }
    }
}

struct SearchImageGrid: View {
    let images: [SearchImage]

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(images, id: \.url) { image in
                    AsyncImage(url: URL(string: image.thumbnailUrl ?? image.url)) { phase in
                        switch phase {
                        case .success(let img):
                            img
                                .resizable()
                                .aspectRatio(contentMode: .fill)
                                .frame(width: 80, height: 80)
                                .clipped()
                                .clipShape(RoundedRectangle(cornerRadius: 8))
                        default:
                            RoundedRectangle(cornerRadius: 8)
                                .fill(Color.white.opacity(0.1))
                                .frame(width: 80, height: 80)
                        }
                    }
                }
            }
        }
    }
}

struct ImagePlaceholder: View {
    let failed: Bool

    var body: some View {
        RoundedRectangle(cornerRadius: 8)
            .fill(Color.white.opacity(0.1))
            .frame(height: 80)
            .overlay {
                if failed {
                    Image(systemName: "photo")
                        .foregroundStyle(.secondary)
                } else {
                    ProgressView()
                        .tint(.white.opacity(0.78))
                }
            }
    }
}

// MARK: - Inline Markdown Image

struct InlineMarkdownImage: View {
    let url: URL?
    @State private var showFullScreen = false

    var body: some View {
        Group {
            if let url = url {
                AsyncImage(url: url) { phase in
                    switch phase {
                    case .success(let image):
                        image
                            .resizable()
                            .aspectRatio(contentMode: .fit)
                            .frame(maxWidth: .infinity)
                            .frame(maxHeight: 300)
                            .clipShape(RoundedRectangle(cornerRadius: 8))
                            .onTapGesture {
                                Haptics.light()
                                showFullScreen = true
                            }
                    case .failure:
                        inlineImagePlaceholder(failed: true)
                    case .empty:
                        inlineImagePlaceholder(failed: false)
                    @unknown default:
                        EmptyView()
                    }
                }
            } else {
                inlineImagePlaceholder(failed: true)
            }
        }
        .fullScreenCover(isPresented: $showFullScreen) {
            if let url = url {
                SingleImageGalleryView(imageURL: url.absoluteString)
            }
        }
    }

    @ViewBuilder
    private func inlineImagePlaceholder(failed: Bool) -> some View {
        RoundedRectangle(cornerRadius: 8)
            .fill(Color.white.opacity(0.05))
            .frame(maxWidth: .infinity)
            .frame(height: 150)
            .overlay {
                if failed {
                    VStack(spacing: 8) {
                        Image(systemName: "photo")
                            .font(.title2)
                            .foregroundStyle(Color.white.opacity(0.3))
                        Text("Image failed to load")
                            .font(.caption)
                            .foregroundStyle(Color.white.opacity(0.5))
                    }
                } else {
                    ProgressView()
                        .tint(.white.opacity(0.78))
                }
            }
    }
}

// MARK: - Single Image Gallery View

struct SingleImageGalleryView: View {
    let imageURL: String
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            ZoomableImageView(imageURL: imageURL)

            VStack {
                HStack {
                    Spacer()
                    Button(action: { dismiss() }) {
                        Image(systemName: "xmark.circle.fill")
                            .font(.system(size: 32))
                            .foregroundStyle(.white.opacity(0.8))
                            .padding()
                    }
                    .accessibilityLabel("Close")
                }
                Spacer()
            }
        }
        .statusBarHidden()
    }
}

struct InlineVideoPlayer: View {
    let video: VideoAttachment

    @State private var playableURL: URL?
    @State private var thumbnail: UIImage?
    @State private var isLoading = true
    @State private var isPlaying = false
    @State private var showFullScreen = false
    @State private var player: AVPlayer?

    var body: some View {
        ZStack {
            if isPlaying, let player = player {
                // Inline video player
                VideoPlayer(player: player)
                    .aspectRatio(16/9, contentMode: .fit)
                    .clipShape(RoundedRectangle(cornerRadius: 12))
                    .overlay(alignment: .topTrailing) {
                        // Full screen button
                        Button {
                            showFullScreen = true
                        } label: {
                            Image(systemName: "arrow.up.left.and.arrow.down.right")
                                .font(.system(size: 14, weight: .medium))
                                .foregroundStyle(.white)
                                .padding(8)
                                .background(.ultraThinMaterial)
                                .clipShape(Circle())
                        }
                        .padding(8)
                    }
            } else {
                // Thumbnail with play button
                thumbnailView
            }
        }
        .onAppear { prepareVideo() }
        .onDisappear { player?.pause() }
        .fullScreenCover(isPresented: $showFullScreen) {
            if let url = playableURL {
                VideoPlayerView(url: url)
            }
        }
        .accessibilityLabel("Video")
        .accessibilityHint("Double tap to play inline")
    }

    @ViewBuilder
    private var thumbnailView: some View {
        ZStack {
            if let thumbnail {
                Image(uiImage: thumbnail)
                    .resizable()
                    .aspectRatio(16/9, contentMode: .fill)
            } else {
                Rectangle()
                    .fill(Color.white.opacity(0.1))
                    .aspectRatio(16/9, contentMode: .fill)
                    .overlay {
                        if isLoading {
                            ProgressView()
                                .tint(.white)
                        } else {
                            // Video info fallback
                            VStack(spacing: 4) {
                                Image(systemName: "film")
                                    .font(.title2)
                                    .foregroundStyle(.secondary)
                                if let duration = video.duration {
                                    Text("\(duration)s")
                                        .font(.caption)
                                        .foregroundStyle(.secondary)
                                }
                                if let resolution = video.resolution {
                                    Text(resolution)
                                        .font(.caption2)
                                        .foregroundStyle(.secondary)
                                }
                            }
                        }
                    }
            }

            // Play button overlay
            if !isLoading {
                Image(systemName: "play.circle.fill")
                    .font(.system(size: 44))
                    .foregroundStyle(.white.opacity(0.9))
            }
        }
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .onTapGesture { startPlayback() }
    }

    private func prepareVideo() {
        Task { @MainActor in
            guard let url = await video.getPlayableURL() else {
                isLoading = false
                return
            }
            playableURL = url
            thumbnail = await video.generateThumbnail(from: url)
            isLoading = false
        }
    }

    private func startPlayback() {
        guard let url = playableURL else { return }
        Haptics.light()
        let newPlayer = AVPlayer(url: url)
        newPlayer.isMuted = true  // Start muted
        player = newPlayer
        isPlaying = true
        newPlayer.play()
    }
}

// MARK: - Markdown Theme

extension MarkdownUI.Theme {
    @MainActor
    static var margot: Theme {
        Theme()
            .text {
                ForegroundColor(.white.opacity(Constants.UI.textPrimary))
                FontFamily(.custom("BricolageGrotesque-Regular"))
                FontSize(15)
            }
            .code {
                FontFamilyVariant(.monospaced)
                FontSize(13)
                BackgroundColor(Color.white.opacity(0.08))
                ForegroundColor(.white.opacity(0.9))
            }
            .codeBlock { config in
                let code = config.content.trimmingCharacters(in: .newlines)

                CodeBlockView(language: config.language, code: code) {
                    config.label
                        .relativeLineSpacing(.em(0.2))
                        .markdownTextStyle {
                            FontFamilyVariant(.monospaced)
                            FontSize(13)
                            ForegroundColor(.white.opacity(Constants.UI.textPrimary))
                        }
                }
            }
            .link {
                ForegroundColor(.white.opacity(0.9))
            }
            .blockquote { config in
                config.label
                    .markdownMargin(top: 8, bottom: 8)
                    .padding(.leading, 12)
                    .overlay(alignment: .leading) {
                        Rectangle()
                            .fill(Color.white.opacity(0.2))
                            .frame(width: 3)
                    }
                    .markdownTextStyle {
                        ForegroundColor(.white.opacity(0.8))
                        FontStyle(.italic)
                    }
            }
            .heading1 { config in
                config.label
                    .markdownMargin(top: 20, bottom: 8)
                    .markdownTextStyle {
                        FontFamily(.custom("BricolageGrotesque-SemiBold"))
                        FontSize(24)
                        ForegroundColor(.white.opacity(0.95))
                    }
            }
            .heading2 { config in
                config.label
                    .markdownMargin(top: 18, bottom: 6)
                    .markdownTextStyle {
                        FontFamily(.custom("BricolageGrotesque-SemiBold"))
                        FontSize(20)
                        ForegroundColor(.white.opacity(0.92))
                    }
            }
            .heading3 { config in
                config.label
                    .markdownMargin(top: 16, bottom: 4)
                    .markdownTextStyle {
                        FontFamily(.custom("BricolageGrotesque-SemiBold"))
                        FontSize(17)
                        ForegroundColor(.white.opacity(0.9))
                    }
            }
            .heading4 { config in
                config.label
                    .markdownMargin(top: 14, bottom: 4)
                    .markdownTextStyle {
                        FontFamily(.custom("BricolageGrotesque-SemiBold"))
                        FontSize(15)
                        ForegroundColor(.white.opacity(0.85))
                    }
            }
            .heading5 { config in
                config.label
                    .markdownMargin(top: 12, bottom: 4)
                    .markdownTextStyle {
                        FontFamily(.custom("BricolageGrotesque-Medium"))
                        FontSize(14)
                        ForegroundColor(.white.opacity(0.8))
                    }
            }
            .heading6 { config in
                config.label
                    .markdownMargin(top: 12, bottom: 4)
                    .markdownTextStyle {
                        FontFamily(.custom("BricolageGrotesque-Medium"))
                        FontSize(13)
                        ForegroundColor(.white.opacity(0.7))
                        FontWeight(.semibold)
                    }
            }
            .strong {
                FontFamily(.custom("BricolageGrotesque-SemiBold"))
            }
            // Tables - fit within available width, center if narrow
            .table { config in
                config.label
                    .markdownTableBorderStyle(
                        .init(color: Color.white.opacity(0.2))
                    )
                    .frame(maxWidth: .infinity)
                    .background(Color.white.opacity(0.03))
                    .clipShape(RoundedRectangle(cornerRadius: 8))
            }
            .tableCell { config in
                config.label
                    .markdownTextStyle {
                        FontSize(13)
                        ForegroundColor(.white.opacity(Constants.UI.textPrimary))
                    }
                    .padding(.horizontal, 10)
                    .padding(.vertical, 6)
                    .frame(maxWidth: .infinity, alignment: config.column == 0 ? .leading : .center)
            }
    }
}

// MARK: - Custom Image Provider

struct MargotImageProvider: ImageProvider {
    func makeImage(url: URL?) -> some View {
        InlineMarkdownImage(url: url)
    }
}

#Preview {
    VStack {
        MessageBubble(message: Message(role: .user, content: "Hello!"))
        MessageBubble(message: Message(role: .assistant, content: "Hi! How can I help you today?"))
    }
    .background(Color.black)
}
