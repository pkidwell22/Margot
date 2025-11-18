# Canvas Mode Implementation Ticket

**Ticket ID**: MARGOT-012  
**Title**: Implement Canvas Mode with Branching Conversations  
**Priority**: Medium  
**Complexity**: High  
**Estimated Effort**: 3-4 days  
**Dependencies**: None (parallel to existing linear chat)

---

## Overview

Add a new "Canvas Mode" to Margot that enables visual branching conversations. Users can create conversation nodes on a 2D canvas, branch from any message to explore alternative paths, and visualize their conversation tree. This mode uses the Ollama Cloud API for model access, keeping it separate from the main OpenRouter-based chat.

**Inspiration**: maxly.chat and forchat.app branching conversation interfaces

---

## Goals

1. ✅ Add canvas mode toggle to switch between linear and canvas views
2. ✅ Implement node-based conversation visualization with pan/zoom
3. ✅ Enable branching from any message to create new conversation paths
4. ✅ Integrate Ollama Cloud API for canvas conversations
5. ✅ Store node positions and relationships in database
6. ✅ Provide smooth UX with visual connection lines between nodes

---

## Non-Goals

- Migrating existing linear conversations to canvas (keep separate)
- Real-time collaboration (single-user for now)
- Advanced canvas features (grouping, annotations, etc.)
- Mobile support (desktop-first, responsive later)

---

## Technical Design

### 1. Frontend Architecture

#### 1.1 Canvas View Component (`src/components/CanvasView.tsx`)

```typescript
import ReactFlow, {
  Node,
  Edge,
  Controls,
  Background,
  useNodesState,
  useEdgesState,
  Connection,
  addEdge,
} from 'reactflow';
import 'reactflow/dist/style.css';

interface ConversationNodeData {
  nodeId: string;
  messages: Message[];
  modelName: string;
  lastMessagePreview: string;
  onBranch: (messageId: string) => void;
}

const ConversationNode = ({ data }: { data: ConversationNodeData }) => {
  return (
    <div className="conversation-node">
      <div className="node-header">
        <span className="model-badge">{data.modelName}</span>
      </div>
      <div className="messages-preview">
        {data.messages.slice(-3).map(msg => (
          <div key={msg.id} className="message-preview">
            <strong>{msg.role}:</strong> {msg.content.slice(0, 100)}...
            {msg.role === 'assistant' && (
              <button onClick={() => data.onBranch(msg.id)}>
                Branch Here
              </button>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

const nodeTypes = {
  conversation: ConversationNode,
};

export const CanvasView = () => {
  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);

  // Load canvas state from API
  useEffect(() => {
    loadCanvasState();
  }, []);

  const loadCanvasState = async () => {
    const response = await fetch('/api/canvas/nodes');
    const data = await response.json();
    setNodes(data.nodes);
    setEdges(data.edges);
  };

  const handleBranch = async (parentNodeId: string, messageId: string) => {
    // Create new node
    const response = await fetch('/api/canvas/branch', {
      method: 'POST',
      body: JSON.stringify({ parentNodeId, messageId }),
    });
    const newNode = await response.json();
    
    // Add to canvas
    setNodes((nds) => [...nds, newNode]);
    setEdges((eds) => [...eds, {
      id: `${parentNodeId}-${newNode.id}`,
      source: parentNodeId,
      target: newNode.id,
      animated: true,
    }]);
  };

  return (
    <div className="canvas-container">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        nodeTypes={nodeTypes}
        fitView
      >
        <Controls />
        <Background />
      </ReactFlow>
      
      {selectedNode && (
        <NodeChatPanel 
          nodeId={selectedNode} 
          onClose={() => setSelectedNode(null)}
        />
      )}
    </div>
  );
};
```

#### 1.2 Node Chat Panel (`src/components/NodeChatPanel.tsx`)

Side panel for chatting within a selected node:

```typescript
interface NodeChatPanelProps {
  nodeId: string;
  onClose: () => void;
}

export const NodeChatPanel = ({ nodeId, onClose }: NodeChatPanelProps) => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);

  useEffect(() => {
    loadNodeMessages(nodeId);
  }, [nodeId]);

  const sendMessage = async () => {
    setIsStreaming(true);
    
    // Stream from Ollama Cloud API
    const response = await fetch('/api/canvas/chat', {
      method: 'POST',
      body: JSON.stringify({
        nodeId,
        message: input,
      }),
    });

    // Handle streaming response
    const reader = response.body?.getReader();
    // ... stream handling logic
  };

  return (
    <div className="node-chat-panel">
      <div className="panel-header">
        <h3>Node {nodeId}</h3>
        <button onClick={onClose}>Close</button>
      </div>
      
      <div className="messages">
        {messages.map(msg => (
          <MessageBubble key={msg.id} message={msg} />
        ))}
      </div>
      
      <div className="input-area">
        <textarea 
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Message this node..."
        />
        <button onClick={sendMessage} disabled={isStreaming}>
          Send
        </button>
      </div>
    </div>
  );
};
```

#### 1.3 Mode Toggle Component

```typescript
// Add to App.tsx or main layout
export const ViewModeToggle = () => {
  const [mode, setMode] = useState<'linear' | 'canvas'>('linear');
  
  return (
    <div className="view-mode-toggle">
      <button 
        className={mode === 'linear' ? 'active' : ''}
        onClick={() => setMode('linear')}
      >
        <MessageIcon /> Linear Chat
      </button>
      <button 
        className={mode === 'canvas' ? 'active' : ''}
        onClick={() => setMode('canvas')}
      >
        <CanvasIcon /> Canvas Mode
      </button>
    </div>
  );
};
```

### 2. Backend Architecture

#### 2.1 Database Schema Changes

```sql
-- New table for canvas nodes
CREATE TABLE canvas_nodes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    parent_node_id UUID REFERENCES canvas_nodes(id) ON DELETE SET NULL,
    branch_from_message_id UUID,
    
    -- Canvas positioning
    position_x FLOAT NOT NULL DEFAULT 0,
    position_y FLOAT NOT NULL DEFAULT 0,
    
    -- Node metadata
    title TEXT,
    model_name TEXT NOT NULL DEFAULT 'ollama/llama3',
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Messages for canvas nodes
CREATE TABLE canvas_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    node_id UUID NOT NULL REFERENCES canvas_nodes(id) ON DELETE CASCADE,
    
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    
    -- Metadata
    token_count INTEGER,
    model_used TEXT,
    
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Indexes for performance
CREATE INDEX idx_canvas_nodes_user_id ON canvas_nodes(user_id);
CREATE INDEX idx_canvas_nodes_parent ON canvas_nodes(parent_node_id);
CREATE INDEX idx_canvas_messages_node ON canvas_messages(node_id);
CREATE INDEX idx_canvas_messages_created ON canvas_messages(created_at DESC);
```

#### 2.2 Ollama Service (`app/services/ollama_service.py`)

```python
import httpx
from typing import AsyncGenerator
import json

class OllamaService:
    """Service for Ollama Cloud API integration"""
    
    def __init__(self, api_key: str, base_url: str = "https://cloud.ollama.ai/api"):
        self.api_key = api_key
        self.base_url = base_url
        self.client = httpx.AsyncClient(timeout=60.0)
    
    async def stream_completion(
        self,
        model: str,
        messages: list[dict],
        temperature: float = 0.7,
        max_tokens: int = 2000,
    ) -> AsyncGenerator[str, None]:
        """Stream completion from Ollama Cloud API"""
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
        }
        
        async with self.client.stream(
            "POST",
            f"{self.base_url}/chat",
            headers=headers,
            json=payload,
        ) as response:
            async for line in response.aiter_lines():
                if line.startswith("data: "):
                    data = line[6:]  # Remove "data: " prefix
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                        if "content" in chunk:
                            yield chunk["content"]
                    except json.JSONDecodeError:
                        continue
    
    async def list_models(self) -> list[dict]:
        """List available Ollama models"""
        headers = {"Authorization": f"Bearer {self.api_key}"}
        response = await self.client.get(
            f"{self.base_url}/models",
            headers=headers,
        )
        return response.json()["models"]
```

#### 2.3 Canvas API Endpoints (`app/api/canvas.py`)

```python
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.services.ollama_service import OllamaService
from app.models.canvas import CanvasNode, CanvasMessage
from typing import List
import uuid

router = APIRouter(prefix="/api/canvas", tags=["canvas"])

@router.get("/nodes")
async def get_canvas_nodes(
    user_id: str,  # From auth middleware
    db: AsyncSession = Depends(get_db),
):
    """Get all canvas nodes for a user"""
    nodes = await db.execute(
        select(CanvasNode)
        .where(CanvasNode.user_id == user_id)
        .order_by(CanvasNode.created_at.desc())
    )
    return {"nodes": nodes.scalars().all()}

@router.post("/branch")
async def create_branch(
    parent_node_id: str,
    message_id: str,
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Create a new conversation branch"""
    
    # Get parent node to determine position
    parent = await db.get(CanvasNode, parent_node_id)
    if not parent:
        raise HTTPException(404, "Parent node not found")
    
    # Create new node offset from parent
    new_node = CanvasNode(
        id=uuid.uuid4(),
        user_id=user_id,
        parent_node_id=parent_node_id,
        branch_from_message_id=message_id,
        position_x=parent.position_x + 400,  # Offset to the right
        position_y=parent.position_y + 200,  # Offset down
        model_name=parent.model_name,
        title=f"Branch from {parent.title}",
    )
    
    db.add(new_node)
    
    # Copy parent context up to branch point
    messages = await db.execute(
        select(CanvasMessage)
        .where(CanvasMessage.node_id == parent_node_id)
        .where(CanvasMessage.id <= message_id)
        .order_by(CanvasMessage.created_at)
    )
    
    for msg in messages.scalars():
        new_msg = CanvasMessage(
            node_id=new_node.id,
            role=msg.role,
            content=msg.content,
        )
        db.add(new_msg)
    
    await db.commit()
    return new_node

@router.post("/chat")
async def canvas_chat(
    node_id: str,
    message: str,
    user_id: str,
    db: AsyncSession = Depends(get_db),
    ollama: OllamaService = Depends(),
):
    """Send message in canvas node and stream response"""
    
    # Get node and verify ownership
    node = await db.get(CanvasNode, node_id)
    if not node or node.user_id != user_id:
        raise HTTPException(404, "Node not found")
    
    # Save user message
    user_msg = CanvasMessage(
        node_id=node_id,
        role="user",
        content=message,
    )
    db.add(user_msg)
    await db.commit()
    
    # Get conversation history
    messages = await db.execute(
        select(CanvasMessage)
        .where(CanvasMessage.node_id == node_id)
        .order_by(CanvasMessage.created_at)
    )
    
    history = [
        {"role": msg.role, "content": msg.content}
        for msg in messages.scalars()
    ]
    
    # Stream response from Ollama
    async def generate():
        full_response = ""
        async for chunk in ollama.stream_completion(
            model=node.model_name,
            messages=history,
        ):
            full_response += chunk
            yield f"data: {chunk}\n\n"
        
        # Save assistant response
        assistant_msg = CanvasMessage(
            node_id=node_id,
            role="assistant",
            content=full_response,
            model_used=node.model_name,
        )
        db.add(assistant_msg)
        await db.commit()
        
        yield "data: [DONE]\n\n"
    
    return StreamingResponse(generate(), media_type="text/event-stream")

@router.patch("/nodes/{node_id}/position")
async def update_node_position(
    node_id: str,
    position_x: float,
    position_y: float,
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Update node position after dragging"""
    node = await db.get(CanvasNode, node_id)
    if not node or node.user_id != user_id:
        raise HTTPException(404, "Node not found")
    
    node.position_x = position_x
    node.position_y = position_y
    await db.commit()
    
    return {"success": True}

@router.delete("/nodes/{node_id}")
async def delete_node(
    node_id: str,
    user_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Delete a canvas node and all its messages"""
    node = await db.get(CanvasNode, node_id)
    if not node or node.user_id != user_id:
        raise HTTPException(404, "Node not found")
    
    # Delete messages (cascade)
    await db.delete(node)
    await db.commit()
    
    return {"success": True}
```

### 3. Styling (`src/styles/canvas.css`)

```css
/* Canvas Container */
.canvas-container {
  width: 100%;
  height: 100vh;
  background: #0a0a0a;
  position: relative;
}

/* Conversation Node */
.conversation-node {
  background: rgba(30, 30, 30, 0.95);
  border: 1px solid rgba(100, 255, 150, 0.3);
  border-radius: 12px;
  padding: 16px;
  min-width: 350px;
  max-width: 450px;
  box-shadow: 0 8px 32px rgba(0, 0, 0, 0.4);
  backdrop-filter: blur(10px);
}

.node-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 12px;
  padding-bottom: 8px;
  border-bottom: 1px solid rgba(100, 255, 150, 0.2);
}

.model-badge {
  background: rgba(100, 255, 150, 0.2);
  color: #64ff96;
  padding: 4px 12px;
  border-radius: 12px;
  font-size: 12px;
  font-weight: 600;
}

.messages-preview {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.message-preview {
  background: rgba(20, 20, 20, 0.6);
  padding: 8px;
  border-radius: 6px;
  font-size: 13px;
  color: #e0e0e0;
  position: relative;
}

.message-preview strong {
  color: #64ff96;
  margin-right: 4px;
}

.message-preview button {
  position: absolute;
  top: 4px;
  right: 4px;
  background: rgba(100, 255, 150, 0.2);
  border: 1px solid #64ff96;
  color: #64ff96;
  padding: 4px 8px;
  border-radius: 4px;
  font-size: 11px;
  cursor: pointer;
  opacity: 0;
  transition: opacity 0.2s;
}

.message-preview:hover button {
  opacity: 1;
}

/* Node Chat Panel */
.node-chat-panel {
  position: fixed;
  right: 0;
  top: 0;
  width: 400px;
  height: 100vh;
  background: rgba(20, 20, 20, 0.98);
  border-left: 1px solid rgba(100, 255, 150, 0.3);
  display: flex;
  flex-direction: column;
  z-index: 1000;
  backdrop-filter: blur(10px);
}

.panel-header {
  padding: 16px;
  border-bottom: 1px solid rgba(100, 255, 150, 0.2);
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.panel-header h3 {
  color: #64ff96;
  margin: 0;
}

/* View Mode Toggle */
.view-mode-toggle {
  display: flex;
  gap: 8px;
  background: rgba(30, 30, 30, 0.8);
  padding: 8px;
  border-radius: 8px;
}

.view-mode-toggle button {
  padding: 8px 16px;
  background: transparent;
  border: 1px solid rgba(100, 255, 150, 0.3);
  color: #64ff96;
  border-radius: 6px;
  cursor: pointer;
  transition: all 0.2s;
  display: flex;
  align-items: center;
  gap: 6px;
}

.view-mode-toggle button.active {
  background: rgba(100, 255, 150, 0.2);
  border-color: #64ff96;
}

/* React Flow Customization */
.react-flow__edge-path {
  stroke: #64ff96;
  stroke-width: 2;
}

.react-flow__node.selected .conversation-node {
  border-color: #64ff96;
  box-shadow: 0 0 20px rgba(100, 255, 150, 0.4);
}
```

### 4. Configuration

#### 4.1 Environment Variables

```bash
# .env (add to existing)
OLLAMA_CLOUD_API_KEY=your_ollama_cloud_api_key
OLLAMA_CLOUD_BASE_URL=https://cloud.ollama.ai/api
```

#### 4.2 Frontend Dependencies

```json
{
  "dependencies": {
    "reactflow": "^11.10.4",
    "@reactflow/core": "^11.10.4",
    "@reactflow/background": "^11.3.9",
    "@reactflow/controls": "^11.2.9"
  }
}
```

#### 4.3 Backend Dependencies

```python
# requirements.txt (add to existing)
httpx==0.25.2  # For Ollama API calls
```

---

## Implementation Phases

### Phase 1: Database & Backend Setup (Day 1)

1. ✅ Create database migrations for canvas_nodes and canvas_messages tables
2. ✅ Implement OllamaService with streaming support
3. ✅ Create canvas API endpoints (/nodes, /branch, /chat)
4. ✅ Add Ollama API key to environment configuration
5. ✅ Test Ollama streaming with Postman/curl

**Success Criteria**:
- Database schema deployed
- Can create canvas nodes via API
- Can stream responses from Ollama
- Branching logic works correctly

### Phase 2: Basic Canvas View (Day 2)

1. ✅ Install React Flow dependencies
2. ✅ Create CanvasView component with basic layout
3. ✅ Implement ConversationNode component
4. ✅ Connect to backend /nodes endpoint
5. ✅ Add pan/zoom controls
6. ✅ Implement view mode toggle

**Success Criteria**:
- Canvas renders with existing nodes
- Can pan and zoom the canvas
- Nodes display message previews
- Mode toggle switches views

### Phase 3: Node Chat & Branching (Day 3)

1. ✅ Create NodeChatPanel component
2. ✅ Implement streaming chat within nodes
3. ✅ Add "Branch Here" button functionality
4. ✅ Handle branch creation and visualization
5. ✅ Update node positions on drag
6. ✅ Add connection lines between parent/child nodes

**Success Criteria**:
- Can chat within a selected node
- Branching creates new nodes correctly
- Visual connections show parent-child relationships
- Node positions persist after drag

### Phase 4: Polish & Testing (Day 4)

1. ✅ Apply canvas styling (dark theme matching existing UI)
2. ✅ Add loading states and error handling
3. ✅ Implement node deletion with confirmation
4. ✅ Add keyboard shortcuts (ESC to close panel, etc.)
5. ✅ Test with multiple concurrent branches
6. ✅ Performance optimization (lazy loading, virtualization)
7. ✅ Write unit tests for critical functions

**Success Criteria**:
- Canvas looks polished with Margot theme
- All user interactions have clear feedback
- No performance issues with 50+ nodes
- Edge cases handled gracefully

---

## Testing Strategy

### Unit Tests

```typescript
// Frontend tests
describe('CanvasView', () => {
  it('should render nodes from API', async () => { /* ... */ });
  it('should create branch when clicking Branch Here', async () => { /* ... */ });
  it('should update node position on drag end', async () => { /* ... */ });
});

describe('NodeChatPanel', () => {
  it('should stream messages from Ollama', async () => { /* ... */ });
  it('should append new messages to history', async () => { /* ... */ });
});
```

```python
# Backend tests
def test_create_branch():
    """Test branching creates new node with copied context"""
    # ... test implementation

def test_ollama_streaming():
    """Test Ollama service streams responses correctly"""
    # ... test implementation

def test_node_positioning():
    """Test node position updates persist"""
    # ... test implementation
```

### Integration Tests

1. **End-to-End Branch Test**:
   - Create initial node
   - Send messages
   - Branch from middle message
   - Verify child node has parent context
   - Continue both branches independently

2. **Multi-Branch Stress Test**:
   - Create 20+ nodes with complex branching
   - Verify performance remains smooth
   - Check database queries are optimized

3. **Ollama API Integration Test**:
   - Test with various models (llama3, mistral, etc.)
   - Verify streaming works reliably
   - Handle API errors gracefully

---

## Security Considerations

1. **Authentication**: All canvas endpoints require valid user_id from auth middleware
2. **Authorization**: Users can only access their own canvas nodes
3. **Input Validation**: Sanitize all user inputs (messages, node titles)
4. **Rate Limiting**: Apply rate limits to prevent API abuse
5. **Ollama API Key**: Store securely, never expose to frontend

---

## Performance Optimization

1. **Lazy Loading**: Only load visible nodes initially, fetch others on demand
2. **Pagination**: Limit initial node count, load more on scroll
3. **Message Truncation**: Show only last N messages per node, full history on click
4. **Debounced Position Updates**: Batch position updates during drag
5. **Connection Pooling**: Reuse Ollama API connections for streaming

---

## User Experience Enhancements

### Quick Wins

1. **Auto-Layout**: Button to automatically arrange nodes in tree structure
2. **Minimap**: Overview of entire canvas for navigation
3. **Search**: Find nodes by content or title
4. **Favorites**: Star important conversation branches
5. **Export**: Download conversation tree as JSON or image

### Future Enhancements

1. **Merge Branches**: Combine insights from multiple branches
2. **Templates**: Start canvas with predefined node structures
3. **Collaborative Canvas**: Share canvas with other users
4. **Time Travel**: Revert node to earlier state
5. **AI Suggestions**: "Branch points where different approaches might help"

---

## Rollout Plan

### Alpha (Internal Testing)

- Deploy to staging environment
- Test with 2-3 power users
- Gather feedback on UX and performance
- Fix critical bugs

### Beta (Limited Release)

- Add feature flag in settings (opt-in)
- Announce in changelog
- Monitor usage metrics and errors
- Iterate based on feedback

### General Availability

- Enable by default for all users
- Write documentation and tutorials
- Create video demo
- Announce on social media

---

## Success Metrics

1. **Adoption**: % of users who try canvas mode
2. **Retention**: % of users who return to canvas mode
3. **Branch Depth**: Average number of branches per canvas
4. **Session Duration**: Time spent in canvas vs linear mode
5. **Error Rate**: Canvas-specific errors and crashes

**Target Metrics** (3 months post-launch):
- 30% of active users try canvas mode
- 15% of users use canvas mode weekly
- Average 5-8 branches per canvas
- Canvas sessions 20% longer than linear
- Error rate <1% of canvas sessions

---

## Documentation Requirements

### User-Facing Docs

1. **Canvas Mode Guide**:
   - What is canvas mode
   - How to create and branch conversations
   - Tips for organizing complex explorations
   
2. **Tutorial Video** (2-3 min):
   - Quick demo of branching workflow
   - Best practices for canvas organization

### Developer Docs

1. **API Documentation**:
   - Canvas endpoints
   - Request/response formats
   - Error codes

2. **Architecture Diagram**:
   - Canvas data flow
   - Ollama integration
   - React Flow component structure

---

## Risks & Mitigations

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| Ollama API reliability | High | Medium | Add fallback to OpenRouter if Ollama fails |
| Performance with many nodes | High | Medium | Implement virtualization and lazy loading |
| User confusion | Medium | High | Clear onboarding, tooltips, tutorial video |
| Data migration issues | High | Low | Keep canvas separate, no migration needed |
| React Flow bugs | Medium | Low | Test extensively, have backup plan for custom canvas |

---

## Rollback Plan

If critical issues arise:

1. **Feature Flag Kill Switch**: Disable canvas mode via environment variable
2. **Database Rollback**: Canvas tables are isolated, can be cleaned without affecting linear chat
3. **Frontend Rollback**: Remove canvas mode toggle, users default to linear
4. **Communicate**: Inform users of issue and expected resolution time

---

## Dependencies

### External Services

- **Ollama Cloud API**: Primary dependency for canvas conversations
  - Fallback: Use OpenRouter if Ollama unavailable
  - Cost: ~$0.001 per 1K tokens (cheaper than OpenRouter)

### Libraries

- **React Flow**: Canvas rendering and interactions
  - Alternative: Custom SVG-based solution if React Flow has issues
  - License: MIT (commercial-friendly)

---

## Acceptance Criteria

Feature is considered complete when:

- ✅ Users can toggle between linear and canvas modes
- ✅ Canvas displays conversation nodes with message previews
- ✅ Users can branch from any message, creating new exploration paths
- ✅ Visual connections show parent-child relationships clearly
- ✅ Chat works within nodes with streaming from Ollama
- ✅ Node positions persist after drag and page reload
- ✅ Canvas supports 50+ nodes without performance degradation
- ✅ Error handling provides clear feedback to users
- ✅ Tests pass with >80% coverage for new code
- ✅ Documentation written and reviewed

---

## Post-Launch Monitoring

### Week 1

- Monitor error logs for canvas-specific issues
- Track usage metrics (adoption rate, branches per user)
- Watch for performance bottlenecks
- Gather user feedback via in-app survey

### Month 1

- Analyze usage patterns (time of day, common workflows)
- Review Ollama API costs vs OpenRouter
- Identify most-requested features
- Plan next iteration improvements

### Quarter 1

- Evaluate success metrics vs targets
- Decide on major enhancements (merge, templates, etc.)
- Consider mobile responsive version
- Assess collaborative features demand

---

## Questions for Discussion

1. **Model Selection**: Should canvas mode support model switching per node, or keep it fixed?
2. **Context Limits**: What's the max number of parent messages to include when branching?
3. **Ollama Fallback**: If Ollama API fails, use OpenRouter or show error?
4. **Node Deletion**: Delete just the node or entire subtree? Or ask user?
5. **Performance**: What's acceptable number of nodes before pagination required?

---

## References

- [React Flow Documentation](https://reactflow.dev/docs)
- [Ollama Cloud API Docs](https://ollama.ai/docs/api)
- [maxly.chat](https://maxly.chat) - Inspiration for branching UI
- [forchat.app](https://forchat.app) - Alternative branching design
- Existing Margot architecture: `agents.md`, `Building_Production-Grade...md`

---

**Created**: 2025-01-17  
**Last Updated**: 2025-01-17  
**Status**: Ready for Review  
**Assigned**: Claude Code (Backend) + Cursor AI (Frontend)