# BROWSER-002: Chrome Integration & Chat UI Controls

**Status:** 🔴 Not Started  
**Priority:** P1 - High  
**Effort:** 1 day  
**Dependencies:** BROWSER-001 ✅

---

## Objective

1. Connect Playwright to user's actual Chrome browser (not separate Chromium)
2. Add "Use Computer" and "Browser Agent" buttons to chat bar + menu
3. User explicitly chooses when to use these capabilities (no autonomous tool selection)

---

## Part A: Chrome CDP Connection

### How It Works

Chrome DevTools Protocol (CDP) lets external tools control Chrome. Only the Chrome instance launched with the flag is controllable - other Chrome windows/profiles remain private.

```
┌─────────────────────────────────────────────────────────────┐
│                     YOUR CHROME PROFILES                     │
│                                                              │
│  ┌──────────────────┐    ┌──────────────────┐               │
│  │ Personal Profile │    │ "Margot" Profile │               │
│  │                  │    │                  │               │
│  │ • Normal launch  │    │ • Launch w/ CDP  │               │
│  │ • Private        │    │ • Margot controls│               │
│  │ • Margot can't   │    │ • Work logins    │               │
│  │   see this       │    │ • PageSpeed, etc │               │
│  └──────────────────┘    └────────┬─────────┘               │
│                                   │                          │
│                                   ▼                          │
│                          localhost:9222                      │
│                                   │                          │
│                                   ▼                          │
│                          ┌───────────────┐                   │
│                          │  Playwright   │                   │
│                          │  MCP Server   │                   │
│                          └───────────────┘                   │
└─────────────────────────────────────────────────────────────┘
```

### Setup (One-Time)

#### Step 1: Create a "Margot" Chrome Profile (Optional but Recommended)

1. Open Chrome → Click profile icon (top right) → "Add"
2. Name it "Margot" or "Work"
3. Log into accounts Margot needs (Google, client sites, etc.)

#### Step 2: Create Launch Alias

```bash
# Add to ~/.zshrc

# Launch your Margot/Work profile with CDP enabled
alias margot-chrome='/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222 --profile-directory="Profile 2"'

# To find your profile directory name:
# ls ~/Library/Application\ Support/Google/Chrome/ | grep Profile
```

Or without a specific profile (uses last-used profile):
```bash
alias margot-chrome='/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome --remote-debugging-port=9222'
```

#### Step 3: Usage

```bash
# When you want Margot to do browser tasks:
margot-chrome

# Your regular Chrome (personal) - launch normally from Dock
# Margot cannot see or control it
```

### Update Playwright MCP Config

Change from headed Chromium to CDP connection:

```json
{
  "playwright": {
    "command": "npx",
    "args": [
      "@playwright/mcp@latest",
      "--cdp-endpoint", "http://localhost:9222"
    ]
  }
}
```

**File:** `margot-backend/app/mcp/servers.json` (or wherever MCP servers are configured)

### Connection Verification

```python
# app/services/browser_control/connection.py

import aiohttp
from typing import Optional
import logging

logger = logging.getLogger(__name__)

CDP_PORT = 9222
CDP_URL = f"http://localhost:{CDP_PORT}"


async def check_chrome_connection() -> dict | None:
    """
    Check if Chrome is running with CDP enabled.
    
    Returns:
        Browser info dict if connected, None if not available.
    """
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{CDP_URL}/json/version",
                timeout=aiohttp.ClientTimeout(total=2)
            ) as resp:
                if resp.status == 200:
                    info = await resp.json()
                    logger.info(f"Chrome connected: {info.get('Browser', 'Unknown')}")
                    return info
    except aiohttp.ClientError as e:
        logger.debug(f"Chrome CDP not available: {e}")
    except Exception as e:
        logger.warning(f"Unexpected error checking Chrome: {e}")
    
    return None


async def get_open_tabs() -> list[dict]:
    """Get list of open Chrome tabs."""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                f"{CDP_URL}/json/list",
                timeout=aiohttp.ClientTimeout(total=2)
            ) as resp:
                if resp.status == 200:
                    tabs = await resp.json()
                    # Filter to actual pages (not extensions, devtools, etc.)
                    return [t for t in tabs if t.get("type") == "page"]
    except:
        pass
    return []


async def get_active_tab() -> dict | None:
    """Get the currently focused tab."""
    tabs = await get_open_tabs()
    # CDP doesn't directly tell us which is focused, 
    # but the first one is usually most recent
    return tabs[0] if tabs else None
```

### Error Handling in Tool Execution

```python
# app/mcp/tools/browser_tools.py

from app.services.browser_control.connection import check_chrome_connection

CHROME_NOT_CONNECTED_ERROR = {
    "success": False,
    "error": "Chrome not connected",
    "message": "Launch Chrome with CDP enabled to use browser tools.",
    "instructions": [
        "Run: margot-chrome (if you set up the alias)",
        "Or: /Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome --remote-debugging-port=9222",
    ],
    "tip": "Add alias to ~/.zshrc for convenience: alias margot-chrome='...'"
}


async def execute_browser_tool(tool_name: str, params: dict) -> dict:
    """Execute a browser tool with connection check."""
    
    # Verify Chrome is connected
    connection = await check_chrome_connection()
    if not connection:
        return CHROME_NOT_CONNECTED_ERROR
    
    # Execute the tool via MCP
    try:
        result = await mcp_client.call_tool(tool_name, params)
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e)}
```

---

## Part B: Chat Bar UI

### Design

Add control mode buttons to the chat input area:

```
┌─────────────────────────────────────────────────────────────────────┐
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ Message Margot...                                            │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                                                                      │
│  [+]  [🖥️ Computer]  [🌐 Browser]                        [Send ➤]   │
│                                                                      │
└─────────────────────────────────────────────────────────────────────┘

When "Browser" is selected (highlighted):
┌─────────────────────────────────────────────────────────────────────┐
│                                                                      │
│  ┌──────────────────────────────────────────────────────────────┐   │
│  │ 🌐 Run PageSpeed audit for gatedepot.com...                  │   │
│  └──────────────────────────────────────────────────────────────┘   │
│                                                                      │
│  [+]  [🖥️ Computer]  [🌐 Browser ✓]                      [Send ➤]   │
│        └─ gray        └─ highlighted                                 │
└─────────────────────────────────────────────────────────────────────┘
```

### Plus Menu (Expanded)

```
┌─────────────────────────────────────────────────────────────────────┐
│  [+] ▼                                                               │
│  ┌────────────────────────┐                                          │
│  │ 📎 Upload File         │                                          │
│  │ 🖼️ Upload Image        │                                          │
│  │ ───────────────────    │                                          │
│  │ 🖥️ Use Computer        │  ← Control native Mac apps               │
│  │ 🌐 Browser Agent       │  ← Control Chrome browser                │
│  │ 🔬 Deep Research       │  ← Multi-researcher analysis             │
│  └────────────────────────┘                                          │
└─────────────────────────────────────────────────────────────────────┘
```

### Component Implementation

```tsx
// components/ChatInput/ControlModeButtons.tsx

import { Monitor, Globe } from 'lucide-react';
import { cn } from '@/lib/utils';

type ControlMode = 'none' | 'computer' | 'browser';

interface ControlModeButtonsProps {
  activeMode: ControlMode;
  onModeChange: (mode: ControlMode) => void;
  browserConnected: boolean;
}

export function ControlModeButtons({ 
  activeMode, 
  onModeChange,
  browserConnected 
}: ControlModeButtonsProps) {
  
  const handleClick = (mode: ControlMode) => {
    // Toggle off if clicking active mode, otherwise switch
    onModeChange(activeMode === mode ? 'none' : mode);
  };

  return (
    <div className="flex items-center gap-1">
      {/* Computer Control Button */}
      <button
        onClick={() => handleClick('computer')}
        className={cn(
          "flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-sm transition-colors",
          activeMode === 'computer'
            ? "bg-green-600/20 text-green-400 border border-green-600/50"
            : "text-neutral-400 hover:text-neutral-200 hover:bg-neutral-800"
        )}
        title="Control native Mac applications"
      >
        <Monitor className="w-4 h-4" />
        <span>Computer</span>
      </button>

      {/* Browser Control Button */}
      <button
        onClick={() => handleClick('browser')}
        className={cn(
          "flex items-center gap-1.5 px-2.5 py-1.5 rounded-md text-sm transition-colors",
          activeMode === 'browser'
            ? "bg-blue-600/20 text-blue-400 border border-blue-600/50"
            : "text-neutral-400 hover:text-neutral-200 hover:bg-neutral-800",
          !browserConnected && "opacity-50"
        )}
        title={browserConnected 
          ? "Control Chrome browser" 
          : "Chrome not connected - launch with margot-chrome"
        }
      >
        <Globe className="w-4 h-4" />
        <span>Browser</span>
        {!browserConnected && (
          <span className="w-2 h-2 rounded-full bg-red-500" title="Not connected" />
        )}
      </button>
    </div>
  );
}
```

### Browser Connection Status Hook

```tsx
// hooks/useBrowserConnection.ts

import { useState, useEffect } from 'react';

interface BrowserStatus {
  connected: boolean;
  browser?: string;
  tabCount?: number;
}

export function useBrowserConnection(pollInterval = 5000) {
  const [status, setStatus] = useState<BrowserStatus>({ connected: false });

  useEffect(() => {
    const checkConnection = async () => {
      try {
        const res = await fetch('/api/browser/status');
        if (res.ok) {
          const data = await res.json();
          setStatus({
            connected: data.connected,
            browser: data.browser,
            tabCount: data.tabCount,
          });
        }
      } catch {
        setStatus({ connected: false });
      }
    };

    checkConnection();
    const interval = setInterval(checkConnection, pollInterval);
    return () => clearInterval(interval);
  }, [pollInterval]);

  return status;
}
```

### Backend Status Endpoint

```python
# app/api/routes/browser.py

from fastapi import APIRouter
from app.services.browser_control.connection import check_chrome_connection, get_open_tabs

router = APIRouter(prefix="/api/browser", tags=["browser"])


@router.get("/status")
async def browser_status():
    """Check if Chrome is connected and ready."""
    connection = await check_chrome_connection()
    
    if not connection:
        return {
            "connected": False,
            "message": "Chrome not running with CDP enabled"
        }
    
    tabs = await get_open_tabs()
    
    return {
        "connected": True,
        "browser": connection.get("Browser", "Chrome"),
        "tabCount": len(tabs),
        "activeTab": tabs[0].get("title") if tabs else None
    }
```

---

## Part C: Message Context Injection

When user selects a control mode, prepend context to their message so the Coordinator knows which tools to use.

### Chat Input Integration

```tsx
// components/ChatInput/index.tsx

const [controlMode, setControlMode] = useState<ControlMode>('none');

const handleSend = () => {
  let messageToSend = inputValue;
  
  // Prepend control mode context
  if (controlMode === 'computer') {
    messageToSend = `[MAC CONTROL MODE]\n${inputValue}`;
  } else if (controlMode === 'browser') {
    messageToSend = `[BROWSER CONTROL MODE]\n${inputValue}`;
  }
  
  onSendMessage(messageToSend);
  
  // Reset mode after sending
  setControlMode('none');
  setInputValue('');
};
```

### Coordinator System Prompt Addition

```markdown
## Control Modes

The user may prefix their message with a control mode indicator:

### [MAC CONTROL MODE]
User wants you to use the `mac_control` tool to control native Mac applications.
- Use this for: Finder, Messages, System Preferences, desktop apps
- Do NOT use browser tools in this mode

### [BROWSER CONTROL MODE]  
User wants you to use `browser_*` tools to control their Chrome browser.
- Use this for: websites, web apps, browser automation
- Do NOT use mac_control in this mode
- If Chrome is not connected, inform the user to launch it with `margot-chrome`

When a control mode is specified, use ONLY that control method. Do not decide autonomously - follow the user's explicit choice.
```

---

## Part D: Connection Status Indicator (Optional Enhancement)

Show persistent indicator in UI when Chrome is/isn't connected:

```tsx
// components/StatusBar/BrowserIndicator.tsx

export function BrowserIndicator() {
  const { connected, tabCount } = useBrowserConnection();
  
  if (!connected) {
    return (
      <div 
        className="flex items-center gap-1.5 text-xs text-neutral-500"
        title="Launch Chrome with: margot-chrome"
      >
        <div className="w-2 h-2 rounded-full bg-neutral-600" />
        <span>Browser offline</span>
      </div>
    );
  }
  
  return (
    <div className="flex items-center gap-1.5 text-xs text-green-500">
      <div className="w-2 h-2 rounded-full bg-green-500" />
      <span>Chrome ({tabCount} tabs)</span>
    </div>
  );
}
```

---

## Implementation Checklist

### Backend
- [ ] Create `app/services/browser_control/connection.py` with CDP check functions
- [ ] Add `/api/browser/status` endpoint
- [ ] Update Playwright MCP config to use `--cdp-endpoint`
- [ ] Add connection check before browser tool execution
- [ ] Update Coordinator system prompt with control mode instructions

### Frontend
- [ ] Create `ControlModeButtons` component
- [ ] Create `useBrowserConnection` hook
- [ ] Add control mode buttons to chat input area
- [ ] Add control modes to + menu
- [ ] Implement message context injection on send
- [ ] Add browser connection status indicator (optional)

### Documentation
- [ ] Update README with Chrome setup instructions
- [ ] Add alias setup to onboarding/setup docs

---

## Testing

### Chrome Connection
```bash
# Terminal 1: Launch Chrome with CDP
margot-chrome

# Terminal 2: Verify CDP is working
curl http://localhost:9222/json/version
# Should return browser info JSON
```

### UI Flow
1. Launch Chrome normally (personal) → Browser indicator shows "offline"
2. Launch with `margot-chrome` → Indicator turns green
3. Click "Browser" button → Highlights
4. Type "Go to google.com" → Sends with `[BROWSER CONTROL MODE]` prefix
5. Margot uses browser_navigate tool
6. Mode resets after send

### Isolation Test
1. Open personal Chrome (normal launch) with sensitive tabs
2. Launch `margot-chrome` (work profile)
3. Ask Margot to "list my open tabs"
4. Verify it only sees work profile tabs, not personal

---

## Success Criteria

- [ ] Playwright connects to user's Chrome (not separate Chromium)
- [ ] Personal Chrome remains private (not controllable)
- [ ] UI shows browser connection status
- [ ] "Computer" and "Browser" buttons work in chat bar
- [ ] Control mode context correctly injected in messages
- [ ] Coordinator respects explicit mode selection
- [ ] Helpful error when Chrome not connected

---

## Security Notes

- CDP only exposes the Chrome instance launched with the flag
- Other Chrome profiles/windows are completely isolated
- No automatic Chrome restart (user controls when Margot has access)
- Recommend dedicated "Margot" profile for work tasks
