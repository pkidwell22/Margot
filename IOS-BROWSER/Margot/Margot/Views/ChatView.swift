import SwiftUI
import PhotosUI
import UniformTypeIdentifiers

struct ChatView: View {
    @Environment(ChatViewModel.self) private var viewModel
    @Environment(AppState.self) private var appState
    @Environment(AppSettings.self) private var settings

    @State private var inputText = ""
    @State private var pendingAttachments: [PendingAttachment] = []
    @State private var scrollProxy: ScrollViewProxy?
    @State private var showReconnectedToast = false
    @State private var showSlashCommands = false
    @State private var showingAttachmentOptions = false

    var body: some View {
        ZStack {
            // Background
            Color.black.ignoresSafeArea()

            // Content
            VStack(spacing: 0) {
                // Messages list
                ScrollViewReader { proxy in
                    ScrollView {
                        LazyVStack(spacing: 0) {
                            // Empty state or no connection view
                            if viewModel.messages.isEmpty && viewModel.streamingState == nil {
                                if !appState.connectionMonitor.isBackendReachable {
                                    NoConnectionView(onRetry: {
                                        Haptics.light()
                                        Task { await appState.connectionMonitor.checkBackend() }
                                    })
                                } else {
                                    EmptyStateView()
                                }
                            }

                            // Messages
                            ForEach(viewModel.messages) { message in
                                MessageBubble(message: message)
                                    .id(message.id)
                            }

                            // Streaming message
                            if let streamingState = viewModel.streamingState {
                                StreamingMessageBubble(state: streamingState)
                                    .id("streaming")
                            }

                            // Upload progress indicator
                            if viewModel.isUploading {
                                UploadProgressView(progress: viewModel.uploadProgress)
                                    .id("uploading")
                            }

                            // Scroll anchor
                            Color.clear
                                .frame(height: 1)
                                .id("bottom")
                        }
                        .padding(.top, 60) // Space for header
                        .padding(.bottom, pendingAttachments.isEmpty ? 80 : 140) // Extra space for attachment bar
                    }
                    .scrollDismissesKeyboard(.interactively)
                    .onAppear {
                        scrollProxy = proxy
                    }
                    .onChange(of: viewModel.messages.count) { _, _ in
                        scrollToBottom()
                    }
                    .onChange(of: viewModel.streamingState?.content) { _, _ in
                        scrollToBottom()
                    }
                    .onChange(of: viewModel.isUploading) { _, _ in
                        scrollToBottom()
                    }
                }
            }

            // Header overlay
            VStack {
                ChatHeaderView()
                Spacer()
            }

            // Connection status badge
            VStack {
                HStack {
                    Spacer()
                    ConnectionBadge()
                    Spacer()
                }
                .padding(.top, 60)
                Spacer()
            }
            .animation(Constants.Animation.standard, value: appState.connectionMonitor.isBackendReachable)

            // Input bar overlay
            VStack {
                Spacer()
                ChatInputBar(
                    text: $inputText,
                    pendingAttachments: $pendingAttachments,
                    isStreaming: viewModel.isStreaming || viewModel.isUploading,
                    onSend: sendMessage,
                    onStop: { viewModel.cancelStream() }
                )
            }

            // Error toast
            if let error = viewModel.errorMessage {
                VStack {
                    ErrorToast(message: error, onDismiss: {
                        viewModel.clearError()
                    })
                    Spacer()
                }
                .padding(.top, 100)
                .transition(.move(edge: .top).combined(with: .opacity))
            }

            // Reconnected toast
            if showReconnectedToast {
                VStack {
                    ReconnectedToast()
                    Spacer()
                }
                .padding(.top, 100)
                .transition(.move(edge: .top).combined(with: .opacity))
                .onAppear {
                    Task {
                        try? await Task.sleep(for: .seconds(2))
                        showReconnectedToast = false
                    }
                }
            }

            // Debug overlay for usage stats
            if settings.showDebugInfo, let stats = viewModel.lastUsageStats {
                VStack(alignment: .leading, spacing: 4) {
                    if let prompt = stats.promptTokens {
                        Text("Prompt: \(prompt)")
                    }
                    if let completion = stats.completionTokens {
                        Text("Completion: \(completion)")
                    }
                    if let prompt = stats.promptTokens, let completion = stats.completionTokens {
                        Text("Total: \(prompt + completion)")
                    }
                }
                .font(.caption.monospaced())
                .foregroundStyle(.secondary)
                .padding(8)
                .background(.ultraThinMaterial)
                .clipShape(RoundedRectangle(cornerRadius: 8))
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topTrailing)
                .padding(.top, 100)
                .padding(.trailing, 16)
            }
        }
        .animation(Constants.Animation.standard, value: viewModel.errorMessage != nil)
        .animation(Constants.Animation.standard, value: showReconnectedToast)
        .animation(Constants.Animation.standard, value: pendingAttachments.count)
        .onChange(of: inputText) { oldValue, newValue in
            // Detect "/" typed at start or after space/newline
            if newValue.hasSuffix("/") {
                let beforeSlash = newValue.dropLast()
                if beforeSlash.isEmpty || beforeSlash.last == " " || beforeSlash.last == "\n" {
                    // Remove the "/" and show menu
                    inputText = String(beforeSlash)
                    showSlashCommands = true
                }
            }
        }
        .sheet(isPresented: $showSlashCommands) {
            SlashCommandSheet(onAddFiles: {
                showingAttachmentOptions = true
            })
        }
        .sheet(isPresented: $showingAttachmentOptions) {
            AttachmentOptionsSheet(pendingAttachments: $pendingAttachments)
        }
        .onReceive(NotificationCenter.default.publisher(for: .connectionStateChanged)) { notification in
            if let isConnected = notification.userInfo?["isConnected"] as? Bool, isConnected {
                showReconnectedToast = true
                Haptics.success()
            }
        }
    }

    private func sendMessage() {
        let message = inputText.trimmingCharacters(in: .whitespacesAndNewlines)
        let attachments = pendingAttachments

        // Clear input immediately for responsive feel
        inputText = ""
        pendingAttachments = []

        viewModel.sendMessage(message, attachments: attachments)

        // Scroll to bottom after slight delay
        Task {
            try? await Task.sleep(for: .milliseconds(100))
            scrollToBottom()
        }
    }

    private func scrollToBottom() {
        withAnimation(Constants.Animation.standard) {
            scrollProxy?.scrollTo("bottom", anchor: .bottom)
        }
    }
}

// MARK: - Upload Progress View

struct UploadProgressView: View {
    let progress: (current: Int, total: Int)?

    var body: some View {
        HStack {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    ProgressView()
                        .tint(.brandGreen)

                    if let progress = progress {
                        Text("Uploading \(progress.current + 1) of \(progress.total)...")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    } else {
                        Text("Uploading...")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(Color.white.opacity(0.05))
            .clipShape(RoundedRectangle(cornerRadius: Constants.UI.cornerRadius))

            Spacer(minLength: 40)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 4)
    }
}

// MARK: - Supporting Views

struct EmptyStateView: View {
    var body: some View {
        VStack(spacing: 16) {
            Image(systemName: "bubble.left.and.bubble.right")
                .font(.system(size: 48))
                .foregroundStyle(.brandGreen.opacity(0.5))

            Text("Start a conversation")
                .font(.title3)
                .foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .padding(.top, 100)
    }
}

struct ChatHeaderView: View {
    @Environment(ChatViewModel.self) private var viewModel
    @Environment(AppState.self) private var appState
    @State private var showSettings = false

    var body: some View {
        HStack {
            // Menu button
            Button(action: { appState.toggleSidebar() }) {
                Image(systemName: "line.3.horizontal")
                    .font(.system(size: 20, weight: .medium))
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(.ultraThinMaterial)
                    .clipShape(Circle())
            }

            Spacer()

            // Title
            if let title = viewModel.conversationTitle {
                Text(title)
                    .font(.headline)
                    .foregroundStyle(.white)
                    .lineLimit(1)
            }

            Spacer()

            // Settings button
            Button(action: { showSettings = true }) {
                Image(systemName: "gearshape")
                    .font(.system(size: 18, weight: .medium))
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(.ultraThinMaterial)
                    .clipShape(Circle())
            }

            // New chat button
            Button(action: { viewModel.newConversation() }) {
                Image(systemName: "square.and.pencil")
                    .font(.system(size: 18, weight: .medium))
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(.ultraThinMaterial)
                    .clipShape(Circle())
            }
        }
        .padding(.horizontal, 16)
        .padding(.top, 8)
        .sheet(isPresented: $showSettings) {
            SettingsView()
        }
    }
}

struct ErrorToast: View {
    let message: String
    let onDismiss: () -> Void

    var body: some View {
        HStack {
            Image(systemName: "exclamationmark.triangle.fill")
                .foregroundStyle(.yellow)

            Text(message)
                .font(.subheadline)
                .foregroundStyle(.white)

            Spacer()

            Button(action: onDismiss) {
                Image(systemName: "xmark")
                    .foregroundStyle(.white.opacity(0.7))
            }
        }
        .padding()
        .background(Color.red.opacity(0.8))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .padding(.horizontal)
    }
}

struct ReconnectedToast: View {
    var body: some View {
        HStack {
            Image(systemName: "checkmark.circle.fill")
                .foregroundStyle(.green)
            Text("Reconnected")
                .font(.subheadline)
                .foregroundStyle(.white)
        }
        .padding()
        .background(Color.green.opacity(0.2))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .padding(.horizontal)
    }
}

struct NoConnectionView: View {
    let onRetry: () -> Void

    var body: some View {
        VStack(spacing: 20) {
            Image(systemName: "wifi.slash")
                .font(.system(size: 56))
                .foregroundStyle(.secondary)

            Text("Can't Connect to Margot")
                .font(.title2)
                .fontWeight(.semibold)
                .foregroundStyle(.white)

            Text("Make sure Tailscale is connected and your backend is running.")
                .font(.subheadline)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
                .padding(.horizontal, 40)

            Button(action: onRetry) {
                Label("Retry", systemImage: "arrow.clockwise")
                    .font(.headline)
                    .foregroundStyle(.white)
                    .padding(.horizontal, 24)
                    .padding(.vertical, 12)
                    .background(Color.brandGreen)
                    .clipShape(Capsule())
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .padding(.top, 100)
    }
}

// MARK: - Attachment Options Sheet

struct AttachmentOptionsSheet: View {
    @Environment(\.dismiss) private var dismiss
    @Binding var pendingAttachments: [PendingAttachment]

    @State private var showPhotoPicker = false
    @State private var showDocumentPicker = false
    @State private var selectedPhotoItems: [PhotosPickerItem] = []

    var body: some View {
        NavigationStack {
            List {
                Section {
                    Button(action: {
                        showPhotoPicker = true
                    }) {
                        HStack(spacing: 12) {
                            Image(systemName: "photo.on.rectangle")
                                .font(.system(size: 20))
                                .foregroundStyle(.brandGreen)
                                .frame(width: 28)

                            VStack(alignment: .leading, spacing: 2) {
                                Text("Photo Library")
                                    .font(.body)
                                    .foregroundStyle(.white)

                                Text("Choose photos or videos")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                            }

                            Spacer()

                            Image(systemName: "chevron.right")
                                .font(.system(size: 14))
                                .foregroundStyle(.secondary)
                        }
                    }
                    .listRowBackground(Color.white.opacity(0.05))

                    Button(action: {
                        showDocumentPicker = true
                    }) {
                        HStack(spacing: 12) {
                            Image(systemName: "doc")
                                .font(.system(size: 20))
                                .foregroundStyle(.brandGreen)
                                .frame(width: 28)

                            VStack(alignment: .leading, spacing: 2) {
                                Text("Choose File")
                                    .font(.body)
                                    .foregroundStyle(.white)

                                Text("Documents, PDFs, and more")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                            }

                            Spacer()

                            Image(systemName: "chevron.right")
                                .font(.system(size: 14))
                                .foregroundStyle(.secondary)
                        }
                    }
                    .listRowBackground(Color.white.opacity(0.05))
                } header: {
                    Text("Add Attachment")
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Color.black)
            .navigationTitle("Add Files")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") {
                        Haptics.light()
                        dismiss()
                    }
                    .foregroundStyle(.brandGreen)
                }
            }
        }
        .photosPicker(
            isPresented: $showPhotoPicker,
            selection: $selectedPhotoItems,
            maxSelectionCount: 5,
            matching: .any(of: [.images, .videos])
        )
        .onChange(of: selectedPhotoItems) { _, newItems in
            Task {
                await processSelectedPhotos(newItems)
                selectedPhotoItems = []
                dismiss()
            }
        }
        .fileImporter(
            isPresented: $showDocumentPicker,
            allowedContentTypes: supportedContentTypes,
            allowsMultipleSelection: true
        ) { result in
            handleFileImportResult(result)
            dismiss()
        }
        .presentationDetents([.medium])
        .presentationDragIndicator(.visible)
        .preferredColorScheme(.dark)
    }

    private var supportedContentTypes: [UTType] {
        [
            .pdf,
            .plainText,
            .rtf,
            .html,
            .json,
            .xml,
            .spreadsheet,
            .presentation,
            .image,
            .movie,
            .audio,
            .data
        ]
    }

    @MainActor
    private func processSelectedPhotos(_ items: [PhotosPickerItem]) async {
        for item in items {
            if let data = try? await item.loadTransferable(type: Data.self) {
                let mimeType: String
                let filename: String
                var thumbnail: UIImage?

                if item.supportedContentTypes.contains(.png) {
                    mimeType = "image/png"
                    filename = "image_\(UUID().uuidString.prefix(8)).png"
                    thumbnail = UIImage(data: data)
                } else if item.supportedContentTypes.contains(.jpeg) {
                    mimeType = "image/jpeg"
                    filename = "image_\(UUID().uuidString.prefix(8)).jpg"
                    thumbnail = UIImage(data: data)
                } else if item.supportedContentTypes.contains(.heic) {
                    mimeType = "image/heic"
                    filename = "image_\(UUID().uuidString.prefix(8)).heic"
                    thumbnail = UIImage(data: data)
                } else if item.supportedContentTypes.contains(.movie) || item.supportedContentTypes.contains(.quickTimeMovie) {
                    mimeType = "video/quicktime"
                    filename = "video_\(UUID().uuidString.prefix(8)).mov"
                    thumbnail = nil
                } else if item.supportedContentTypes.contains(.mpeg4Movie) {
                    mimeType = "video/mp4"
                    filename = "video_\(UUID().uuidString.prefix(8)).mp4"
                    thumbnail = nil
                } else {
                    mimeType = "image/jpeg"
                    filename = "image_\(UUID().uuidString.prefix(8)).jpg"
                    thumbnail = UIImage(data: data)
                }

                if thumbnail == nil, let uiImage = UIImage(data: data) {
                    thumbnail = uiImage
                }

                let attachment = PendingAttachment(
                    data: data,
                    filename: filename,
                    mimeType: mimeType,
                    thumbnail: thumbnail
                )
                pendingAttachments.append(attachment)
            }
        }
    }

    private func handleFileImportResult(_ result: Result<[URL], Error>) {
        switch result {
        case .success(let urls):
            for url in urls {
                guard url.startAccessingSecurityScopedResource() else { continue }
                defer { url.stopAccessingSecurityScopedResource() }

                do {
                    let data = try Data(contentsOf: url)
                    let filename = url.lastPathComponent
                    let mimeType = mimeTypeForURL(url)

                    var thumbnail: UIImage?
                    if mimeType.hasPrefix("image/"), let image = UIImage(data: data) {
                        thumbnail = image
                    }

                    let attachment = PendingAttachment(
                        data: data,
                        filename: filename,
                        mimeType: mimeType,
                        thumbnail: thumbnail
                    )
                    pendingAttachments.append(attachment)
                } catch {
                    print("[AttachmentOptionsSheet] Failed to read file: \(error)")
                }
            }
        case .failure(let error):
            print("[AttachmentOptionsSheet] File import failed: \(error)")
        }
    }

    private func mimeTypeForURL(_ url: URL) -> String {
        let pathExtension = url.pathExtension.lowercased()

        let mimeTypes: [String: String] = [
            "pdf": "application/pdf",
            "txt": "text/plain",
            "rtf": "application/rtf",
            "html": "text/html",
            "htm": "text/html",
            "json": "application/json",
            "xml": "application/xml",
            "csv": "text/csv",
            "doc": "application/msword",
            "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "xls": "application/vnd.ms-excel",
            "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "ppt": "application/vnd.ms-powerpoint",
            "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "png": "image/png",
            "jpg": "image/jpeg",
            "jpeg": "image/jpeg",
            "gif": "image/gif",
            "heic": "image/heic",
            "webp": "image/webp",
            "mp4": "video/mp4",
            "mov": "video/quicktime",
            "mp3": "audio/mpeg",
            "wav": "audio/wav",
            "m4a": "audio/mp4"
        ]

        return mimeTypes[pathExtension] ?? "application/octet-stream"
    }
}

#Preview {
    ChatView()
        .environment(ChatViewModel())
        .environment(AppState())
        .environment(AppSettings())
}
