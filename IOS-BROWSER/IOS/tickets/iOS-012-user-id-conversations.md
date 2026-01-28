# iOS-012: Pass User ID to Conversation List API

## Overview
`ConversationListViewModel` calls `listConversations()` without passing `settings.userId`, so it always uses "default" regardless of user settings.

## Priority
🟠 **P1 - HIGH** - Causes data isolation issues with multiple users

## Estimated Effort
10 minutes

## Dependencies
- iOS-007 (Settings View) - Need access to AppSettings

---

## Problem

**Current (Broken):**
```swift
// ConversationListViewModel.swift
func loadConversations() async {
    // ...
    let response = try await apiClient.listConversations(
        page: currentPage,
        limit: pageSize
    )
    // Missing: userId parameter!
}
```

The `APIClient.listConversations()` method has a default `userId: String = "default"`, so it always queries for "default" user's conversations instead of the configured user.

---

## Solution

### 1. Add AppSettings Dependency
```swift
// ConversationListViewModel.swift
@MainActor
@Observable
final class ConversationListViewModel {
    // ... existing properties ...
    
    private weak var settings: AppSettings?  // ADD THIS
    
    init() {
        // existing notification setup
    }
    
    /// Bind settings for user ID (call from app setup)
    func bind(settings: AppSettings) {  // ADD THIS
        self.settings = settings
    }
    
    // ... rest unchanged
}
```

### 2. Pass User ID in API Calls
```swift
func loadConversations() async {
    isLoading = true
    currentPage = 1
    errorMessage = nil

    do {
        let response = try await apiClient.listConversations(
            userId: settings?.userId ?? "default",  // ADD THIS
            page: currentPage,
            limit: pageSize
        )
        // ...
    }
}

private func loadMore() async {
    isLoading = true
    currentPage += 1

    do {
        let response = try await apiClient.listConversations(
            userId: settings?.userId ?? "default",  // ADD THIS
            page: currentPage,
            limit: pageSize
        )
        // ...
    }
}
```

### 3. Wire Up Settings in App
```swift
// ContentView.swift or wherever ConversationListViewModel is created
let conversationListVM = ConversationListViewModel()
conversationListVM.bind(settings: appSettings)
```

---

## Files to Modify
1. `ViewModels/ConversationListViewModel.swift` - Add settings binding and use userId
2. `ContentView.swift` or parent view - Wire up settings to ViewModel

---

## Testing
1. Set a custom userId in Settings (e.g., "patrick")
2. Create some conversations
3. Change userId to something else (e.g., "test")
4. Verify sidebar shows different (or empty) conversation list
5. Change back to "patrick" - original conversations reappear

---

## Acceptance Criteria
- [ ] ConversationListViewModel has access to AppSettings
- [ ] API calls include correct userId from settings
- [ ] Different users see different conversation lists
