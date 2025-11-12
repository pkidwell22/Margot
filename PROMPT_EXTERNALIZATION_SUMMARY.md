# 🎯 SYSTEM PROMPT EXTERNALIZATION - SUMMARY

## ✅ WHAT I CREATED

### 1. Prompts Directory Structure
```
/Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/
├── README.md              # Complete documentation
├── coordinator.txt        # Active prompt for gpt-oss-120b
└── writer.txt            # Placeholder for future
```

### 2. Documentation Files
- `EXTERNAL_PROMPT_IMPLEMENTATION.md` - Complete implementation guide for Claude Code
- `prompts/README.md` - User guide for editing prompts

---

## 🚀 NEXT STEPS

### For Claude Code (Do First):

**Give Claude Code this prompt:**
```
Implement external system prompt loading following this guide:
/Users/patrickkidwell/Desktop/Margot/EXTERNAL_PROMPT_IMPLEMENTATION.md

Summary:
1. Add imports: os, Path
2. Add load_system_prompt() function at module level
3. Load from: /Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/coordinator.txt
4. Replace hardcoded SYSTEM_PROMPT with loaded version
5. Test that it loads and tool calling still works

This should take 5-10 minutes. The prompt file already exists and is ready to use.
```

### For You (Do After):

**Edit your system prompt:**
```bash
# Open in your editor
code /Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/coordinator.txt

# Or
nano /Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/coordinator.txt
```

**Test your changes:**
```bash
# Restart server (or it auto-reloads with --reload flag)
# Then test with UI or curl

curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hello Margot"}]}'
```

---

## 📁 WHERE EVERYTHING IS

### Active Prompt (Edit This!)
```
/Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/coordinator.txt
```

### Code That Loads It (Don't Touch After Setup!)
```
/Users/patrickkidwell/Desktop/Margot/margot-backend/app/routers/chat.py
```

### Documentation
```
/Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/README.md
```

---

## 🎯 BENEFITS OF THIS APPROACH

### Before (Hardcoded in Code):
```python
# In chat.py
SYSTEM_PROMPT = """You are Margot, an intelligent AI assistant...
(500 lines of prompt text)
"""
```

**Problems:**
- ❌ Need to restart server to edit
- ❌ Mixing prompt content with code
- ❌ Hard to version control prompts
- ❌ Scary for non-devs to edit

### After (External File):
```
# In prompts/coordinator.txt
You are Margot, an intelligent AI assistant...
(clean text file)
```

**Benefits:**
- ✅ Edit without touching code
- ✅ Restart server to apply (with --reload)
- ✅ Git tracks prompt changes separately
- ✅ Easy for anyone to edit

---

## 🎨 CUSTOMIZATION IDEAS

### Make Margot More Concise
```markdown
# In coordinator.txt, add:

## RESPONSE LENGTH
- Keep under 3 sentences unless asked for detail
- Use bullet points for lists
- Be direct and efficient
```

### Add Personality
```markdown
## PERSONALITY
- Witty but professional
- Use occasional emojis (🎯 for goals, ✅ for success)
- When user is frustrated, be extra patient
- Never say "I don't have access" - you have search!
```

### Domain-Specific
```markdown
## EXPERTISE
You specialize in software development. When discussing:
- Always include code examples
- Mention version numbers and compatibility
- Search for latest library versions
```

---

## 🧪 TESTING WORKFLOW

1. **Edit prompt file:**
   ```bash
   nano /Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/coordinator.txt
   ```

2. **Restart server** (or it auto-reloads):
   ```bash
   # Server logs should show:
   # INFO - Loaded system prompt from coordinator.txt (1456 chars)
   ```

3. **Test behavior:**
   ```bash
   # Should search for current events
   curl -X POST http://127.0.0.1:8000/api/chat/completions \
     -H "Content-Type: application/json" \
     -d '{"messages":[{"role":"user","content":"Who won 2025 Super Bowl?"}]}'
   
   # Should NOT search for general knowledge
   curl -X POST http://127.0.0.1:8000/api/chat/completions \
     -H "Content-Type: application/json" \
     -d '{"messages":[{"role":"user","content":"What is Python?"}]}'
   ```

4. **Iterate!**

---

## 🔄 VERSION CONTROL STRATEGY

### Track Prompt Changes
```bash
# Prompts are in git, so you can:
git log prompts/coordinator.txt      # See change history
git diff prompts/coordinator.txt     # See what changed
git checkout HEAD~1 prompts/coordinator.txt  # Rollback to previous
```

### Test Multiple Versions
```bash
# Create variants
cp prompts/coordinator.txt prompts/coordinator_concise.txt
cp prompts/coordinator.txt prompts/coordinator_technical.txt

# Edit each variant differently

# Switch between them (future enhancement)
COORDINATOR_PROMPT_VERSION=concise python3 -m uvicorn...
```

---

## 📊 WHAT STAYS IN CODE vs FILE

### In Code (chat.py):
- ✅ Loading logic
- ✅ Error handling
- ✅ Tool definitions (SEARCH_TOOL)
- ✅ API endpoints

### In Prompt File (coordinator.txt):
- ✅ System instructions
- ✅ Personality
- ✅ Search rules
- ✅ Examples
- ✅ Response format guidelines

**Clean separation of concerns!**

---

## 🚨 IMPORTANT NOTES

### File Encoding
- Must be UTF-8 (not UTF-16, not Windows-1252)
- Most editors default to UTF-8, but check if you see weird characters

### File Permissions
- Read access required for the server process
- Should work by default on macOS

### Server Restart
- With `--reload` flag: Auto-reloads when `chat.py` changes
- But prompt changes require manual restart (or implement hot reload endpoint)

---

## 🎯 IMPLEMENTATION STATUS

| Step | Status | Notes |
|------|--------|-------|
| Create prompts directory | ✅ Done | `/margot-backend/prompts/` |
| Create coordinator.txt | ✅ Done | Active prompt ready |
| Create README.md | ✅ Done | Full documentation |
| Create writer.txt | ✅ Done | Placeholder for future |
| Write implementation guide | ✅ Done | For Claude Code |
| **Implement loader in code** | ⏳ **Next** | **Give to Claude Code** |
| Test loading | ⏳ After | Verify it works |
| Customize prompt | ⏳ After | Add your personality |

---

## 🚀 READY TO PROCEED

**1. Give Claude Code this task:**
```
Implement external system prompt loading:
/Users/patrickkidwell/Desktop/Margot/EXTERNAL_PROMPT_IMPLEMENTATION.md

The prompt file is already created at:
/Users/patrickkidwell/Desktop/Margot/margot-backend/prompts/coordinator.txt

Just need to load it in chat.py instead of hardcoding. Should take 5-10 minutes.
```

**2. After Claude Code finishes:**
- Server will load prompt from file
- You can edit `coordinator.txt` anytime
- Restart server to see changes
- Tool calling will still work perfectly

**3. Customize to your heart's content!**
- Edit `coordinator.txt` to add personality
- Test different approaches
- Version control your changes
- Share prompts with team

---

**This is production-ready architecture!** 🎯

You can now iterate on Margot's personality and behavior without ever touching the code again!
