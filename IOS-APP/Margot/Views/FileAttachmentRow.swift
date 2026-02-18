import SwiftUI

struct FileAttachmentRow: View {
    let file: FileAttachment

    var body: some View {
        HStack(spacing: 12) {
            // File icon
            Image(systemName: iconName)
                .font(.system(size: 20))
                .foregroundStyle(.brandGreen)
                .frame(width: 40, height: 40)
                .background(Color.brandGreen.opacity(0.15))
                .clipShape(RoundedRectangle(cornerRadius: 8))

            // File info
            VStack(alignment: .leading, spacing: 2) {
                Text(file.filename)
                    .font(.subheadline)
                    .fontWeight(.medium)
                    .foregroundStyle(.white)
                    .lineLimit(1)

                Text(formattedSize)
                    .font(.caption)
                    .foregroundStyle(.secondary)
            }

            Spacer()

            // Preview indicator (if available)
            if file.previewText != nil {
                Image(systemName: "eye")
                    .font(.system(size: 14))
                    .foregroundStyle(.secondary)
            }
        }
        .padding(12)
        .background(Color.white.opacity(0.05))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(file.filename), \(formattedSize)")
    }

    private var iconName: String {
        let mimeType = file.mimeType.lowercased()

        if mimeType.hasPrefix("image/") {
            return "photo"
        } else if mimeType.hasPrefix("video/") {
            return "video"
        } else if mimeType.hasPrefix("audio/") {
            return "waveform"
        } else if mimeType == "application/pdf" {
            return "doc.text"
        } else if mimeType.contains("word") || mimeType.contains("document") {
            return "doc.richtext"
        } else if mimeType.contains("sheet") || mimeType.contains("excel") {
            return "tablecells"
        } else if mimeType.contains("presentation") || mimeType.contains("powerpoint") {
            return "slider.horizontal.below.rectangle"
        } else if mimeType.hasPrefix("text/") {
            return "doc.plaintext"
        } else if mimeType.contains("json") || mimeType.contains("xml") {
            return "curlybraces"
        } else {
            return "doc"
        }
    }

    private var formattedSize: String {
        let formatter = ByteCountFormatter()
        formatter.countStyle = .file
        return formatter.string(fromByteCount: Int64(file.fileSizeBytes))
    }
}

// MARK: - File Attachments Grid

struct FileAttachmentsGrid: View {
    let files: [FileAttachment]

    var body: some View {
        VStack(spacing: 8) {
            ForEach(files) { file in
                FileAttachmentRow(file: file)
            }
        }
    }
}

#Preview {
    VStack(spacing: 8) {
        FileAttachmentRow(file: FileAttachment(
            id: "1",
            filename: "document.pdf",
            mimeType: "application/pdf",
            fileSizeBytes: 1_234_567,
            previewText: "Sample preview text..."
        ))

        FileAttachmentRow(file: FileAttachment(
            id: "2",
            filename: "spreadsheet.xlsx",
            mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            fileSizeBytes: 567_890,
            previewText: nil
        ))

        FileAttachmentRow(file: FileAttachment(
            id: "3",
            filename: "code.json",
            mimeType: "application/json",
            fileSizeBytes: 12_345,
            previewText: "{ \"key\": \"value\" }"
        ))
    }
    .padding()
    .background(Color.black)
}
