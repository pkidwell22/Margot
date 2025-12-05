# Services (`margot-backend/app/services/`)

Business logic layer containing all major features.

## Directory Structure

```
services/
├── deep_research/           # Legacy deep research (deprecated)
├── deep_research_v2/        # Deep Research V2 (premium tier)
├── light_research/          # Light Research (fast, cheap)
├── memory/                  # Multi-tier memory system
├── google_cloud/            # Google Cloud integration
├── coding_agent.py          # Freya coding subagent
├── coding_chat_service.py   # Freya chat handling
├── coding_rag.py            # Freya RAG system
├── conversation_service.py  # Conversation persistence
├── context_manager.py       # Context window management
├── elevenlabs_service.py    # TTS integration
├── file_processor.py        # File upload processing
├── firecrawl_service.py     # Web search service
├── git_service.py           # Git operations
├── google_oauth.py          # OAuth flow
├── image_service.py         # Image generation
├── lint_middleware.py       # Code linting
├── llm_service.py           # LLM API wrapper
├── tool_summarizer.py       # Tool output summarization
└── video_service.py         # Video processing
```

## Core Services

### LLM Service (`llm_service.py`)
OpenRouter API wrapper:
- Model selection
- Streaming completions
- Token counting
- Cost estimation

### Conversation Service (`conversation_service.py`)
Conversation persistence:
- Create/read/update/delete conversations
- Message history management
- SQLite storage

### Context Manager (`context_manager.py`)
Context window optimization:
- Message truncation
- Token budgeting
- Priority-based retention

## AI Services

### Coding Agent (`coding_agent.py`)
Freya coding subagent:
- Code generation
- Code review
- Best practices enforcement
- RAG-based knowledge retrieval

### Image Service (`image_service.py`)
Nano Banana image generation:
- Prompt processing
- Image generation API
- Result caching

### Tool Summarizer (`tool_summarizer.py`)
Summarizes verbose tool outputs:
- Token reduction
- Key information extraction
- Context preservation

## Research Services

### Light Research (`light_research/`)
Fast 4-agent parallel research:
- Explorer, Analyst, Synthesizer, Specialist
- ~30 seconds, ~$0.01 per query
- See `light_research/agents.md`

### Deep Research V2 (`deep_research_v2/`)
Premium thorough research:
- 4 independent researchers
- Cross-pollination (Round 2)
- Qualifying questions
- ~2-3 minutes, ~$0.02 per query
- See `deep_research_v2/agents.md`

## Integration Services

### Google OAuth (`google_oauth.py`)
OAuth 2.0 flow for Google Cloud:
- Token management
- Refresh handling
- Multi-account support

### ElevenLabs Service (`elevenlabs_service.py`)
Text-to-speech:
- Voice selection
- Audio streaming
- Cache management

### Git Service (`git_service.py`)
Git operations:
- Repository status
- Commit history
- Branch management
- Diff generation

## File Services

### File Processor (`file_processor.py`)
Upload handling:
- PDF extraction
- Image analysis
- Document parsing

### Video Service (`video_service.py`)
Video processing:
- Transcription
- Frame extraction
- Duration detection
