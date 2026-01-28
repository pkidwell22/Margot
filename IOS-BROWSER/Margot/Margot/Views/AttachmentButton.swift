import SwiftUI
import PhotosUI
import UniformTypeIdentifiers

struct AttachmentButton: View {
    @Binding var pendingAttachments: [PendingAttachment]

    @State private var showPhotoPicker = false
    @State private var showDocumentPicker = false
    @State private var selectedPhotoItems: [PhotosPickerItem] = []
    @State private var showAlert = false
    @State private var alertMessage = ""

    private var remainingSlots: Int {
        Constants.Attachments.maxTotalAttachments - pendingAttachments.count
    }

    private var canAddMore: Bool {
        remainingSlots > 0
    }

    var body: some View {
        Menu {
            Button(action: { showPhotoPicker = true }) {
                Label("Photo Library", systemImage: "photo.on.rectangle")
            }
            .disabled(!canAddMore)

            Button(action: { showDocumentPicker = true }) {
                Label("Choose File", systemImage: "doc")
            }
            .disabled(!canAddMore)
        } label: {
            Image(systemName: "plus.circle.fill")
                .font(.system(size: 24))
                .foregroundStyle(canAddMore ? .brandGreen : .gray)
        }
        .disabled(!canAddMore)
        .menuActionDismissBehavior(.enabled)
        .photosPicker(
            isPresented: $showPhotoPicker,
            selection: $selectedPhotoItems,
            maxSelectionCount: min(5, remainingSlots),
            matching: .any(of: [.images, .videos])
        )
        .onChange(of: selectedPhotoItems) { _, newItems in
            Task {
                await processSelectedPhotos(newItems)
                selectedPhotoItems = []
            }
        }
        .fileImporter(
            isPresented: $showDocumentPicker,
            allowedContentTypes: supportedContentTypes,
            allowsMultipleSelection: true
        ) { result in
            handleFileImportResult(result)
        }
        .alert("Attachment Limit", isPresented: $showAlert) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(alertMessage)
        }
        .accessibilityLabel("Add attachment")
        .accessibilityHint(canAddMore ? "Opens menu to choose photos or files" : "Attachment limit reached")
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
        let processor = AttachmentProcessor.shared
        let result = await processor.processPhotos(items, remainingSlots: remainingSlots)

        pendingAttachments.append(contentsOf: result.attachments)

        if !result.skippedFiles.isEmpty {
            alertMessage = processor.formatFileTooLargeMessage(filenames: result.skippedFiles)
            showAlert = true
        }
    }

    private func handleFileImportResult(_ result: Result<[URL], Error>) {
        switch result {
        case .success(let urls):
            let processor = AttachmentProcessor.shared
            let processingResult = processor.processFiles(urls, remainingSlots: remainingSlots)

            pendingAttachments.append(contentsOf: processingResult.attachments)

            if !processingResult.skippedFiles.isEmpty {
                alertMessage = processor.formatFileTooLargeMessage(filenames: processingResult.skippedFiles)
                showAlert = true
            } else if processingResult.slotLimitReached {
                alertMessage = processor.formatSlotLimitMessage(added: processingResult.attachments.count)
                showAlert = true
            }

        case .failure(let error):
            print("[AttachmentButton] File import failed: \(error)")
        }
    }
}

#Preview {
    HStack {
        AttachmentButton(pendingAttachments: .constant([]))
        Spacer()
    }
    .padding()
    .background(Color.black)
}
