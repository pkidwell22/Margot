# iOS-030: Desktop Welcome Message Position Bug

**Priority:** Low  
**Effort:** Low (30 minutes)  
**Component:** Desktop `margot-ui` (React) - NOT iOS  
**Created:** 2026-01-28

---

## Problem

On the DESKTOP application, the "Hi! I'm Margot." welcome message appears INSIDE the input field area (right side, alongside the placeholder text) instead of being centered in the main chat area. This is a layout/positioning bug in the React frontend, not the iOS app.

## Current Behavior

```
┌─────────────────────────────────────────────────────────┐
│  ☰                                          ⚙️  📝     │
│                                                         │
│                                                         │
│                                                         │
│                                                         │
│                                                         │
│  [+] [Message Margot...          Hi! I'm Margot.]  [↑] │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

## Expected Behavior

```
┌─────────────────────────────────────────────────────────┐
│  ☰                                          ⚙️  📝     │
│                                                         │
│                                                         │
│                     Hi! I'm Margot.                     │
│                                                         │
│                                                         │
│  [+] [Message Margot...                         ]  [↑] │
│                                                         │
└─────────────────────────────────────────────────────────┘
```

## Technical Approach

### Locate Welcome Message Component

```tsx
// Likely in ChatArea.tsx or similar
// Find where welcome message is rendered

// WRONG - Inside or near input component
<ChatInput>
    {messages.length === 0 && <WelcomeMessage />}
</ChatInput>

// CORRECT - In main chat area, separate from input
<div className="chat-container">
    {messages.length === 0 ? (
        <WelcomeMessage />
    ) : (
        <MessageList messages={messages} />
    )}
    <ChatInput />
</div>
```

### Check CSS Positioning

```css
/* Welcome message should be positioned in chat area */
.welcome-message {
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    /* NOT relative to input */
}

/* Or flexbox centering */
.chat-area {
    display: flex;
    flex-direction: column;
    justify-content: center;
    align-items: center;
    flex: 1;
}

.chat-area.has-messages {
    justify-content: flex-start;
}
```

### Verify Component Hierarchy

```tsx
// App.tsx or ChatView.tsx
<div className="app-container">
    <Sidebar />
    <main className="chat-main">
        <Header />
        
        <div className="chat-content">
            {messages.length === 0 ? (
                <div className="welcome-container">
                    <h2>Hi! I'm Margot.</h2>
                </div>
            ) : (
                <MessageList messages={messages} />
            )}
        </div>
        
        <ChatInput /> {/* Separate from chat-content */}
    </main>
</div>
```

## Acceptance Criteria

- [ ] Welcome message centered vertically in chat area (not in input)
- [ ] Welcome message horizontally centered
- [ ] Input field shows only placeholder text ("Message Margot...")
- [ ] Welcome disappears when conversation has messages
- [ ] No layout shift when first message is sent

## Files to Modify (Desktop React)

- `margot-ui/src/components/ChatArea.tsx` - Or equivalent
- `margot-ui/src/index.css` - Positioning styles

## Testing

1. Open desktop app with no messages (fresh conversation)
2. Verify "Hi! I'm Margot." is centered in main area
3. Verify input shows only placeholder
4. Send a message
5. Verify welcome disappears
6. Start new conversation
7. Verify welcome reappears centered

## Notes

This is a desktop bug, not iOS. Including in iOS tickets folder for completeness since it was discovered during iOS testing session. Could be moved to a desktop-specific ticket location.

The iOS version appears to handle this correctly (welcome centered in chat area).
