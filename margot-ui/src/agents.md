# Frontend Application (`margot-ui/src/`)

> Legacy note: this directory-local context file is retained for compatibility,
> but it is no longer the canonical frontend architecture reference. Some route,
> component, and dev-server details here may be stale. Use
> `documentation/architecture/client-surfaces.md` and
> `documentation/operations/local-dev-runbook.md` for current guidance.

React + TypeScript frontend for Margot AI Assistant.

## Directory Structure

```
src/
├── App.tsx              # Main application component
├── App.css              # Global app styles
├── index.css            # Base styles (75KB)
├── main.tsx             # Entry point
├── types.ts             # TypeScript type definitions
├── components/          # React components
├── hooks/               # Custom React hooks
├── services/            # API services
├── contexts/            # React contexts
├── store/               # State management
├── utils/               # Utility functions
└── assets/              # Static assets
```

## Key Components

### Chat Components

| Component | Description |
|-----------|-------------|
| `ChatInput.tsx` | Main input with slash commands, file upload |
| `ChatMessage.tsx` | Message rendering with markdown, code blocks |
| `MessageContent.tsx` | Content type rendering |
| `ReasoningBlock.tsx` | Extended thinking display |
| `TypingIndicator.tsx` | Loading animation |

### Research Components

| Component | Description |
|-----------|-------------|
| `DeepResearchV2Progress.tsx` | Deep Research V2 dashboard |
| `LightResearchProgress.tsx` | Light Research dashboard |
| `DeepResearchProgress.tsx` | Legacy deep research UI |

### Conversation Components

| Component | Description |
|-----------|-------------|
| `ConversationList.tsx` | Sidebar conversation list |
| `ConversationItem.tsx` | Individual conversation |
| `ConversationMenu.tsx` | Context menu |
| `ChatLibraryHeader.tsx` | Header with new chat button |

### UI Components

| Component | Description |
|-----------|-------------|
| `Sidebar.tsx` | Main navigation sidebar |
| `MargotLogo.tsx` | Animated logo |
| `TTSControls.tsx` | Text-to-speech controls |
| `VoiceInputButton.tsx` | Voice input trigger |
| `Toast.tsx` | Notification toasts |
| `ErrorBoundary.tsx` | Error handling wrapper |

## Key Hooks

### `useChat.ts` (56KB)
Main chat state management:
- Message streaming via SSE
- Tool call handling
- Research mode integration
- File attachment handling
- Slash command processing

### `useDeepResearchV2.ts` (15KB)
Deep Research V2 state:
- Session management
- SSE event handling
- Agent progress tracking
- Report display

### `useLightResearch.ts` (9KB)
Light Research state:
- Session management
- Agent tracking
- Source/fact display

### `useConversations.ts` (6KB)
Conversation CRUD:
- Create/read/update/delete
- Search and filter
- Sync with backend

### `useFileUpload.ts` (5KB)
File attachment handling:
- Upload progress
- File type detection
- Error handling

### `useAudioPlayback.ts` (6KB)
TTS audio playback:
- ElevenLabs integration
- Playback controls
- Queue management

### `useSpeechRecognition.ts` (7KB)
Voice input:
- Web Speech API
- Continuous recognition
- Language detection

## State Management

### Chat State (`useChat`)
```typescript
interface ChatState {
  messages: Message[];
  isLoading: boolean;
  isStreaming: boolean;
  deepResearchV2Progress: DeepResearchV2State;
  lightResearchProgress: LightResearchState;
  attachments: FileAttachment[];
}
```

### Research State
```typescript
interface DeepResearchV2State {
  phase: 'idle' | 'started' | 'qualifying' | 'researching' | 'complete';
  qualifyingQuestions: Question[];
  agents: Record<string, AgentProgress>;
  report: ResearchReport | null;
}
```

## SSE Event Handling

Frontend receives Server-Sent Events for real-time updates:

```typescript
// useChat.ts streaming pattern
const response = await fetch('/api/chat/stream', { method: 'POST', body });
const reader = response.body.getReader();

while (true) {
  const { done, value } = await reader.read();
  if (done) break;

  const event = JSON.parse(new TextDecoder().decode(value));
  handleStreamEvent(event);
}
```

## Styling

- **index.css** - Global styles, CSS variables, themes
- **Component.css** - Component-specific styles
- Apple-inspired glass morphism aesthetic
- Dark mode support

## Running the Frontend

```bash
cd margot-ui
npm install
npm run dev  # Development server on :5173
npm run build  # Production build
```

## Related Files

- `vite.config.ts` - Vite configuration
- `tsconfig.json` - TypeScript configuration
- `package.json` - Dependencies
