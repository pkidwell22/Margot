import SwiftUI
import PhotosUI

struct ChatInput: View {
    @Binding var text: String
    @FocusState private var isFocused: Bool
    let onSend: () -> Void
    let onCancel: (() -> Void)?
    let isLoading: Bool

    @State private var showingAttachMenu = false
    @State private var showingPhotoPicker = false
    @State private var showingCamera = false
    @State private var showingFilePicker = false
    @State private var selectedPhotoItem: PhotosPickerItem?

    init(text: Binding<String>, onSend: @escaping () -> Void, onCancel: (() -> Void)? = nil, isLoading: Bool) {
        self._text = text
        self.onSend = onSend
        self.onCancel = onCancel
        self.isLoading = isLoading
    }

    var body: some View {
        HStack(spacing: 12) {
            // Attach menu button with glass effect
            Menu {
                Button(action: { showingPhotoPicker = true }) {
                    Label("Photo Library", systemImage: "photo.on.rectangle")
                }
                Button(action: { showingCamera = true }) {
                    Label("Take Photo", systemImage: "camera")
                }
                Button(action: { showingFilePicker = true }) {
                    Label("Choose File", systemImage: "doc")
                }
            } label: {
                Image(systemName: "plus")
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundColor(.white.opacity(0.9))
                    .frame(width: 36, height: 36)
                    .background(.thinMaterial)
                    .clipShape(Circle())
                    .overlay(
                        Circle()
                            .stroke(Color.white.opacity(0.15), lineWidth: 0.5)
                    )
                    .shadow(color: .black.opacity(0.2), radius: 6, y: 3)
            }

            // Text field with glass effect
            TextField("The work is mysterious and important...", text: $text, axis: .vertical)
                .textFieldStyle(.plain)
                .font(.body)
                .foregroundColor(.white)
                .tint(.white)
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
                .background(.ultraThinMaterial)
                .clipShape(RoundedRectangle(cornerRadius: 24))
                .overlay(
                    RoundedRectangle(cornerRadius: 24)
                        .stroke(Color.white.opacity(0.15), lineWidth: 0.5)
                )
                .shadow(color: .black.opacity(0.2), radius: 8, y: 4)
                .focused($isFocused)
                .lineLimit(1...6)
                .submitLabel(.send)
                .onSubmit {
                    if !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !isLoading {
                        onSend()
                    }
                }

            // Send/Cancel button with glass effect
            Button(action: {
                if isLoading {
                    onCancel?()
                } else {
                    onSend()
                }
            }) {
                Image(systemName: isLoading ? "stop.fill" : "arrow.up")
                    .font(.system(size: 16, weight: .semibold))
                    .foregroundColor(isLoading ? .red : (canSend ? .white : .white.opacity(0.4)))
                    .frame(width: 36, height: 36)
                    .background(
                        Group {
                            if canSend && !isLoading {
                                Color.margotGreen
                            } else if isLoading {
                                Color.clear.overlay(.thinMaterial)
                            } else {
                                Color.clear.overlay(.thinMaterial)
                            }
                        }
                    )
                    .clipShape(Circle())
                    .overlay(
                        Circle()
                            .stroke(Color.white.opacity(0.15), lineWidth: 0.5)
                    )
                    .shadow(color: .black.opacity(0.2), radius: 6, y: 3)
            }
            .disabled(!canSend && !isLoading)
        }
        .padding(.horizontal, 16)
        .padding(.top, 12)
        .padding(.bottom, 8)
    }

    private var canSend: Bool {
        !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty && !isLoading
    }
}

#Preview {
    ZStack {
        Color.margotBackground.ignoresSafeArea()

        VStack {
            Spacer()
            ChatInput(text: .constant("Hello Margot"), onSend: {}, onCancel: {}, isLoading: false)
            ChatInput(text: .constant(""), onSend: {}, onCancel: {}, isLoading: true)
        }
    }
}
