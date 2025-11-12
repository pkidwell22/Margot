# 🎯 EXTERNAL SYSTEM PROMPT IMPLEMENTATION

## MISSION

Load system prompts from external text files instead of hardcoding them in `chat.py`.

**Benefits:**
- ✅ Easy to edit prompts without touching code
- ✅ Version control friendly
- ✅ Non-technical team can edit prompts
- ✅ Test multiple prompt versions easily
- ✅ Cleaner code separation

---

## 📁 STRUCTURE CREATED

```
/Users/patrickkidwell/Desktop/Margot/margot-backend/
├── prompts/
│   ├── README.md              # Documentation
│   ├── coordinator.txt        # Main prompt (USE THIS)
│   └── writer.txt            # Future writer model
└── app/
    └── routers/
        └── chat.py           # MODIFY THIS FILE
```

---

## 🛠️ IMPLEMENTATION FOR CLAUDE CODE

**File to modify:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py`

### STEP 1: Add Imports at Top

```python
"""Chat completion endpoints with tool calling support."""
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
from app.services.llm_service import LLMService
from app.services.firecrawl_service import FirecrawlService
import json
import logging
import os  # ← ADD THIS
from pathlib import Path  # ← ADD THIS

logger = logging.getLogger(__name__)
```

### STEP 2: Load Prompt at Module Level

Add this RIGHT AFTER the logger setup (around line 12):

```python
logger = logging.getLogger(__name__)

# ===== ADD THIS SECTION =====
# Load system prompt from external file
PROMPTS_DIR = Path(__file__).parent.parent / "prompts"
COORDINATOR_PROMPT_FILE = PROMPTS_DIR / "coordinator.txt"

def load_system_prompt(prompt_file: Path) -> str:
    """Load system prompt from file."""
    try:
        with open(prompt_file, "r", encoding="utf-8") as f:
            prompt = f.read().strip()
        logger.info(f"Loaded system prompt from {prompt_file.name} ({len(prompt)} chars)")
        return prompt
    except FileNotFoundError:
        logger.error(f"System prompt file not found: {prompt_file}")
        # Fallback to minimal prompt
        return "You are Margot, an intelligent AI assistant."
    except Exception as e:
        logger.error(f"Error loading system prompt: {e}")
        return "You are Margot, an intelligent AI assistant."

# Load prompt once at startup
SYSTEM_PROMPT = load_system_prompt(COORDINATOR_PROMPT_FILE)
# ===== END NEW SECTION =====

router = APIRouter(prefix="/chat", tags=["chat"])
llm_service = LLMService()
search_service = FirecrawlService()
```

### STEP 3: Use the Loaded Prompt

In the `create_completion()` function, find where the system prompt gets added.

**CURRENT CODE (after your consistency fix):**
```python
@router.post("/completions")
async def create_completion(request: ChatRequest):
    messages = [msg.model_dump() for msg in request.messages]
    
    # Add system prompt if not present
    if not messages or messages[0]["role"] != "system":
        SYSTEM_PROMPT = """You are Margot, an intelligent AI assistant with web search capabilities.
        
CRITICAL RULES FOR SEARCH:
..."""  # ← This hardcoded prompt
        
        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})
```

**NEW CODE (loading from file):**
```python
@router.post("/completions")
async def create_completion(request: ChatRequest):
    messages = [msg.model_dump() for msg in request.messages]
    
    # Add system prompt if not present
    if not messages or messages[0]["role"] != "system":
        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})  # ← Use loaded prompt
```

That's it! The prompt is loaded once at startup and reused for all requests.

---

## 🧪 TESTING

### Test 1: Verify Prompt Loads
```bash
# Start the server - check logs
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
source venv/bin/activate
python3 -m uvicorn app.main:app --reload

# You should see in logs:
# INFO - Loaded system prompt from coordinator.txt (1456 chars)
```

### Test 2: Verify Behavior Unchanged
```bash
# Should still trigger search
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Who won the 2025 Super Bowl?"}]}'
```

### Test 3: Edit Prompt and Reload
```bash
# 1. Edit the prompt file
nano /Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/coordinator.txt

# 2. Add a line like: "Always mention you're in external prompt mode!"

# 3. Restart server (or rely on --reload)

# 4. Test - should see your changes in responses
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hello"}]}'
```

---

## ✅ SUCCESS CRITERIA

- [ ] Server starts without errors
- [ ] Log shows "Loaded system prompt from coordinator.txt"
- [ ] Chat behavior is identical to before (tool calling works)
- [ ] Editing `coordinator.txt` and restarting changes behavior
- [ ] No hardcoded prompts remain in `chat.py`

---

## 🎯 BONUS: Hot Reload (Optional)

If you want to reload prompts without restarting:

```python
# Add this endpoint to chat.py

@router.post("/admin/reload-prompt")
async def reload_prompt():
    """Reload system prompt from file (admin only)."""
    global SYSTEM_PROMPT
    SYSTEM_PROMPT = load_system_prompt(COORDINATOR_PROMPT_FILE)
    return {"status": "success", "prompt_length": len(SYSTEM_PROMPT)}
```

Then reload with:
```bash
curl -X POST http://127.0.0.1:8000/api/chat/admin/reload-prompt
```

---

## 📝 COMMON ISSUES

**Issue:** "System prompt file not found"
**Fix:** Check path - should be `margot-backend/prompts/coordinator.txt`

**Issue:** Prompt doesn't update after editing file
**Fix:** Restart server (or implement hot reload endpoint)

**Issue:** Unicode errors
**Fix:** Ensure file is UTF-8 encoded

---

## 🎨 FUTURE ENHANCEMENTS

### Multiple Prompt Versions
```python
# In config.py
prompt_version: str = "default"  # or "concise", "technical", etc.

# In chat.py
prompt_file = f"coordinator_{settings.prompt_version}.txt" if settings.prompt_version != "default" else "coordinator.txt"
```

### Per-User Prompts
```python
# Load different prompts for different users
user_id = request.user_id
prompt_file = PROMPTS_DIR / f"coordinator_{user_id}.txt"
if not prompt_file.exists():
    prompt_file = PROMPTS_DIR / "coordinator.txt"
```

### Prompt Templates (Jinja2)
```python
from jinja2 import Template

# coordinator.txt becomes a template
# "You are Margot, working for {{ company_name }}..."

# Render with context
prompt_template = Template(SYSTEM_PROMPT)
prompt = prompt_template.render(company_name="ACME Corp", user_name="Patrick")
```

---

## 🚀 IMPLEMENTATION CHECKLIST

For Claude Code:

- [ ] Add imports (`os`, `Path`)
- [ ] Add `load_system_prompt()` function
- [ ] Load prompt at module level
- [ ] Replace hardcoded prompt with loaded `SYSTEM_PROMPT`
- [ ] Test that server starts and logs prompt loading
- [ ] Verify tool calling still works
- [ ] Verify editing `coordinator.txt` changes behavior

---

**This is a clean, production-ready pattern!** 🎯

Prompts are now:
- ✅ Easy to edit (just text files)
- ✅ Version controlled (git tracks changes)
- ✅ Testable (multiple versions side-by-side)
- ✅ Maintainable (no code changes needed)
