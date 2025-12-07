import SwiftUI

struct ChatImageView: View {
    let image: ImageAttachment

    @State private var showFullScreen = false
    @State private var loadedImage: UIImage?
    @State private var isLoading = true
    @State private var loadError = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Image container
            ZStack {
                if isLoading {
                    LoadingImagePlaceholder()
                } else if loadError {
                    ImageErrorView(onRetry: { await loadImage() })
                } else if let uiImage = loadedImage {
                    Image(uiImage: uiImage)
                        .resizable()
                        .aspectRatio(contentMode: .fit)
                        .cornerRadius(12)
                        .onTapGesture {
                            showFullScreen = true
                        }
                }
            }
            .frame(maxWidth: 280, maxHeight: 280)

            // Prompt caption (if available)
            if let prompt = image.prompt {
                Text(prompt)
                    .font(.system(size: 12))
                    .foregroundColor(.white.opacity(0.5))
                    .lineLimit(2)
            }
        }
        .task {
            await loadImage()
        }
        .fullScreenCover(isPresented: $showFullScreen) {
            if let uiImage = loadedImage {
                FullScreenImageView(image: uiImage, prompt: image.prompt)
            }
        }
    }

    @MainActor
    private func loadImage() async {
        isLoading = true
        loadError = false

        guard let url = URL(string: image.url) else {
            loadError = true
            isLoading = false
            return
        }

        do {
            let (data, _) = try await URLSession.shared.data(from: url)
            if let uiImage = UIImage(data: data) {
                loadedImage = uiImage
            } else {
                loadError = true
            }
        } catch {
            loadError = true
        }

        isLoading = false
    }
}

struct LoadingImagePlaceholder: View {
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Color.white.opacity(0.05))

            VStack(spacing: 12) {
                ProgressView()
                    .scaleEffect(1.2)
                    .tint(.margotGreen)

                Text("Generating image...")
                    .font(.system(size: 13))
                    .foregroundColor(.white.opacity(0.5))
            }
        }
        .frame(width: 200, height: 200)
    }
}

struct ImageErrorView: View {
    let onRetry: () async -> Void

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Color.white.opacity(0.05))

            VStack(spacing: 12) {
                Image(systemName: "exclamationmark.triangle")
                    .font(.system(size: 32))
                    .foregroundColor(.orange)

                Text("Failed to load image")
                    .font(.system(size: 13))
                    .foregroundColor(.white.opacity(0.6))

                Button("Retry") {
                    Task { await onRetry() }
                }
                .font(.system(size: 14, weight: .medium))
                .foregroundColor(.margotGreen)
            }
        }
        .frame(width: 200, height: 200)
    }
}

#Preview {
    VStack {
        ChatImageView(image: ImageAttachment(
            url: "https://picsum.photos/400/300",
            prompt: "A beautiful sunset over mountains with clouds"
        ))
    }
    .padding()
    .background(Color.black)
}
