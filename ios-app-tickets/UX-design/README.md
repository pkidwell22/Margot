# Margot iOS UX Design Tickets

## Overview

Implementation tickets for achieving feature parity between Margot iOS and Desktop apps.

**Total Effort Estimate**: 35-50 hours

---

## Ticket Index

### Phase 1: Essential UX (P0) - Critical Path
| Ticket | Feature | Effort | Status |
|--------|---------|--------|--------|
| [P0-001](./P0-001-status-indicators.md) | Real-Time Status Indicators | 4-6 hrs | ✅ |
| [P0-002](./P0-002-chat-history.md) | Chat History & Conversations | 8-12 hrs | ✅ |

**Phase 1 Total**: 12-18 hours

### Phase 2: Content Rendering (P1) - High Priority
| Ticket | Feature | Effort | Status |
|--------|---------|--------|--------|
| [P1-001](./P1-001-markdown-rendering.md) | Markdown Rendering | 4-6 hrs | ✅ |
| [P1-002](./P1-002-code-blocks.md) | Code Block Display | 4-6 hrs | ✅ |

**Phase 2 Total**: 8-12 hours

### Phase 3: Media Support (P2) - Medium Priority
| Ticket | Feature | Effort | Status |
|--------|---------|--------|--------|
| [P2-001](./P2-001-image-display.md) | Image Display (Nano Banana) | 3-5 hrs | ✅ |
| [P2-002](./P2-002-tool-visibility.md) | Tool Visibility & Calls | 4-6 hrs | ✅ |

**Phase 3 Total**: 7-11 hours

### Phase 4: Polish (P3) - Nice to Have
| Ticket | Feature | Effort | Status |
|--------|---------|--------|--------|
| [P3-001](./P3-001-video-display.md) | Video Display (Veo) | 4-6 hrs | ✅ |
| [P3-002](./P3-002-conversation-search.md) | Conversation Search | 4-6 hrs | ✅ |

**Phase 4 Total**: 8-12 hours

---

## Dependency Graph

```
P0-001 (Status Indicators)
   │
   └─────────────────────────────────────┐
                                         │
P0-002 (Chat History) ─────────────────► P3-002 (Conversation Search)
                                         
P1-001 (Markdown) ─────────────────────► P1-002 (Code Blocks)
        │                                      │
        └──────────────────────────────────────┤
                                               │
                                         P2-001 (Image Display)
                                               │
                                         P2-002 (Tool Visibility)
                                               │
                                         P3-001 (Video Display)
```

---

## Implementation Order (Recommended)

1. **P0-001** - Status Indicators (standalone, immediate UX win)
2. **P0-002** - Chat History (critical for usability)
3. **P1-001** - Markdown (needed for readable responses)
4. **P1-002** - Code Blocks (depends on markdown parser)
5. **P2-001** - Images (uses markdown integration)
6. **P2-002** - Tool Visibility (uses status indicator patterns)
7. **P3-001** - Video (builds on image patterns)
8. **P3-002** - Search (depends on chat history)

---

## Files Created/Modified Summary

### New Files (Create)
```
Models/
├── WorkflowStatus.swift        (P0-001)
├── StatusEvent.swift           (P0-001)
├── MarkdownSegment.swift       (P1-001)
├── ImageAttachment.swift       (P2-001)
├── VideoAttachment.swift       (P3-001)
├── ToolCall.swift              (P2-002)
└── SearchResult.swift          (P3-002)

Views/
├── StatusIndicatorView.swift   (P0-001)
├── ConversationListView.swift  (P0-002)
├── ConversationRow.swift       (P0-002)
├── MarkdownView.swift          (P1-001)
├── InlineMarkdownText.swift    (P1-001)
├── ListView.swift              (P1-001)
├── CodeBlockView.swift         (P1-002)
├── CopyButton.swift            (P1-002)
├── ChatImageView.swift         (P2-001)
├── FullScreenImageView.swift   (P2-001)
├── ToolCallView.swift          (P2-002)
├── ToolCallsSection.swift      (P2-002)
├── ChatVideoView.swift         (P3-001)
├── VideoPlayerView.swift       (P3-001)
├── ConversationSearchView.swift(P3-002)
└── HighlightedText.swift       (P3-002)

ViewModels/
├── ConversationListViewModel.swift (P0-002)
└── SearchViewModel.swift           (P3-002)

Services/
├── ConversationService.swift   (P0-002)
├── MarkdownParser.swift        (P1-001)
└── SyntaxHighlighter.swift     (P1-002)
```

### Modified Files
```
Models/
├── Message.swift              (P0-002, P2-001, P2-002)
└── Conversation.swift         (P0-002)

Views/
├── ChatView.swift             (P0-001, P0-002)
├── MessageBubble.swift        (P1-001, P2-001, P2-002, P3-001)
└── ConversationListView.swift (P3-002)

ViewModels/
└── ChatViewModel.swift        (P0-001, P0-002, P2-001, P2-002)

Services/
└── SSEParser.swift            (P0-001, P2-002)

Config/
└── Info.plist                 (P2-001, P3-001)
```

---

## Backend Requirements

Some features require backend API support:

| Feature | Endpoint | Notes |
|---------|----------|-------|
| Chat History | `GET /api/conversations` | May already exist |
| Chat History | `GET /api/conversations/{id}` | May already exist |
| Chat History | `POST /api/conversations` | May already exist |
| Chat History | `DELETE /api/conversations/{id}` | May already exist |
| Conversation Search | `GET /api/conversations/search` | **New endpoint needed** |
| Status Events | SSE `event: status` | Verify being sent |
| Tool Events | SSE `event: tool_call/tool_result` | Verify format |

---

## Testing Strategy

Each ticket includes:
- Unit test checklist
- Integration test scenarios  
- Manual test procedures
- Rollback instructions

---

## Status Legend

- 🔲 Not Started
- 🟡 In Progress
- ✅ Complete
- ❌ Blocked

---

## Notes

- All tickets use Swift 6 / iOS 26+ patterns (`@Observable`, `@MainActor`)
- Consistent with existing app architecture
- Dark theme only (matches desktop)
- Brand colors: `#00D26A` (Margot green)
