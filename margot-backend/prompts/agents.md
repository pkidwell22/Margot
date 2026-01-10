# System Prompts (`margot-backend/prompts/`)

System prompts for all LLM agents.

## Directory Structure

```
prompts/
├── coordinator.txt              # Main Margot assistant prompt (48KB)
├── writer.txt                   # Writing/formatting agent
├── deep_research_agent.txt      # Deep Research V2 researcher prompt
├── deep_research_orchestrator.txt # Deep Research V2 orchestrator
├── deep_research_synthesis.txt  # Deep Research V2 synthesis
└── README.md                    # Prompt documentation
```

## Prompt Files

### `coordinator.txt` (48KB)
Main system prompt for Margot assistant:
- Identity and personality
- Tool usage guidelines
- MCP tool instructions
- Memory system integration
- Research mode selection
- Safety guidelines

### `writer.txt` (1.3KB)
Writing and formatting agent:
- Clear, concise output
- Markdown formatting
- Code block handling

### `deep_research_agent.txt` (10KB)
Individual researcher prompt for Deep Research V2:
- Research methodology
- Source credibility assessment
- Finding extraction
- Report structure
- Criticism search requirements

### `deep_research_orchestrator.txt` (10KB)
Orchestrator prompt for Deep Research V2:
- Query analysis
- Angle generation
- Qualifying question detection
- Agent coordination

### `deep_research_synthesis.txt` (3KB)
Synthesis prompt for Deep Research V2:
- Report merging
- Conflict resolution
- Citation formatting
- Executive summary generation

## Loading Prompts

```python
from app.services.deep_research_v2.prompt_manager import load_prompt

# Load coordinator prompt
coordinator_prompt = load_prompt("coordinator")

# Load with variable substitution
researcher_prompt = load_prompt(
    "deep_research_agent",
    angle_title="Economic Impact",
    min_searches=5,
    max_searches=12
)
```

## Prompt Variables

Prompts support `{variable}` substitution:

```text
You are researching: {angle_title}

Requirements:
- Minimum {min_searches} searches
- Maximum {max_searches} searches
- Focus on {focus_area}
```

## Best Practices

1. **Keep prompts in files** - Easier to version control and edit
2. **Use variables** - Avoid hardcoding dynamic values
3. **Test changes** - Prompt changes can significantly affect behavior
4. **Document purpose** - Add comments at top of prompt files

## Related Files

- `app/services/deep_research_v2/prompt_manager.py` - Prompt loading
- `app/routers/chat.py` - Coordinator prompt usage
- `app/config.py` - Prompt directory configuration
