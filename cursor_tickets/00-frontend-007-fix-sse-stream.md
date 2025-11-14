# Frontend Ticket 007: Fix SSE Stream Consumption After Tool Calls

**Status:** CRITICAL BUG  
**Time Estimate:** 10-15 minutes  
**Priority:** HIGHEST  
**Tool:** Cursor

---

## 🐛 BUG IDENTIFIED

**Problem:** Frontend shows "Searching..." forever after Desktop Commander (or any tool) completes.

**Backend logs show:**
```
✅ Tool call executes successfully (list_directory works!)
✅ Backend gets response from OpenRouter
❌ Frontend never receives/displays the response
```

**Root cause:** SSE stream handling is broken after tool call responses.

---

## 🔍 DIAGNOSIS

From server logs:
```
receive_response_body.failed exception=GeneratorExit()
```

This means the streaming response generator exited prematurely. The frontend likely:
1. Isn't properly consuming the SSE stream
2. Closes connection before reading all data
3. Has incorrect stream parsing logic

---

## 🔧 THE FIX

### Find the chat/streaming code

Look for where chat completions are handled. Likely in:
- `src/hooks/useChat.ts`
- `src/services/chat.ts` 
- Component that calls the API

### Issue 1: Loading State Management

**Problem:** "Searching..." never clears

**Fix:** Ensure loading state is set to false when stream completes:

```typescript
// BAD - Loading never clears
setIsLoading(true);
await streamResponse();
// Loading stays true forever!

// GOOD - Clear loading when done
setIsLoading(true);
try {
  await streamResponse();
} finally {
  setIsLoading(false); // Always clear
}
```

### Issue 2: SSE Stream Not Being Read

**Problem:** Connection closes before reading all chunks

**Fix:** Ensure you read the ENTIRE stream:

```typescript
const response = await fetch('/api/chat/completions', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ messages, stream: true })
});

if (!response.ok) {
  throw new Error(`HTTP ${response.status}`);
}

// CRITICAL: Must read the entire body
const reader = response.body!.getReader();
const decoder = new TextDecoder();

try {
  while (true) {
    const { done, value } = await reader.read();
    
    if (done) {
      console.log('Stream complete');
      break;
    }
    
    const chunk = decoder.decode(value, { stream: true });
    const lines = chunk.split('\n');
    
    for (const line of lines) {
      if (line.startsWith('data: ')) {
        const data = line.slice(6).trim();
        
        if (data === '[DONE]') {
          console.log('Received [DONE]');
          break;
        }
        
        if (data) {
          try {
            const parsed = JSON.parse(data);
            const content = parsed.choices?.[0]?.delta?.content;
            
            if (content) {
              // Append to current message
              setMessages(prev => {
                const updated = [...prev];
                const lastMsg = updated[updated.length - 1];
                
                if (lastMsg && lastMsg.role === 'assistant') {
                  lastMsg.content += content;
                } else {
                  // Create new assistant message
                  updated.push({
                    role: 'assistant',
                    content: content
                  });
                }
                
                return updated;
              });
            }
            
            // Check for tool calls
            const toolCall = parsed.choices?.[0]?.delta?.tool_calls?.[0];
            if (toolCall) {
              console.log('Tool call detected:', toolCall);
              // Tool calls are handled server-side, keep streaming
            }
            
          } catch (e) {
            console.error('Parse error:', e, 'for line:', data);
          }
        }
      }
    }
  }
} finally {
  reader.releaseLock();
  setIsLoading(false); // Clear loading state
}
```

### Issue 3: "Searching..." Indicator

**Problem:** Shows "Searching..." even when doing local file operations

**Fix:** Update loading message based on action:

```typescript
const [loadingMessage, setLoadingMessage] = useState<string>('');

// When sending message
const sendMessage = async (content: string) => {
  // Detect what type of operation
  const hasFilePath = /\/Users\/|~\/|C:\\/.test(content);
  const hasFileWords = /my (files|code|project|backend|frontend)/i.test(content);
  
  if (hasFilePath || hasFileWords) {
    setLoadingMessage('Accessing files...');
  } else if (/latest|recent|2024|2025|price|news/i.test(content)) {
    setLoadingMessage('Searching web...');
  } else {
    setLoadingMessage('Thinking...');
  }
  
  setIsLoading(true);
  
  try {
    await streamChatCompletion(content);
  } finally {
    setIsLoading(false);
    setLoadingMessage('');
  }
};
```

### Issue 4: Tool Call Handling in Stream

**Problem:** Stream parser doesn't handle tool calls properly

**Fix:** When backend executes tools, it:
1. Sends tool call to model
2. Gets tool response
3. Sends another completion request WITH tool results
4. Streams final answer

Your stream handler needs to handle this flow:

```typescript
// Don't show user-facing "tool call" messages
// Just keep the loading indicator active until final answer streams

const handleStreamChunk = (parsed: any) => {
  // Check if this is a tool call (model requesting to use tool)
  const toolCalls = parsed.choices?.[0]?.delta?.tool_calls;
  if (toolCalls) {
    console.log('Model requested tool:', toolCalls);
    // Keep loading, don't create message
    return;
  }
  
  // Check for content (the actual response)
  const content = parsed.choices?.[0]?.delta?.content;
  if (content) {
    // This is the real answer - add to messages
    appendToMessage(content);
  }
};
```

---

## 🧪 TESTING

After fix, test these:

**Test 1: File operation**
```
"Look at /Users/patrickkidwell/Desktop/Margot/margot-backend"
```
Expected:
1. Shows "Accessing files..." (not "Searching...")
2. Desktop Commander executes
3. Response streams in
4. Loading clears when done

**Test 2: Web search**
```
"What's the latest Bitcoin price?"
```
Expected:
1. Shows "Searching web..."
2. Firecrawl executes
3. Response streams in
4. Loading clears

**Test 3: Combined**
```
"Search for FastAPI docs, then list my backend files"
```
Expected:
1. Shows appropriate loading messages
2. Both tools execute
3. Full response streams in
4. Loading clears

---

## 🎯 KEY POINTS

1. **MUST read entire SSE stream** - Don't close connection early
2. **MUST clear loading state** - Use try/finally
3. **MUST handle tool calls transparently** - Don't show them to user
4. **MUST parse all chunk types** - Content, tool calls, finish reasons

---

## 📝 FILES TO CHECK

- `src/hooks/useChat.ts` (most likely location)
- `src/services/api.ts` (if API abstraction exists)
- Any component handling streaming

**Look for:**
- `fetch('/api/chat/completions')`
- SSE/EventSource handling
- `setIsLoading` calls
- Message state updates

---

## ⏱️ TIME ESTIMATE

- Find streaming code: 2 min
- Fix stream consumption: 5 min
- Add proper loading states: 3 min
- Test all scenarios: 5 min
- **Total: ~15 minutes**

---

## 💡 DEBUG TIPS

Add console logs:
```typescript
console.log('Starting stream...');
console.log('Received chunk:', chunk);
console.log('Parsed delta:', parsed.choices?.[0]?.delta);
console.log('Stream done, clearing loading');
```

This will help identify exactly where the stream stops being consumed.

---

## ✅ SUCCESS CRITERIA

After fix:
- [ ] "Searching..." clears when response arrives
- [ ] Assistant response appears in chat
- [ ] File operations work (Desktop Commander)
- [ ] Web searches work (Firecrawl)
- [ ] Combined operations work
- [ ] Loading states are accurate
- [ ] No hanging streams
- [ ] Console shows no errors
