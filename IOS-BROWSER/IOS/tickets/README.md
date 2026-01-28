# Margot iOS App - Implementation Tickets

## Overview
Complete rebuild of the Margot iOS companion app with proper architecture, streaming SSE support, and native SwiftUI design.

**Target Platform:** iOS 17+  
**Tech Stack:** SwiftUI, Swift 6, URLSession, MarkdownUI  
**Backend:** FastAPI at configurable URL (default: `http://100.109.119.79:8000` via Tailscale)  
**Auth:** Tailscale-only trust (no API token required)

---

## Ticket Summary

### Phase 1: Core MVP (~12.5 hours) ✅ IMPLEMENTED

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

### Phase 2: Enhanced Features (~4.5 hours) ✅ IMPLEMENTED

| Ticket | Title | Priority | Effort | Status |
|--------|-------|----------|--------|--------|
| [iOS-009](./iOS-009-attachments.md) | File Attachments & Media Upload | 🟢 Phase 2 | ~3h | ✅ Done |
| [iOS-010](./iOS-010-advanced-settings.md) | Advanced Settings | 🟢 Phase 2 | ~1.5h | ✅ Done |

### Phase 3: Bug Fixes & Parity (~3 hours)

| Ticket | Title | Priority | Effort | Status |
|--------|-------|----------|--------|--------|
| [iOS-011](./iOS-011-file-upload-endpoint-fix.md) | Fix File Upload Endpoint Path | 🔴 P0 Critical | ~5m | ⬜ TODO |
| [iOS-012](./iOS-012-user-id-conversations.md) | Pass User ID to Conversation List | 🟠 P1 High | ~10m | ⬜ TODO |
| [iOS-013](./iOS-013-cancel-upload-handling.md) | Differentiate Cancel vs Error | 🟠 P1 High | ~20m | ⬜ TODO |
| [iOS-014](./iOS-014-video-playback.md) | Implement Video Playback | 🟡 P2 Medium | ~1h | ⬜ TODO |
| [iOS-015](./iOS-015-attachment-guardrails.md) | Add Attachment Guardrails | 🟡 P2 Medium | ~30m | ⬜ TODO |
| [iOS-016](./iOS-016-usage-stats.md) | Capture Usage Stats from SSE | 🟢 P3 Low | ~30m | ⬜ TODO |
| [iOS-017](./iOS-017-ats-configuration.md) | Broaden ATS Exceptions | 🟢 P3 Low | ~15m | ⬜ TODO |

### Phase 4: Future Features

| Ticket | Title | Priority | Effort | Status |
|--------|-------|----------|--------|--------|
| [iOS-018](./iOS-018-conversation-sync-brainstorm.md) | Conversation Sync (Brainstorm) | 🔵 Future | 2-4 weeks | 📋 Planning |

---

## Critical Bugs Found (Code Review)

### 🔴 P0 - File Upload Broken
**iOS-011**: App posts to `/api/files` but backend expects `/api/files/upload`. Every file upload returns 404.

### 🟠 P1 - User Isolation
**iOS-012**: Conversation list always queries "default" user instead of configured `settings.userId`.

### 🟠 P1 - Cancel UX  
**iOS-013**: Cancelling during upload shows "Upload failed" error and error haptics.

---

## Dependency Graph

```
Phase 1 & 2 (Complete)
    │
    └── Phase 3: Bug Fixes
            │
            ├── iOS-011 (Upload Endpoint) ← CRITICAL
            ├── iOS-012 (User ID) ← HIGH
            ├── iOS-013 (Cancel Handling) ← HIGH
            │
            ├── iOS-014 (Video Playback)
            ├── iOS-015 (Attachment Guardrails)
            ├── iOS-016 (Usage Stats)
            └── iOS-017 (ATS Config)
                    │
                    └── Phase 4: Future
                            └── iOS-018 (Conversation Sync)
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
| `/api/files/upload` | POST | Upload file ⚠️ iOS currently uses wrong path |

---

## Implementation Priority

**Do these first (blocking bugs):**
1. iOS-011 - Fix file upload endpoint (5 min)
2. iOS-012 - Pass userId to conversations (10 min)
3. iOS-013 - Cancel handling (20 min)

**Then these (parity with desktop):**
4. iOS-014 - Video playback (1 hour)
5. iOS-015 - Attachment guardrails (30 min)

**Nice to have:**
6. iOS-016 - Usage stats (30 min)
7. iOS-017 - ATS config (15 min)

**Future planning:**
8. iOS-018 - Conversation sync (requires architectural decisions)

---

## Files Structure

```
Margot/
├── MargotApp.swift
├── ContentView.swift
├── Info.plist                    ← ATS exception for Tailscale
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
│   ├── APIClient.swift           ← ⚠️ Fix filesEndpoint
│   ├── SSEClient.swift
│   ├── SSEParser.swift
│   └── ConnectionMonitor.swift
├── ViewModels/
│   ├── ChatViewModel.swift
│   ├── ConversationListViewModel.swift  ← ⚠️ Pass userId
│   ├── AppState.swift
│   └── AppSettings.swift
├── Views/
│   ├── ChatView.swift
│   ├── MessageBubble.swift       ← ⚠️ VideoThumbnail needs tap
│   ├── AttachmentButton.swift    ← ⚠️ Add guardrails
│   ├── ... other views
└── Utilities/
    ├── Constants.swift           ← ⚠️ Add filesUploadEndpoint
    ├── Colors.swift
    └── Haptics.swift
```

---

## Success Criteria

✅ Phase 1 & 2 complete  
⬜ Phase 3 bug fixes complete  
⬜ Parity with desktop app achieved  
⬜ Conversation sync architecture decided
