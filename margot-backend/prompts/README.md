# Margot System Prompts

This directory contains system prompts for different AI models used by Margot.

## Structure

```
prompts/
├── coordinator.txt         # Main orchestrator (gpt-oss-120b)
├── writer.txt             # Creative writing (Claude 3.5 Sonnet) - future
├── researcher.txt         # Deep research agent - future
└── README.md             # This file
```

## Active Prompts

### coordinator.txt
**Model:** openai/gpt-oss-120b  
**Purpose:** Main conversation handler with web search capabilities  
**Used by:** `/api/chat/completions` endpoint  
**Key features:**
- Autonomous web search decision-making
- Tool calling for current events
- General conversation handling

## Future Prompts

### writer.txt (Not Yet Implemented)
**Model:** anthropic/claude-3-5-sonnet-20241022  
**Purpose:** Long-form content creation, creative writing, reports  
**Planned for:** Phase 2 - Multi-model routing

### researcher.txt (Not Yet Implemented)
**Model:** TBD  
**Purpose:** Deep research with multiple search queries and synthesis  
**Planned for:** Phase 3 - Advanced workflows

## How to Edit Prompts

1. **Open the prompt file** you want to edit (e.g., `coordinator.txt`)
2. **Make your changes** - the file is just plain text!
3. **Save the file**
4. **Restart the backend** (or it will auto-reload if using `--reload` flag)
5. **Test with curl or the UI**

The backend loads these prompts at startup, so changes take effect immediately with auto-reload.

## Prompt Format

Prompts are plain text files with markdown formatting for readability. The entire file content is sent as the system prompt to the model.

**Best practices:**
- Keep under 1000 words (longer = more expensive + slower)
- Use clear section headers (##)
- Include specific examples
- Be directive ("You MUST do X") not suggestive ("You might do X")
- Test changes with various query types

## Testing Your Prompts

After editing a prompt, test with these queries:

**For coordinator.txt:**
```bash
# Should trigger search (current events)
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Who won the 2025 Super Bowl?"}]}'

# Should NOT search (general knowledge)
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"What is Python?"}]}'

# Should NOT search (casual chat)
curl -X POST http://127.0.0.1:8000/api/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"Hello!"}]}'
```

## Version Control

This directory is tracked in git, making it easy to:
- See prompt changes over time
- Roll back to previous versions
- A/B test different prompts
- Share prompt improvements with the team

## Tips for Prompt Engineering

### Make Rules Explicit
[BAD]: "Search when you need current information"
[GOOD]: "You MUST use search_web() for ANY information after April 2024"

### Include Examples
[BAD]: "Search for current events"
[GOOD]: 
```
Example: "Who won the NYC mayoral race in 2025?"
Action: Call search_web("NYC mayoral election 2025 results")
```

### Be Specific About Tool Use
[BAD]: "You can search the web"
[GOOD]: "You MUST call search_web() before saying 'I don't have that information'"

### Test Edge Cases
- Ambiguous queries ("tell me about Python" - language or snake?)
- Recent dates ("last week", "yesterday", "this year")
- Implicit current events ("who's president?" - depends on when you ask!)

## Troubleshooting

**Prompt not loading?**
- Check file path is correct in `chat.py`
- Ensure file encoding is UTF-8
- Restart the backend server

**Model not following instructions?**
- Make rules more explicit (use MUST/NEVER)
- Add more examples
- Lower temperature in `config.py` (0.7 → 0.3)
- Consider switching to a smarter model

**Responses too long/short?**
- Add length guidelines to prompt
- Example: "Keep responses under 3 sentences unless asked for detail"

## Advanced: Multiple Prompt Versions

You can test different prompt versions by creating variants:

```
prompts/
├── coordinator.txt           # Active version
├── coordinator_v1.txt        # Original
├── coordinator_v2_concise.txt   # Testing shorter responses
└── coordinator_v3_technical.txt # Testing domain-specific
```

Then switch which version is loaded in `chat.py`:

```python
# Load different versions for testing
PROMPT_VERSION = os.getenv("COORDINATOR_PROMPT_VERSION", "default")
prompt_file = f"coordinator_{PROMPT_VERSION}.txt" if PROMPT_VERSION != "default" else "coordinator.txt"
```

---

**Questions?** Check the main project documentation or ask Patrick!
