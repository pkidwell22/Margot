import SwiftUI

struct AttachmentPreviewBar: View {
    @Binding var attachments: [PendingAttachment]

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(attachments) { attachment in
                    AttachmentChip(
                        attachment: attachment,
                        onRemove: { removeAttachment(attachment) }
                    )
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 8)
        }
        .background(.ultraThinMaterial)
    }

    private func removeAttachment(_ attachment: PendingAttachment) {
        Haptics.light()
        withAnimation(Constants.Animation.standard) {
            attachments.removeAll { $0.id == attachment.id }
        }
    }
}

struct AttachmentChip: View {
    let attachment: PendingAttachment
    let onRemove: () -> Void

    var body: some View {
        HStack(spacing: 8) {
            // Thumbnail or icon
            if let thumbnail = attachment.thumbnail {
                Image(uiImage: thumbnail)
                    .resizable()
                    .aspectRatio(contentMode: .fill)
                    .frame(width: 36, height: 36)
                    .clipShape(RoundedRectangle(cornerRadius: 6))
            } else {
                Image(systemName: attachment.iconName)
                    .font(.system(size: 18))
                    .foregroundStyle(.brandGreen)
                    .frame(width: 36, height: 36)
                    .background(Color.brandGreen.opacity(0.15))
                    .clipShape(RoundedRectangle(cornerRadius: 6))
            }

            // File info
            VStack(alignment: .leading, spacing: 2) {
                Text(attachment.filename)
                    .font(.caption)
                    .fontWeight(.medium)
                    .foregroundStyle(.white)
                    .lineLimit(1)

                Text(attachment.formattedSize)
                    .font(.caption2)
                    .foregroundStyle(.secondary)
            }
            .frame(maxWidth: 100, alignment: .leading)

            // Remove button
            Button(action: onRemove) {
                Image(systemName: "xmark.circle.fill")
                    .font(.system(size: 18))
                    .foregroundStyle(.white.opacity(0.6))
            }
            .buttonStyle(.plain)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 8)
        .background(Color.white.opacity(0.1))
        .clipShape(RoundedRectangle(cornerRadius: 12))
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(attachment.filename), \(attachment.formattedSize)")
        .accessibilityHint("Double tap to remove")
        .accessibilityAddTraits(.isButton)
    }
}

#Preview {
    VStack {
        Spacer()
        AttachmentPreviewBar(attachments: .constant([]))
    }
    .background(Color.black)
}
