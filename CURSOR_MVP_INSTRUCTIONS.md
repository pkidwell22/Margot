# CURSOR: Build Margot MVP Frontend

## 🎯 Mission
Build minimal working chat UI that connects to the running backend.

## 📍 Project Setup

### Location
```bash
cd /Users/patrickkidwell/Desktop/Margot
npm create tauri-app@latest margot-ui
```

**Choices:**
- Package manager: `npm`
- UI template: `React`
- TypeScript: `Yes`
- UI library: `None` (will add Tailwind manually)

### Install Dependencies
```bash
cd margot-ui
npm install
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p
```

---

## ✅ MVP Scope (Build ONLY This)

### Features:
1. **Chat window** with message list
2. **Input box** at bottom with send button
3. **SSE streaming** - messages appear word-by-word
4. **Basic styling** - clean, minimal, macOS-feel

### What NOT to Build:
- ❌ Model selector
- ❌ Temperature controls
- ❌ History/persistence
- ❌ Markdown rendering
- ❌ Settings panel
- ❌ Dark mode

**Goal:** Working chat in 2-3 hours. Features come later.

---

## 🔌 Backend API (Already Running)

**Base URL:** `http://127.0.0.1:8000`

**Endpoint:**
```
POST /api/chat/completions
```

**Request:**
```json
{
  "messages": [
    {"role": "user", "content": "Hello"}
  ],
  "stream": true
}
```

**Response (SSE):**
```
data: {"content": "Hi"}
data: {"content": " there"}
data: [DONE]
```

---

## 💻 Implementation Guide

### 1. Project Structure
```
src/
├── App.tsx              ← Main chat interface
├── hooks/
│   └── useChat.ts       ← SSE streaming logic
├── types.ts             ← TypeScript types
└── index.css            ← Tailwind imports
```

### 2. State Management
**Use React hooks** - `useState` and `useCallback`

**Example:** See `FRONTEND_HANDOFF.md` lines 100-180 for complete `useChat` hook

### 3. Types
```typescript
// src/types.ts
export interface Message {
  role: 'user' | 'assistant';
  content: string;
}
```

### 4. Tailwind Config
```js
// tailwind.config.js
export default {
  content: ["./src/**/*.{js,ts,jsx,tsx}"],
  theme: { extend: {} },
  plugins: [],
}
```

```css
/* src/index.css */
@tailwind base;
@tailwind components;
@tailwind utilities;
```

### 5. Tauri Config
```json
// src-tauri/tauri.conf.json
{
  "tauri": {
    "allowlist": {
      "http": {
        "all": true,
        "scope": ["http://127.0.0.1:8000/**"]
      }
    }
  }
}
```

---

## 🎨 UI Requirements

### Layout:
```
┌─────────────────────────────────┐
│         Margot                  │ ← Header (minimal)
├─────────────────────────────────┤
│                                 │
│  User: Hello                    │ ← Right side, blue
│                                 │
│  Assistant: Hi! How can I help? │ ← Left side, gray
│                                 │
│  User: Tell me a joke           │
│                                 │
│  Assistant: Why did the...      │
│                                 │
├─────────────────────────────────┤
│ [Type message...        ] [Send]│ ← Input at bottom
└─────────────────────────────────┘
```

### Styling:
- **Font:** System default (`-apple-system, BlinkMacSystemFont`)
- **User messages:** Right-aligned, blue background (#667eea)
- **Assistant messages:** Left-aligned, gray background (#f3f4f6)
- **Input:** Border, padding, focus state
- **Button:** Blue (#667eea), white text, hover effect

---

## 🧪 Testing

### Start Backend First:
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
source venv/bin/activate
python3 -m uvicorn app.main:app --reload
```

### Then Start Frontend:
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-ui
npm run tauri dev
```

### Test Cases:
1. ✅ Send "Hello" → Response streams word-by-word
2. ✅ Send multiple messages → Context maintained
3. ✅ Input disabled while streaming
4. ✅ Auto-scroll to bottom on new messages

---

## 📚 Reference

**Working example:** `/Users/patrickkidwell/Desktop/Margot/test-ui.html`
- Lines 130-180: SSE streaming implementation
- Lines 180-220: UI update logic

**Copy this JavaScript logic and adapt to React/TypeScript.**

---

## ⏱️ Timeline

- **30 min:** Tauri setup + Tailwind
- **60 min:** Chat UI components
- **60 min:** SSE streaming hook
- **30 min:** Testing & polish

**Total:** ~3 hours to working MVP

---

## 🚨 Common Issues

**CORS Error:**
- Backend already configured for `tauri://localhost`
- Should work out of the box

**SSE Not Working:**
- Check Network tab in dev tools
- Verify `Content-Type: text/event-stream` in response
- Check console for JavaScript errors

**Tauri Can't Reach Backend:**
- Verify backend is running on port 8000
- Check `tauri.conf.json` has http allowlist

---

## ✅ Definition of Done

When you can:
1. Type a message
2. Click send
3. See response stream word-by-word
4. Send another message (with context)

**That's MVP!** Everything else is Phase 2.

---

## 🤝 Need Backend Changes?

Tag Patrick for:
- New API endpoints
- Backend configuration
- MCP server integration
- Database setup

Keep frontend and backend work separate for efficiency.
