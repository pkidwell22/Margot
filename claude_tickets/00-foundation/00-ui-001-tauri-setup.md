# 00-ui-001: Tauri Desktop Application Setup

**Status**: 🟡 READY  
**Phase**: 00 - Foundation  
**Priority**: P0 - Core infrastructure  
**Estimated Effort**: 4-6 hours (with Claude Code)

## Description

Set up the Tauri 2.0 desktop application with React, TypeScript, and core UI infrastructure. This includes the basic chat interface, SSE streaming connection to FastAPI backend, and native macOS integrations.

## Dependencies

- ✅ 00-arch-001: Framework Decision (Tauri chosen)

## Implementation Tasks

### 1. Initial Project Setup (Claude Code Prompt)

```
Create a new Tauri 2.0 project with the following structure:

**Frontend (src/)**:
- React 18 with TypeScript
- Vite for build tooling
- Tailwind CSS for styling
- Zustand for state management

**Project Structure**:
src/
├── components/
│   ├── Chat/
│   │   ├── ChatInterface.tsx
│   │   ├── MessageList.tsx
│   │   ├── MessageInput.tsx
│   │   └── StreamingMessage.tsx
│   ├── Layout/
│   │   ├── AppLayout.tsx
│   │   └── Sidebar.tsx
│   └── Settings/
│       └── SettingsPanel.tsx
├── stores/
│   ├── chatStore.ts
│   └── settingsStore.ts
├── services/
│   ├── api.ts           # FastAPI HTTP client
│   └── streaming.ts     # SSE EventSource handler
├── types/
│   └── index.ts
├── App.tsx
└── main.tsx

**Tauri Backend (src-tauri/src/)**:
- main.rs - App entry point
- commands.rs - Tauri commands
- mcp.rs - MCP server management
- lib.rs - Library exports

**Features**:
1. Chat interface with message history
2. Streaming message display (token-by-token)
3. Dark mode support (system-aware)
4. Glass effect window on macOS
5. Menu bar integration (system tray)
6. Global keyboard shortcut (Cmd+Shift+M)
```

### 2. Tauri Configuration

**tauri.conf.json**:
```json
{
  "build": {
    "beforeDevCommand": "npm run dev",
    "beforeBuildCommand": "npm run build",
    "devPath": "http://localhost:5173",
    "distDir": "../dist"
  },
  "package": {
    "productName": "Margot",
    "version": "0.1.0"
  },
  "tauri": {
    "allowlist": {
      "all": false,
      "shell": {
        "all": false,
        "execute": true,
        "sidecar": true,
        "open": true
      },
      "fs": {
        "all": false,
        "readFile": true,
        "writeFile": true,
        "readDir": true,
        "createDir": true,
        "scope": ["$APPDATA/*", "$DOCUMENT/*"]
      },
      "http": {
        "all": false,
        "request": true,
        "scope": ["http://localhost:8000/*"]
      }
    },
    "bundle": {
      "active": true,
      "identifier": "com.margot.app",
      "icon": [
        "icons/32x32.png",
        "icons/128x128.png",
        "icons/icon.icns",
        "icons/icon.ico"
      ],
      "macOS": {
        "entitlements": null,
        "frameworks": [],
        "minimumSystemVersion": "10.15"
      }
    },
    "security": {
      "csp": "default-src 'self'; connect-src 'self' http://localhost:8000"
    },
    "windows": [
      {
        "title": "Margot",
        "width": 1000,
        "height": 700,
        "resizable": true,
        "fullscreen": false,
        "decorations": true,
        "transparent": true,
        "visible": true
      }
    ],
    "systemTray": {
      "iconPath": "icons/icon.png",
      "menuOnLeftClick": false
    }
  }
}
```

### 3. Core Tauri Commands (Claude Code Prompt)

```rust
Create the following Tauri commands in src-tauri/src/commands.rs:

1. spawn_mcp_server(server_path: String) -> Result<u32, String>
   - Spawns a Python MCP server process via stdio
   - Returns process ID for management
   - Handles stderr output logging
   - Implements graceful shutdown on app exit

2. call_mcp_tool(server_id: u32, tool: String, args: Value) -> Result<Value, String>
   - Sends JSON-RPC request to MCP server
   - Awaits response with timeout (30s)
   - Returns tool execution result
   - Handles errors gracefully

3. kill_mcp_server(server_id: u32) -> Result<(), String>
   - Gracefully terminates MCP server process
   - Cleans up resources
   - Returns success/failure

4. get_app_config() -> Result<AppConfig, String>
   - Reads app configuration
   - Returns settings for UI

5. set_app_config(config: AppConfig) -> Result<(), String>
   - Saves app configuration
   - Persists to app data directory

Implement proper error handling, async/await, and logging throughout.
```

### 4. SSE Streaming Service (Frontend)

```typescript
// src/services/streaming.ts
import { create } from 'zustand';

interface StreamingState {
  isStreaming: boolean;
  currentMessage: string;
  error: string | null;
  
  startStream: (endpoint: string, onToken: (token: string) => void) => void;
  stopStream: () => void;
}

export const useStreaming = create<StreamingState>((set, get) => ({
  isStreaming: false,
  currentMessage: '',
  error: null,
  
  startStream: (endpoint: string, onToken: (token: string) => void) => {
    const eventSource = new EventSource(endpoint);
    
    set({ isStreaming: true, error: null });
    
    eventSource.onmessage = (event) => {
      if (event.data === '[DONE]') {
        eventSource.close();
        set({ isStreaming: false });
        return;
      }
      
      try {
        const data = JSON.parse(event.data);
        onToken(data.content);
      } catch (err) {
        console.error('Failed to parse SSE data:', err);
      }
    };
    
    eventSource.onerror = (error) => {
      console.error('SSE error:', error);
      eventSource.close();
      set({ 
        isStreaming: false, 
        error: 'Connection to backend failed' 
      });
    };
    
    // Store reference for cleanup
    (get() as any).eventSource = eventSource;
  },
  
  stopStream: () => {
    const eventSource = (get() as any).eventSource;
    if (eventSource) {
      eventSource.close();
    }
    set({ isStreaming: false });
  }
}));
```

### 5. Chat Interface Component

```typescript
// src/components/Chat/ChatInterface.tsx
import { useState } from 'react';
import { useStreaming } from '../../services/streaming';
import { useChatStore } from '../../stores/chatStore';

export function ChatInterface() {
  const [input, setInput] = useState('');
  const { messages, addMessage } = useChatStore();
  const { isStreaming, startStream, currentMessage } = useStreaming();
  
  const handleSend = async () => {
    if (!input.trim() || isStreaming) return;
    
    // Add user message
    addMessage({ role: 'user', content: input });
    setInput('');
    
    // Start streaming assistant response
    let assistantMessage = '';
    const conversationId = crypto.randomUUID();
    
    startStream(
      `http://localhost:8000/api/chat/stream?message=${encodeURIComponent(input)}&conversation_id=${conversationId}`,
      (token: string) => {
        assistantMessage += token;
        // Update UI in real-time
      }
    );
    
    // After stream completes, add full message
    addMessage({ role: 'assistant', content: assistantMessage });
  };
  
  return (
    <div className="flex flex-col h-screen bg-gray-50 dark:bg-gray-900">
      <MessageList messages={messages} />
      <MessageInput 
        value={input}
        onChange={setInput}
        onSend={handleSend}
        disabled={isStreaming}
      />
    </div>
  );
}
```

### 6. Menu Bar Integration (Tauri)

```rust
// src-tauri/src/main.rs
use tauri::{
    CustomMenuItem, SystemTray, SystemTrayEvent, SystemTrayMenu,
    Manager, GlobalShortcutManager
};

fn main() {
    let tray_menu = SystemTrayMenu::new()
        .add_item(CustomMenuItem::new("show".to_string(), "Show Margot"))
        .add_item(CustomMenuItem::new("quit".to_string(), "Quit"));
    
    let system_tray = SystemTray::new().with_menu(tray_menu);
    
    tauri::Builder::default()
        .system_tray(system_tray)
        .on_system_tray_event(|app, event| match event {
            SystemTrayEvent::MenuItemClick { id, .. } => {
                match id.as_str() {
                    "show" => {
                        let window = app.get_window("main").unwrap();
                        window.show().unwrap();
                        window.set_focus().unwrap();
                    }
                    "quit" => {
                        std::process::exit(0);
                    }
                    _ => {}
                }
            }
            _ => {}
        })
        .setup(|app| {
            // Register global shortcut (Cmd+Shift+M)
            let mut shortcut_manager = app.global_shortcut_manager();
            shortcut_manager.register("CommandOrControl+Shift+M", move || {
                // Toggle window visibility
            })?;
            
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
```

## Testing Strategy

### 1. Basic Functionality
```bash
# Development mode
npm run tauri dev

# Test SSE streaming
# Ensure FastAPI backend is running on :8000
# Send message and verify streaming works
```

### 2. Tauri Commands
```typescript
// In browser console
import { invoke } from '@tauri-apps/api/tauri';

// Test MCP server spawning
const serverId = await invoke('spawn_mcp_server', { 
  serverPath: 'path/to/mcp/server.py' 
});

// Test tool calling
const result = await invoke('call_mcp_tool', {
  serverId,
  tool: 'search_web',
  args: { query: 'test' }
});
```

### 3. Performance Testing
- Startup time: <0.5s
- Memory usage: <50MB idle
- SSE latency: Measure time-to-first-token
- Rendering: Smooth token-by-token display

## Success Criteria

- [ ] Tauri project created and running in dev mode
- [ ] Chat interface renders correctly
- [ ] SSE streaming works from FastAPI backend
- [ ] Messages display with token-by-token streaming
- [ ] Menu bar integration functional
- [ ] Global keyboard shortcut works (Cmd+Shift+M)
- [ ] Dark mode support working
- [ ] Glass effect window on macOS
- [ ] Tauri commands for MCP spawning implemented
- [ ] Build produces <5MB bundle

## Performance Targets

- Startup: <0.5 seconds
- Memory (idle): <50 MB
- Bundle size: <5 MB
- SSE latency: <100ms
- UI responsiveness: 60fps

## Dependencies

- 00-arch-001: Framework Decision ✅

## Blocks

- 00-backend-001: FastAPI Backend (for SSE endpoint)
- 00-backend-003: Firecrawl MCP (for testing MCP commands)

## References

- Tauri 2.0 docs: https://v2.tauri.app/
- React SSE guide: https://developer.mozilla.org/en-US/docs/Web/API/EventSource
- Zustand: https://github.com/pmndrs/zustand
- Tailwind CSS: https://tailwindcss.com/

## Notes

**Claude Code Development**: The entire Tauri backend (Rust) can be generated by Claude Code. Focus your effort on:
1. Describing what you need clearly
2. Testing the generated code
3. Iterating with Claude on issues

**Parallel Development**: Start this ticket in parallel with 00-backend-001. The frontend can work with mock data until backend is ready.

**Glass Effect**: macOS vibrancy/glass effect requires NSVisualEffectView integration. Claude Code can generate the necessary Objective-C bridge code.

**MCP Commands**: These are placeholders - full implementation comes in 00-backend-003 ticket. For now, just the scaffolding.
