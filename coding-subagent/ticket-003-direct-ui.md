# Ticket 003: Direct User Interface for Coding Subagent

**Status**: 🟡 Not Started  
**Priority**: P1 - High  
**Effort**: 2-3 days  
**Dependencies**: Ticket 002 (Subagent Core)  
**Updated**: 2025-11-23

---

## Objective

Create a direct chat interface that allows users to interact with the Coding Subagent independently from the main Coordinator, enabling focused coding sessions with persistent conversation history and specialized tools.

---

## Business Value

- **Focused Coding Sessions**: Direct access to coding expert without coordinator overhead
- **Faster Iterations**: Skip coordinator routing for pure coding tasks
- **Learning Tool**: See MiniMax-M2's reasoning process explicitly
- **Experimentation**: Test patterns and get immediate feedback
- **Context Preservation**: Maintain long coding sessions with full context

---

## Technical Specifications

### Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   Margot Frontend                            │
│                                                              │
│  Chat Interface with Mode Toggle:                           │
│  • Main Chat (Grok 4.1 Fast - General)                      │
│  • Coding Mode (MiniMax-M2 - Coding Subagent) ← NEW         │
└──────────────────┬──────────────────────────────────────────┘
                   │
       ┌───────────┼───────────────────────────────────┐
       │           │                                   │
┌──────▼─────┐ ┌───▼────────────┐ ┌────────────────────▼─────┐
│  Grok Chat │ │ Coding Subagent│ │  Shared Services         │
│  Endpoint  │ │ Chat Endpoint  │ │                          │
│            │ │                │ │  • Memory System         │
│  /api/chat │ │ /api/coding-   │ │  • RAG System            │
│            │ │  chat          │ │  • Tool Services         │
└────────────┘ └────────────────┘ └──────────────────────────┘
```

### Database Schema Addition

```sql
-- Add conversation_type column to conversations table
ALTER TABLE conversations 
ADD COLUMN conversation_type VARCHAR(50) DEFAULT 'main';

-- Index for filtering by type
CREATE INDEX idx_conversations_type 
ON conversations(user_id, conversation_type, last_message_at DESC);

-- Values: 'main' (Grok), 'coding' (MiniMax-M2)
```

---

## Implementation Steps

### Phase 1: Database Migration

**File**: `alembic/versions/007_add_conversation_type.py`

```python
"""add conversation_type to conversations

Revision ID: 007
Revises: 006
Create Date: 2025-11-23
"""
from alembic import op
import sqlalchemy as sa

def upgrade():
    # Add conversation_type column
    op.add_column(
        'conversations',
        sa.Column(
            'conversation_type',
            sa.String(50),
            nullable=False,
            server_default='main'
        )
    )
    
    # Create index for filtering
    op.create_index(
        'idx_conversations_type',
        'conversations',
        ['user_id', 'conversation_type', sa.text('last_message_at DESC')]
    )

def downgrade():
    op.drop_index('idx_conversations_type', 'conversations')
    op.drop_column('conversations', 'conversation_type')
```

**Run Migration**:
```bash
alembic upgrade head
```

### Phase 2: Enhanced Models

**File**: `app/models/conversation.py` (update)

```python
from enum import Enum

class ConversationType(str, Enum):
    MAIN = "main"  # Grok coordinator
    CODING = "coding"  # MiniMax-M2 coding subagent

class ConversationCreate(BaseModel):
    user_id: str
    title: Optional[str] = None
    conversation_type: ConversationType = ConversationType.MAIN

class ConversationResponse(BaseModel):
    # ... existing fields ...
    conversation_type: ConversationType
```

**File**: `app/models/chat.py` (update)

```python
class ChatRequest(BaseModel):
    message: str
    user_id: str
    conversation_id: Optional[str] = None
    conversation_type: ConversationType = ConversationType.MAIN  # NEW
    enable_memory: bool = True
    
    # Coding-specific options
    include_tests: bool = True
    target_language: Optional[str] = None
    target_framework: Optional[str] = None
```

### Phase 3: Coding Chat Service

**File**: `app/services/coding_chat_service.py`

```python
import asyncpg
from typing import AsyncIterator, Optional
import json
import logging
from uuid import UUID

from app.services.coding_agent import CodingAgent
from app.services.memory.memory_manager import MemoryManager
from app.models.chat import ChatRequest
from app.models.coding_task import ReasoningDetail

logger = logging.getLogger(__name__)

class CodingChatService:
    """
    Chat service for direct Coding Subagent interaction.
    
    Differences from main chat:
    - Uses MiniMax-M2 instead of Grok
    - Focused on coding tasks
    - Streams reasoning blocks
    - Maintains coding context
    - Access to coding-specific tools
    """
    
    def __init__(self):
        self.coding_agent = CodingAgent()
        self.memory_manager = MemoryManager()
    
    async def stream_response(
        self,
        db: asyncpg.Connection,
        request: ChatRequest
    ) -> AsyncIterator[str]:
        """
        Stream coding subagent response with reasoning.
        
        SSE Events:
        - status: Agent status updates
        - reasoning: Thinking process (visible)
        - content: Code/text response
        - tool_call: Tool execution
        - tool_result: Tool output
        - done: Completion metadata
        
        Args:
            db: Database connection
            request: Chat request
        
        Yields:
            SSE-formatted strings
        """
        try:
            # Load or create conversation
            if request.conversation_id:
                conversation_id = UUID(request.conversation_id)
            else:
                conversation_id = await self.memory_manager.create_conversation(
                    db=db,
                    user_id=request.user_id,
                    title=f"Coding: {request.message[:50]}...",
                    conversation_type="coding"
                )
            
            yield self._emit_status("analyzing", "Understanding your coding task...")
            
            # Add user message
            await self.memory_manager.add_message(
                db=db,
                conversation_id=conversation_id,
                role="user",
                content=request.message
            )
            
            # Get recent conversation history
            messages = await self.memory_manager.get_recent_messages(
                db=db,
                conversation_id=conversation_id,
                limit=20
            )
            
            # Get memory context (semantic + procedural practices)
            if request.enable_memory:
                memory_context = await self.memory_manager.get_context(
                    db=db,
                    user_id=request.user_id,
                    query=request.message,
                    conversation_id=conversation_id
                )
                
                # Inject coding-relevant memories
                system_context = self._format_memory_context(memory_context)
            else:
                system_context = ""
            
            # Build conversation with system prompt
            conversation = self._build_conversation(
                messages=messages,
                system_context=system_context,
                current_query=request.message
            )
            
            yield self._emit_status("thinking", "Planning approach...")
            
            # Stream from MiniMax-M2
            full_response = ""
            reasoning_blocks = []
            tool_calls_made = []
            
            async for chunk in self.coding_agent.llm_service.stream_completion_with_tools(
                messages=conversation,
                model=self.coding_agent.model,
                temperature=self.coding_agent.temperature,
                tools=self.coding_agent.tools,
                reasoning={"enabled": True}
            ):
                # Handle different chunk types
                if chunk.get("type") == "reasoning":
                    # Stream reasoning/thinking
                    reasoning_text = chunk.get("text", "")
                    reasoning_blocks.append(reasoning_text)
                    
                    yield self._emit_reasoning(reasoning_text)
                
                elif chunk.get("type") == "content":
                    # Stream content
                    content = chunk.get("content", "")
                    full_response += content
                    
                    yield self._emit_content(content)
                
                elif chunk.get("type") == "tool_call":
                    # Tool execution
                    tool_call = chunk.get("tool_call")
                    tool_calls_made.append(tool_call)
                    
                    yield self._emit_tool_call(tool_call)
                    
                    # Execute tool
                    yield self._emit_status(
                        "tool_executing",
                        f"Using {tool_call['function']['name']}..."
                    )
                    
                    result = await self.coding_agent._execute_tool(
                        tool_name=tool_call['function']['name'],
                        arguments=json.loads(tool_call['function']['arguments']),
                        files_modified=[],
                        files_created=[]
                    )
                    
                    yield self._emit_tool_result(tool_call['id'], result)
            
            # Save assistant response with reasoning
            await self.memory_manager.add_message(
                db=db,
                conversation_id=conversation_id,
                role="assistant",
                content=full_response,
                metadata={
                    "reasoning_blocks": reasoning_blocks,
                    "tool_calls": tool_calls_made,
                    "model": self.coding_agent.model
                }
            )
            
            # Background: Extract memories
            # (Focus on coding patterns, not semantic facts)
            # TODO: Implement coding-specific memory extraction
            
            yield self._emit_done(conversation_id, len(reasoning_blocks))
        
        except Exception as e:
            logger.error(f"[CODING_CHAT] Error: {e}")
            yield self._emit_error(str(e))
    
    def _build_conversation(
        self,
        messages: list,
        system_context: str,
        current_query: str
    ) -> list:
        """Build conversation with system prompt"""
        
        system_prompt = f"""You are an expert coding assistant using MiniMax-M2.

# Your Role
Provide expert coding assistance with:
- Clear explanations and reasoning
- Production-quality code
- Best practices adherence
- Test generation when appropriate

# Reasoning
Your thinking process is visible to the user. Use reasoning blocks to:
- Explain your approach
- Show problem-solving steps
- Justify decisions
- Consider alternatives

# Tools Available
- read_file: Read file contents
- write_file: Create/modify files
- list_directory: Explore structure
- search_codebase: Find patterns
- execute_command: Run safe commands

{system_context}

Be concise but thorough. Show your reasoning, then provide solutions."""
        
        conversation = [{"role": "system", "content": system_prompt}]
        
        # Add conversation history (preserving reasoning_details!)
        for msg in messages:
            conv_msg = {
                "role": msg["role"],
                "content": msg["content"]
            }
            
            # Preserve reasoning blocks
            if msg.get("metadata", {}).get("reasoning_blocks"):
                conv_msg["reasoning_details"] = [
                    {
                        "type": "reasoning.text",
                        "format": "anthropic-claude-v1",
                        "text": block
                    }
                    for block in msg["metadata"]["reasoning_blocks"]
                ]
            
            # Preserve tool calls
            if msg.get("metadata", {}).get("tool_calls"):
                conv_msg["tool_calls"] = msg["metadata"]["tool_calls"]
            
            conversation.append(conv_msg)
        
        return conversation
    
    def _format_memory_context(self, memory_context: dict) -> str:
        """Format memory context for system prompt"""
        sections = []
        
        # Procedural memories (coding workflows)
        if memory_context.get("procedural"):
            workflows = "\n".join([
                f"- {m['name']}: {m['description']}"
                for m in memory_context["procedural"]
            ])
            sections.append(f"## Known Workflows\n{workflows}")
        
        # Semantic memories (preferences)
        if memory_context.get("semantic"):
            prefs = "\n".join([
                f"- {m['content']}"
                for m in memory_context["semantic"]
                if m['category'] == 'PREFERENCE'
            ])
            if prefs:
                sections.append(f"## User Preferences\n{prefs}")
        
        return "\n\n".join(sections) if sections else ""
    
    def _emit_status(self, status: str, detail: str) -> str:
        """Emit status event"""
        return f"data: {json.dumps({'type': 'status', 'status': status, 'detail': detail})}\n\n"
    
    def _emit_reasoning(self, text: str) -> str:
        """Emit reasoning/thinking event"""
        return f"data: {json.dumps({'type': 'reasoning', 'text': text})}\n\n"
    
    def _emit_content(self, content: str) -> str:
        """Emit content chunk"""
        return f"data: {json.dumps({'type': 'content', 'content': content})}\n\n"
    
    def _emit_tool_call(self, tool_call: dict) -> str:
        """Emit tool call event"""
        return f"data: {json.dumps({'type': 'tool_call', 'tool_call': tool_call})}\n\n"
    
    def _emit_tool_result(self, tool_id: str, result: dict) -> str:
        """Emit tool result"""
        return f"data: {json.dumps({'type': 'tool_result', 'tool_id': tool_id, 'result': result})}\n\n"
    
    def _emit_done(self, conversation_id: UUID, reasoning_count: int) -> str:
        """Emit completion event"""
        return f"data: {json.dumps({'type': 'done', 'conversation_id': str(conversation_id), 'reasoning_blocks': reasoning_count})}\n\n"
    
    def _emit_error(self, error: str) -> str:
        """Emit error event"""
        return f"data: {json.dumps({'type': 'error', 'error': error})}\n\n"
```

### Phase 4: Chat Endpoint

**File**: `app/routers/chat.py` (update)

```python
from app.services.coding_chat_service import CodingChatService
from app.models.conversation import ConversationType

coding_chat_service = CodingChatService()

@router.post("/coding-chat")
async def coding_chat_endpoint(
    request: ChatRequest,
    db: asyncpg.Connection = Depends(get_db)
):
    """
    Direct chat with Coding Subagent (MiniMax-M2).
    
    Separate from main chat - focused on coding tasks.
    Returns SSE stream with reasoning visibility.
    """
    return StreamingResponse(
        coding_chat_service.stream_response(db, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )
```

### Phase 5: Frontend - Mode Toggle

**File**: `margot-ui/src/components/ChatInput.tsx` (update)

```typescript
interface ChatInputProps {
  // ... existing props ...
  chatMode: 'main' | 'coding';
  onModeChange: (mode: 'main' | 'coding') => void;
}

export function ChatInput({ chatMode, onModeChange, ...props }: ChatInputProps) {
  return (
    <div className="chat-input-container">
      {/* Mode Toggle */}
      <div className="chat-mode-toggle">
        <button
          className={`mode-button ${chatMode === 'main' ? 'active' : ''}`}
          onClick={() => onModeChange('main')}
          title="Main Chat (Grok 4.1 Fast)"
        >
          💬 Main
        </button>
        <button
          className={`mode-button ${chatMode === 'coding' ? 'active' : ''}`}
          onClick={() => onModeChange('coding')}
          title="Coding Mode (MiniMax-M2)"
        >
          💻 Coding
        </button>
      </div>
      
      {/* Existing input area */}
      {/* ... */}
    </div>
  );
}
```

**File**: `margot-ui/src/hooks/useChat.ts` (update)

```typescript
interface UseChatOptions {
  chatMode?: 'main' | 'coding';
}

export function useChat({ chatMode = 'main' }: UseChatOptions = {}) {
  const [mode, setMode] = useState<'main' | 'coding'>(chatMode);
  
  const sendMessage = async (message: string) => {
    const endpoint = mode === 'coding' 
      ? '/api/coding-chat'
      : '/api/chat';
    
    // ... rest of implementation
  };
  
  return {
    // ... existing exports
    mode,
    setMode
  };
}
```

### Phase 6: Frontend - Reasoning Display

**File**: `margot-ui/src/components/ReasoningBlock.tsx` (new)

```typescript
interface ReasoningBlockProps {
  text: string;
  index: number;
}

export function ReasoningBlock({ text, index }: ReasoningBlockProps) {
  const [expanded, setExpanded] = useState(false);
  
  // Extract <think>...</think> content
  const thinkingContent = text.match(/<think>(.*?)<\/think>/s)?.[1] || text;
  
  return (
    <div className="reasoning-block">
      <button
        className="reasoning-toggle"
        onClick={() => setExpanded(!expanded)}
      >
        <span className="reasoning-icon">🧠</span>
        <span className="reasoning-label">
          Reasoning Step {index + 1}
        </span>
        <span className="reasoning-expand-icon">
          {expanded ? '▼' : '▶'}
        </span>
      </button>
      
      {expanded && (
        <div className="reasoning-content">
          <pre>{thinkingContent}</pre>
        </div>
      )}
    </div>
  );
}
```

**File**: `margot-ui/src/components/ChatMessage.tsx` (update)

```typescript
// Add reasoning display for coding mode messages
{message.reasoningBlocks && message.reasoningBlocks.length > 0 && (
  <div className="reasoning-blocks">
    {message.reasoningBlocks.map((block, idx) => (
      <ReasoningBlock key={idx} text={block} index={idx} />
    ))}
  </div>
)}
```

### Phase 7: Styling

**File**: `margot-ui/src/index.css` (additions)

```css
/* Chat Mode Toggle */
.chat-mode-toggle {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
  padding: 8px;
  background: rgba(0, 0, 0, 0.3);
  border-radius: 8px;
}

.mode-button {
  flex: 1;
  padding: 8px 16px;
  background: transparent;
  color: white;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.15s ease;
  font-size: 14px;
  font-weight: 500;
}

.mode-button:hover {
  background: rgba(255, 255, 255, 0.1);
  border-color: rgba(255, 255, 255, 0.4);
}

.mode-button.active {
  background: white;
  color: black;
  border-color: white;
}

/* Reasoning Blocks */
.reasoning-blocks {
  margin: 12px 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.reasoning-block {
  background: rgba(0, 0, 0, 0.2);
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 6px;
  overflow: hidden;
}

.reasoning-toggle {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: transparent;
  color: white;
  border: none;
  cursor: pointer;
  font-size: 13px;
  transition: background 0.15s ease;
}

.reasoning-toggle:hover {
  background: rgba(255, 255, 255, 0.05);
}

.reasoning-icon {
  font-size: 16px;
}

.reasoning-label {
  flex: 1;
  text-align: left;
  font-weight: 500;
}

.reasoning-expand-icon {
  font-size: 10px;
  color: rgba(255, 255, 255, 0.6);
}

.reasoning-content {
  padding: 12px;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
}

.reasoning-content pre {
  margin: 0;
  font-size: 12px;
  line-height: 1.5;
  color: rgba(255, 255, 255, 0.9);
  white-space: pre-wrap;
  word-wrap: break-word;
}
```

---

## Testing Requirements

### Backend Tests

```python
@pytest.mark.asyncio
async def test_coding_chat_stream(db):
    """Test coding chat SSE stream"""
    service = CodingChatService()
    
    request = ChatRequest(
        message="Create a FastAPI endpoint",
        user_id="test-user",
        conversation_type=ConversationType.CODING
    )
    
    events = []
    async for event in service.stream_response(db, request):
        events.append(json.loads(event.split("data: ")[1]))
    
    # Verify event sequence
    assert any(e['type'] == 'reasoning' for e in events)
    assert any(e['type'] == 'content' for e in events)
    assert any(e['type'] == 'done' for e in events)
```

### Frontend Tests

```typescript
test('mode toggle switches between main and coding', () => {
  const { getByText } = render(<ChatInput />);
  
  const codingButton = getByText('💻 Coding');
  fireEvent.click(codingButton);
  
  expect(codingButton).toHaveClass('active');
});

test('reasoning blocks display and expand', () => {
  const message = {
    content: 'Here is the code...',
    reasoningBlocks: ['<think>First I need to...</think>']
  };
  
  const { getByText } = render(<ChatMessage message={message} />);
  
  const toggle = getByText('Reasoning Step 1');
  fireEvent.click(toggle);
  
  expect(getByText('First I need to...')).toBeInTheDocument();
});
```

---

## Success Criteria

✅ **Mode Toggle**:
- Toggle visible in chat input
- Switches between main/coding modes
- Mode persists during session

✅ **Coding Chat**:
- SSE streaming working
- Reasoning blocks streamed separately
- Tool calls visible in real-time
- Responses from MiniMax-M2

✅ **Reasoning Display**:
- Reasoning blocks collapsible
- Thinking content readable
- Multiple steps tracked

✅ **Conversation Management**:
- Coding conversations separate from main
- Conversation list shows type filter
- Context preserved across sessions

✅ **Performance**:
- Mode switch: instant (<100ms)
- First token: <2s
- Reasoning overhead: <20%

---

## Rollback Plan

```bash
# Revert migration
alembic downgrade -1

# Remove backend files
rm app/services/coding_chat_service.py

# Revert frontend files
git checkout HEAD -- \
  margot-ui/src/components/ChatInput.tsx \
  margot-ui/src/hooks/useChat.ts \
  margot-ui/src/index.css

# Restart
supervisorctl restart margot-backend
cd margot-ui && npm run dev
```

---

## Next Steps

After completing this ticket:
- **Ticket 004**: Coordinator Integration (auto-delegate to subagent)
- **Ticket 005**: Best Practices Ingestion