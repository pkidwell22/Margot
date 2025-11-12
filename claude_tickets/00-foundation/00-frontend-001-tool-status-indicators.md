# Frontend-001: Tool Execution Status Indicators

**Status**: Ready for Implementation  
**Priority**: HIGH (Major UX improvement)  
**Estimated Time**: 45-60 minutes  
**Owner**: Cursor AI (Frontend)

---

## Problem

Users don't see what Margot is doing during tool execution. Multi-step workflows feel "frozen" with no feedback:

```
User: "Research quantum computing and write a report"
  ↓
[Margot appears frozen for 10-15 seconds...]
  ↓
[Suddenly, complete response appears]
```

**What's actually happening** (invisible to user):
1. Searching the web... (5s)
2. Creating directory... (1s)  
3. Writing file... (4s)
4. Responding...

---

## Solution

Display a simple text status line above the chat input showing current tool execution. Clean and minimal - matches the terminal-style aesthetic.

### Visual Design: Simple Text Line

**Current UI** (from screenshot):
- Pure black background (#000000)
- White text directly on black
- No bubbles, cards, or containers
- Terminal-style, minimal aesthetic

**Status Indicator Design**:
```
Searching the web...                          ← Simple text line, muted white
─────────────────────────────────────────────  ← Thin divider line
Ask Margot anything...                        ← Input field
```

**Design Specifications**:

```css
/* Status text line - simple and clean */
position: absolute;
bottom: 72px; /* Above input field */
left: 0;
right: 0;
padding: 8px 24px;
background: transparent; /* No background */
color: rgba(255, 255, 255, 0.5); /* Muted white */
font-size: 13px;
font-weight: 400;
text-align: left;
border-bottom: 1px solid rgba(255, 255, 255, 0.1); /* Subtle divider */
transition: opacity 150ms ease;
```

**No animations**:
- Simple fade in: `opacity: 0 → 1` (150ms)
- Simple fade out: `opacity: 1 → 0` (150ms)
- No pulsing dots, no rings, no movement

---

## Backend Already Sends Status Events

**Backend code** (`/app/routers/chat.py`, line 606-612):

```python
# Send status notification before executing tool
try:
    args_preview = json.loads(arguments_str)
    query_preview = args_preview.get('query', '')
    yield f"data: {json.dumps({'status': 'executing_tool', 'tool': function_name, 'query': query_preview})}\n\n"
except:
    yield f"data: {json.dumps({'status': 'executing_tool', 'tool': function_name})}\n\n"
```

**SSE Event Format**:
```json
{
  "status": "executing_tool",
  "tool": "search_web",
  "query": "quantum computing 2025"
}
```

---

## Frontend Implementation

### Part 1: Add Status State to Chat Component

**File**: `/src/App.tsx`

Add state after existing state declarations (around line 13):

```tsx
const [toolStatus, setToolStatus] = useState<string | null>(null);
```

---

### Part 2: Listen for Status Events in EventSource

**File**: `/src/hooks/useChat.ts` (or wherever EventSource is configured)

Update the EventSource `onmessage` handler:

```tsx
eventSource.onmessage = (event) => {
  try {
    const data = JSON.parse(event.data);
    
    // Handle tool execution status
    if (data.status === 'executing_tool') {
      const message = getToolMessage(data.tool, data.query);
      setToolStatus(message);
      return;
    }
    
    // Handle regular content
    if (data.content) {
      // ... existing content handling ...
      
      // Clear status when content starts streaming
      setToolStatus(null);
    }
    
    // Handle errors
    if (data.error) {
      setToolStatus(null);
      // ... existing error handling ...
    }
    
  } catch (e) {
    console.error('Failed to parse SSE data:', e);
  }
};

// Clear status when streaming stops
eventSource.onerror = () => {
  setToolStatus(null);
  // ... existing error handling ...
};
```

**Alternative**: If `useChat` doesn't expose `setToolStatus`, pass it as a callback:

```tsx
// In App.tsx
const { messages, sendMessage, isStreaming, clearMessages } = useChat({
  onToolStatusChange: setToolStatus
});
```

---

### Part 3: Create Tool Message Mapping Utility

**File**: `/src/utils/toolMessages.ts` (new file)

```tsx
// Tool name to display message mapping
const TOOL_MESSAGES: Record<string, string> = {
  // Web search
  'search_web': 'Searching the web',
  
  // Desktop Commander - Filesystem
  'read_file': 'Reading file',
  'write_file': 'Writing file',
  'create_directory': 'Creating directory',
  'list_directory': 'Listing directory',
  'edit_block': 'Editing file',
  'read_multiple_files': 'Reading files',
  'move_file': 'Moving file',
  
  // Desktop Commander - Process
  'start_process': 'Running command',
  'interact_with_process': 'Executing command',
  'read_process_output': 'Reading output',
  
  // Desktop Commander - Search
  'start_search': 'Searching files',
  'get_more_search_results': 'Fetching results',
  
  // GitHub MCP
  'search_repositories': 'Searching GitHub repositories',
  'search_code': 'Searching GitHub code',
  'search_users': 'Searching GitHub users',
  'search_issues': 'Searching GitHub issues',
  'get_file_contents': 'Fetching file from GitHub',
  'create_repository': 'Creating repository',
  'create_issue': 'Creating issue',
  'create_pull_request': 'Creating pull request',
  'list_pull_requests': 'Listing pull requests',
  'fork_repository': 'Forking repository',
  'create_branch': 'Creating branch',
  'push_files': 'Pushing files to GitHub',
  
  // Fallback
  'default': 'Processing'
};

export function getToolMessage(toolName: string, query?: string): string {
  const baseMessage = TOOL_MESSAGES[toolName] || TOOL_MESSAGES['default'];
  
  // For search operations, optionally append query preview
  const isSearchTool = toolName.includes('search') || toolName === 'search_web';
  
  if (query && isSearchTool) {
    const queryPreview = query.length > 40 ? query.substring(0, 40) + '...' : query;
    return `${baseMessage}: "${queryPreview}"`;
  }
  
  return `${baseMessage}...`;
}
```

---

### Part 4: Render Status Indicator

**File**: `/src/App.tsx`

Add the status line in the input container section (around line 154), positioned above the ChatInput:

```tsx
{/* Input Container */}
<div className="input-container px-6 py-4">
  {/* Tool Status Line */}
  {toolStatus && (
    <div className="tool-status-line">
      {toolStatus}
    </div>
  )}
  
  <ChatInput
    value={inputValue}
    onChange={setInputValue}
    onSubmit={handleSubmit}
    disabled={isStreaming || isSearching}
    placeholder={isSearching ? 'Searching...' : isStreaming ? 'Margot is typing...' : 'Ask Margot anything...'}
    inputRef={inputRef}
  />
</div>
```

**Import the utility at the top**:
```tsx
import { getToolMessage } from './utils/toolMessages';
```

---

### Part 5: Add CSS Styles

**File**: `/src/index.css`

Add at the end of the file:

```css
/* Tool Status Line - Minimal Design */
.tool-status-line {
  position: absolute;
  bottom: 72px;
  left: 0;
  right: 0;
  padding: 8px 24px;
  background: transparent;
  color: rgba(255, 255, 255, 0.5);
  font-size: 13px;
  font-weight: 400;
  text-align: left;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
  animation: simpleFadeIn 150ms ease-out;
  pointer-events: none;
}

@keyframes simpleFadeIn {
  from {
    opacity: 0;
  }
  to {
    opacity: 1;
  }
}

.tool-status-line.fade-out {
  animation: simpleFadeOut 150ms ease-in forwards;
}

@keyframes simpleFadeOut {
  from {
    opacity: 1;
  }
  to {
    opacity: 0;
  }
}
```

---

## Example User Flows

### Single Tool Execution
```
User: "What's the weather in SF?"
  ↓
Searching the web...                    ← Appears above input
  ↓
[Response starts streaming]
  ↓
[Status line fades out]
```

### Multi-Step Workflow
```
User: "Research quantum computing and write a report"
  ↓
Searching the web...
  ↓
Creating directory...
  ↓
Writing file...
  ↓
[Status line fades out]
```

### GitHub with Query Preview
```
User: "Search GitHub for FastAPI examples"
  ↓
Searching GitHub repositories: "FastAPI examples"
  ↓
[Response streams, status fades]
```

---

## Testing Checklist

### Test 1: Web Search
- **Query**: "Who won last night's game?"
- **Expected**: "Searching the web..." appears above input
- **Verify**: Fades in smoothly, disappears when response streams

### Test 2: File Operations
- **Query**: "List files in my Desktop folder"
- **Expected**: "Listing directory..." appears
- **Verify**: Clean fade in/out

### Test 3: Multi-Tool Workflow
- **Query**: "Research AI and save to summary.md"
- **Expected**: Status updates sequentially
- **Verify**: Each status visible for appropriate duration

### Test 4: GitHub Search
- **Query**: "Search GitHub for React hooks"
- **Expected**: "Searching GitHub repositories: 'React hooks'"
- **Verify**: Query preview shows correctly

### Test 5: No Status Flickering
- **Action**: Send multiple queries rapidly
- **Expected**: Status updates cleanly for each
- **Verify**: No overlapping text or glitches

---

## Success Criteria

✅ **Status appears as simple text line above input**  
✅ **Muted white color (50% opacity)**  
✅ **No bubbles, no cards, no containers**  
✅ **No pulsing dots or animations**  
✅ **Simple fade in/out (150ms)**  
✅ **Subtle divider line at bottom**  
✅ **Works for all tool types**  
✅ **Handles multi-step workflows**  
✅ **Query preview for searches (40 char limit)**  
✅ **Clears on error or completion**  
✅ **Matches terminal-style aesthetic**

---

## Implementation Order

**Step 1: Create Utility (10 min)**
- Create `/src/utils/toolMessages.ts`
- Implement tool name mapping
- Add query preview logic

**Step 2: Add State (5 min)**
- Add `toolStatus` state to App.tsx
- Import `getToolMessage`

**Step 3: Update EventSource (15 min)**
- Modify `useChat.ts` to detect status events
- Clear status on content/error

**Step 4: Add CSS (10 min)**
- Add minimal styles to `index.css`
- Simple fade animations only

**Step 5: Render Component (10 min)**
- Add status line to App.tsx
- Position above input

**Step 6: Test (10 min)**
- Verify all tool types
- Check multi-step workflows

**Total: ~60 minutes**

---

## Visual Reference

**Current UI** (from screenshot):
- Pure black background
- White text on black
- No visual containers for messages
- Simple, clean, terminal-style

**Status Line** (matches this aesthetic):
- White text at 50% opacity
- No background
- No borders (except subtle divider below)
- No animations except simple fade

---

## Notes

- Status line is positioned absolutely above input
- Uses minimal CSS - no fancy effects
- Matches terminal-style aesthetic perfectly
- Text fades in/out simply, no movement
- Muted color ensures it doesn't distract
- Divider line provides subtle separation from input
