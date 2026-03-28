# Client Surfaces

## Purpose

This document maps the active desktop/web and iOS product surfaces and highlights where they share backend contracts versus where they still diverge in implementation.

## Desktop / Web

### App Shell

- root app: `margot-ui/src/App.tsx`
- navigation: `margot-ui/src/components/Sidebar.tsx`
- primary sections: chat, code, scheduled tasks, configuration

### Chat Flow

- state and SSE orchestration: `margot-ui/src/hooks/useChat.ts`
- stream transport/parser:
  - `margot-ui/src/utils/chatStreamTransport.ts`
  - `margot-ui/src/utils/chatEventParser.ts`
- main UI:
  - `margot-ui/src/components/ChatInput.tsx`
  - `margot-ui/src/components/AssistantTurnView.tsx`
  - `margot-ui/src/components/ChatMessage.tsx`

### Trace UI

- trace state: `margot-ui/src/hooks/useTrace.ts`
- trace models: `margot-ui/src/types/trace.ts`
- trace rendering:
  - `margot-ui/src/components/trace/TraceStep.tsx`
  - `margot-ui/src/components/trace/ToolCallCard.tsx`
  - `margot-ui/src/components/trace/ReasoningBlock.tsx`
  - `margot-ui/src/components/trace/trace.css`

### Conversations

- store: `margot-ui/src/store/conversationStore.ts`
- API: `margot-ui/src/services/conversationsApi.ts`
- UI:
  - `margot-ui/src/components/ConversationList.tsx`
  - `margot-ui/src/components/ConversationItem.tsx`

### Scheduled Tasks

- UI: `margot-ui/src/components/ScheduledTasksPage.tsx`
- API: `margot-ui/src/services/scheduledTasksApi.ts`

### Settings / Model Surfaces

- model picker: `margot-ui/src/components/ModelPicker.tsx`
- reasoning picker: `margot-ui/src/components/ThinkingLevelPicker.tsx`
- web provider picker: `margot-ui/src/components/WebProviderPicker.tsx`
- persisted model settings: `margot-ui/src/services/modelSettings.ts`

### Active Implementation Notes

- desktop/web is the most advanced client for parts-first trace rendering
- skill-first slash UX is active and central to composition flow
- Tauri integration affects some configuration/window behavior

### Important Seam

- live rendering uses parts-first trace state (via partsBuilder)
- persisted conversations use `metadata.parts` directly (via turnAdapter + deserializePersistedParts)
- iOS persisted rendering now prefers `metadata.parts` and falls back to `metadata.trace` for historical messages

Loaded conversations may not preserve full live interleaving exactly the way streaming sessions do.

## iOS

### App Shell

- entry/shell:
  - `IOS-APP/Margot/ContentView.swift`
  - `IOS-APP/Margot/Views/SidebarContainer.swift`
  - `IOS-APP/Margot/Views/ConversationSidebar.swift`

### Chat Flow

- chat screen: `IOS-APP/Margot/Views/ChatView.swift`
- input: `IOS-APP/Margot/Views/ChatInputBar.swift`
- bubble rendering: `IOS-APP/Margot/Views/MessageBubble.swift`
- state/networking:
  - `IOS-APP/Margot/ViewModels/ChatViewModel.swift`
  - `IOS-APP/Margot/Services/APIClient.swift`
  - `IOS-APP/Margot/Services/SSEClient.swift`

### Trace UI

- models: `IOS-APP/Margot/Models/TraceModels.swift`
- streaming state: `IOS-APP/Margot/Models/StreamingState.swift`
- UI: `IOS-APP/Margot/Views/ToolTraceFeed.swift`

### Conversations

- view model: `IOS-APP/Margot/ViewModels/ConversationListViewModel.swift`
- model: `IOS-APP/Margot/Models/Conversation.swift`
- sidebar/history UI: `IOS-APP/Margot/Views/ConversationSidebar.swift`

### Scheduled Tasks

- UI: `IOS-APP/Margot/Views/ScheduledTasksView.swift`
- API access still flows through `IOS-APP/Margot/Services/APIClient.swift`

### Settings / Model Surfaces

- settings UI:
  - `IOS-APP/Margot/Views/SettingsView.swift`
  - `IOS-APP/Margot/Views/AdvancedSettingsView.swift`
- persisted app settings: `IOS-APP/Margot/ViewModels/AppSettings.swift`
- model catalog services:
  - `IOS-APP/Margot/Services/ModelCatalogService.swift`
  - `IOS-APP/Margot/Services/ModelCatalogClient.swift`

## Cross-Client Reality

- both clients depend on the same backend chat, conversations, tasks, skills, and model-catalog APIs
- desktop/web trace rendering is further along than iOS in parts-first architecture
- iOS still maintains its own native trace accumulation/render path rather than sharing a unified render contract with web

## Canonical Backend Coupling

- chat: `margot-backend/app/routers/chat.py`
- conversations: `margot-backend/app/routers/conversations.py`
- tasks: `margot-backend/app/routers/scheduled_tasks.py`
- skills: `margot-backend/app/routers/skills.py`
- coordinator models: `margot-backend/app/routers/models.py`

## Active vs Compatibility

### Active

- desktop/web parts-first trace UI
- iOS native trace feed UI
- skill-first chat composition
- scheduled tasks on both clients

### Compatibility / Transitional

- historical conversation messages may still rely on `metadata.trace` fallback when `metadata.parts` is absent
- older research UI components kept around for compatibility rather than as the preferred surface
