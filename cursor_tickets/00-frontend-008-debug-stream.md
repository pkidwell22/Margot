# Frontend Ticket 008: Add Stream Debugging Logs

**Status:** DEBUG  
**Time Estimate:** 5 minutes  
**Priority:** CRITICAL  
**Tool:** Cursor

---

## 🐛 PROBLEM

Frontend still hanging on "Searching..." after tool calls execute successfully.

Backend logs show stream starts but closes with `GeneratorExit()` - meaning frontend closes the connection before reading all data.

---

## 🔧 ADD DETAILED LOGGING

### Find the stream handling code

Look for where chat completions are streamed. Likely in:
- `src/hooks/useChat.ts`
- `src/services/chat.ts`
- Component handling API calls

### Add console.log statements

Add these logs to identify EXACTLY where the stream breaks:

```typescript
const streamChatCompletion = async (userMessage: string) => {
  console.log('🚀 Starting stream for message:', userMessage);
  
  setIsLoading(true);
  
  try {
    console.log('📡 Sending request to /api/chat/completions');
    
    const response = await fetch('http://localhost:8000/api/chat/completions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        messages: conversationHistory,
        stream: true
      })
    });
    
    console.log('✅ Got response:', response.status, response.statusText);
    
    if (!response.ok) {
      console.error('❌ Response not OK:', response.status);
      throw new Error(`HTTP ${response.status}`);
    }
    
    if (!response.body) {
      console.error('❌ No response body');
      throw new Error('No response body');
    }
    
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    
    console.log('📖 Starting to read stream...');
    
    let chunkCount = 0;
    let messageStarted = false;
    
    try {
      while (true) {
        console.log(`📦 Reading chunk ${chunkCount}...`);
        
        const { done, value } = await reader.read();
        
        if (done) {
          console.log('✅ Stream complete (done=true)');
          break;
        }
        
        chunkCount++;
        const chunk = decoder.decode(value, { stream: true });
        
        console.log(`📦 Chunk ${chunkCount}:`, chunk.substring(0, 100) + '...');
        
        const lines = chunk.split('\n');
        
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6).trim();
            
            if (data === '[DONE]') {
              console.log('✅ Received [DONE] marker');
              break;
            }
            
            if (data) {
              try {
                const parsed = JSON.parse(data);
                console.log('📝 Parsed data:', {
                  hasContent: !!parsed.choices?.[0]?.delta?.content,
                  hasToolCall: !!parsed.choices?.[0]?.delta?.tool_calls,
                  finishReason: parsed.choices?.[0]?.finish_reason
                });
                
                const content = parsed.choices?.[0]?.delta?.content;
                
                if (content) {
                  if (!messageStarted) {
                    console.log('✨ First content received, creating assistant message');
                    messageStarted = true;
                  }
                  
                  // Update message
                  setMessages(prev => {
                    const updated = [...prev];
                    const lastMsg = updated[updated.length - 1];
                    
                    if (lastMsg && lastMsg.role === 'assistant') {
                      console.log('➕ Appending to existing message');
                      lastMsg.content += content;
                    } else {
                      console.log('✨ Creating new assistant message');
                      updated.push({
                        role: 'assistant',
                        content: content
                      });
                    }
                    
                    return updated;
                  });
                }
                
                // Log tool calls but don't display them
                const toolCall = parsed.choices?.[0]?.delta?.tool_calls;
                if (toolCall) {
                  console.log('🔧 Tool call detected:', toolCall);
                }
                
              } catch (e) {
                console.error('❌ Parse error:', e, 'for data:', data);
              }
            }
          }
        }
      }
      
      console.log(`✅ Stream reading complete. Total chunks: ${chunkCount}`);
      
    } catch (streamError) {
      console.error('❌ Error during stream reading:', streamError);
      throw streamError;
    } finally {
      console.log('🔒 Releasing reader lock');
      reader.releaseLock();
    }
    
  } catch (error) {
    console.error('❌ Stream error:', error);
    throw error;
  } finally {
    console.log('🏁 Clearing loading state');
    setIsLoading(false);
  }
};
```

---

## 🧪 TEST WITH LOGGING

After adding logs, test this query:
```
"Look at /Users/patrickkidwell/Desktop/Margot/margot-backend"
```

**Expected console output:**
```
🚀 Starting stream for message: Look at...
📡 Sending request to /api/chat/completions
✅ Got response: 200 OK
📖 Starting to read stream...
📦 Reading chunk 0...
📦 Chunk 0: data: {...
📝 Parsed data: { hasContent: false, hasToolCall: true, ... }
🔧 Tool call detected: [...]
📦 Reading chunk 1...
...
✨ First content received, creating assistant message
➕ Appending to existing message
➕ Appending to existing message
✅ Received [DONE] marker
✅ Stream complete (done=true)
✅ Stream reading complete. Total chunks: 15
🔒 Releasing reader lock
🏁 Clearing loading state
```

**If stream breaks, you'll see WHERE:**
```
🚀 Starting stream for message: Look at...
📡 Sending request to /api/chat/completions
✅ Got response: 200 OK
📖 Starting to read stream...
📦 Reading chunk 0...
❌ Error during stream reading: [error details]
```

---

## 🎯 COMMON ISSUES TO LOOK FOR

### Issue 1: Stream closes before while loop
```
📖 Starting to read stream...
🔒 Releasing reader lock  ← Closes immediately!
```
**Fix:** Check if there's an early return or error before the while loop

### Issue 2: Never enters while loop
```
📖 Starting to read stream...
🏁 Clearing loading state  ← Skips reading!
```
**Fix:** Check if while loop condition is correct

### Issue 3: Reads one chunk then stops
```
📦 Reading chunk 0...
📦 Chunk 0: data: {...
🔒 Releasing reader lock  ← Stops after 1 chunk!
```
**Fix:** Check for break statements inside loop

### Issue 4: Doesn't handle tool calls
```
🔧 Tool call detected: [...]
🔒 Releasing reader lock  ← Exits when tool call seen!
```
**Fix:** Keep reading after tool calls

---

## 📊 SHARE LOGS

After running with logging, share the console output here so we can identify the exact break point.

**Open browser console:**
1. Right-click in Margot → Inspect
2. Go to Console tab  
3. Send message
4. Copy all console logs

---

## ⏱️ TIME: 5 minutes

Just add the console.log statements throughout the stream handling code.

---

## ✅ SUCCESS

When working correctly, you should see:
- Stream starts
- Multiple chunks received
- Content accumulates
- [DONE] received
- Loading clears
- Message appears in UI
