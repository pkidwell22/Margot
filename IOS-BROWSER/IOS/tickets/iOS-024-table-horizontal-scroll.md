# iOS-024: Mobile Table Rendering - Horizontal Scroll Support

**Priority:** High  
**Effort:** Medium (2-3 hours)  
**Component:** `MessageBubble.swift` / `MargotMarkdownTheme.swift`  
**Created:** 2026-01-28

---

## Problem

Data tables are unreadable on mobile. Column headers and values are severely truncated (e.g., "Rev...", "Tra...", "Mon...") making analytics data essentially useless. This was observed with the Gate Depot revenue comparison table showing Jan-May 2024 vs 2025 data.

## Current Behavior

- Tables render with fixed width constrained to screen width
- Columns compress and truncate text aggressively
- Headers show as "2024 Rev...", "2024 Tra...", "2025 Rev..."
- No way to see full column content
- Data is unreadable and defeats the purpose of table output

## Expected Behavior

- Tables should be horizontally scrollable when content exceeds screen width
- Users can swipe left/right to see all columns
- Column widths should respect content (no truncation of values)
- Visual indicator (scroll bar or edge fade) showing more content exists
- Tables that fit within screen width remain static (no unnecessary scroll)

## Technical Approach

### Option A: ScrollView Wrapper (Recommended)

Wrap table rendering in horizontal ScrollView:

```swift
// In MargotMarkdownTheme.swift - table block handler
struct MobileTableView: View {
    let table: MarkdownTable // or however tables are passed
    
    var body: some View {
        ScrollView(.horizontal, showsIndicators: true) {
            tableContent
                .frame(minWidth: calculateMinTableWidth())
        }
        .frame(maxWidth: .infinity)
    }
    
    private func calculateMinTableWidth() -> CGFloat {
        // Minimum 80pt per column, or calculate based on content
        return CGFloat(table.columnCount) * 100
    }
}
```

### Option B: Custom Table Renderer

If MarkdownUI doesn't support easy wrapping, create custom table renderer:

```swift
struct HorizontalScrollTable: View {
    let rows: [[String]]
    let headers: [String]
    
    var body: some View {
        ScrollView(.horizontal, showsIndicators: true) {
            VStack(alignment: .leading, spacing: 0) {
                // Header row
                HStack(spacing: 0) {
                    ForEach(headers, id: \.self) { header in
                        Text(header)
                            .font(.system(.caption, weight: .semibold))
                            .frame(minWidth: 80, alignment: .leading)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 6)
                            .background(Color.white.opacity(0.1))
                    }
                }
                
                // Data rows
                ForEach(rows.indices, id: \.self) { rowIndex in
                    HStack(spacing: 0) {
                        ForEach(rows[rowIndex].indices, id: \.self) { colIndex in
                            Text(rows[rowIndex][colIndex])
                                .font(.system(.caption))
                                .frame(minWidth: 80, alignment: .leading)
                                .padding(.horizontal, 8)
                                .padding(.vertical, 4)
                        }
                    }
                    .background(rowIndex % 2 == 0 ? Color.clear : Color.white.opacity(0.05))
                }
            }
        }
        .background(Color.white.opacity(0.05))
        .cornerRadius(8)
    }
}
```

### Visual Enhancement

Add edge fade to indicate scrollable content:

```swift
.mask(
    HStack(spacing: 0) {
        LinearGradient(colors: [.clear, .white], startPoint: .leading, endPoint: .trailing)
            .frame(width: 20)
        Color.white
        LinearGradient(colors: [.white, .clear], startPoint: .leading, endPoint: .trailing)
            .frame(width: 20)
    }
)
```

## Acceptance Criteria

- [ ] Tables with content wider than screen width are horizontally scrollable
- [ ] Horizontal scroll indicator visible during active scrolling
- [ ] Column content (headers and values) is NOT truncated
- [ ] Tables smaller than screen width remain static (no unnecessary scroll)
- [ ] Performance acceptable with large tables (20+ rows)
- [ ] Table styling matches existing dark theme (borders, backgrounds)
- [ ] Currency values remain properly formatted ($XXX,XXX)

## Files to Modify

- `Margot/Utilities/MargotMarkdownTheme.swift` - Table rendering theme
- `Margot/Views/MessageBubble.swift` - If table detection happens here

## Testing

1. Send message: "Show Gate Depot revenue by month for 2024 vs 2025"
2. Verify table renders with scrollable view
3. Swipe horizontally to see all columns
4. Verify no text truncation in any cell
5. Test on iPhone SE (smallest screen) and iPhone Pro Max

## Dependencies

- MarkdownUI library table support
- May need to intercept table blocks before MarkdownUI renders them

## Notes

This is the highest-impact UI fix. Analytics tables are a core use case and currently unusable on mobile.
