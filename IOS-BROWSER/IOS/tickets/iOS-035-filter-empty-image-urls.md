# iOS-035: Filter Empty Image URLs

## Priority: MEDIUM (Visual Bug)

## Problem

Firecrawl search results can return images with empty `imageUrl` strings. The iOS app renders these as blank/broken tiles in the image grid that are tappable but fail to display anything in the gallery.

### Root Cause

**Backend** (`firecrawl_service.py` line 234):
```python
"imageUrl": img.get("imageUrl", ""),  # Returns "" if key missing
```

**iOS** (`Attachments.swift` line 41):
```swift
struct SearchImage: Codable, Equatable, Sendable {
    let url: String  // Non-optional, accepts empty strings
```

**Result**: 
- `URL(string: "")` returns `nil` in Swift
- `AsyncImage(url: nil)` shows loading spinner forever or placeholder
- User can tap the tile but gallery shows "Failed to load image"

## Solution

Filter out invalid images at two levels:

1. **iOS (immediate)**: Filter images with empty URLs before rendering
2. **Backend (optional)**: Drop images with empty `imageUrl` before SSE emission

## Implementation

### Files to Modify

1. **`Models/Attachments.swift`** - Add URL validation helper
2. **`Views/MessageBubble.swift`** - Filter invalid images in grids
3. **`Models/Message.swift`** - Filter in `allImages` computed property

### Code Changes

#### 1. Attachments.swift - Add Validation

```swift
struct SearchImage: Codable, Equatable, Sendable {
    let url: String
    let thumbnailUrl: String?
    let title: String?
    let source: String?

    // ... existing CodingKeys ...
    
    /// Whether this image has a valid displayable URL
    var hasValidURL: Bool {
        !url.isEmpty && URL(string: url) != nil
    }
    
    /// Best available URL for display (prefers main URL, falls back to source page)
    var displayURL: String? {
        if !url.isEmpty && URL(string: url) != nil {
            return url
        }
        // Could fall back to source for "view on site" but not for image display
        return nil
    }
}

extension ImageAttachment {
    /// Whether this image has a valid displayable URL
    var hasValidURL: Bool {
        !url.isEmpty && URL(string: url) != nil
    }
    
    /// Best URL for thumbnail display
    var thumbnailDisplayURL: String {
        thumbnailUrl ?? url
    }
    
    /// Best URL for full-screen display
    var fullDisplayURL: String {
        // Prefer full URL, fall back to thumbnail
        if !url.isEmpty && URL(string: url) != nil {
            return url
        }
        return thumbnailUrl ?? url
    }
}
```

#### 2. Message.swift - Filter in allImages

```swift
extension Message {
    /// All valid images associated with this message (filters out broken URLs)
    var allImages: [ImageAttachment] {
        var images: [ImageAttachment] = []
        
        if let msgImages = metadata?.images {
            images.append(contentsOf: msgImages.filter { $0.hasValidURL })
        }
        
        if let searchImages = metadata?.searchImages {
            // Only include search images with valid URLs
            let validSearchImages = searchImages.filter { $0.hasValidURL }
            images.append(contentsOf: validSearchImages.map {
                ImageAttachment(
                    url: $0.url,
                    thumbnailUrl: $0.thumbnailUrl,
                    title: $0.title
                )
            })
        }
        
        return images
    }
    
    /// Check if message has displayable images
    var hasImages: Bool {
        !allImages.isEmpty
    }
}
```

#### 3. MessageBubble.swift - Update SearchImageGrid

```swift
struct SearchImageGrid: View {
    let images: [SearchImage]

    /// Filtered images with valid URLs
    private var validImages: [SearchImage] {
        images.filter { $0.hasValidURL }
    }

    var body: some View {
        if validImages.isEmpty {
            EmptyView()
        } else {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(validImages, id: \.url) { image in
                        AsyncImage(url: URL(string: image.thumbnailUrl ?? image.url)) { phase in
                            // ... existing rendering logic ...
                        }
                    }
                }
            }
        }
    }
}
```

### Backend Fix (Optional but Recommended)

**`margot-backend/app/services/firecrawl_service.py`** (around line 230):

```python
# Add formatted images if present (cap at 3 for display)
if "images" in result and result["images"]:
    formatted_images = []
    for img in result["images"][:3]:
        image_url = img.get("imageUrl", "")
        # Skip images with empty or missing URLs
        if not image_url:
            logger.debug(f"Skipping image with empty URL: {img.get('title', 'untitled')}")
            continue
        formatted_images.append({
            "title": img.get("title", ""),
            "imageUrl": image_url,
            "imageWidth": img.get("imageWidth"),
            "imageHeight": img.get("imageHeight"),
            "sourceUrl": img.get("url", ""),
        })
    if formatted_images:  # Only include if we have valid images
        response["images"] = formatted_images
        logger.info(f"Including {len(formatted_images)} images with search results")
```

## Testing

### Test Cases

1. **Search with mixed results**
   - Trigger a search that returns some empty image URLs
   - Expected: Only valid images appear in grid

2. **All empty images**
   - Mock response with all empty `imageUrl` fields
   - Expected: No image grid shown, no errors

3. **Gallery navigation**
   - Search results with valid images
   - Tap to open gallery
   - Expected: Gallery shows full-size images correctly

4. **Thumbnail fallback**
   - Image with valid `thumbnailUrl` but invalid main `url`
   - Expected: Thumbnail displays in grid, gallery uses thumbnail

### Verification

1. Search "recent tech news images" 
2. Observe grid renders without blank tiles
3. Tap images - all should open in gallery
4. Check console for any URL-related errors

## Acceptance Criteria

- [ ] Empty URL images don't appear in grids
- [ ] No "Failed to load" placeholders for filtered images
- [ ] Gallery only shows tappable images that will display
- [ ] No crashes on malformed image data
- [ ] Backend filters invalid images before sending (optional)

## Effort Estimate

- **Complexity**: Low
- **Time**: 1 hour
- **Risk**: Very Low

## Dependencies

- None
