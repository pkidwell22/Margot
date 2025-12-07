# P3-002: Conversation Search

**Priority**: P3 - Lower
**Effort**: Medium (4-6 hours)
**Dependencies**: P0-002 (Chat History)

---

## Overview

Implement full-text search across conversation history, allowing users to find past discussions by searching titles and message content.

## Current State

- No search functionality
- Users must scroll through conversation list
- No way to find specific discussions
- No way to search message content

## Target State

- Search bar in conversation list
- Search by title
- Search by message content
- Highlighted search results
- Jump to matching message
- Recent searches
- Voice search option

---

## Technical Design

### Backend API

Endpoint for conversation search:

```
GET /api/conversations/search?q={query}&limit=20&offset=0
```

Response:
```json
{
  "results": [
    {
      "conversation": {
        "id": "uuid",
        "title": "Discussion about React hooks",
        "preview_text": "...",
        "message_count": 15,
        "created_at": "...",
        "updated_at": "..."
      },
      "matches": [
        {
          "message_id": "msg_uuid",
          "content_snippet": "...the **useState** hook is used for...",
          "match_position": 45,
          "role": "assistant"
        }
      ],
      "match_count": 3
    }
  ],
  "total": 12,
  "query": "useState hook"
}
```

### New Model: `SearchResult.swift`

```swift
import Foundation

struct ConversationSearchResponse: Codable {
    let results: [ConversationSearchResult]
    let total: Int
    let query: String
}

struct ConversationSearchResult: Identifiable, Codable {
    let conversation: Conversation
    let matches: [MessageMatch]
    let matchCount: Int
    
    var id: String { conversation.id }
    
    enum CodingKeys: String, CodingKey {
        case conversation
        case matches
        case matchCount = "match_count"
    }
}

struct MessageMatch: Identifiable, Codable {
    let messageId: String
    let contentSnippet: String
    let matchPosition: Int
    let role: String
    
    var id: String { messageId }
    
    enum CodingKeys: String, CodingKey {
        case messageId = "message_id"
        case contentSnippet = "content_snippet"
        case matchPosition = "match_position"
        case role
    }
}
```

### New Service: Add to `ConversationService.swift`

```swift
extension ConversationService {
    func searchConversations(query: String, limit: Int = 20, offset: Int = 0) async throws -> ConversationSearchResponse {
        guard !query.isEmpty else {
            return ConversationSearchResponse(results: [], total: 0, query: query)
        }
        
        let encodedQuery = query.addingPercentEncoding(withAllowedCharacters: .urlQueryAllowed) ?? query
        let url = URL(string: "\(baseURL)/api/conversations/search?q=\(encodedQuery)&limit=\(limit)&offset=\(offset)")!
        
        var request = URLRequest(url: url)
        request.httpMethod = "GET"
        request.setValue("application/json", forHTTPHeaderField: "Accept")
        
        let (data, response) = try await URLSession.shared.data(for: request)
        
        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw APIError.invalidResponse
        }
        
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return try decoder.decode(ConversationSearchResponse.self, from: data)
    }
}
```

### New ViewModel: `SearchViewModel.swift`

```swift
import Foundation

@Observable
@MainActor
class SearchViewModel {
    var query: String = ""
    var results: [ConversationSearchResult] = []
    var isSearching = false
    var error: String?
    var recentSearches: [String] = []
    
    private let service = ConversationService()
    private var searchTask: Task<Void, Never>?
    
    // UserDefaults key for recent searches
    private let recentSearchesKey = "RecentSearches"
    
    init() {
        loadRecentSearches()
    }
    
    var hasResults: Bool {
        !results.isEmpty
    }
    
    var showRecentSearches: Bool {
        query.isEmpty && !recentSearches.isEmpty
    }
    
    func search() {
        // Cancel previous search
        searchTask?.cancel()
        
        // Don't search empty queries
        guard !query.trimmingCharacters(in: .whitespaces).isEmpty else {
            results = []
            return
        }
        
        // Debounce
        searchTask = Task {
            try? await Task.sleep(nanoseconds: 300_000_000) // 300ms
            
            guard !Task.isCancelled else { return }
            
            await performSearch()
        }
    }
    
    private func performSearch() async {
        isSearching = true
        error = nil
        
        do {
            let response = try await service.searchConversations(query: query)
            results = response.results
            
            // Save to recent searches
            addRecentSearch(query)
        } catch {
            self.error = "Search failed"
            results = []
        }
        
        isSearching = false
    }
    
    func clearSearch() {
        query = ""
        results = []
        searchTask?.cancel()
    }
    
    // MARK: - Recent Searches
    
    private func loadRecentSearches() {
        if let saved = UserDefaults.standard.stringArray(forKey: recentSearchesKey) {
            recentSearches = saved
        }
    }
    
    private func addRecentSearch(_ query: String) {
        let trimmed = query.trimmingCharacters(in: .whitespaces)
        guard !trimmed.isEmpty else { return }
        
        // Remove if exists, add to front
        recentSearches.removeAll { $0.lowercased() == trimmed.lowercased() }
        recentSearches.insert(trimmed, at: 0)
        
        // Keep only last 10
        if recentSearches.count > 10 {
            recentSearches = Array(recentSearches.prefix(10))
        }
        
        UserDefaults.standard.set(recentSearches, forKey: recentSearchesKey)
    }
    
    func removeRecentSearch(_ query: String) {
        recentSearches.removeAll { $0 == query }
        UserDefaults.standard.set(recentSearches, forKey: recentSearchesKey)
    }
    
    func clearRecentSearches() {
        recentSearches = []
        UserDefaults.standard.removeObject(forKey: recentSearchesKey)
    }
    
    func selectRecentSearch(_ query: String) {
        self.query = query
        search()
    }
}
```

### New View: `ConversationSearchView.swift`

```swift
import SwiftUI

struct ConversationSearchView: View {
    @Bindable var viewModel: SearchViewModel
    @Binding var selectedConversation: Conversation?
    @Binding var selectedMessageId: String?
    @Binding var isPresented: Bool
    
    @FocusState private var isSearchFocused: Bool
    
    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                // Search bar
                HStack(spacing: 12) {
                    HStack(spacing: 8) {
                        Image(systemName: "magnifyingglass")
                            .foregroundColor(.white.opacity(0.5))
                        
                        TextField("Search conversations...", text: $viewModel.query)
                            .foregroundColor(.white)
                            .autocorrectionDisabled()
                            .focused($isSearchFocused)
                            .onChange(of: viewModel.query) { _, _ in
                                viewModel.search()
                            }
                        
                        if !viewModel.query.isEmpty {
                            Button(action: { viewModel.clearSearch() }) {
                                Image(systemName: "xmark.circle.fill")
                                    .foregroundColor(.white.opacity(0.5))
                            }
                        }
                    }
                    .padding(.horizontal, 12)
                    .padding(.vertical, 10)
                    .background(Color.white.opacity(0.1))
                    .cornerRadius(10)
                    
                    // Microphone button (voice search)
                    Button(action: startVoiceSearch) {
                        Image(systemName: "mic.fill")
                            .foregroundColor(Colors.margotGreen)
                    }
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 12)
                
                Divider()
                    .background(Color.white.opacity(0.1))
                
                // Content
                if viewModel.isSearching {
                    Spacer()
                    ProgressView()
                        .scaleEffect(1.2)
                        .tint(Colors.margotGreen)
                    Spacer()
                } else if viewModel.showRecentSearches {
                    RecentSearchesView(
                        searches: viewModel.recentSearches,
                        onSelect: { viewModel.selectRecentSearch($0) },
                        onRemove: { viewModel.removeRecentSearch($0) },
                        onClear: { viewModel.clearRecentSearches() }
                    )
                } else if viewModel.hasResults {
                    SearchResultsListView(
                        results: viewModel.results,
                        query: viewModel.query,
                        onSelect: { result, messageId in
                            selectedConversation = result.conversation
                            selectedMessageId = messageId
                            isPresented = false
                        }
                    )
                } else if !viewModel.query.isEmpty {
                    // No results
                    Spacer()
                    VStack(spacing: 12) {
                        Image(systemName: "magnifyingglass")
                            .font(.system(size: 40))
                            .foregroundColor(.white.opacity(0.3))
                        
                        Text("No results found")
                            .font(.system(size: 16, weight: .medium))
                            .foregroundColor(.white.opacity(0.6))
                        
                        Text("Try different keywords")
                            .font(.system(size: 14))
                            .foregroundColor(.white.opacity(0.4))
                    }
                    Spacer()
                } else {
                    // Empty state - show prompt
                    Spacer()
                    VStack(spacing: 12) {
                        Image(systemName: "text.magnifyingglass")
                            .font(.system(size: 40))
                            .foregroundColor(.white.opacity(0.3))
                        
                        Text("Search your conversations")
                            .font(.system(size: 16, weight: .medium))
                            .foregroundColor(.white.opacity(0.6))
                    }
                    Spacer()
                }
            }
            .background(Color.black)
            .navigationTitle("Search")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") {
                        isPresented = false
                    }
                }
            }
        }
        .onAppear {
            isSearchFocused = true
        }
    }
    
    private func startVoiceSearch() {
        // Voice search implementation (requires Speech framework)
        // For now, just focus the text field
        isSearchFocused = true
    }
}

struct RecentSearchesView: View {
    let searches: [String]
    let onSelect: (String) -> Void
    let onRemove: (String) -> Void
    let onClear: () -> Void
    
    var body: some View {
        List {
            Section {
                ForEach(searches, id: \.self) { search in
                    Button(action: { onSelect(search) }) {
                        HStack {
                            Image(systemName: "clock.arrow.circlepath")
                                .foregroundColor(.white.opacity(0.4))
                            
                            Text(search)
                                .foregroundColor(.white)
                            
                            Spacer()
                        }
                    }
                    .swipeActions {
                        Button(role: .destructive) {
                            onRemove(search)
                        } label: {
                            Label("Remove", systemImage: "trash")
                        }
                    }
                }
            } header: {
                HStack {
                    Text("Recent Searches")
                    Spacer()
                    Button("Clear") {
                        onClear()
                    }
                    .font(.system(size: 14))
                    .foregroundColor(Colors.margotGreen)
                }
            }
        }
        .listStyle(.insetGrouped)
        .scrollContentBackground(.hidden)
    }
}

struct SearchResultsListView: View {
    let results: [ConversationSearchResult]
    let query: String
    let onSelect: (ConversationSearchResult, String?) -> Void
    
    var body: some View {
        List {
            ForEach(results) { result in
                SearchResultRow(result: result, query: query)
                    .onTapGesture {
                        // Jump to first match if available
                        let messageId = result.matches.first?.messageId
                        onSelect(result, messageId)
                    }
            }
        }
        .listStyle(.insetGrouped)
        .scrollContentBackground(.hidden)
    }
}

struct SearchResultRow: View {
    let result: ConversationSearchResult
    let query: String
    
    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            // Conversation title
            HStack {
                Text(result.conversation.displayTitle)
                    .font(.system(size: 16, weight: .medium))
                    .foregroundColor(.white)
                
                Spacer()
                
                Text("\(result.matchCount) match\(result.matchCount == 1 ? "" : "es")")
                    .font(.system(size: 12))
                    .foregroundColor(Colors.margotGreen)
            }
            
            // First match snippet
            if let firstMatch = result.matches.first {
                HighlightedText(
                    text: firstMatch.contentSnippet,
                    highlight: query
                )
                .font(.system(size: 14))
                .foregroundColor(.white.opacity(0.7))
                .lineLimit(2)
            }
            
            // Date
            Text(result.conversation.relativeDate)
                .font(.system(size: 12))
                .foregroundColor(.white.opacity(0.4))
        }
        .padding(.vertical, 4)
        .listRowBackground(Color.white.opacity(0.05))
    }
}

struct HighlightedText: View {
    let text: String
    let highlight: String
    
    var body: some View {
        highlightedAttributedString
    }
    
    private var highlightedAttributedString: Text {
        guard !highlight.isEmpty else {
            return Text(text)
        }
        
        var result = Text("")
        var remaining = text
        let lowercasedHighlight = highlight.lowercased()
        
        while let range = remaining.lowercased().range(of: lowercasedHighlight) {
            // Text before match
            let prefix = String(remaining[..<range.lowerBound])
            result = result + Text(prefix)
            
            // Highlighted match
            let match = String(remaining[range])
            result = result + Text(match)
                .foregroundColor(Colors.margotGreen)
                .fontWeight(.semibold)
            
            // Continue with remaining
            remaining = String(remaining[range.upperBound...])
        }
        
        // Add remaining text
        result = result + Text(remaining)
        
        return result
    }
}

#Preview {
    let viewModel = SearchViewModel()
    
    return ConversationSearchView(
        viewModel: viewModel,
        selectedConversation: .constant(nil),
        selectedMessageId: .constant(nil),
        isPresented: .constant(true)
    )
}
```

### Integration: Update `ConversationListView.swift`

Add search button and sheet:

```swift
struct ConversationListView: View {
    // ... existing properties ...
    
    @State private var showSearch = false
    @State private var searchViewModel = SearchViewModel()
    @State private var selectedMessageId: String?
    
    var body: some View {
        NavigationStack {
            List {
                // ... existing content ...
            }
            .navigationTitle("Conversations")
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button(action: { showSearch = true }) {
                        Image(systemName: "magnifyingglass")
                    }
                }
                
                // ... existing toolbar items ...
            }
            .sheet(isPresented: $showSearch) {
                ConversationSearchView(
                    viewModel: searchViewModel,
                    selectedConversation: $selectedConversation,
                    selectedMessageId: $selectedMessageId,
                    isPresented: $showSearch
                )
                .presentationDetents([.large])
            }
        }
    }
}
```

---

## Backend Requirements

Add search endpoint to backend:

```python
@router.get("/api/conversations/search")
async def search_conversations(
    q: str,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db)
):
    """Full-text search across conversations and messages."""
    
    # Search in conversation titles
    title_query = select(Conversation).where(
        Conversation.title.ilike(f"%{q}%")
    )
    
    # Search in message content
    message_query = select(Message).where(
        Message.content.ilike(f"%{q}%")
    )
    
    # ... combine results with snippets and match positions
```

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `Models/SearchResult.swift` | CREATE | Search response models |
| `ViewModels/SearchViewModel.swift` | CREATE | Search state management |
| `Views/ConversationSearchView.swift` | CREATE | Main search UI |
| `Views/SearchResultsListView.swift` | CREATE | Results list |
| `Views/HighlightedText.swift` | CREATE | Highlight component |
| `Views/RecentSearchesView.swift` | CREATE | Recent searches |
| `Services/ConversationService.swift` | MODIFY | Add search method |
| `Views/ConversationListView.swift` | MODIFY | Add search button |

---

## Testing Checklist

- [ ] Search bar focuses on open
- [ ] Typing triggers search (debounced)
- [ ] Clear button clears query
- [ ] Loading indicator shows during search
- [ ] Results display with highlights
- [ ] Match count shows per conversation
- [ ] Snippets show context around match
- [ ] Tapping result opens conversation
- [ ] Scrolls to matched message
- [ ] Recent searches save
- [ ] Recent searches display when empty
- [ ] Swipe to remove recent search
- [ ] Clear all recent searches works
- [ ] No results state shows
- [ ] Empty state shows

---

## Success Criteria

1. Users can find past conversations quickly
2. Search results are relevant and highlighted
3. Navigation to matches is seamless
4. Performance is acceptable (<500ms)

---

## Rollback

```bash
git checkout HEAD~1 -- Margot/Views/ConversationSearchView.swift Margot/ViewModels/SearchViewModel.swift
```
