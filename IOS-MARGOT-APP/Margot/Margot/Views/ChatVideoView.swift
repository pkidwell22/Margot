import SwiftUI
import AVKit

struct ChatVideoView: View {
    let video: VideoAttachment

    @State private var showPlayer = false
    @State private var thumbnail: UIImage?
    @State private var isLoading = true
    @State private var loadError = false

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Video thumbnail with play button
            ZStack {
                if isLoading {
                    VideoLoadingPlaceholder()
                } else if loadError {
                    VideoErrorView(onRetry: { await loadThumbnail() })
                } else {
                    // Thumbnail
                    if let thumb = thumbnail {
                        Image(uiImage: thumb)
                            .resizable()
                            .aspectRatio(contentMode: .fill)
                            .frame(maxWidth: 280, maxHeight: 180)
                            .clipped()
                            .cornerRadius(12)
                    } else {
                        Rectangle()
                            .fill(Color.white.opacity(0.1))
                            .frame(width: 280, height: 180)
                            .cornerRadius(12)
                    }

                    // Play button overlay
                    Circle()
                        .fill(Color.black.opacity(0.6))
                        .frame(width: 56, height: 56)
                        .overlay(
                            Image(systemName: "play.fill")
                                .font(.system(size: 24))
                                .foregroundColor(.white)
                                .offset(x: 2)
                        )

                    // Duration badge
                    if let duration = video.formattedDuration {
                        VStack {
                            Spacer()
                            HStack {
                                Spacer()
                                Text(duration)
                                    .font(.system(size: 12, weight: .medium, design: .monospaced))
                                    .foregroundColor(.white)
                                    .padding(.horizontal, 8)
                                    .padding(.vertical, 4)
                                    .background(Color.black.opacity(0.7))
                                    .cornerRadius(4)
                                    .padding(8)
                            }
                        }
                        .frame(maxWidth: 280, maxHeight: 180)
                    }
                }
            }
            .frame(maxWidth: 280, maxHeight: 180)
            .onTapGesture {
                showPlayer = true
            }

            // Prompt caption
            if let prompt = video.prompt {
                Text(prompt)
                    .font(.system(size: 12))
                    .foregroundColor(.white.opacity(0.5))
                    .lineLimit(2)
            }
        }
        .task {
            await loadThumbnail()
        }
        .fullScreenCover(isPresented: $showPlayer) {
            VideoPlayerView(video: video)
        }
    }

    @MainActor
    private func loadThumbnail() async {
        isLoading = true
        loadError = false

        // Try thumbnail URL first
        if let thumbUrl = video.thumbnailUrl,
           let url = URL(string: thumbUrl) {
            do {
                let (data, _) = try await URLSession.shared.data(from: url)
                if let image = UIImage(data: data) {
                    thumbnail = image
                    isLoading = false
                    return
                }
            } catch {
                // Fall through to video thumbnail extraction
            }
        }

        // Extract thumbnail from video
        guard let videoUrl = URL(string: video.url) else {
            loadError = true
            isLoading = false
            return
        }

        let asset = AVAsset(url: videoUrl)
        let generator = AVAssetImageGenerator(asset: asset)
        generator.appliesPreferredTrackTransform = true

        do {
            let cgImage = try await generator.image(at: .zero).image
            thumbnail = UIImage(cgImage: cgImage)
        } catch {
            loadError = true
        }

        isLoading = false
    }
}

struct VideoLoadingPlaceholder: View {
    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Color.white.opacity(0.05))

            VStack(spacing: 12) {
                ProgressView()
                    .scaleEffect(1.2)
                    .tint(.margotGreen)

                Text("Loading video...")
                    .font(.system(size: 13))
                    .foregroundColor(.white.opacity(0.5))
            }
        }
        .frame(width: 280, height: 180)
    }
}

struct VideoErrorView: View {
    let onRetry: () async -> Void

    var body: some View {
        ZStack {
            RoundedRectangle(cornerRadius: 12)
                .fill(Color.white.opacity(0.05))

            VStack(spacing: 12) {
                Image(systemName: "video.slash")
                    .font(.system(size: 32))
                    .foregroundColor(.orange)

                Text("Failed to load video")
                    .font(.system(size: 13))
                    .foregroundColor(.white.opacity(0.6))

                Button("Retry") {
                    Task { await onRetry() }
                }
                .font(.system(size: 14, weight: .medium))
                .foregroundColor(.margotGreen)
            }
        }
        .frame(width: 280, height: 180)
    }
}

#Preview {
    VStack {
        ChatVideoView(video: VideoAttachment(
            url: "https://example.com/video.mp4",
            thumbnailUrl: "https://picsum.photos/400/225",
            prompt: "A cat playing piano in a studio",
            duration: 5.0
        ))
    }
    .padding()
    .background(Color.black)
}
