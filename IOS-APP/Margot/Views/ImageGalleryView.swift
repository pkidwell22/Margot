import SwiftUI

struct ImageGalleryView: View {
    let images: [ImageAttachment]
    @Binding var selectedIndex: Int?

    @State private var scale: CGFloat = 1.0
    @State private var lastScale: CGFloat = 1.0
    @State private var offset: CGSize = .zero
    @State private var lastOffset: CGSize = .zero

    @Environment(\.dismiss) private var dismiss

    var body: some View {
        ZStack {
            // Background
            Color.black.ignoresSafeArea()

            // Image pager
            TabView(selection: Binding(
                get: { selectedIndex ?? 0 },
                set: { selectedIndex = $0 }
            )) {
                ForEach(Array(images.enumerated()), id: \.offset) { index, image in
                    ZoomableImageView(imageURL: image.thumbnailUrl ?? image.url)
                        .tag(index)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: images.count > 1 ? .automatic : .never))
            .ignoresSafeArea()

            // Close button
            VStack {
                HStack {
                    Spacer()
                    Button(action: { dismiss() }) {
                        Image(systemName: "xmark.circle.fill")
                            .font(.system(size: 32))
                            .foregroundStyle(.white.opacity(0.8))
                            .padding()
                    }
                    .accessibilityLabel("Close gallery")
                }
                Spacer()
            }

            // Page indicator (if multiple images)
            if images.count > 1 {
                VStack {
                    Spacer()
                    Text("\((selectedIndex ?? 0) + 1) / \(images.count)")
                        .font(.caption)
                        .fontWeight(.medium)
                        .foregroundStyle(.white.opacity(0.8))
                        .padding(.horizontal, 12)
                        .padding(.vertical, 6)
                        .background(.ultraThinMaterial)
                        .clipShape(Capsule())
                        .padding(.bottom, 60)
                }
            }
        }
        .statusBarHidden()
    }
}

struct ZoomableImageView: View {
    let imageURL: String

    @State private var scale: CGFloat = 1.0
    @State private var lastScale: CGFloat = 1.0
    @State private var offset: CGSize = .zero
    @State private var lastOffset: CGSize = .zero

    var body: some View {
        GeometryReader { geometry in
            AsyncImage(url: URL(string: imageURL)) { phase in
                switch phase {
                case .success(let image):
                    image
                        .resizable()
                        .aspectRatio(contentMode: .fit)
                        .scaleEffect(scale)
                        .offset(offset)
                        .gesture(magnificationGesture)
                        .gesture(dragGesture)
                        .onTapGesture(count: 2) {
                            withAnimation(Constants.Animation.spring) {
                                if scale > 1.0 {
                                    scale = 1.0
                                    offset = .zero
                                } else {
                                    scale = 2.0
                                }
                                lastScale = scale
                                lastOffset = offset
                            }
                        }
                        .frame(maxWidth: .infinity, maxHeight: .infinity)

                case .failure:
                    VStack(spacing: 12) {
                        Image(systemName: "photo")
                            .font(.system(size: 48))
                            .foregroundStyle(.secondary)
                        Text("Failed to load image")
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                    }
                    .frame(maxWidth: .infinity, maxHeight: .infinity)

                case .empty:
                    ProgressView()
                        .tint(.white.opacity(0.78))
                        .frame(maxWidth: .infinity, maxHeight: .infinity)

                @unknown default:
                    EmptyView()
                }
            }
        }
    }

    private var magnificationGesture: some Gesture {
        MagnificationGesture()
            .onChanged { value in
                let delta = value / lastScale
                lastScale = value
                scale = min(max(scale * delta, 1.0), 4.0)
            }
            .onEnded { _ in
                lastScale = 1.0
                if scale < 1.0 {
                    withAnimation(Constants.Animation.spring) {
                        scale = 1.0
                        offset = .zero
                    }
                }
            }
    }

    private var dragGesture: some Gesture {
        DragGesture()
            .onChanged { value in
                if scale > 1.0 {
                    offset = CGSize(
                        width: lastOffset.width + value.translation.width,
                        height: lastOffset.height + value.translation.height
                    )
                }
            }
            .onEnded { _ in
                lastOffset = offset
                if scale <= 1.0 {
                    withAnimation(Constants.Animation.spring) {
                        offset = .zero
                        lastOffset = .zero
                    }
                }
            }
    }
}

#Preview {
    ImageGalleryView(
        images: [
            ImageAttachment(url: "https://via.placeholder.com/800x600"),
            ImageAttachment(url: "https://via.placeholder.com/600x800")
        ],
        selectedIndex: .constant(0)
    )
}
