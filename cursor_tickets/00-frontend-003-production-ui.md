# 00-frontend-003: Production-Grade Professional UI

**Status**: 🟡 READY TO START  
**Phase**: 00 - Foundation  
**Priority**: P1 - High  
**Estimated Effort**: 1-2 hours  
**Assigned to**: Cursor

---

## 🎯 MISSION

Transform Margot from "working prototype" to "production-quality app" with professional UI/UX that rivals ChatGPT and Claude.

**Current:** Basic functional interface  
**Goal:** Polished, professional, delightful to use

---

## 🎨 DESIGN REQUIREMENTS

### Design Inspiration
**Reference:** ChatGPT, Claude.ai, Arc Browser, Linear
**Style:** Clean, minimal, modern, Apple-quality

**Core principles:**
- Clean typography (SF Pro or Inter)
- Generous whitespace
- Subtle animations
- Glass/blur effects
- Dark mode support
- Responsive layout

---

## 📋 IMPLEMENTATION TASKS

### Task 1: Glass/Blur Window Design (20 min)

**Goal:** Modern, translucent window with blur effect

**Tauri window config:**
```json
// src-tauri/tauri.conf.json
{
  "windows": [{
    "title": "Margot",
    "width": 900,
    "height": 700,
    "minWidth": 600,
    "minHeight": 400,
    "transparent": true,
    "decorations": false,
    "titleBarStyle": "Overlay"
  }]
}
```

**Custom window controls:**
```tsx
// src/components/WindowControls.tsx
import { appWindow } from '@tauri-apps/api/window';

export function WindowControls() {
  return (
    <div className="window-controls" data-tauri-drag-region>
      <div className="traffic-lights">
        <button 
          className="traffic-light close"
          onClick={() => appWindow.close()}
        />
        <button 
          className="traffic-light minimize"
          onClick={() => appWindow.minimize()}
        />
        <button 
          className="traffic-light maximize"
          onClick={() => appWindow.toggleMaximize()}
        />
      </div>
      <div className="window-title" data-tauri-drag-region>
        Margot
      </div>
    </div>
  );
}
```

**Styling:**
```css
.app {
  background: rgba(255, 255, 255, 0.7);
  backdrop-filter: blur(40px) saturate(180%);
  -webkit-backdrop-filter: blur(40px) saturate(180%);
  border-radius: 12px;
  border: 1px solid rgba(255, 255, 255, 0.3);
  box-shadow: 
    0 8px 32px rgba(0, 0, 0, 0.1),
    inset 0 0 0 1px rgba(255, 255, 255, 0.2);
  margin: 8px;
  height: calc(100vh - 16px);
}

.window-controls {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 12px 16px;
  -webkit-app-region: drag;
}

.traffic-lights {
  display: flex;
  gap: 8px;
}

.traffic-light {
  width: 12px;
  height: 12px;
  border-radius: 50%;
  border: none;
  cursor: pointer;
  -webkit-app-region: no-drag;
  transition: all 0.2s;
}

.traffic-light.close {
  background: #FF5F57;
}
.traffic-light.minimize {
  background: #FEBC2E;
}
.traffic-light.maximize {
  background: #28C840;
}

.traffic-light:hover {
  filter: brightness(1.2);
  transform: scale(1.1);
}

.window-title {
  font-weight: 600;
  font-size: 13px;
  color: rgba(0, 0, 0, 0.7);
  flex: 1;
  text-align: center;
  -webkit-app-region: drag;
}
```

---

### Task 2: Professional Chat Interface (30 min)

**Layout:**
```
┌─────────────────────────────────────┐
│  🚦 Margot              [_ □ ×]     │  ← Traffic lights + title
├─────────────────────────────────────┤
│                                     │
│  [Chat Messages]                    │  ← Messages area
│                                     │
│                                     │
├─────────────────────────────────────┤
│  Type a message...         [Send]   │  ← Input area
└─────────────────────────────────────┘
```

**Message bubbles:**
```tsx
// src/components/Message.tsx
interface MessageProps {
  role: 'user' | 'assistant';
  content: string;
  timestamp?: Date;
}

export function Message({ role, content, timestamp }: MessageProps) {
  return (
    <div className={`message ${role}`}>
      <div className="message-avatar">
        {role === 'user' ? '👤' : '🤖'}
      </div>
      <div className="message-content">
        <div className="message-bubble">
          <ReactMarkdown>{content}</ReactMarkdown>
        </div>
        {timestamp && (
          <div className="message-timestamp">
            {timestamp.toLocaleTimeString()}
          </div>
        )}
      </div>
    </div>
  );
}
```

**Styling:**
```css
.chat-container {
  display: flex;
  flex-direction: column;
  height: 100%;
  padding: 0 16px;
}

.messages {
  flex: 1;
  overflow-y: auto;
  padding: 20px 0;
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.message {
  display: flex;
  gap: 12px;
  animation: fadeIn 0.3s ease;
}

.message.user {
  flex-direction: row-reverse;
}

.message-avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 16px;
  background: rgba(255, 255, 255, 0.5);
  backdrop-filter: blur(10px);
  flex-shrink: 0;
}

.message-content {
  max-width: 70%;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.message.user .message-content {
  align-items: flex-end;
}

.message-bubble {
  padding: 12px 16px;
  border-radius: 16px;
  font-size: 15px;
  line-height: 1.5;
  word-wrap: break-word;
}

.message.user .message-bubble {
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  border-bottom-right-radius: 4px;
}

.message.assistant .message-bubble {
  background: rgba(255, 255, 255, 0.8);
  backdrop-filter: blur(10px);
  color: #1a1a1a;
  border: 1px solid rgba(0, 0, 0, 0.05);
  border-bottom-left-radius: 4px;
}

.message-timestamp {
  font-size: 11px;
  color: rgba(0, 0, 0, 0.4);
  padding: 0 8px;
}

@keyframes fadeIn {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
```

---

### Task 3: Modern Input Area (20 min)

**Features:**
- Auto-growing textarea
- Send button with icon
- Keyboard shortcut (Cmd+Enter)
- Loading state
- Character count (optional)

**Component:**
```tsx
// src/components/ChatInput.tsx
export function ChatInput({ onSend, isLoading }: ChatInputProps) {
  const [message, setMessage] = useState('');
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const handleSend = () => {
    if (message.trim() && !isLoading) {
      onSend(message);
      setMessage('');
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      handleSend();
    }
  };

  // Auto-grow textarea
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.style.height = textareaRef.current.scrollHeight + 'px';
    }
  }, [message]);

  return (
    <div className="chat-input-container">
      <div className="input-wrapper">
        <textarea
          ref={textareaRef}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Type a message... (⌘+Enter to send)"
          disabled={isLoading}
          rows={1}
          className="chat-input"
        />
        <button 
          onClick={handleSend}
          disabled={!message.trim() || isLoading}
          className="send-button"
        >
          {isLoading ? (
            <Spinner />
          ) : (
            <SendIcon />
          )}
        </button>
      </div>
    </div>
  );
}
```

**Styling:**
```css
.chat-input-container {
  padding: 16px;
  border-top: 1px solid rgba(0, 0, 0, 0.05);
}

.input-wrapper {
  display: flex;
  align-items: flex-end;
  gap: 12px;
  padding: 12px;
  background: rgba(255, 255, 255, 0.6);
  backdrop-filter: blur(20px);
  border-radius: 16px;
  border: 1px solid rgba(0, 0, 0, 0.05);
  transition: all 0.2s;
}

.input-wrapper:focus-within {
  background: rgba(255, 255, 255, 0.9);
  border-color: #667eea;
  box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
}

.chat-input {
  flex: 1;
  border: none;
  background: transparent;
  font-size: 15px;
  font-family: inherit;
  resize: none;
  outline: none;
  max-height: 200px;
  overflow-y: auto;
  line-height: 1.5;
}

.send-button {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  border: none;
  background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  color: white;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.2s;
  flex-shrink: 0;
}

.send-button:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4);
}

.send-button:active:not(:disabled) {
  transform: translateY(0);
}

.send-button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
```

---

### Task 4: Professional Search Results (20 min)

**Enhanced cards with better styling:**

```css
.search-results-container {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin: 16px 0;
}

.search-result-card {
  background: rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(20px);
  border: 1px solid rgba(0, 0, 0, 0.06);
  border-radius: 12px;
  padding: 16px;
  transition: all 0.2s;
  animation: slideIn 0.3s ease;
}

.search-result-card:hover {
  border-color: #667eea;
  transform: translateY(-2px);
  box-shadow: 
    0 8px 24px rgba(0, 0, 0, 0.08),
    0 0 0 1px rgba(102, 126, 234, 0.1);
}

.search-result-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  font-size: 11px;
  font-weight: 600;
  color: #667eea;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.search-result-title {
  font-size: 16px;
  font-weight: 600;
  color: #1a1a1a;
  margin-bottom: 8px;
  line-height: 1.4;
}

.search-result-url {
  font-size: 13px;
  color: #667eea;
  text-decoration: none;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-bottom: 8px;
  transition: all 0.2s;
}

.search-result-url:hover {
  color: #764ba2;
  gap: 6px;
}

.search-result-snippet {
  font-size: 14px;
  color: #666;
  line-height: 1.6;
}

@keyframes slideIn {
  from {
    opacity: 0;
    transform: translateY(20px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
```

---

### Task 5: Loading States & Animations (15 min)

**Typing indicator:**
```tsx
// src/components/TypingIndicator.tsx
export function TypingIndicator() {
  return (
    <div className="typing-indicator">
      <div className="message assistant">
        <div className="message-avatar">🤖</div>
        <div className="message-bubble typing">
          <span className="dot"></span>
          <span className="dot"></span>
          <span className="dot"></span>
        </div>
      </div>
    </div>
  );
}
```

**Styling:**
```css
.typing-indicator .message-bubble.typing {
  padding: 16px 20px;
  display: flex;
  gap: 4px;
}

.dot {
  width: 8px;
  height: 8px;
  background: rgba(0, 0, 0, 0.3);
  border-radius: 50%;
  animation: typing 1.4s infinite;
}

.dot:nth-child(2) {
  animation-delay: 0.2s;
}

.dot:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes typing {
  0%, 60%, 100% {
    transform: translateY(0);
    opacity: 0.7;
  }
  30% {
    transform: translateY(-10px);
    opacity: 1;
  }
}
```

---

### Task 6: Dark Mode Support (15 min)

**CSS variables approach:**
```css
:root {
  --bg-primary: rgba(255, 255, 255, 0.7);
  --bg-secondary: rgba(255, 255, 255, 0.9);
  --border-color: rgba(0, 0, 0, 0.06);
  --text-primary: #1a1a1a;
  --text-secondary: #666;
  --accent: #667eea;
}

@media (prefers-color-scheme: dark) {
  :root {
    --bg-primary: rgba(30, 30, 30, 0.8);
    --bg-secondary: rgba(40, 40, 40, 0.95);
    --border-color: rgba(255, 255, 255, 0.1);
    --text-primary: #ffffff;
    --text-secondary: #a0a0a0;
    --accent: #8b9dff;
  }
  
  .app {
    background: var(--bg-primary);
    border-color: var(--border-color);
  }
  
  .message.assistant .message-bubble {
    background: var(--bg-secondary);
    color: var(--text-primary);
  }
}
```

---

### Task 7: Keyboard Shortcuts (10 min)

**Shortcuts to add:**
- `Cmd+Enter` - Send message
- `Cmd+K` - Focus input
- `Cmd+L` - Clear conversation
- `Escape` - Cancel message

```tsx
// src/hooks/useKeyboardShortcuts.ts
export function useKeyboardShortcuts({
  onSend,
  onClear,
  onFocusInput,
  onCancel,
}: ShortcutHandlers) {
  useEffect(() => {
    const handleKeyPress = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'k') {
        e.preventDefault();
        onFocusInput();
      }
      
      if ((e.metaKey || e.ctrlKey) && e.key === 'l') {
        e.preventDefault();
        onClear();
      }
      
      if (e.key === 'Escape') {
        onCancel();
      }
    };

    window.addEventListener('keydown', handleKeyPress);
    return () => window.removeEventListener('keydown', handleKeyPress);
  }, [onSend, onClear, onFocusInput, onCancel]);
}
```

---

## 🎨 TYPOGRAPHY

**Font stack:**
```css
body {
  font-family: -apple-system, BlinkMacSystemFont, 'SF Pro Display', 
               'Segoe UI', 'Inter', system-ui, sans-serif;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}
```

**Sizes:**
- Headers: 24px / 600
- Body: 15px / 400
- Small: 13px / 400
- Tiny: 11px / 500

---

## ✅ SUCCESS CRITERIA

**Must Have:**
- [ ] Glass/blur window with traffic lights
- [ ] Professional chat bubbles (user/assistant)
- [ ] Auto-growing input with send button
- [ ] Smooth animations (fade-in, slide-in)
- [ ] Professional search result cards
- [ ] Typing indicator for loading
- [ ] Dark mode support
- [ ] Keyboard shortcuts work
- [ ] Scrolling smooth (no jank)
- [ ] Responsive layout (600px min width)

**Should Have:**
- [ ] Message timestamps
- [ ] Hover effects on interactive elements
- [ ] Focus states for accessibility
- [ ] Error states styled
- [ ] Empty state (no messages yet)

**Nice to Have:**
- [ ] Markdown rendering in messages
- [ ] Code syntax highlighting
- [ ] Copy button for code blocks
- [ ] Export conversation
- [ ] Settings panel

---

## 🧪 TESTING CHECKLIST

- [ ] Window dragging works
- [ ] Traffic lights work (close/minimize/maximize)
- [ ] Input grows with content
- [ ] Cmd+Enter sends message
- [ ] Typing indicator appears during loading
- [ ] Messages animate in smoothly
- [ ] Search results look professional
- [ ] URLs are clickable
- [ ] Dark mode switches correctly
- [ ] Scrolling is smooth
- [ ] Layout doesn't break at different sizes

---

## 📂 FILES TO CREATE/MODIFY

**New files:**
- `src/components/WindowControls.tsx`
- `src/components/Message.tsx`
- `src/components/ChatInput.tsx`
- `src/components/TypingIndicator.tsx`
- `src/components/SearchResult.tsx`
- `src/hooks/useKeyboardShortcuts.ts`
- `src/styles/theme.css`

**Modify:**
- `src/App.tsx` - Main layout
- `src/index.css` - Global styles
- `src-tauri/tauri.conf.json` - Window config

---

## 🚀 TIMELINE

| Task | Time | Priority |
|------|------|----------|
| Glass window | 20 min | P0 |
| Chat interface | 30 min | P0 |
| Input area | 20 min | P0 |
| Search results | 20 min | P0 |
| Loading states | 15 min | P1 |
| Dark mode | 15 min | P1 |
| Keyboard shortcuts | 10 min | P2 |
| **Total** | **2 hours** | |

---

## 💡 DESIGN REFERENCES

**Screenshot goals:**
- ChatGPT-quality message bubbles
- Claude.ai-quality input area
- Arc Browser-quality glass effects
- Linear-quality animations

**Color palette:**
- Primary: #667eea → #764ba2 (gradient)
- Background: rgba(255, 255, 255, 0.7) + blur
- Text: #1a1a1a (light) / #ffffff (dark)
- Borders: rgba(0, 0, 0, 0.06)

---

**END RESULT: Production-quality UI that looks like a $100M app!** 🎨
