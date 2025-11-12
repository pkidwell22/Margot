# Margot Frontend Implementation Guide for Cursor

## 🎯 Project Overview

**Backend Status:** ✅ FULLY WORKING
- FastAPI server running on `http://127.0.0.1:8000`
- OpenRouter integration complete with streaming
- API key configured and tested

**Your Mission:** Build the Tauri + React frontend that connects to this working backend.

---

## 📡 Backend API Reference

### Base URL
```
http://127.0.0.1:8000
```

### Endpoints

#### 1. Health Check
```http
GET /api/health
```

**Response:**
```json
{
  "status": "healthy",
  "service": "margot-api",
  "version": "0.1.0"
}
```

#### 2. Chat Completions (Streaming)
```http
POST /api/chat/completions
```

**Request Body:**
```json
{
  "messages": [
    {"role": "user", "content": "Hello Margot"}
  ],
  "model": "openai/gpt-4o-mini",  // optional, defaults to gpt-4o-mini
  "temperature": 0.7,               // optional
  "max_tokens": 4096,               // optional
  "stream": true                    // always true for now
}
```

**Response Format (SSE):**
```
data: {"content": "Hello"}
data: {"content": "!"}
data: {"content": " How"}
data: {"content": " can"}
data: {"content": " I"}
data: {"content": " help"}
data: {"content": "?"}
data: [DONE]
```

---

## 🚀 Tauri Setup Instructions

### Step 1: Initialize Tauri Project

```bash
cd /Users/patrickkidwell/Desktop/Margot

# Create Tauri + React project
npm create tauri-app@latest margot-ui
# Choose:
# - Package manager: npm
# - UI template: React
# - TypeScript: Yes
# - UI library: None (we'll add Tailwind manually)

cd margot-ui
npm install
```

### Step 2: Install Dependencies

```bash
# Tailwind CSS
npm install -D tailwindcss postcss autoprefixer
npx tailwindcss init -p

# Additional dependencies
npm install axios  # or use fetch API
```

### Step 3: Configure Tailwind

**tailwind.config.js:**
```js
/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {},
  },
  plugins: [],
}
```

**src/index.css:**
```css
@tailwind base;
@tailwind components;
@tailwind utilities;
```

### Step 4: Configure Tauri for API Access

**src-tauri/tauri.conf.json:**

Add to `allowlist`:
```json
{
  "http": {
    "all": true,
    "request": true,
    "scope": ["http://127.0.0.1:8000/**"]
  }
}
```

---

## 💻 Frontend Architecture

### Recommended Structure
```
margot-ui/
├── src/
│   ├── components/
│   │   ├── Chat/
│   │   │   ├── ChatContainer.tsx
│   │   │   ├── ChatMessage.tsx
│   │   │   └── ChatInput.tsx
│   │   └── Layout/
│   │       ├── Sidebar.tsx
│   │       └── Header.tsx
│   ├── services/
│   │   └── api.ts              // API client for backend
│   ├── hooks/
│   │   └── useChat.ts          // Chat state management
│   ├── types/
│   │   └── index.ts            // TypeScript types
│   ├── App.tsx
│   └── main.tsx
└── src-tauri/
    └── (Rust code - mostly auto-generated)
```

---

## 🔌 SSE Streaming Implementation

### Example React Hook

**src/hooks/useChat.ts:**
```typescript
import { useState, useCallback } from 'react';

interface Message {
  role: 'user' | 'assistant';
  content: string;
}

export const useChat = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);

  const sendMessage = useCallback(async (content: string) => {
    // Add user message
    const userMessage: Message = { role: 'user', content };
    setMessages(prev => [...prev, userMessage]);
    
    // Start streaming
    setIsStreaming(true);
    let assistantMessage = '';
    
    try {
      const response = await fetch('http://127.0.0.1:8000/api/chat/completions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          messages: [...messages, userMessage].map(m => ({
            role: m.role,
            content: m.content
          })),
          stream: true
        })
      });

      const reader = response.body?.getReader();
      const decoder = new TextDecoder();

      while (true) {
        const { done, value } = await reader!.read();
        if (done) break;

        const chunk = decoder.decode(value);
        const lines = chunk.split('\n');

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6);
            if (data === '[DONE]') continue;

            try {
              const parsed = JSON.parse(data);
              if (parsed.content) {
                assistantMessage += parsed.content;
                
                // Update assistant message in real-time
                setMessages(prev => {
                  const updated = [...prev];
                  const lastMsg = updated[updated.length - 1];
                  
                  if (lastMsg?.role === 'assistant') {
                    updated[updated.length - 1] = {
                      role: 'assistant',
                      content: assistantMessage
                    };
                  } else {
                    updated.push({
                      role: 'assistant',
                      content: assistantMessage
                    });
                  }
                  
                  return updated;
                });
              }
            } catch (e) {
              console.error('Parse error:', e);
            }
          }
        }
      }
    } catch (error) {
      console.error('Chat error:', error);
    } finally {
      setIsStreaming(false);
    }
  }, [messages]);

  return { messages, sendMessage, isStreaming };
};
```

---

## 🎨 UI Requirements

### Must-Have Features (MVP)
1. **Chat Interface**
   - Message list with user/assistant messages
   - Input box at bottom
   - Send button
   - Auto-scroll to bottom on new messages

2. **Streaming Visualization**
   - Show tokens appearing word-by-word
   - Loading indicator while streaming
   - Disable input while streaming

3. **macOS Native Feel**
   - System font (SF Pro)
   - Native window controls
   - Dark mode support
   - Vibrancy/transparency (optional)

### Nice-to-Have (Phase 2)
- Conversation history
- Model selector dropdown
- Temperature slider
- Clear conversation button
- Markdown rendering for code blocks
- Syntax highlighting

---

## 🧪 Testing Checklist

### Before Starting
- [ ] Verify backend is running: `curl http://127.0.0.1:8000/api/health`
- [ ] Confirm OpenRouter API key is set in backend `.env`

### During Development
- [ ] Test SSE streaming with curl first
- [ ] Verify CORS headers in browser console
- [ ] Check Network tab for API calls
- [ ] Test with multiple messages (conversation context)

### Final Testing
- [ ] Send simple message → Response streams correctly
- [ ] Send multiple messages → Context is maintained
- [ ] Rapid fire messages → No race conditions
- [ ] Network failure → Graceful error handling
- [ ] Window resize → UI adapts properly

---

## 🚨 Common Issues & Solutions

### Issue: CORS Errors
**Solution:** Backend already configured to allow:
- `tauri://localhost`
- `http://localhost:1420`
- `null` (for file:// protocol)

If you see CORS errors, verify you're using one of these origins.

### Issue: SSE Not Streaming
**Solution:** 
1. Check browser console for errors
2. Verify `Content-Type: text/event-stream` in response headers
3. Ensure you're using `fetch` with streaming, not `axios` (axios doesn't handle SSE well)

### Issue: Tauri Can't Access Backend
**Solution:**
Add to `tauri.conf.json`:
```json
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

## 📚 Reference Implementation

See the working test UI at: `/Users/patrickkidwell/Desktop/Margot/test-ui.html`

This HTML file demonstrates:
- ✅ Correct SSE streaming implementation
- ✅ Message parsing
- ✅ UI updates during streaming
- ✅ Conversation history management

You can copy the JavaScript logic and adapt it to React.

---

## 🎯 Development Workflow

1. **Start backend** (in one terminal):
   ```bash
   cd /Users/patrickkidwell/Desktop/Margot/margot-backend
   source venv/bin/activate
   python3 -m uvicorn app.main:app --reload
   ```

2. **Start Tauri dev server** (in another terminal):
   ```bash
   cd /Users/patrickkidwell/Desktop/Margot/margot-ui
   npm run tauri dev
   ```

3. **Develop** → Changes auto-reload

4. **Build** when ready:
   ```bash
   npm run tauri build
   ```

---

## 🤝 Handoff to Claude (Backend Developer)

When you need backend changes:
- New API endpoints
- Model configuration changes
- MCP server integrations
- Database setup
- Memory system implementation

Tag Claude with specific backend tasks and he'll handle them using Desktop Commander.

---

## 🚀 Next Steps

1. Initialize Tauri project with React
2. Set up basic UI layout
3. Implement SSE streaming hook
4. Build chat interface
5. Test end-to-end
6. Add polish (styling, animations)

**Estimated Time:** 2-3 hours for working MVP

Good luck! The backend is rock solid and ready for you. 🎉
