# Margot Desktop & Browser Control

**Status:** 🚧 In Development  
**Priority:** High  
**Epic:** Enable Margot to control your Mac and browser like a human operator

---

## Overview

Desktop & Browser Control extends Margot beyond API-based tools into the physical world. Margot can now perform **any task a human can** - controlling native Mac apps, automating browser workflows, and bridging gaps where no API exists.

## Architecture

```
┌──────────────────────────────────────────────────────────────────────────┐
│                         MARGOT COORDINATOR                                │
│                        (Grok 4.1 Fast - 2M context)                       │
│                                                                           │
│  Routes tasks → API tools | Browser tools | Mac Agent                     │
└──────────────────────────────┬────────────────────────────────────────────┘
                               │
       ┌───────────────────────┼───────────────────────┐
       │                       │                       │
┌──────▼──────┐      ┌─────────▼─────────┐    ┌───────▼───────┐
│ API TOOLS   │      │ BROWSER TOOLS     │    │ MAC AGENT     │
│ (MCP)       │      │ (Playwright MCP)  │    │ (Claude CU)   │
│             │      │                   │    │               │
│ • gmail_*   │      │ • browser_navigate│    │ • Open apps   │
│ • drive_*   │      │ • browser_click   │    │ • Send texts  │
│ • github_*  │      │ • browser_type    │    │ • Finder ops  │
│ • ga4_*     │      │ • browser_snapshot│    │ • System prefs│
│ • 132+ more │      │ • browser_wait    │    │ • Any Mac app │
└─────────────┘      └─────────┬─────────┘    └───────┬───────┘
                               │                      │
                    ┌──────────▼──────────┐  ┌────────▼────────┐
                    │   HEADED BROWSER    │  │  PYAUTOGUI      │
                    │   (Chromium)        │  │  + Claude Vision│
                    │                     │  │                 │
                    │ • User can watch    │  │ • Screenshots   │
                    │ • Your cookies/     │  │ • Mouse/keyboard│
                    │   logins available  │  │ • Pixel control │
                    └─────────────────────┘  └─────────────────┘
```

## Why Two Control Methods?

### Browser Tools (Playwright MCP)
- **For:** Websites, web apps, anything in a browser
- **How:** DOM selectors, accessibility tree (no screenshots)
- **Speed:** 100-500ms per action
- **Accuracy:** ~99%
- **Cost:** Near zero (text-based, no vision API)

### Mac Agent (Claude Computer Use)
- **For:** Native Mac apps - Finder, Messages, System Preferences, Figma, etc.
- **How:** Screenshots + Claude vision → PyAutoGUI execution
- **Speed:** 2-5s per action
- **Accuracy:** 80-90%
- **Cost:** $3-15/M tokens (vision-heavy)

**The Coordinator decides:** URL or web-related → Browser tools. Native app → Mac Agent.

---

## Example Workflows

### PageSpeed Audit Workflow (Browser Tools)
```
User: "Run PageSpeed audits for gatedepot.com and create a report for the client"

Coordinator executes:
  1. browser_navigate → gatedepot.com/sitemap.xml
  2. browser_snapshot → extract all URLs
  3. FOR each URL:
     - browser_navigate → pagespeed.web.dev
     - browser_type → URL
     - browser_click → Analyze
     - browser_wait_for → results loaded
     - browser_snapshot → capture scores
  4. browser_navigate → docs.google.com/document/create
  5. browser_type → formatted report
  6. browser_click → Share → Add stakeholders
  7. Return: "Report created and shared: [link]"
```

### Text + Email Workflow (Mac Agent + API)
```
User: "Text John that the report is ready, then email him the link"

Coordinator executes:
  1. mac_control("Open Messages, send 'Report is ready!' to John")
     → Mac Agent: screenshots → finds Messages → types → sends
  2. gmail_send(to="john@...", body="Here's the link...")
     → API tool (instant)
  3. Return: "Text sent and email delivered"
```

### Mixed Workflow (Both)
```
User: "Open Figma, export the hero image, upload it to the website CMS"

Coordinator executes:
  1. mac_control("Open Figma, select hero image, export as PNG to Desktop")
     → Mac Agent handles native Figma app
  2. browser_navigate → cms.website.com/media
  3. browser_click → Upload
  4. browser_type → /Users/patrick/Desktop/hero.png
  5. browser_click → Confirm
  6. Return: "Hero image exported and uploaded"
```

---

## Implementation Tickets

| Ticket | Focus | Effort | Status |
|--------|-------|--------|--------|
| [MAC-001](./MAC-001-core-control-loop.md) | Mac Agent core loop | 3-4 days | 🟡 90% |
| [MAC-002](./MAC-002-safety-layer.md) | Safety & approvals | 1-2 days | 🔴 Not Started |
| [BROWSER-001](./BROWSER-001-playwright-integration.md) | Playwright MCP tools | 2-3 hours | 🔴 Not Started |
| [DASHBOARD-001](./DASHBOARD-001-control-center.md) | Unified control UI | 2-3 days | 🔴 Not Started |
| [MAC-003](./MAC-003-advanced-capabilities.md) | Accessibility API, workflows | Ongoing | 🔴 Not Started |

---

## Quick Start

### Browser Tools (Playwright)
```bash
# Add to Margot's MCP servers config
{
  "playwright": {
    "command": "npx",
    "args": ["@playwright/mcp@latest", "--headed"]
  }
}
```

The Coordinator can now use `browser_*` tools directly.

### Mac Agent
```python
# Coordinator invokes Mac Agent for native app tasks
result = await mac_control("Open Calculator and compute 15% of 847")
```

---

## File Structure

```
margot-backend/
├── app/
│   ├── services/
│   │   └── mac_control/          # Mac Agent (Claude Computer Use)
│   │       ├── __init__.py
│   │       ├── agent.py          # Control loop with tool_result feedback
│   │       ├── vision.py         # Claude computer-use API
│   │       ├── executor.py       # PyAutoGUI wrapper
│   │       └── prompts.py        # System prompts
│   │
│   └── mcp/
│       └── servers.json          # Includes Playwright MCP config
│
├── desktop-control/              # Tickets & documentation (this directory)
│   ├── README.md
│   ├── STATUS.md
│   ├── MAC-001-core-control-loop.md
│   ├── MAC-002-safety-layer.md
│   ├── MAC-003-advanced-capabilities.md
│   ├── BROWSER-001-playwright-integration.md
│   └── DASHBOARD-001-control-center.md
```

---

## Cost Analysis

| Task Type | Method | Cost per 20 actions |
|-----------|--------|---------------------|
| Web workflows | Playwright | ~$0.01 (text only) |
| Native Mac apps | Claude Vision | ~$0.20-0.60 |
| Mixed workflow | Smart routing | ~$0.05-0.15 |

---

## Success Criteria

- [ ] Coordinator correctly routes web tasks to browser tools
- [ ] Coordinator correctly routes native app tasks to Mac Agent
- [ ] PageSpeed audit workflow completes end-to-end
- [ ] User can watch browser actions (headed mode)
- [ ] User can approve/abort dangerous actions
- [ ] Handoffs between browser and Mac Agent work seamlessly

---

## Related Documentation

- [Margot Agent Architecture](../agents.md)
- [Deep Research Implementation](../deep-research/)
- [Microsoft Playwright MCP](https://github.com/microsoft/playwright-mcp)
- [Anthropic Computer Use](https://docs.anthropic.com/en/docs/build-with-claude/computer-use)
