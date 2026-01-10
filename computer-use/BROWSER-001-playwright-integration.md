# BROWSER-001: Playwright MCP Integration

**Status:** 🔴 Not Started  
**Priority:** P1 - High  
**Effort:** 2-3 hours  
**Dependencies:** None

---

## Objective

Add Playwright MCP tools to Margot's Coordinator for fast, reliable browser automation. This is **not** a separate agent - just additional tools the Coordinator can use directly.

## Why Playwright Tools (Not Mac Agent) for Browsers

| Aspect | Mac Agent (Claude Vision) | Playwright Tools |
|--------|---------------------------|------------------|
| **How it works** | Screenshot → guess coordinates | DOM selectors, accessibility tree |
| **Speed** | 2-5s per action | 100-500ms per action |
| **Accuracy** | 80-90% | ~99% |
| **Cost** | $3-15/M (vision) | ~$0 (text only) |
| **Dynamic content** | Struggles with carousels, SPAs | Handles perfectly |

**For any browser task, Playwright tools are faster, cheaper, and more reliable.**

---

## Architecture

Playwright tools integrate directly into the Coordinator - no separate agent needed:

```
┌──────────────────────────────────────────────────────────────┐
│                    MARGOT COORDINATOR                         │
│                   (Grok 4.1 Fast)                             │
│                                                               │
│  Existing tools:           New tools:                         │
│  • gmail_send             • browser_navigate                  │
│  • drive_create           • browser_click                     │
│  • github_*               • browser_type                      │
│  • ga4_query              • browser_snapshot                  │
│  • 132+ more...           • browser_wait_for                  │
│                           • browser_press_key                 │
└──────────────────────────────┬────────────────────────────────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │   PLAYWRIGHT MCP     │
                    │   (MCP Server)       │
                    │                      │
                    │   Headed Chromium    │
                    │   (User can watch)   │
                    └──────────────────────┘
```

---

## Implementation

### Step 1: Install Playwright MCP

```bash
# Install globally
npm install -g @playwright/mcp

# Or use npx (auto-installs latest)
npx @playwright/mcp@latest --help
```

### Step 2: Add to MCP Server Configuration

Add to Margot's MCP servers config (e.g., `mcp_servers.json`):

```json
{
  "playwright": {
    "command": "npx",
    "args": [
      "@playwright/mcp@latest",
      "--headed"
    ]
  }
}
```

**Flags:**
- `--headed`: Show browser window (user can watch)
- `--user-data-dir <path>`: Use existing Chrome profile (cookies, logins)
- `--viewport-size 1280x720`: Set window size

### Step 3: Optional - Use Your Chrome Profile

To keep your logged-in sessions (Netflix, Gmail, etc.):

```json
{
  "playwright": {
    "command": "npx",
    "args": [
      "@playwright/mcp@latest",
      "--headed",
      "--user-data-dir",
      "/Users/user/margot-browser-profile"
    ]
  }
}
```

**Note:** Create a separate profile to avoid conflicts with your running Chrome.

---

## Available Tools

Once configured, the Coordinator has access to:

### Navigation
| Tool | Description |
|------|-------------|
| `browser_navigate` | Go to URL |
| `browser_navigate_back` | Go back |
| `browser_navigate_forward` | Go forward |

### Interaction
| Tool | Description |
|------|-------------|
| `browser_click` | Click element by text, selector, or ref |
| `browser_type` | Type in input field |
| `browser_select_option` | Select dropdown option |
| `browser_press_key` | Press keyboard key |

### Observation
| Tool | Description |
|------|-------------|
| `browser_snapshot` | Get accessibility tree (structured page content) |
| `browser_screenshot` | Take visual screenshot |

### Waiting
| Tool | Description |
|------|-------------|
| `browser_wait_for` | Wait for element/state |

### Tab Management
| Tool | Description |
|------|-------------|
| `browser_tab_new` | Open new tab |
| `browser_tab_close` | Close tab |
| `browser_tab_list` | List all tabs |
| `browser_tab_select` | Switch tabs |

---

## Coordinator System Prompt Update

Add to the Coordinator's system prompt:

```markdown
## Browser Tools

You have Playwright browser tools for web automation. Use these for ANY browser/website task.

**Use browser tools for:**
- Websites (Netflix, Twitter, Amazon, etc.)
- Web apps (Google Docs, Figma web, Canva)
- Any task involving a browser

**Use mac_control for:**
- Native Mac apps (Messages, Finder, System Preferences)
- Desktop applications NOT in a browser

### Workflow Pattern

1. `browser_navigate` - Go to the URL
2. `browser_snapshot` - See page structure (accessibility tree)
3. `browser_click` / `browser_type` - Interact with elements
4. `browser_wait_for` - Wait for loading if needed
5. Repeat until done

### Example: Netflix

User: "Play Stranger Things on Netflix"

1. browser_navigate(url="https://netflix.com")
2. browser_snapshot() → see page structure
3. browser_click(element="Search")
4. browser_type(element="Search", text="Stranger Things")
5. browser_press_key(key="Enter")
6. browser_wait_for(text="Stranger Things")
7. browser_click(element="Stranger Things")
8. browser_click(element="Play")
```

---

## Example Workflows

### PageSpeed Audit

```
User: "Run PageSpeed tests for gatedepot.com and document the results"

Coordinator:
1. browser_navigate(url="https://gatedepot.com/sitemap.xml")
2. browser_snapshot() → extract URLs
3. FOR each URL:
   - browser_navigate(url="https://pagespeed.web.dev")
   - browser_type(element="URL input", text=url)
   - browser_click(element="Analyze")
   - browser_wait_for(text="Performance")
   - browser_snapshot() → capture scores
4. browser_navigate(url="https://docs.google.com")
5. browser_click(element="Blank document")
6. browser_type(text="PageSpeed Report\n\n...")
7. browser_click(element="Share")
```

### Social Media Post

```
User: "Post 'Hello world!' on Twitter"

Coordinator:
1. browser_navigate(url="https://twitter.com")
2. browser_snapshot()
3. browser_click(element="Post" or "What's happening")
4. browser_type(text="Hello world!")
5. browser_click(element="Post") 
6. Return: "Posted to Twitter"
```

---

## Testing

### Manual Test

```bash
# Start Playwright MCP server
npx @playwright/mcp@latest --headed --port 8931

# Server is now running, browser opens
# Test with MCP client or curl
```

### Integration Test

Have the Coordinator execute:
```
"Go to google.com and search for 'Anthropic Claude'"
```

Expected:
1. Browser opens (headed)
2. Navigates to google.com
3. Types in search box
4. Presses Enter
5. Results appear

---

## Success Criteria

- [ ] Playwright MCP server starts with Margot
- [ ] Browser window visible (headed mode)
- [ ] `browser_navigate` works
- [ ] `browser_snapshot` returns accessibility tree
- [ ] `browser_click` finds and clicks elements
- [ ] `browser_type` enters text
- [ ] Netflix workflow completes successfully
- [ ] Coordinator correctly uses browser tools for web tasks

---

## Safety Notes

Same safety considerations as Mac Agent (will be implemented in MAC-002):

| Risk | Mitigation |
|------|------------|
| Accidental purchases | Detect checkout pages |
| Posting to social media | Require approval |
| Sensitive forms | Detect password/payment fields |

For now, the user can watch the headed browser and interrupt if needed.

---

## Cost

**Near zero.** Playwright tools are text-based (accessibility tree). No vision API calls, no screenshots sent to LLMs.

| Approach | Cost per 20 actions |
|----------|---------------------|
| Mac Agent (Claude Vision) | ~$0.20-0.60 |
| **Playwright Tools** | **~$0.01** |

---

## References

- [Microsoft Playwright MCP](https://github.com/microsoft/playwright-mcp)
- [Playwright MCP Tools](https://github.com/microsoft/playwright-mcp#tools)
- [MCP Protocol](https://modelcontextprotocol.io/)
