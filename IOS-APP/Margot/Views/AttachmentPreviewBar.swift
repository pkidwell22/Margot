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
            .padding(.vertical, 2)
        }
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
                    .clipShape(RoundedRectangle(cornerRadius: 7, style: .continuous))
            } else {
                Image(systemName: attachment.iconName)
                    .font(.system(size: 15, weight: .medium))
                    .foregroundStyle(.white.opacity(0.72))
                    .frame(width: 36, height: 36)
                    .background(Color(hex: "252525"))
                    .clipShape(RoundedRectangle(cornerRadius: 7, style: .continuous))
            }

            // File info
            VStack(alignment: .leading, spacing: 2) {
                Text(attachment.filename)
                    .font(.custom("BricolageGrotesque-Medium", size: 12))
                    .foregroundStyle(.white.opacity(Constants.UI.textPrimary))
                    .lineLimit(1)
                    .truncationMode(.tail)

                Text(attachment.formattedSize)
                    .font(.custom("BricolageGrotesque-Regular", size: 11))
                    .foregroundStyle(.white.opacity(Constants.UI.textMuted))
            }
            .frame(maxWidth: 122, alignment: .leading)

            // Remove button
            Button(action: onRemove) {
                Text("x")
                    .font(.custom("BricolageGrotesque-Medium", size: 13))
                    .foregroundStyle(.white.opacity(Constants.UI.textMuted))
                    .padding(.horizontal, 2)
            }
            .buttonStyle(.plain)
        }
        .padding(.horizontal, 10)
        .padding(.vertical, 8)
        .background(Color(hex: "1f1f1f"))
        .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
        .overlay(
            RoundedRectangle(cornerRadius: 10, style: .continuous)
                .strokeBorder(Color(hex: "303030"), lineWidth: 1)
        )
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
