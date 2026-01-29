# iOS-027: Web Search Images - Display at Top of Message

**Priority:** High  
**Effort:** Medium (1-2 hours)  
**Component:** `MessageBubble.swift`  
**Created:** 2026-01-28

---

## Problem

When Margot performs web searches that return images (news articles, product searches, etc.), the images appear at the BOTTOM of the message after all the text content. This is counterintuitive - images should appear at the TOP to provide immediate visual context before the text explanation.

## Current Behavior

```
┌─────────────────────────────────────┐
│ Here's what I found about the       │
│ latest news from Greece...          │
│                                     │
│ [Long text explanation]             │
│ [More text content]                 │
│ [Citations and sources]             │
│                                     │
│ ┌─────────┐  ┌─────────┐           │
│ │  Image  │  │  Image  │           │
│ └─────────┘  └─────────┘           │
└─────────────────────────────────────┘
```

## Expected Behavior

```
┌─────────────────────────────────────┐
│ ┌─────────┐  ┌─────────┐           │
│ │  Image  │  │  Image  │           │
│ └─────────┘  └─────────┘           │
│                                     │
│ Here's what I found about the       │
│ latest news from Greece...          │
│                                     │
│ [Text explanation]                  │
│ [Citations and sources]             │
└─────────────────────────────────────┘
```

## Technical Approach

### Investigate Message Structure

First, understand how images are attached to messages:

```swift
// Message.swift - check structure
struct Message {
    let id: UUID
    let role: Role
    let content: String
    var images: [ImageAttachment]?  // Where are these rendered?
    var searchResults: [SearchResult]?
}
```

### Modify MessageBubble Rendering Order

```swift
// MessageBubble.swift
var body: some View {
    VStack(alignment: message.role == .user ? .trailing : .leading, spacing: 8) {
        
        // IMAGES FIRST (if present)
        if let images = message.images, !images.isEmpty {
            ImageGalleryView(images: images)
        }
        
        // Then search result images (if different from attachments)
        if let searchResults = message.searchResults {
            SearchImagesView(results: searchResults.filter { $0.hasImage })
        }
        
        // TEXT CONTENT LAST
        MarkdownContent(content: message.content)
    }
}
```

### Handle Inline Images in Markdown

If images are embedded in markdown content, need to extract and reorder:

```swift
struct MessageBubble: View {
    let message: Message
    
    var extractedImages: [URL] {
        // Regex to find ![alt](url) patterns
        let pattern = #"!\[.*?\]\((.*?)\)"#
        // Extract image URLs from content
    }
    
    var textWithoutImages: String {
        // Remove image markdown from content
        content.replacingOccurrences(of: imagePattern, with: "")
    }
    
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Extracted images first
            if !extractedImages.isEmpty {
                HStack(spacing: 8) {
                    ForEach(extractedImages, id: \.self) { url in
                        AsyncImage(url: url) { image in
                            image.resizable().aspectRatio(contentMode: .fill)
                        } placeholder: {
                            ProgressView()
                        }
                        .frame(width: 150, height: 100)
                        .cornerRadius(8)
                    }
                }
            }
            
            // Text content after
            MarkdownText(textWithoutImages)
        }
    }
}
```

### Image Gallery Component

```swift
struct SearchImageGallery: View {
    let images: [ImageAttachment]
    
    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                ForEach(images) { image in
                    ChatImageView(attachment: image)
                        .frame(width: 140, height: 100)
                        .cornerRadius(8)
                }
            }
        }
    }
}
```

## Acceptance Criteria

- [ ] Web search images appear at TOP of assistant message
- [ ] Images display in horizontal scrollable row if multiple
- [ ] Text content flows naturally below images
- [ ] User-uploaded images (attachments) remain at logical position
- [ ] No duplicate images (don't show same image twice)
- [ ] Loading placeholders shown while images load
- [ ] Tapping image opens full-screen viewer (existing behavior preserved)

## Files to Modify

- `Margot/Views/MessageBubble.swift` - Reorder rendering
- `Margot/Views/ChatImageView.swift` - May need adjustments
- `Margot/Models/Message.swift` - Check image property structure

## Testing

1. Ask "What's the latest news from Greece?"
2. Wait for response with images
3. Verify images appear at TOP of message
4. Verify text content appears below images
5. Test with single image result
6. Test with multiple image results
7. Test with no image results (text-only)

## Backend Consideration

If images are sent as part of the SSE stream, verify the order images are received vs when they should be displayed. May need frontend-only reordering regardless of backend order.

## Notes

This is a UX improvement that makes search results feel more like a visual experience. Users immediately see relevant images rather than scrolling past text to find them.
