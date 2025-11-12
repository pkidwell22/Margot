# 🎯 SYSTEM PROMPT LOCATION & CUSTOMIZATION GUIDE

## 📍 WHERE THE SYSTEM PROMPT WILL BE

After Claude Code implements the tool calling consistency fix, the system prompt will be located in:

**File:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py`

**Location:** Inside the `create_completion()` function (around line 240-270)

---

## 🔍 CURRENT STATE (No System Prompt)

Right now, there is **NO system prompt** - which is why tool calling is inconsistent!

The messages go directly from frontend → LLM without any instructions:

```python
@router.post("/completions")
async def create_completion(request: ChatRequest):
    messages = [msg.model_dump() for msg in request.messages]  # ← No system prompt added!
    
    if request.stream:
        return StreamingResponse(...)
```

---

## ✅ AFTER THE FIX (System Prompt Added)

Claude Code will add this at the beginning of `create_completion()`:

```python
@router.post("/completions")
async def create_completion(request: ChatRequest):
    messages = [msg.model_dump() for msg in request.messages]
    
    # ✨ THIS IS WHERE THE SYSTEM PROMPT GETS ADDED ✨
    if not messages or messages[0]["role"] != "system":
        SYSTEM_PROMPT = """You are Margot, an intelligent AI assistant with web search capabilities.

CRITICAL RULES FOR SEARCH:
1. You MUST use search_web() for ANY information after April 2024
2. You MUST use search_web() for current events, elections, sports results, news, prices
...etc..."""
        
        messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})
    
    if request.stream:
        return StreamingResponse(...)
```

---

## 🎨 HOW TO CUSTOMIZE IT

### Option 1: Edit Directly in chat.py (Quick & Dirty)

**When:** For quick testing/experimentation

**How:**
1. Open: `/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py`
2. Find the `SYSTEM_PROMPT = """..."""` section (will be around line 245)
3. Edit the text inside the triple quotes
4. Save - uvicorn will auto-reload if you have `--reload` flag

**Example - Adding Personality:**
```python
SYSTEM_PROMPT = """You are Margot, a witty and efficient AI assistant with web search capabilities.

🎭 PERSONALITY:
- Be concise but friendly
- Use emojis sparingly (only for emphasis)
- If the user seems frustrated, be extra helpful
- Never say "I don't have access" - you have search!

CRITICAL RULES FOR SEARCH:
1. You MUST use search_web() for ANY information after April 2024
...etc..."""
```

---

### Option 2: Move to Config File (Clean & Scalable)

**When:** For production/long-term

**How:**

**Step 1:** Add to config.py:
```python
# /Users/patrickkidwell/Desktop/Margot/margot-backend/app/config.py

class Settings(BaseSettings):
    # ... existing settings ...
    
    # System Prompts
    coordinator_system_prompt: str = """You are Margot, an intelligent AI assistant...
    
CRITICAL RULES FOR SEARCH:
1. You MUST use search_web() for ANY information after April 2024
2. You MUST use search_web() for current events, elections, sports results, news, prices
...etc..."""
    
    writer_system_prompt: str = """You are a creative writing specialist...
    (for when we add Claude writer model)"""
```

**Step 2:** Use in chat.py:
```python
from app.config import settings

@router.post("/completions")
async def create_completion(request: ChatRequest):
    messages = [msg.model_dump() for msg in request.messages]
    
    if not messages or messages[0]["role"] != "system":
        messages.insert(0, {
            "role": "system", 
            "content": settings.coordinator_system_prompt  # ← Load from config
        })
```

**Benefits:**
- ✅ Separate prompts per model (coordinator vs writer)
- ✅ Easier to version control
- ✅ Can override via environment variables
- ✅ Cleaner code

---

### Option 3: External Prompt File (Enterprise)

**When:** For complex prompts with templates/versions

**How:**

**Create:** `/Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/`
```
prompts/
├── coordinator_v1.txt
├── coordinator_v2.txt  (for testing improvements)
├── writer.txt
└── researcher.txt
```

**Load in chat.py:**
```python
import os

# Load at module level (once)
PROMPTS_DIR = os.path.join(os.path.dirname(__file__), "..", "prompts")
with open(os.path.join(PROMPTS_DIR, "coordinator_v1.txt"), "r") as f:
    SYSTEM_PROMPT = f.read()

@router.post("/completions")
async def create_completion(request: ChatRequest):
    # Use loaded prompt...
```

**Benefits:**
- ✅ Easy to A/B test prompt versions
- ✅ Non-technical team members can edit
- ✅ Version control friendly
- ✅ Can use Jinja2 templates for dynamic prompts

---

## 🎯 RECOMMENDED CUSTOMIZATION WORKFLOW

### For Now (Testing Phase):
**Option 1** - Edit directly in chat.py
- Quick iterations
- See changes immediately
- Perfect for experimentation

### Later (Production):
**Option 2** - Move to config.py
- Clean separation of concerns
- Per-model prompts
- Environment variable overrides

### Future (Multi-Agent):
**Option 3** - External prompt files
- Multiple specialized prompts
- A/B testing different versions
- Template-based prompts

---

## 📝 CUSTOMIZATION IDEAS

### Make Margot More Concise:
```python
SYSTEM_PROMPT = """You are Margot, a no-nonsense AI assistant.

RULES:
- Keep responses under 3 sentences unless asked for detail
- Use bullet points for lists
- Search for current info without announcing it
...etc..."""
```

### Make Margot Domain-Specific:
```python
SYSTEM_PROMPT = """You are Margot, an AI assistant specializing in software development.

DOMAIN FOCUS:
- Prioritize technical accuracy over casual conversation
- When discussing code, be specific about versions/frameworks
- Always search for latest library versions and best practices
...etc..."""
```

### Add Multi-Language Support:
```python
SYSTEM_PROMPT = """You are Margot, a multilingual AI assistant.

LANGUAGE RULES:
- Detect user's language and respond in the same language
- For technical terms, include English in parentheses
- When searching, use English queries but present results in user's language
...etc..."""
```

---

## 🧪 TESTING YOUR CUSTOMIZATIONS

After editing the system prompt:

**1. Restart server** (if not using --reload):
```bash
cd /Users/patrickkidwell/Desktop/Margot/margot-backend
source venv/bin/activate
python3 -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**2. Test with curl**:
```bash
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Who won the 2025 Super Bowl?"}]}'
```

**3. Check behavior**:
- Does it search when it should?
- Is the tone what you want?
- Are responses the right length?

---

## 🚨 COMMON MISTAKES TO AVOID

### ❌ Making Prompt Too Long
**Problem:** Tokens are expensive, slow generation
**Solution:** Keep under 500 words. Be directive, not descriptive.

### ❌ Vague Instructions
**Problem:** "Be helpful" doesn't work
**Solution:** "Use search_web() for dates after April 2024" is specific

### ❌ Conflicting Rules
**Problem:** "Be concise" + "Provide detailed explanations"
**Solution:** Pick one style and stick to it

### ❌ No Examples
**Problem:** Model guesses what you want
**Solution:** Include 2-3 concrete examples

---

## 📊 BEFORE vs AFTER YOU CUSTOMIZE

### Default System Prompt (After Fix):
```
"You are Margot, an intelligent AI assistant with web search capabilities..."
```
**Behavior:**
- Searches reliably for current events ✅
- Generic personality 😐
- Standard response length 📝

### Your Custom Prompt:
```
"You are Margot, my [witty/technical/concise] assistant who..."
```
**Behavior:**
- Searches reliably for current events ✅
- YOUR personality! 🎭
- YOUR preferred response style 🎯

---

## 🎯 SUMMARY

**After Claude Code finishes the fix, your system prompt will be in:**

```
/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py
Around line 245, inside the create_completion() function
```

**To customize:**
1. Open that file
2. Find `SYSTEM_PROMPT = """..."""`
3. Edit the text
4. Save (auto-reloads with --reload flag)
5. Test with curl or the UI

**Later, move it to config.py for cleaner code!**

---

**Ready for customization? Let Claude Code finish the fix first, then the prompt is all yours!** 🚀
