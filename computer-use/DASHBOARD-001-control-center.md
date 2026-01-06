# DASHBOARD-001: Control Center UI

**Status:** 🔴 Not Started  
**Priority:** P2 - Medium  
**Effort:** 2-3 days  
**Dependencies:** MAC-001 (core loop), BROWSER-001 (playwright)

---

## Objective

Build a unified dashboard that shows what Margot is doing when controlling your Mac or browser, with controls to pause, approve, or abort.

## Design Philosophy

| Control Method | Visual Feedback |
|----------------|-----------------|
| **Browser Tools** | User watches the headed browser window directly |
| **Mac Agent** | Dashboard shows screenshot stream + action overlay |

**Key insight:** For browser tasks, the browser IS the preview. We only need heavy dashboard UI for Mac Agent.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         CONTROL CENTER                                   │
│                                                                          │
│  ┌─────────────────────────────────────────────────────────────────────┐│
│  │  STATUS BAR                                                         ││
│  │  [🟢 Active] Mac Agent: "Opening Messages..."           [⏸️] [⏹️]  ││
│  └─────────────────────────────────────────────────────────────────────┘│
│                                                                          │
│  ┌─────────────────────────────┐  ┌──────────────────────────────────┐ │
│  │  SCREEN PREVIEW             │  │  ACTION LOG                      │ │
│  │  (Mac Agent only)           │  │                                  │ │
│  │                             │  │  12:01:05 click (450, 320)       │ │
│  │  ┌───────────────────────┐  │  │  12:01:06 type "Hello John"     │ │
│  │  │                       │  │  │  12:01:08 key "Return"          │ │
│  │  │   Live Screenshot     │  │  │  12:01:09 wait 0.5s             │ │
│  │  │   + Action Overlay    │  │  │  12:01:10 ✓ Task complete       │ │
│  │  │   (crosshair, click   │  │  │                                  │ │
│  │  │    indicators)        │  │  │                                  │ │
│  │  │                       │  │  │                                  │ │
│  │  └───────────────────────┘  │  │                                  │ │
│  │                             │  │                                  │ │
│  └─────────────────────────────┘  └──────────────────────────────────┘ │
│                                                                          │
│  ┌─────────────────────────────────────────────────────────────────────┐│
│  │  APPROVAL DIALOG (appears when needed)                              ││
│  │  ⚠️ High-risk action detected: "Click 'Place Order'"                ││
│  │  Reason: Checkout page detected                                     ││
│  │  [Screenshot preview]                                               ││
│  │  [Approve] [Deny] [Abort Task]                                      ││
│  └─────────────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────────────┘
```

---

## Components

### 1. StatusBar

Shows current activity and global controls.

```tsx
interface StatusBarProps {
  controlMethod: "mac_agent" | "browser" | "idle";
  currentTask: string;
  stepCount: number;
  onPause: () => void;
  onAbort: () => void;
}

function StatusBar({ controlMethod, currentTask, stepCount, onPause, onAbort }: StatusBarProps) {
  return (
    <div className="flex items-center justify-between p-2 bg-neutral-900 border-b border-neutral-800">
      <div className="flex items-center gap-3">
        <StatusIndicator active={controlMethod !== "idle"} />
        <span className="text-sm text-neutral-400">
          {controlMethod === "mac_agent" && "Mac Agent"}
          {controlMethod === "browser" && "Browser"}
          {controlMethod === "idle" && "Idle"}
        </span>
        {currentTask && (
          <span className="text-sm text-white truncate max-w-md">
            {currentTask}
          </span>
        )}
        {stepCount > 0 && (
          <span className="text-xs text-neutral-500">
            Step {stepCount}
          </span>
        )}
      </div>
      
      <div className="flex items-center gap-2">
        <button 
          onClick={onPause}
          className="p-2 hover:bg-neutral-800 rounded"
          title="Pause"
        >
          <PauseIcon className="w-4 h-4" />
        </button>
        <button 
          onClick={onAbort}
          className="p-2 hover:bg-red-900 rounded text-red-500"
          title="Abort"
        >
          <StopIcon className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}
```

### 2. ScreenPreview (Mac Agent Only)

Live screenshot stream with action overlays.

```tsx
interface ScreenPreviewProps {
  screenshot: string | null;  // base64
  currentAction: Action | null;
  lastClickPosition: { x: number; y: number } | null;
}

function ScreenPreview({ screenshot, currentAction, lastClickPosition }: ScreenPreviewProps) {
  if (!screenshot) {
    return (
      <div className="flex items-center justify-center h-full bg-neutral-900 text-neutral-500">
        No active Mac Agent session
      </div>
    );
  }
  
  return (
    <div className="relative">
      <img 
        src={`data:image/png;base64,${screenshot}`}
        alt="Screen"
        className="w-full h-auto"
      />
      
      {/* Click indicator */}
      {lastClickPosition && (
        <div 
          className="absolute w-6 h-6 rounded-full border-2 border-green-500 animate-ping"
          style={{
            left: `${(lastClickPosition.x / screenWidth) * 100}%`,
            top: `${(lastClickPosition.y / screenHeight) * 100}%`,
            transform: "translate(-50%, -50%)"
          }}
        />
      )}
      
      {/* Current action label */}
      {currentAction && (
        <div className="absolute bottom-2 left-2 bg-black/70 px-2 py-1 rounded text-xs">
          {formatAction(currentAction)}
        </div>
      )}
    </div>
  );
}
```

### 3. ActionLog

Scrolling log of all actions taken.

```tsx
interface ActionLogProps {
  actions: ActionEntry[];
}

interface ActionEntry {
  timestamp: Date;
  action: string;
  details: string;
  status: "pending" | "success" | "failed";
}

function ActionLog({ actions }: ActionLogProps) {
  const logRef = useRef<HTMLDivElement>(null);
  
  // Auto-scroll to bottom
  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [actions]);
  
  return (
    <div 
      ref={logRef}
      className="h-full overflow-y-auto p-2 font-mono text-xs space-y-1"
    >
      {actions.map((entry, i) => (
        <div key={i} className="flex items-start gap-2">
          <span className="text-neutral-500">
            {entry.timestamp.toLocaleTimeString()}
          </span>
          <StatusDot status={entry.status} />
          <span className="text-neutral-300">
            {entry.action}
          </span>
          <span className="text-neutral-500">
            {entry.details}
          </span>
        </div>
      ))}
    </div>
  );
}
```

### 4. ApprovalDialog

Modal for high-risk action approval.

```tsx
interface ApprovalDialogProps {
  open: boolean;
  request: ApprovalRequest | null;
  onApprove: () => void;
  onDeny: () => void;
  onAbort: () => void;
}

function ApprovalDialog({ open, request, onApprove, onDeny, onAbort }: ApprovalDialogProps) {
  if (!open || !request) return null;
  
  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-neutral-900 border border-neutral-700 rounded-lg p-6 max-w-lg">
        <div className="flex items-center gap-2 text-yellow-500 mb-4">
          <AlertIcon className="w-5 h-5" />
          <span className="font-semibold">Approval Required</span>
        </div>
        
        <p className="text-white mb-2">
          {request.actionDescription}
        </p>
        
        <p className="text-neutral-400 text-sm mb-4">
          Reason: {request.riskReason}
        </p>
        
        {request.screenshot && (
          <img 
            src={`data:image/png;base64,${request.screenshot}`}
            alt="Context"
            className="w-full h-auto rounded mb-4 border border-neutral-700"
          />
        )}
        
        <div className="flex gap-2 justify-end">
          <button
            onClick={onAbort}
            className="px-4 py-2 text-red-500 hover:bg-red-900/30 rounded"
          >
            Abort Task
          </button>
          <button
            onClick={onDeny}
            className="px-4 py-2 bg-neutral-700 hover:bg-neutral-600 rounded"
          >
            Deny
          </button>
          <button
            onClick={onApprove}
            className="px-4 py-2 bg-green-600 hover:bg-green-500 rounded"
          >
            Approve
          </button>
        </div>
      </div>
    </div>
  );
}
```

---

## WebSocket Protocol

Real-time updates from backend to dashboard.

```typescript
// Message types
type ControlMessage = 
  | { type: "session_start"; method: "mac_agent" | "browser"; task: string }
  | { type: "session_end"; success: boolean; result: string }
  | { type: "screenshot"; data: string }  // base64, Mac Agent only
  | { type: "action"; action: Action; step: number }
  | { type: "approval_needed"; request: ApprovalRequest }
  | { type: "error"; message: string };

// Client responses
type ClientMessage =
  | { type: "approval_response"; approved: boolean }
  | { type: "pause" }
  | { type: "resume" }
  | { type: "abort" };
```

### Backend WebSocket Handler

```python
# In FastAPI
from fastapi import WebSocket

class ControlCenterWS:
    def __init__(self):
        self.connections: list[WebSocket] = []
    
    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.connections.append(ws)
    
    async def broadcast(self, message: dict):
        for ws in self.connections:
            await ws.send_json(message)
    
    async def send_screenshot(self, screenshot_b64: str):
        await self.broadcast({
            "type": "screenshot",
            "data": screenshot_b64
        })
    
    async def send_action(self, action: dict, step: int):
        await self.broadcast({
            "type": "action",
            "action": action,
            "step": step
        })
    
    async def request_approval(self, request: ApprovalRequest) -> bool:
        await self.broadcast({
            "type": "approval_needed",
            "request": asdict(request)
        })
        # Wait for response...
```

---

## Integration

### With Mac Agent

```python
# agent.py

async def run(self, task: str, ws: ControlCenterWS = None):
    """Execute with dashboard updates."""
    
    if ws:
        await ws.broadcast({"type": "session_start", "method": "mac_agent", "task": task})
    
    for step in range(self.max_steps):
        screenshot = self.executor.screenshot()
        
        if ws:
            await ws.send_screenshot(screenshot)
        
        action = await self.vision.get_action(screenshot, task)
        
        if ws:
            await ws.send_action(action, step)
        
        # ... rest of loop
    
    if ws:
        await ws.broadcast({"type": "session_end", "success": True, "result": "..."})
```

### With Browser Tools

Browser tools don't need screenshot streaming (user watches the headed browser), but we still log actions:

```python
# In coordinator's browser tool execution

async def execute_browser_tool(self, tool_name: str, params: dict):
    if self.ws:
        await self.ws.send_action({
            "action": tool_name,
            "params": params
        }, self.browser_step_count)
    
    result = await self.mcp_client.call_tool(tool_name, params)
    self.browser_step_count += 1
    return result
```

---

## File Structure

```
margot-frontend/src/
├── components/
│   └── ControlCenter/
│       ├── index.tsx           # Main container
│       ├── StatusBar.tsx
│       ├── ScreenPreview.tsx   # Mac Agent only
│       ├── ActionLog.tsx
│       ├── ApprovalDialog.tsx
│       └── hooks/
│           └── useControlSocket.ts
```

---

## Success Criteria

- [ ] StatusBar shows active control method
- [ ] ScreenPreview streams screenshots (Mac Agent)
- [ ] Click positions shown with visual indicator
- [ ] ActionLog updates in real-time
- [ ] ApprovalDialog blocks on high-risk actions
- [ ] Abort button immediately stops automation
- [ ] WebSocket reconnects on disconnect

---

## Design Notes

- **Minimal UI**: Match Margot's terminal aesthetic (black bg, white text, green accents)
- **Non-intrusive**: Dashboard can be hidden, automation continues
- **Accessible**: Keyboard shortcuts for approve/deny/abort
- **Mobile-friendly**: Works on iOS companion app too
