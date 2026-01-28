# Margot iOS App - Implementation Tickets

## Overview
Complete rebuild of the Margot iOS companion app with proper architecture, streaming SSE support, and native SwiftUI design.

**Target Platform:** iOS 17+  
**Tech Stack:** SwiftUI, Swift 6, URLSession, MarkdownUI  
**Backend:** FastAPI at configurable URL (default: `http://100.109.119.79:8000` via Tailscale)  
**Auth:** Tailscale-only trust (no API token required)

---

## Ticket Summary

### Phase 1: Core MVP ✅ COMPLETE

| Ticket | Title | Priority | Effort | Status |
|--------|-------|----------|--------|--------|
| [iOS-001](./iOS-001-project-setup.md) | Project Setup (+ ATS Exception) | 🔴 Critical | ~1h | ✅ Done |
| [iOS-002](./iOS-002-data-models.md) | Data Models (+ full SSE schema) | 🔴 Critical | ~45m | ✅ Done |
| [iOS-003](./iOS-003-networking-layer.md) | Networking (+ configurable URL, retry) | 🔴 Critical | ~2h | ✅ Done |
| [iOS-004](./iOS-004-chat-viewmodel.md) | Chat ViewModel (dynamic settings) | 🔴 Critical | ~1.5h | ✅ Done |
| [iOS-005](./iOS-005-chat-ui.md) | Chat UI (+ image/video display) | 🟡 High | ~2.5h | ✅ Done |
| [iOS-006](./iOS-006-conversation-sidebar.md) | Conversation Sidebar | 🟡 High | ~1.5h | ✅ Done |
| [iOS-007](./iOS-007-settings-view.md) | Settings (+ Server URL config) | 🟢 Medium | ~1h | ✅ Done |
| [iOS-008](./iOS-008-polish.md) | Polish (+ reconnection feedback) | 🟢 Medium | ~2h | ✅ Done |

### Phase 2: Enhanced Features ✅ COMPLETE

| Ticket | Title | Priority | Effort | Status |
|--------|-------|----------|--------|--------|
| [iOS-009](./iOS-009-attachments.md) | File Attachments & Media Upload | 🟢 Phase 2 | ~3h | ✅ Done |
| [iOS-010](./iOS-010-advanced-settings.md) | Advanced Settings | 🟢 Phase 2 | ~1.5h | ✅ Done |

### Phase 3: Bug Fixes & Parity ✅ COMPLETE

| Ticket | Title | Priority | Effort | Status |
|--------|-------|----------|--------|--------|
| [iOS-011](./iOS-011-file-upload-endpoint-fix.md) | Fix File Upload Endpoint Path | 🔴 P0 Critical | ~5m | ✅ Done |
| [iOS-012](./iOS-012-user-id-conversations.md) | Pass User ID to Conversation List | 🟠 P1 High | ~10m | ✅ Done |
| [iOS-013](./iOS-013-cancel-upload-handling.md) | Differentiate Cancel vs Error | 🟠 P1 High | ~20m | ✅ Done |
| [iOS-014](./iOS-014-video-playback.md) | Implement Video Playback | 🟡 P2 Medium | ~1h | ✅ Done |
| [iOS-015](./iOS-015-attachment-guardrails.md) | Add Attachment Guardrails | 🟡 P2 Medium | ~30m | ✅ Done |
| [iOS-016](./iOS-016-usage-stats.md) | Capture Usage Stats from SSE | 🟢 P3 Low | ~30m | ✅ Done |
| [iOS-017](./iOS-017-ats-configuration.md) | Broaden ATS Exceptions | 🟢 P3 Low | ~15m | ✅ Done |

### Phase 4: Future Features

| Ticket | Title | Priority | Effort | Status |
|--------|-------|----------|--------|--------|
| [iOS-018](./iOS-018-conversation-sync-brainstorm.md) | Conversation Sync (Brainstorm) | 🔵 Future | 2-4 weeks | 📋 Planning |

### Phase 5: Code Quality Improvements (Code Review Findings)

| Ticket | Title | Priority | Effort | Status |
|--------|-------|----------|--------|--------|
| [iOS-019](./iOS-019-attachment-options-sheet-guardrails.md) | AttachmentOptionsSheet Missing Guardrails | 🟠 High | ~30m | ⬜ Open |
| [iOS-020](./iOS-020-sseclient-thread-safety.md) | Fix SSEClient Thread Safety | 🟡 Medium | ~20m | ⬜ Open |
| [iOS-021](./iOS-021-conversation-load-error-feedback.md) | Show Error on Conversation Load Failure | 🟡 Medium | ~15m | ⬜ Open |
| [iOS-022](./iOS-022-refresh-conversations-on-userid-change.md) | Refresh Conversations on User ID Change | 🟢 Low | ~10m | ⬜ Open |
| [iOS-023](./iOS-023-fix-hardcoded-timezone.md) | Fix Hardcoded Timezone in Date Decoder | 🟢 Low | ~5m | ⬜ Open |

---

## Code Review Summary (Jan 28, 2026)

**Overall Assessment:** Production-ready for current use case. Critical features work correctly.

### ✅ Verified Working
- Architecture (MVVM, @Observable, @MainActor)
- Settings binding to ConversationListViewModel
- File upload endpoint and guardrails
- Video playback with base64 support
- Usage stats from SSE .done event
- ATS configuration for Tailscale
- SSE parsing with type inference

### ⚠️ Issues Found
| Issue | Severity | Ticket |
|-------|----------|--------|
| AttachmentOptionsSheet bypasses size limits | High | iOS-019 |
| SSEClient data race on `isActive` | Medium | iOS-020 |
| Silent failure on conversation load | Medium | iOS-021 |
| Conversation list not refreshed on userId change | Low | iOS-022 |
| Hardcoded America/New_York timezone | Low | iOS-023 |

---

## Dependency Graph

```
Phase 1-3 ✅ Complete
    │
    └── Phase 4: Planning
    │       └── iOS-018 (Conversation Sync)
    │
    └── Phase 5: Code Quality
            ├── iOS-019 (AttachmentOptionsSheet Guardrails) ← HIGH
            ├── iOS-020 (SSEClient Thread Safety) ← MEDIUM
            ├── iOS-021 (Conversation Load Error) ← MEDIUM
            ├── iOS-022 (Refresh on userId Change) ← LOW
            └── iOS-023 (Timezone Fix) ← LOW
```

---

## SSE Event Types (Complete Schema)

From backend analysis - all events iOS handles:

| Event Type | Fields | Description |
|------------|--------|-------------|
| `status` | status, detail, timestamp | Status updates (searching, thinking, generating) |
| `content` | content | Streaming text content |
| `search_images` | search_images[] | Web search image results |
| `images` | images[] | Generated images (Nano Banana) |
| `video` | video | Generated video (Veo) |
| `title_update` | conversation_id, title | Auto-generated conversation title |
| `done` | usage | Stream complete (usage stats available) |
| `error` | message/error | Error occurred |
| `keepalive` | - | Connection heartbeat (ignore) |

---

## Backend API Reference

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/api/health` | GET | Connection check |
| `/api/chat/completions` | POST (SSE) | Chat with streaming |
| `/api/conversations` | GET | List conversations |
| `/api/conversations/{id}/messages` | GET | Get conversation messages |
| `/api/files/upload` | POST | Upload file |

---

## Implementation Priority (Next Steps)

**Phase 5 Code Quality (1.5 hours total):**

1. **iOS-019** - AttachmentOptionsSheet guardrails (30 min) ← Prevents oversized uploads
2. **iOS-020** - SSEClient thread safety (20 min) ← Prevents potential crashes
3. **iOS-021** - Conversation load error feedback (15 min) ← Better UX
4. **iOS-022** - Refresh on userId change (10 min) ← Edge case fix
5. **iOS-023** - Timezone fix (5 min) ← Code correctness

**Future Planning:**
- **iOS-018** - Conversation sync (requires architectural decisions)

---

## Files Structure

```
Margot/
├── MargotApp.swift
├── ContentView.swift
├── Info.plist                    ← ATS exceptions configured
├── Models/
│   ├── Message.swift
│   ├── Conversation.swift
│   ├── ChatRequest.swift
│   ├── SSEEvent.swift
│   ├── Attachments.swift
│   ├── FileUpload.swift
│   ├── ToolCall.swift
│   └── StreamingState.swift
├── Services/
│   ├── APIClient.swift           ← ⚠️ Hardcoded timezone (iOS-023)
│   ├── SSEClient.swift           ← ⚠️ Thread safety (iOS-020)
│   ├── SSEParser.swift
│   └── ConnectionMonitor.swift
├── ViewModels/
│   ├── ChatViewModel.swift
│   ├── ConversationListViewModel.swift  ← ⚠️ userId change (iOS-022)
│   ├── AppState.swift
│   └── AppSettings.swift
├── Views/
│   ├── ChatView.swift            ← ⚠️ AttachmentOptionsSheet (iOS-019)
│   ├── MessageBubble.swift
│   ├── AttachmentButton.swift
│   ├── ConversationSidebar.swift ← ⚠️ Load error (iOS-021)
│   └── ... other views
└── Utilities/
    ├── Constants.swift
    ├── Colors.swift
    └── Haptics.swift
```

---

## Success Criteria

✅ Phase 1 & 2 complete  
✅ Phase 3 bug fixes complete  
✅ Parity with desktop app achieved  
⬜ Phase 5 code quality improvements  
⬜ Conversation sync architecture decided
