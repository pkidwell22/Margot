# iOS-037: Gallery Thumbnail Fallback

## Priority: LOW (Polish)

## Problem

When opening an image in the full-screen gallery, `ImageGalleryView` always uses `image.url` with no fallback to `thumbnailUrl`. If the main URL fails but thumbnail worked in the grid, the gallery shows an error.

### Current Behavior

**Grid** (`MessageBubble.swift` line 205):
```swift
AsyncImage(url: URL(string: image.thumbnailUrl ?? image.url))  // ✅ Has fallback
```

**Gallery** (`ImageGalleryView.swift` line 25):
```swift
ZoomableImageView(imageURL: image.url)  // ❌ No fallback
```

**Result**: Image loads fine in grid (using thumbnail), user taps it, gallery shows "Failed to load image".

## Solution

Use consistent fallback logic in the gallery view.

## Implementation

### Files to Modify

1. **`Views/ImageGalleryView.swift`** - Add fallback URL logic

### Code Changes

#### ImageGalleryView.swift

```swift
struct ImageGalleryView: View {
    let images: [ImageAttachment]
    @Binding var selectedIndex: Int?

    // ... existing state properties ...

    var body: some View {
        ZStack {
            Color.black.ignoresSafeArea()

            TabView(selection: Binding(
                get: { selectedIndex ?? 0 },
                set: { selectedIndex = $0 }
            )) {
                ForEach(Array(images.enumerated()), id: \.element.id) { index, image in
                    // Use fallback URL logic
                    ZoomableImageView(imageURL: image.fullDisplayURL)
                        .tag(index)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: images.count > 1 ? .automatic : .never))
            .ignoresSafeArea()

            // ... rest of view ...
        }
    }
}
```

This relies on the `fullDisplayURL` property added in iOS-035. If implementing standalone:

```swift
// Inline fallback
let displayURL = image.url.isEmpty ? (image.thumbnailUrl ?? image.url) : image.url
ZoomableImageView(imageURL: displayURL)
```

### Alternative: Enhanced ZoomableImageView

Could also add retry/fallback logic inside `ZoomableImageView`:

```swift
struct ZoomableImageView: View {
    let imageURL: String
    let fallbackURL: String?
    
    @State private var useFallback = false
    
    private var currentURL: String {
        useFallback ? (fallbackURL ?? imageURL) : imageURL
    }

    var body: some View {
        GeometryReader { geometry in
            AsyncImage(url: URL(string: currentURL)) { phase in
                switch phase {
                case .success(let image):
                    // ... existing success handling ...
                    
                case .failure:
                    if !useFallback && fallbackURL != nil {
                        // Try fallback URL
                        Color.clear.onAppear { useFallback = true }
                    } else {
                        // Show error
                        VStack(spacing: 12) {
                            Image(systemName: "photo")
                                .font(.system(size: 48))
                                .foregroundStyle(.secondary)
                            Text("Failed to load image")
                                .font(.subheadline)
                                .foregroundStyle(.secondary)
                        }
                    }
                    
                // ... rest of cases ...
                }
            }
        }
    }
}
```

## Testing

### Test Cases

1. **Main URL works**
   - Image with valid `url` and `thumbnailUrl`
   - Expected: Gallery shows full-size image

2. **Main URL fails, thumbnail works**
   - Image where main `url` 404s but `thumbnailUrl` loads
   - Expected: Gallery shows thumbnail (degraded but functional)

3. **Both URLs fail**
   - Image with broken URLs
   - Expected: Error placeholder shown

4. **Search images**
   - Firecrawl search images (may only have main URL)
   - Expected: Gallery works normally

## Acceptance Criteria

- [ ] Gallery uses thumbnail as fallback when main URL fails
- [ ] No visual regression for working images
- [ ] Error state shown when all URLs fail
- [ ] Consistent behavior with grid view

## Effort Estimate

- **Complexity**: Low
- **Time**: 30 minutes
- **Risk**: Very Low

## Dependencies

- Ideally implement after iOS-035 (shares URL validation helpers)
- Can be implemented standalone with inline fallback

## Notes

This is a polish item. The scenario (main URL fails but thumbnail works) is uncommon since both usually point to the same CDN. However, it provides defensive handling and consistency with the grid view.
