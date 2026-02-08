# iOS-048: Conversation List Pagination

## Priority: HIGH
## Effort: 2-3 hours
## Type: Feature
## Depends On: Backend pagination already implemented (no backend changes needed)

---

## Problem

The iOS app fetches a single page of conversations (50 or 100) with no ability to load more. As conversation count grows, older conversations become inaccessible. The desktop app is getting pagination via CONVERSATION-PAGINATION-001 — iOS needs parity.

## Solution

Add "Load More" functionality to the iOS conversation list, mirroring the desktop implementation.

---

## Implementation

### Phase 1: Update ViewModel

**File**: `ConversationListViewModel.swift` (or equivalent)

Add pagination state:
```swift
@Published var hasMore: Bool = false
@Published var isLoadingMore: Bool = false
private var currentPage: Int = 1
private let pageSize: Int = 100
```

Update `loadConversations()`:
```swift
func loadConversations() async {
    currentPage = 1
    let response = try await api.fetchConversations(page: 1, limit: pageSize)
    conversations = response.conversations
    hasMore = response.hasMore
}

func loadMoreConversations() async {
    guard hasMore, !isLoadingMore else { return }
    isLoadingMore = true
    
    let nextPage = currentPage + 1
    let response = try await api.fetchConversations(page: nextPage, limit: pageSize)
    
    // Deduplicate
    let existingIds = Set(conversations.map(\.id))
    let newConversations = response.conversations.filter { !existingIds.contains($0.id) }
    
    conversations.append(contentsOf: newConversations)
    hasMore = response.hasMore
    currentPage = nextPage
    isLoadingMore = false
}
```

### Phase 2: Update UI

**File**: Conversation list view

Add Load More at bottom of list:
```swift
if viewModel.hasMore {
    Button {
        Task { await viewModel.loadMoreConversations() }
    } label: {
        if viewModel.isLoadingMore {
            ProgressView()
                .frame(maxWidth: .infinity)
                .padding()
        } else {
            Text("Load More Conversations")
                .foregroundColor(.secondary)
                .frame(maxWidth: .infinity)
                .padding()
        }
    }
    .disabled(viewModel.isLoadingMore)
}
```

**Alternative**: Use `.onAppear` on the last item for infinite scroll:
```swift
.onAppear {
    if conversation == viewModel.conversations.last {
        Task { await viewModel.loadMoreConversations() }
    }
}
```

Recommendation: Start with explicit button for consistency with desktop, consider infinite scroll as a follow-up.

### Phase 3: Update API Response Model

Ensure `ConversationListResponse` Codable struct includes `hasMore` (or `has_more` with CodingKeys mapping).

---

## Testing Checklist

- [ ] Initial load returns first page of conversations
- [ ] Load More button appears when `hasMore` is true
- [ ] Tapping Load More fetches next page
- [ ] No duplicate conversations after loading more
- [ ] Button disappears when all conversations loaded
- [ ] Loading indicator shown during fetch
- [ ] Button disabled during fetch (no double-tap)
- [ ] Pull-to-refresh resets to page 1 (see iOS-051)
- [ ] Existing features (search, pin, delete, swipe) work with loaded conversations

## Related Tickets

- `CONVERSATION-PAGINATION-001.md` — Desktop equivalent
- `iOS-049-conversation-accordion.md` — Accordion groups on iOS
- `iOS-051-pull-to-refresh.md` — Pull to refresh resets pagination
