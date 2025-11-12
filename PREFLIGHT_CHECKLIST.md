# Pre-Flight Checklist: Foundation Implementation Analysis

**Goal:** Get basic Tauri + FastAPI + OpenRouter foundation working tonight  
**Scope:** 00-ui-001, 00-backend-001, 00-backend-002  
**Date:** November 9, 2024

---

## ✅ What We're Building Tonight

### Minimal Viable Foundation
1. **Tauri App**: Basic chat UI that connects to backend
2. **FastAPI Backend**: SSE streaming endpoint
3. **OpenRouter Integration**: Real LLM streaming (GPT-4, Claude, gpt-oss-120b)

### Success Definition
```
User types "Hello" in Tauri app
→ Message sent to FastAPI backend
→ Backend calls OpenRouter
→ Tokens stream back via SSE
→ UI displays response token-by-token
✅ Working end-to-end!
```

---

## 🚨 Critical Blockers (Must Have Before Starting)

### 1. **OpenRouter API Key** ⚠️ CRITICAL
**Problem:** Can't test LLM integration without it  
**Solution:**
```bash
# Get key at https://openrouter.ai/keys
# Add credits: $5-10 for testing
# Save to .env file
```

**Status:** ❓ Do you have this?

### 2. **Rust Toolchain** ⚠️ REQUIRED FOR TAURI
**Problem:** Tauri requires Rust installed  
**Check:**
```bash
rustc --version  # Should show 1.70+
cargo --version  # Should show 1.70+
```

**Install if missing:**
```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
```

**Status:** ❓ Is Rust installed?

### 3. **Node.js & npm** ⚠️ REQUIRED
**Check:**
```bash
node --version   # Should be 18+ or 20+
npm --version    # Should be 9+
```

**Status:** ❓ Confirmed?

### 4. **Python 3.11+** ⚠️ REQUIRED
**Check:**
```bash
python3 --version  # Should be 3.11 or 3.12
```

**Status:** ❓ Confirmed?

---

## ⚠️ Potential Blockers (Issues We'll Hit)

### Issue #1: Tauri First-Time Setup is SLOW
**Problem:** First `npm run tauri dev` downloads 500MB+ of dependencies  
**Timeline:** 10-20 minutes on first run  
**Solution:** Start this FIRST, let it download while you work on backend  

**Workaround:**
```bash
# Terminal 1: Start Tauri (will take 15+ min first time)
cd tauri-frontend
npm install
npm run tauri dev  # Start this and LEAVE IT RUNNING

# Terminal 2: While Tauri compiles, work on backend
cd margot-backend
# ...work on FastAPI...
```

### Issue #2: CORS Will Break Things
**Problem:** Tauri uses `tauri://localhost` origin, not `http://localhost`  
**Symptoms:** 
- API calls fail with CORS errors
- Browser console shows "blocked by CORS policy"

**Solution (FastAPI):**
```python
# app/main.py
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:*",
        "tauri://localhost",  # ← CRITICAL FOR TAURI
        "http://tauri.localhost",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**Testing Hack:**
```javascript
// If CORS breaks, test backend with curl first:
curl -N http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"hi"}],"stream":true}'
```

### Issue #3: SSE EventSource Won't Work from Tauri
**Problem:** Tauri's security model may block EventSource  
**Symptoms:** EventSource connection fails silently  

**Workaround:** Use `fetch` with streaming instead:
```typescript
// Instead of EventSource
const response = await fetch('http://localhost:8000/api/chat/stream', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ messages: [...] })
});

const reader = response.body.getReader();
const decoder = new TextDecoder();

while (true) {
  const { done, value } = await reader.read();
  if (done) break;
  
  const chunk = decoder.decode(value);
  // Process SSE chunk
}
```

### Issue #4: OpenRouter Model IDs May Be Wrong
**Problem:** gpt-oss-120b path might not be correct  
**Solution:** Check actual model list first:
```bash
curl https://openrouter.ai/api/v1/models \
  -H "Authorization: Bearer $OPENROUTER_API_KEY" \
  | jq '.data[] | select(.id | contains("gpt-oss"))'
```

**Fallback:** Start with known-working models:
```python
# Use these initially
"openai/gpt-4o-mini"  # Fast, cheap, reliable
"anthropic/claude-3-5-sonnet-20241022"  # Known working
```

### Issue #5: Path Issues in Tauri Commands
**Problem:** Tauri commands need explicit type conversions  
**Common error:** "expected String, found &str"  

**Solution:**
```rust
// In Tauri commands, always use .to_string()
#[tauri::command]
fn my_command(path: String) -> Result<String, String> {
    // Do stuff
    Ok("result".to_string())  // ← Must be String, not &str
}
```

### Issue #6: Async Runtime Issues
**Problem:** Tauri uses tokio, might conflict with other async code  
**Solution:** Use `#[tokio::main]` in async Tauri commands:
```rust
#[tauri::command]
async fn async_command() -> Result<String, String> {
    // Async code here works
    Ok("done".to_string())
}
```

### Issue #7: Port Conflicts
**Problem:** 8000 might already be in use  
**Check:**
```bash
lsof -i :8000  # Check if port is in use
lsof -i :5173  # Vite dev server
```

**Solution:** Kill existing process or change ports

---

## 🎯 Smart Implementation Order (Minimize Blockers)

### Phase 1: FastAPI First (30-45 min)
**Why:** Can test backend independently with curl  
**Steps:**
```bash
# 1. Create project structure
mkdir -p margot-backend/app/{routers,services,models,middleware}
cd margot-backend

# 2. Create venv
python3 -m venv venv
source venv/bin/activate

# 3. Install deps
pip install fastapi uvicorn openai python-dotenv

# 4. Create .env
echo "OPENROUTER_API_KEY=sk-or-v1-..." > .env

# 5. Create minimal main.py + chat.py
# (Copy from tickets)

# 6. Test immediately
uvicorn app.main:app --reload

# 7. Test with curl (before Tauri)
curl -N http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"hi"}],"stream":true}'
```

**Success:** See streaming tokens from curl  
**Time:** 30-45 minutes

### Phase 2: Tauri Setup (parallel, 45-60 min)
**Why:** Can start compiling while backend works  
**Steps:**
```bash
# In separate terminal
npm create tauri-app@latest

# Choose:
# - Project name: margot-frontend
# - Framework: React
# - TypeScript: Yes
# - Package manager: npm

cd margot-frontend
npm install

# Start dev (takes 15+ min first time)
npm run tauri dev
```

**Success:** Empty Tauri window opens  
**Time:** 45-60 minutes (mostly waiting for Rust compile)

### Phase 3: Connect Them (30 min)
**Why:** Now both pieces work independently  
**Steps:**
```typescript
// src/services/api.ts
export async function sendMessage(message: string) {
  const response = await fetch('http://localhost:8000/api/chat/completions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      messages: [{ role: 'user', content: message }],
      stream: true
    })
  });
  
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  
  return {
    async *[Symbol.asyncIterator]() {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        
        const chunk = decoder.decode(value);
        const lines = chunk.split('\n');
        
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6);
            if (data === '[DONE]') return;
            
            try {
              const json = JSON.parse(data);
              yield json.content;
            } catch {}
          }
        }
      }
    }
  };
}
```

**Success:** Type in Tauri UI, see streaming response  
**Time:** 30 minutes

---

## 📋 Pre-Flight Checklist (Complete Before Starting)

### System Requirements
- [ ] Rust installed (`rustc --version` → 1.70+)
- [ ] Node.js installed (`node --version` → 18+)
- [ ] Python 3.11+ installed
- [ ] Git installed

### API Keys
- [ ] OpenRouter API key obtained
- [ ] $5-10 credits added to OpenRouter account
- [ ] Key tested with curl:
```bash
curl https://openrouter.ai/api/v1/models \
  -H "Authorization: Bearer sk-or-v1-..." \
  | grep gpt-4o-mini
```

### Project Directory
- [ ] `/Users/patrickkidwell/Desktop/Margot/` created
- [ ] claude_tickets/ folder with all tickets
- [ ] Ready to create margot-backend/ and margot-frontend/

### Environment
- [ ] Two terminal windows ready
- [ ] Text editor/IDE open (VS Code, Cursor, etc.)
- [ ] Claude Code ready for generating Rust

---

## 🚀 Estimated Timeline

### Optimistic (3-4 hours)
```
18:00 - 18:30  FastAPI setup + basic endpoint
18:30 - 19:00  OpenRouter integration + testing
19:00 - 20:00  Tauri setup (compiling) + basic UI
20:00 - 21:00  Connect frontend to backend
21:00 - 21:30  Debug CORS, SSE issues
21:30 - 22:00  Test end-to-end, celebrate! 🎉
```

### Realistic (4-6 hours)
```
18:00 - 19:00  FastAPI + OpenRouter
19:00 - 20:30  Tauri setup (slow first compile)
20:30 - 21:30  Frontend implementation
21:30 - 23:00  Integration debugging (CORS, SSE)
23:00 - 24:00  Polish and test
```

### If Things Go Wrong (6-8 hours)
```
Common time sinks:
- Rust compilation issues (1-2 hours)
- CORS debugging (30-60 min)
- SSE streaming bugs (30-60 min)
- OpenRouter model ID confusion (15-30 min)
- Python dependency conflicts (15-30 min)
```

---

## 🎯 Minimum Success Criteria for Tonight

### Must Have (MVP)
- [x] FastAPI running on :8000
- [x] OpenRouter integration working
- [x] Tauri app compiles and opens
- [x] Can type message in UI
- [x] Message reaches backend
- [x] Response streams back
- [x] Tokens display in UI

### Nice to Have (If Time)
- [ ] Dark mode
- [ ] Message history (in-memory)
- [ ] Multiple models selector
- [ ] Error handling UI
- [ ] Loading states

### Skip for Tonight
- ❌ Menu bar integration
- ❌ Global hotkey
- ❌ Glass effects
- ❌ MCP server spawning
- ❌ Persistence
- ❌ Memory system

---

## 🛟 Emergency Shortcuts (If Running Out of Time)

### Option 1: Skip Tauri, Use Web UI
```bash
# If Tauri is taking too long
cd margot-backend
python -m http.server 3000 --directory frontend

# Create simple frontend/index.html with fetch API
# Test end-to-end without Tauri compilation
```

### Option 2: Mock OpenRouter
```python
# If OpenRouter issues, use mock for now
async def stream_completion(messages, model):
    for word in "Hello from Margot!".split():
        yield word + " "
        await asyncio.sleep(0.1)
```

### Option 3: Simplify Tauri
```rust
// Skip complex commands, just open window
fn main() {
    tauri::Builder::default()
        .run(tauri::generate_context!())
        .expect("error while running");
}
```

---

## 🔍 Debugging Guide

### FastAPI Not Starting
```bash
# Check Python version
python3 --version

# Check if port is free
lsof -i :8000

# Check dependencies
pip list | grep fastapi

# Run with debug
uvicorn app.main:app --reload --log-level debug
```

### Tauri Not Compiling
```bash
# Check Rust
rustc --version
cargo --version

# Clean and rebuild
cd margot-frontend
cargo clean
npm run tauri dev

# Check Tauri CLI
npm install -g @tauri-apps/cli
```

### CORS Errors
```bash
# Test backend first with curl
curl http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"test"}]}'

# Check CORS middleware in FastAPI
# Verify allow_origins includes tauri://localhost
```

### SSE Not Streaming
```bash
# Test SSE format
curl -N http://localhost:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[...],"stream":true}' \
  | head -20

# Should see: data: {...}\n\n format
```

---

## 📝 Notes for Claude Code

When using Claude Code to generate Tauri code:

**Good Prompts:**
```
"Create a Tauri command that spawns a Python subprocess
and reads its stdout line by line"

"Implement SSE streaming in React using fetch API with
error handling and automatic reconnection"

"Set up FastAPI with CORS for Tauri desktop app"
```

**What Claude Code Excels At:**
- Rust async/await boilerplate
- Tauri command scaffolding
- Error handling patterns
- Type definitions

**What You Should Review:**
- Security (Tauri allowlist)
- API endpoints (make sure they match frontend)
- Environment variables (are they loaded?)

---

## ✅ Final Go/No-Go Decision

### GREEN LIGHT (Start Building) If:
- ✅ All system requirements installed
- ✅ OpenRouter API key ready
- ✅ 4-6 hours available tonight
- ✅ Comfortable with debugging
- ✅ Both terminals ready

### YELLOW LIGHT (Proceed with Caution) If:
- ⚠️ Missing Rust (can install quickly)
- ⚠️ Missing OpenRouter key (can get in 5 min)
- ⚠️ Only 2-3 hours available (do backend only)

### RED LIGHT (Don't Start Tonight) If:
- 🛑 Less than 2 hours available
- 🛑 Multiple system dependencies missing
- 🛑 No OpenRouter key and can't get one
- 🛑 Internet connection unstable (big downloads needed)

---

## 🎯 Recommended Approach for Tonight

### Conservative (Guaranteed Success)
**Just do backend (2-3 hours):**
1. FastAPI setup (45 min)
2. OpenRouter integration (30 min)
3. Test with curl extensively (45 min)
4. Save Tauri for tomorrow

**Benefit:** Solid foundation, fully tested backend

### Aggressive (Full Stack)
**Do everything (5-6 hours):**
1. FastAPI + OpenRouter (1.5 hours)
2. Tauri setup (2 hours)
3. Integration (2 hours)
4. Testing & polish (0.5 hour)

**Benefit:** Complete working MVP tonight

### Balanced (Recommended)
**Backend + Simple UI (3-4 hours):**
1. FastAPI + OpenRouter (1.5 hours)
2. Simple HTML/JS frontend (1 hour)
3. Test thoroughly (1 hour)
4. Do Tauri tomorrow with fresh energy

**Benefit:** End-to-end working tonight, professional UI tomorrow

---

## Summary: Before You Type `npm create`...

**Answer these:**
1. ❓ Is Rust installed? (`rustc --version`)
2. ❓ Do you have OpenRouter key with credits?
3. ❓ Are you ready for 4-6 hours of work?
4. ❓ Do you have 2 terminal windows ready?
5. ❓ Is `/Users/patrickkidwell/Desktop/Margot/` created?

**If all YES → Let's build! 🚀**

**If any NO → Address it first, or start smaller (just backend)**
