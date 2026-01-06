# Desktop & Browser Control - Status

**Last Updated:** January 5, 2025

---

## Quick Summary

| Component | Status | What It Does |
|-----------|--------|--------------|
| **Mac Agent** | ✅ Complete | Controls native Mac apps via Claude vision |
| **Browser Tools** | ✅ Complete | Web automation via Playwright MCP |
| **Safety Layer** | 🔴 Not Started | Approval flow for risky actions |
| **Dashboard** | 🔴 Not Started | UI to watch and control automation |

---

## Architecture

```
┌──────────────────────────────────────────────────────────────────────────┐
│                         MARGOT COORDINATOR                                │
│                        (Grok 4.1 Fast - 2M context)                       │
│                                                                           │
│  132+ API tools + Browser tools + Mac Agent invocation                    │
└──────────────────────────────────────────────────────────────────────────┘
                               │
       ┌───────────────────────┼───────────────────────┐
       │                       │                       │
       ▼                       ▼                       ▼
┌─────────────┐      ┌─────────────────┐      ┌───────────────┐
│ API TOOLS   │      │ BROWSER TOOLS   │      │ MAC AGENT     │
│ (existing)  │      │ (Playwright MCP)│      │ (Claude CU)   │
│             │      │                 │      │               │
│ Just tools  │      │ Just tools      │      │ Separate loop │
│ Coordinator │      │ Coordinator     │      │ Vision-based  │
│ calls them  │      │ calls them      │      │ Screenshots   │
└─────────────┘      └────────┬────────┘      └───────┬───────┘
                              │                       │
                              ▼                       ▼
                     ┌────────────────┐      ┌───────────────┐
                     │ Headed Browser │      │ PyAutoGUI     │
                     │ (user watches) │      │ (mouse/keys)  │
                     └────────────────┘      └───────────────┘
```

**Key Insight:** Browser tools are just MCP tools the Coordinator calls directly. Only Mac Agent needs its own control loop (because of Claude's vision + tool_result conversation pattern).

---

## Ticket Status

### MAC-001: Core Control Loop
**Status:** ✅ Complete
**Completed:** January 5, 2025

What's done:
- [x] Screenshot capture (PyAutoGUI/PIL)
- [x] Claude Computer Use API integration (Sonnet 4.5)
- [x] Action execution (click, type, key, hotkey, scroll)
- [x] Agent control loop with step callbacks
- [x] **Conversation state management** - tool_result feedback loop working
- [x] Multi-monitor support (locked to 3440x1440)
- [x] Screenshot scaling with coordinate correction
- [x] Test with Calculator app ✅ (15% tip calculation works)

What's remaining:
- [ ] Test with Messages app
- [ ] Test with Finder

### BROWSER-001: Playwright Integration
**Status:** ✅ Complete
**Completed:** January 5, 2025

What's done:
- [x] Created `playwright_client.py` - MCP client with stdio transport
- [x] 22 browser tools discovered: navigate, snapshot, click, type, press_key, etc.
- [x] Updated `tool_router.py` with `browser_` prefix routing
- [x] Updated `tool_definitions.py` with browser tool definitions
- [x] 10MB buffer limit for large page snapshots
- [x] 3-second startup delay for server initialization
- [x] Request serialization lock for stdio protocol
- [x] Test with Google search ✅ (navigate, type, enter, get results)

Tools available:
- `browser_navigate`, `browser_navigate_back`
- `browser_snapshot`, `browser_take_screenshot`
- `browser_click`, `browser_type`, `browser_press_key`
- `browser_select_option`, `browser_hover`, `browser_drag`
- `browser_tabs`, `browser_close`, `browser_resize`
- `browser_wait_for`, `browser_fill_form`
- `browser_evaluate`, `browser_run_code`, `browser_network_requests`

### MAC-002: Safety Layer
**Status:** 🔴 Not Started  
**Depends on:** MAC-001 working

Risk assessment + approval flow for:
- Checkout/payment pages
- Social media posting
- Messages app
- Destructive actions (delete, remove)

### MAC-003: Advanced Capabilities
**Status:** 🔴 Not Started  
**Depends on:** MAC-002

Future enhancements:
- macOS Accessibility API for precise element finding
- Workflow recording/replay
- Procedural memory for learned tasks
- OCR fallback for text finding

### DASHBOARD-001: Control Center
**Status:** 🔴 Not Started  
**Depends on:** MAC-001, BROWSER-001

Unified UI showing:
- Current activity status
- Screenshot stream (Mac Agent only)
- Action log
- Approval dialogs
- Abort controls

---

## Next Steps

1. ~~**Fix MAC-001 conversation loop**~~ ✅ Done
2. ~~**Test Mac Agent with Calculator**~~ ✅ Done (15% tip calculation)
3. ~~**Add BROWSER-001**~~ ✅ Done (Playwright MCP integration)
4. **Test Mac Agent with Messages** - Send texts
5. **Add MAC-002 Safety Layer** - Before production use
6. **Add DASHBOARD-001** - Control center UI

---

## Cost Analysis

| Control Method | Cost per 20 actions | Best For |
|----------------|---------------------|----------|
| Browser Tools (Playwright) | ~$0.01 | Websites, web apps |
| Mac Agent (Claude Vision) | ~$0.20-0.60 | Native Mac apps |
| API Tools (existing) | ~$0.01 | Services with APIs |

**Recommendation:** Use Browser Tools for anything in a browser. Reserve Mac Agent for native apps without web versions.

---

## Files

```
margot/computer-use/                       # Tickets & documentation
├── README.md                              # Architecture overview
├── STATUS.md                              # This file
├── MAC-001-core-control-loop.md           # Mac Agent implementation ✅
├── MAC-002-safety-layer.md                # Safety & approvals
├── MAC-003-advanced-capabilities.md       # Future enhancements
├── BROWSER-001-playwright-integration.md  # Playwright MCP setup
└── DASHBOARD-001-control-center.md        # Control center UI
```

```
margot-backend/app/services/mac_control/   # Mac Agent code ✅
├── __init__.py
├── agent.py                               # MacAgent class with control loop
├── vision.py                              # ClaudeComputerUse API integration
├── executor.py                            # PyAutoGUI + multi-monitor support
└── prompts.py                             # MAC_AGENT_SYSTEM_PROMPT

margot-backend/app/mcp/tools/mac_control.py  # Coordinator tool definition
margot-backend/app/mcp/playwright_client.py  # Playwright MCP client ✅
```
