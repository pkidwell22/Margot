# iOS-049: Conversation List Accordion Groups

## Priority: MEDIUM
## Effort: 3-4 hours
## Type: Feature
## Depends On: iOS-048-conversation-pagination

---

## Problem

The iOS conversation list is a flat list with no temporal grouping. As pagination enables access to hundreds of conversations, the list needs organizational structure matching the desktop's accordion groups (Pinned, Last 7 Days, monthly groups).

## Solution

Implement collapsible `Section` groups in SwiftUI's `List`, matching the desktop's accordion behavior from CONVERSATION-ACCORDION-001.

---

## Implementation

### Grouping Logic

Port the `groupConversationsByTime()` logic from the desktop's `monthGrouping.ts` to Swift:

```swift
struct ConversationGroup: Identifiable {
    let id: String          // "pinned", "last7days", "2025-12", etc.
    let label: String       // "Pinned", "Last 7 Days", "December 2025"
    let conversations: [Conversation]
    let isAlwaysExpanded: Bool
    let defaultExpanded: Bool
}

func groupConversations(_ conversations: [Conversation]) -> [ConversationGroup] {
    let pinned = conversations.filter(\.isPinned)
    let unpinned = conversations.filter { !$0.isPinned }
    
    let sevenDaysAgo = Calendar.current.date(byAdding: .day, value: -7, to: Date())!
    let recent = unpinned.filter { ($0.lastMessageAt ?? $0.createdAt) >= sevenDaysAgo }
    let older = unpinned.filter { ($0.lastMessageAt ?? $0.createdAt) < sevenDaysAgo }
    
    var groups: [ConversationGroup] = []
    
    if !pinned.isEmpty {
        groups.append(ConversationGroup(id: "pinned", label: "Pinned", conversations: pinned, isAlwaysExpanded: true, defaultExpanded: true))
    }
    
    groups.append(ConversationGroup(id: "last7days", label: "Last 7 Days", conversations: recent.sorted { ($0.lastMessageAt ?? $0.createdAt) > ($1.lastMessageAt ?? $1.createdAt) }, isAlwaysExpanded: true, defaultExpanded: true))
    
    // Group older by month
    let grouped = Dictionary(grouping: older) { conv -> String in
        let date = conv.lastMessageAt ?? conv.createdAt
        let formatter = DateFormatter()
        formatter.dateFormat = "yyyy-MM"
        return formatter.string(from: date)
    }
    
    for key in grouped.keys.sorted().reversed() {
        let convs = grouped[key]!.sorted { ($0.lastMessageAt ?? $0.createdAt) > ($1.lastMessageAt ?? $1.createdAt) }
        let label = formatMonthLabel(key)
        groups.append(ConversationGroup(id: key, label: label, conversations: convs, isAlwaysExpanded: false, defaultExpanded: false))
    }
    
    return groups
}
```

### SwiftUI Sections

```swift
@State private var expandedSections: Set<String> = ["pinned", "last7days"]

List {
    ForEach(conversationGroups) { group in
        Section(isExpanded: binding(for: group)) {
            ForEach(group.conversations) { conversation in
                ConversationRow(conversation: conversation)
            }
        } header: {
            HStack {
                if group.id == "pinned" { Image(systemName: "pin.fill") }
                Text(group.label)
                Spacer()
                Text("\(group.conversations.count)")
                    .foregroundColor(.secondary)
                    .font(.caption)
            }
        }
    }
}
.listStyle(.sidebar)

func binding(for group: ConversationGroup) -> Binding<Bool> {
    if group.isAlwaysExpanded {
        return .constant(true)
    }
    return Binding(
        get: { expandedSections.contains(group.id) },
        set: { isExpanded in
            if isExpanded {
                expandedSections.insert(group.id)
            } else {
                expandedSections.remove(group.id)
            }
        }
    )
}
```

### State Persistence

Store `expandedSections` in `UserDefaults` (or `@AppStorage`) so collapse/expand state survives app restarts.

---

## Testing Checklist

- [ ] Pinned section always expanded, cannot collapse
- [ ] Last 7 Days always expanded
- [ ] Monthly sections collapsed by default
- [ ] Tap section header to expand/collapse
- [ ] Conversation counts correct in headers
- [ ] Expand/collapse state persists across app launches
- [ ] Pinned conversations don't appear in monthly groups (no duplicates)
- [ ] Works correctly with pagination (new conversations appear in correct groups)
- [ ] Empty months hidden
- [ ] Smooth expand/collapse animation (native SwiftUI)

## Related Tickets

- `CONVERSATION-ACCORDION-001.md` — Desktop equivalent
- `iOS-048-conversation-pagination.md` — Pagination provides the conversation data
