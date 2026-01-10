# P0-002: Chat History & Conversation Management

**Priority**: P0 - Critical
**Effort**: Large (8-12 hours)
**Dependencies**: Backend API endpoints (may already exist)

---

## Overview

Implement chat history functionality allowing users to view past conversations, switch between them, create new chats, and see conversation metadata (title, preview, timestamp).

## Current State

- Each app launch starts a fresh conversation
- No persistence of conversation ID across sessions
- No way to access previous conversations
- No conversation list UI

## Target State

- Sidebar or sheet showing conversation history
- Auto-generated titles (from first message or LLM summary)
- Preview text for each conversation
- Tap to switch conversations
- "New Chat" button
- Conversation timestamps ("Today", "Yesterday", "Dec 5")
- Pull-to-refresh

---

## Technical Design

### Backend API Endpoints

Verify these exist in `margot-backend`:

```
GET  /api/conversations              # List conversations for user
GET  /api/conversations/{id}         # Get single conversation with messages
POST /api/conversations              # Create new conversation
DELETE /api/conversations/{id}       # Delete conversation
PATCH /api/conversations/{id}        # Update title, pin status
```

Expected response for list:
```json
{
  "conversations": [
    {
      "id": "uuid",
      "title": "Research on AI frameworks",
      "preview_text": "Can you help me compare...",
      "message_count": 12,
      "created_at": "2024-12-05T10:30:00Z",
      "updated_at": "2024-12-05T14:22:00Z",
      "last_message_at": "2024-12-05T14:22:00Z",
      "is_pinned": false
    }
  ],
  "total": 45,
  "page": 1,
  "per_page": 20
}
```

### New Model: `Conversation.swift`

```swift
import Foundation

struct Conversation: Codable, Identifiable, Equatable {
    let id: String
    var title: String?
    var previewText: String?
    let messageCount: Int
    let createdAt: Date
    let updatedAt: Date
    let lastMessageAt: Date?
    var isPinned: Bool
    
    enum CodingKeys: String, CodingKey {
        case id
        case title
        case previewText = "preview_text"
        case messageCount = "message_count"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
        case lastMessageAt = "last_message_at"
        case isPinned = "is_pinned"
    }
    
    var displayTitle: String {
        title ?? "New Conversation"
    }
    
    var relativeDate: String {
        let formatter = RelativeDateTimeFormatter()
        formatter.unitsStyle = .abbreviated
        return formatter.localizedString(for: lastMessageAt ?? updatedAt, relativeTo: Date())
    }
    
    var formattedDate: String {
        let calendar = Calendar.current
        let date = lastMessageAt ?? updatedAt
        
        if calendar.isDateInToday(date) {
            return "Today"
        } else if calendar.isDateInYesterday(date) {
            return "Yesterday"
        } else if calendar.isDate(date, equalTo: Date(), toGranularity: .weekOfYear) {
            let formatter = DateFormatter()
            formatter.dateFormat = "EEEE"  // "Monday"
            return formatter.string(from: date)
        } else {
            let formatter = DateFormatter()
            formatter.dateFormat = "MMM d"  // "Dec 5"
            return formatter.string(from: date)
        }
    }
}

struct ConversationsResponse: Codable {
    let conversations: [Conversation]
    let total: Int
    let page: Int
    let perPage: Int
    
    enum CodingKeys: String, CodingKey {
        case conversations
        case total
        case page
        case perPage = "per_page"
    }
}
```

### New Service: `ConversationService.swift`

```swift
import Foundation

actor ConversationService {
    private let baseURL: String
    
    init(baseURL: String = Constants.apiBaseURL) {
        self.baseURL = baseURL
    }
    
    func fetchConversations(page: Int = 1, perPage: Int = 20) async throws -> ConversationsResponse {
        let url = URL(string: "\(baseURL)/api/conversations?page=\(page)&per_page=\(perPage)")!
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
        return try decoder.decode(ConversationsResponse.self, from: data)
    }
    
    func fetchConversation(id: String) async throws -> ConversationDetail {
        let url = URL(string: "\(baseURL)/api/conversations/\(id)")!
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
        return try decoder.decode(ConversationDetail.self, from: data)
    }
    
    func createConversation(title: String? = nil) async throws -> Conversation {
        let url = URL(string: "\(baseURL)/api/conversations")!
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        
        let body: [String: Any] = title != nil ? ["title": title!] : [:]
        request.httpBody = try JSONSerialization.data(withJSONObject: body)
        
        let (data, response) = try await URLSession.shared.data(for: request)
        
        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 201 else {
            throw APIError.invalidResponse
        }
        
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return try decoder.decode(Conversation.self, from: data)
    }
    
    func deleteConversation(id: String) async throws {
        let url = URL(string: "\(baseURL)/api/conversations/\(id)")!
        var request = URLRequest(url: url)
        request.httpMethod = "DELETE"
        
        let (_, response) = try await URLSession.shared.data(for: request)
        
        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 204 else {
            throw APIError.invalidResponse
        }
    }
    
    func updateConversation(id: String, title: String? = nil, isPinned: Bool? = nil) async throws -> Conversation {
        let url = URL(string: "\(baseURL)/api/conversations/\(id)")!
        var request = URLRequest(url: url)
        request.httpMethod = "PATCH"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        
        var body: [String: Any] = [:]
        if let title = title { body["title"] = title }
        if let isPinned = isPinned { body["is_pinned"] = isPinned }
        request.httpBody = try JSONSerialization.data(withJSONObject: body)
        
        let (data, response) = try await URLSession.shared.data(for: request)
        
        guard let httpResponse = response as? HTTPURLResponse,
              httpResponse.statusCode == 200 else {
            throw APIError.invalidResponse
        }
        
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return try decoder.decode(Conversation.self, from: data)
    }
}

struct ConversationDetail: Codable {
    let conversation: Conversation
    let messages: [Message]
}

enum APIError: Error {
    case invalidResponse
    case decodingError
    case networkError(Error)
}
```

### New ViewModel: `ConversationListViewModel.swift`

```swift
import Foundation

@Observable
@MainActor
class ConversationListViewModel {
    var conversations: [Conversation] = []
    var isLoading = false
    var error: String?
    var hasMore = true
    
    private let service = ConversationService()
    private var currentPage = 1
    
    var pinnedConversations: [Conversation] {
        conversations.filter { $0.isPinned }
    }
    
    var unpinnedConversations: [Conversation] {
        conversations.filter { !$0.isPinned }
    }
    
    // Group by date
    var groupedConversations: [(String, [Conversation])] {
        let grouped = Dictionary(grouping: unpinnedConversations) { $0.formattedDate }
        let order = ["Today", "Yesterday"]
        
        return grouped.sorted { first, second in
            let firstIndex = order.firstIndex(of: first.key) ?? Int.max
            let secondIndex = order.firstIndex(of: second.key) ?? Int.max
            
            if firstIndex != secondIndex {
                return firstIndex < secondIndex
            }
            
            // Sort by actual date for non-special dates
            let firstDate = first.value.first?.lastMessageAt ?? first.value.first?.updatedAt ?? Date.distantPast
            let secondDate = second.value.first?.lastMessageAt ?? second.value.first?.updatedAt ?? Date.distantPast
            return firstDate > secondDate
        }
    }
    
    func loadConversations() async {
        isLoading = true
        error = nil
        currentPage = 1
        
        do {
            let response = try await service.fetchConversations(page: currentPage)
            conversations = response.conversations
            hasMore = response.conversations.count == response.perPage
        } catch {
            self.error = "Failed to load conversations"
        }
        
        isLoading = false
    }
    
    func loadMore() async {
        guard !isLoading && hasMore else { return }
        
        isLoading = true
        currentPage += 1
        
        do {
            let response = try await service.fetchConversations(page: currentPage)
            conversations.append(contentsOf: response.conversations)
            hasMore = response.conversations.count == response.perPage
        } catch {
            currentPage -= 1  // Revert on failure
        }
        
        isLoading = false
    }
    
    func deleteConversation(_ conversation: Conversation) async {
        do {
            try await service.deleteConversation(id: conversation.id)
            conversations.removeAll { $0.id == conversation.id }
        } catch {
            self.error = "Failed to delete conversation"
        }
    }
    
    func togglePin(_ conversation: Conversation) async {
        do {
            let updated = try await service.updateConversation(
                id: conversation.id,
                isPinned: !conversation.isPinned
            )
            if let index = conversations.firstIndex(where: { $0.id == conversation.id }) {
                conversations[index] = updated
            }
        } catch {
            self.error = "Failed to update conversation"
        }
    }
    
    func createNewConversation() async -> Conversation? {
        do {
            let conversation = try await service.createConversation()
            conversations.insert(conversation, at: 0)
            return conversation
        } catch {
            self.error = "Failed to create conversation"
            return nil
        }
    }
}
```

### New View: `ConversationListView.swift`

```swift
import SwiftUI

struct ConversationListView: View {
    @Bindable var viewModel: ConversationListViewModel
    @Binding var selectedConversation: Conversation?
    @Binding var isPresented: Bool
    
    let onNewChat: () -> Void
    
    var body: some View {
        NavigationStack {
            List {
                // New Chat Button
                Button(action: {
                    Task {
                        if let conversation = await viewModel.createNewConversation() {
                            selectedConversation = conversation
                            isPresented = false
                        }
                    }
                }) {
                    HStack {
                        Image(systemName: "plus.circle.fill")
                            .foregroundColor(Colors.margotGreen)
                        Text("New Chat")
                            .fontWeight(.medium)
                    }
                }
                .listRowBackground(Color.clear)
                
                // Pinned Section
                if !viewModel.pinnedConversations.isEmpty {
                    Section("Pinned") {
                        ForEach(viewModel.pinnedConversations) { conversation in
                            ConversationRow(
                                conversation: conversation,
                                isSelected: selectedConversation?.id == conversation.id
                            )
                            .onTapGesture {
                                selectedConversation = conversation
                                isPresented = false
                            }
                            .swipeActions(edge: .trailing) {
                                Button(role: .destructive) {
                                    Task { await viewModel.deleteConversation(conversation) }
                                } label: {
                                    Label("Delete", systemImage: "trash")
                                }
                            }
                            .swipeActions(edge: .leading) {
                                Button {
                                    Task { await viewModel.togglePin(conversation) }
                                } label: {
                                    Label("Unpin", systemImage: "pin.slash")
                                }
                                .tint(.orange)
                            }
                        }
                    }
                }
                
                // Grouped by Date
                ForEach(viewModel.groupedConversations, id: \.0) { dateGroup, conversations in
                    Section(dateGroup) {
                        ForEach(conversations) { conversation in
                            ConversationRow(
                                conversation: conversation,
                                isSelected: selectedConversation?.id == conversation.id
                            )
                            .onTapGesture {
                                selectedConversation = conversation
                                isPresented = false
                            }
                            .swipeActions(edge: .trailing) {
                                Button(role: .destructive) {
                                    Task { await viewModel.deleteConversation(conversation) }
                                } label: {
                                    Label("Delete", systemImage: "trash")
                                }
                            }
                            .swipeActions(edge: .leading) {
                                Button {
                                    Task { await viewModel.togglePin(conversation) }
                                } label: {
                                    Label("Pin", systemImage: "pin")
                                }
                                .tint(.orange)
                            }
                        }
                    }
                }
                
                // Load More
                if viewModel.hasMore {
                    ProgressView()
                        .frame(maxWidth: .infinity)
                        .listRowBackground(Color.clear)
                        .onAppear {
                            Task { await viewModel.loadMore() }
                        }
                }
            }
            .listStyle(.insetGrouped)
            .scrollContentBackground(.hidden)
            .background(Color.black)
            .navigationTitle("Conversations")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Done") {
                        isPresented = false
                    }
                }
            }
            .refreshable {
                await viewModel.loadConversations()
            }
        }
        .task {
            if viewModel.conversations.isEmpty {
                await viewModel.loadConversations()
            }
        }
    }
}

struct ConversationRow: View {
    let conversation: Conversation
    let isSelected: Bool
    
    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 4) {
                HStack {
                    Text(conversation.displayTitle)
                        .font(.system(size: 16, weight: .medium))
                        .foregroundColor(.white)
                        .lineLimit(1)
                    
                    if conversation.isPinned {
                        Image(systemName: "pin.fill")
                            .font(.system(size: 10))
                            .foregroundColor(Colors.margotGreen)
                    }
                }
                
                if let preview = conversation.previewText {
                    Text(preview)
                        .font(.system(size: 14))
                        .foregroundColor(.white.opacity(0.6))
                        .lineLimit(2)
                }
            }
            
            Spacer()
            
            VStack(alignment: .trailing, spacing: 4) {
                Text(conversation.relativeDate)
                    .font(.system(size: 12))
                    .foregroundColor(.white.opacity(0.5))
                
                Text("\(conversation.messageCount) msgs")
                    .font(.system(size: 11))
                    .foregroundColor(.white.opacity(0.4))
            }
        }
        .padding(.vertical, 4)
        .listRowBackground(
            isSelected 
                ? Colors.margotGreen.opacity(0.15)
                : Color.white.opacity(0.05)
        )
    }
}

#Preview {
    let viewModel = ConversationListViewModel()
    
    return ConversationListView(
        viewModel: viewModel,
        selectedConversation: .constant(nil),
        isPresented: .constant(true),
        onNewChat: {}
    )
}
```

### Integration: Update `ChatView.swift`

```swift
struct ChatView: View {
    @Bindable var viewModel: ChatViewModel
    @State private var showConversationList = false
    @State private var conversationListVM = ConversationListViewModel()
    
    var body: some View {
        VStack(spacing: 0) {
            // Header with history button
            HStack {
                Button(action: { showConversationList = true }) {
                    Image(systemName: "list.bullet")
                        .font(.system(size: 20))
                        .foregroundColor(.white)
                }
                
                Spacer()
                
                Text(viewModel.currentConversation?.displayTitle ?? "New Chat")
                    .font(.headline)
                    .foregroundColor(.white)
                
                Spacer()
                
                Button(action: { Task { await startNewChat() } }) {
                    Image(systemName: "square.and.pencil")
                        .font(.system(size: 20))
                        .foregroundColor(.white)
                }
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)
            .background(Color.black)
            
            // Messages
            ScrollView { ... }
            
            // Input
            ChatInput(...)
        }
        .sheet(isPresented: $showConversationList) {
            ConversationListView(
                viewModel: conversationListVM,
                selectedConversation: $viewModel.currentConversation,
                isPresented: $showConversationList,
                onNewChat: { Task { await startNewChat() } }
            )
            .presentationDetents([.large])
            .presentationDragIndicator(.visible)
        }
        .onChange(of: viewModel.currentConversation) { _, newConversation in
            if let conversation = newConversation {
                Task { await viewModel.loadConversation(conversation.id) }
            }
        }
    }
    
    private func startNewChat() async {
        viewModel.currentConversation = nil
        viewModel.messages = []
        // Optionally create on backend immediately
    }
}
```

### Update `ChatViewModel.swift`

```swift
@Observable
@MainActor
class ChatViewModel {
    var messages: [Message] = []
    var currentConversation: Conversation?
    var isLoading = false
    
    private let conversationService = ConversationService()
    
    func loadConversation(_ id: String) async {
        isLoading = true
        
        do {
            let detail = try await conversationService.fetchConversation(id: id)
            currentConversation = detail.conversation
            messages = detail.messages
        } catch {
            // Handle error
        }
        
        isLoading = false
    }
    
    // Ensure conversation exists before sending
    func sendMessage(_ content: String) async {
        // Create conversation if needed
        if currentConversation == nil {
            do {
                currentConversation = try await conversationService.createConversation()
            } catch {
                // Handle error
                return
            }
        }
        
        guard let conversationId = currentConversation?.id else { return }
        
        // ... existing send logic, include conversationId in request
    }
}
```

---

## Files to Create/Modify

| File | Action | Description |
|------|--------|-------------|
| `Models/Conversation.swift` | MODIFY | Add full model with date formatting |
| `Services/ConversationService.swift` | CREATE | API client for conversations |
| `ViewModels/ConversationListViewModel.swift` | CREATE | List state management |
| `Views/ConversationListView.swift` | CREATE | History sheet UI |
| `Views/ChatView.swift` | MODIFY | Add header, sheet trigger |
| `ViewModels/ChatViewModel.swift` | MODIFY | Add conversation loading |

---

## Backend Verification

Ensure these endpoints exist with correct response shapes:

```bash
# Test list endpoint
curl http://100.109.119.79:8000/api/conversations

# Test single conversation
curl http://100.109.119.79:8000/api/conversations/{id}

# Test create
curl -X POST http://100.109.119.79:8000/api/conversations \
  -H "Content-Type: application/json" \
  -d '{}'
```

---

## Testing Checklist

- [ ] Conversation list loads on first open
- [ ] Pull-to-refresh works
- [ ] Tapping conversation switches to it
- [ ] Messages load for selected conversation
- [ ] New chat button creates conversation
- [ ] Swipe to delete works
- [ ] Swipe to pin/unpin works
- [ ] Pinned conversations appear at top
- [ ] Date grouping is correct
- [ ] Pagination loads more conversations
- [ ] Empty state shows when no conversations
- [ ] Title displays in header
- [ ] New messages update conversation in list

---

## Success Criteria

1. Users can access all past conversations
2. Switching conversations loads correct messages
3. New chats work seamlessly
4. Performance: List loads < 500ms

---

## Rollback

```bash
git checkout HEAD~1 -- Margot/Views/ConversationListView.swift Margot/Services/ConversationService.swift
```
