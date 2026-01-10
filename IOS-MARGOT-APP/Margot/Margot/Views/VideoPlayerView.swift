import SwiftUI
import AVKit
import Photos
import Combine

struct VideoPlayerView: View {
    let video: VideoAttachment

    @Environment(\.dismiss) private var dismiss
    @State private var player: AVPlayer?
    @State private var isPlaying = false
    @State private var showControls = true
    @State private var progress: Double = 0
    @State private var duration: Double = 0
    @State private var isSaving = false
    @State private var saveSuccess = false
    @State private var showShareSheet = false

    private let timer = Timer.publish(every: 0.1, on: .main, in: .common).autoconnect()

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            // Video player
            if let player = player {
                VideoPlayer(player: player)
                    .ignoresSafeArea()
                    .onTapGesture {
                        withAnimation { showControls.toggle() }
                    }
            } else {
                ProgressView()
                    .scaleEffect(1.5)
                    .tint(.white)
            }

            // Controls overlay
            if showControls {
                VStack {
                    // Top bar
                    HStack {
                        Button(action: { dismiss() }) {
                            Image(systemName: "xmark")
                                .font(.system(size: 18, weight: .medium))
                                .foregroundColor(.white)
                                .padding(12)
                                .background(Color.black.opacity(0.5))
                                .clipShape(Circle())
                        }

                        Spacer()

                        // Share
                        Button(action: { showShareSheet = true }) {
                            Image(systemName: "square.and.arrow.up")
                                .font(.system(size: 18, weight: .medium))
                                .foregroundColor(.white)
                                .padding(12)
                                .background(Color.black.opacity(0.5))
                                .clipShape(Circle())
                        }

                        // Save
                        Button(action: saveVideo) {
                            Group {
                                if isSaving {
                                    ProgressView()
                                        .scaleEffect(0.8)
                                        .tint(.white)
                                } else {
                                    Image(systemName: saveSuccess ? "checkmark" : "arrow.down.to.line")
                                        .font(.system(size: 18, weight: .medium))
                                        .foregroundColor(saveSuccess ? .margotGreen : .white)
                                }
                            }
                            .frame(width: 44, height: 44)
                            .background(Color.black.opacity(0.5))
                            .clipShape(Circle())
                        }
                        .disabled(isSaving)
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 60)

                    Spacer()

                    // Bottom controls
                    VStack(spacing: 16) {
                        // Progress bar
                        HStack(spacing: 12) {
                            Text(formatTime(progress))
                                .font(.system(size: 12, design: .monospaced))
                                .foregroundColor(.white)

                            Slider(value: $progress, in: 0...max(duration, 1)) { editing in
                                if !editing {
                                    player?.seek(to: CMTime(seconds: progress, preferredTimescale: 600))
                                }
                            }
                            .tint(.margotGreen)

                            Text(formatTime(duration))
                                .font(.system(size: 12, design: .monospaced))
                                .foregroundColor(.white)
                        }
                        .padding(.horizontal, 16)

                        // Play/pause button
                        Button(action: togglePlayback) {
                            Image(systemName: isPlaying ? "pause.fill" : "play.fill")
                                .font(.system(size: 28))
                                .foregroundColor(.white)
                                .frame(width: 64, height: 64)
                                .background(Color.black.opacity(0.5))
                                .clipShape(Circle())
                        }

                        // Prompt
                        if let prompt = video.prompt {
                            Text(prompt)
                                .font(.system(size: 14))
                                .foregroundColor(.white.opacity(0.8))
                                .multilineTextAlignment(.center)
                                .padding(.horizontal, 32)
                        }
                    }
                    .padding(.bottom, 40)
                    .background(
                        LinearGradient(
                            colors: [Color.clear, Color.black.opacity(0.8)],
                            startPoint: .top,
                            endPoint: .bottom
                        )
                    )
                }
            }
        }
        .statusBarHidden(!showControls)
        .onAppear {
            setupPlayer()
        }
        .onDisappear {
            player?.pause()
            player = nil
        }
        .onReceive(timer) { _ in
            updateProgress()
        }
        .sheet(isPresented: $showShareSheet) {
            if let url = URL(string: video.url) {
                ShareSheet(items: [url])
            }
        }
    }

    private func setupPlayer() {
        guard let url = URL(string: video.url) else { return }

        player = AVPlayer(url: url)

        // Get duration
        Task {
            if let item = player?.currentItem {
                let dur = try? await item.asset.load(.duration)
                if let dur = dur {
                    await MainActor.run {
                        duration = dur.seconds
                    }
                }
            }
        }

        // Auto-play
        player?.play()
        isPlaying = true

        // Loop
        NotificationCenter.default.addObserver(
            forName: .AVPlayerItemDidPlayToEndTime,
            object: player?.currentItem,
            queue: .main
        ) { _ in
            player?.seek(to: .zero)
            player?.play()
        }
    }

    private func togglePlayback() {
        if isPlaying {
            player?.pause()
        } else {
            player?.play()
        }
        isPlaying.toggle()
    }

    private func updateProgress() {
        guard let player = player else { return }
        progress = player.currentTime().seconds
    }

    private func formatTime(_ seconds: Double) -> String {
        let mins = Int(seconds) / 60
        let secs = Int(seconds) % 60
        return String(format: "%d:%02d", mins, secs)
    }

    private func saveVideo() {
        guard let url = URL(string: video.url) else { return }

        isSaving = true

        Task {
            do {
                // Download video
                let (tempURL, _) = try await URLSession.shared.download(from: url)

                // Move to temp with .mp4 extension
                let destinationURL = FileManager.default.temporaryDirectory
                    .appendingPathComponent(UUID().uuidString)
                    .appendingPathExtension("mp4")
                try FileManager.default.moveItem(at: tempURL, to: destinationURL)

                // Save to Photos
                try await PHPhotoLibrary.shared().performChanges {
                    PHAssetChangeRequest.creationRequestForAssetFromVideo(atFileURL: destinationURL)
                }

                // Cleanup
                try? FileManager.default.removeItem(at: destinationURL)

                await MainActor.run {
                    isSaving = false
                    saveSuccess = true

                    let generator = UINotificationFeedbackGenerator()
                    generator.notificationOccurred(.success)

                    DispatchQueue.main.asyncAfter(deadline: .now() + 2) {
                        saveSuccess = false
                    }
                }
            } catch {
                await MainActor.run {
                    isSaving = false
                }
            }
        }
    }
}

#Preview {
    VideoPlayerView(video: VideoAttachment(
        url: "https://example.com/video.mp4",
        prompt: "A cat playing piano",
        duration: 5.0
    ))
}
