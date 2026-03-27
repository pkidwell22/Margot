# API Routers (`margot-backend/app/routers/`)

> Legacy note: this directory-local context file is retained for compatibility,
> but it is no longer the canonical router reference. Endpoint examples here may
> be stale, including older chat route assumptions. Use
> `documentation/architecture/backend-runtime.md` and
> `documentation/architecture/conversations-and-persistence.md` for current state.

FastAPI route handlers for all API endpoints.

## Directory Structure

```
routers/
├── health.py                    # Health check
├── chat.py                      # Main chat endpoint (122KB - largest file)
├── auth.py                      # OAuth authentication
├── google_cloud_connections.py  # Google Cloud multi-account
├── conversations.py             # Conversation CRUD
├── uploads.py                   # File uploads
├── images.py                    # Image generation
├── tts.py                       # Text-to-speech
├── search.py                    # Web search
├── admin.py                     # Admin/debug
├── light_research.py            # Light Research API
├── deep_research_v2.py          # Deep Research V2 API
├── specialized_research.py      # Legacy research (deprecated)
└── research.py                  # Generic research utilities
```

## Key Routers

### `chat.py` (Primary)
The main chat endpoint handling:
- SSE streaming for real-time responses
- Tool execution via MCP clients
- Multi-turn conversation management
- Model selection (coordinator, writer, fast)
- Memory integration
- File attachment handling

**Endpoints:**
- `POST /api/chat/stream` - Main streaming chat
- `POST /api/chat/complete` - Non-streaming completion

### `deep_research_v2.py`
Deep Research V2 API (premium tier):
- `POST /api/deep-research-v2/start` - Start research
- `GET /api/deep-research-v2/stream/{session_id}` - SSE progress stream
- `POST /api/deep-research-v2/continue` - Continue with answers
- `GET /api/deep-research-v2/status/{session_id}` - Session status
- `GET /api/deep-research-v2/report/{session_id}` - Final report

### `light_research.py`
Light Research API (fast, cheap):
- `POST /api/light-research/start` - Start research
- `GET /api/light-research/stream/{session_id}` - SSE progress
- `GET /api/light-research/status/{session_id}` - Session status

### `google_cloud_connections.py`
Multi-account Google Cloud management:
- `POST /api/auth/google/start` - Begin OAuth
- `GET /api/auth/google/callback` - OAuth callback
- `GET /api/google-cloud/connections` - List connections
- `POST /api/google-cloud/connections/{id}/activate` - Switch account

### `images.py`
Nano Banana image generation:
- `POST /api/images/generate` - Generate images
- `GET /api/images/{id}` - Get generated image

### `tts.py`
ElevenLabs text-to-speech:
- `POST /api/tts/synthesize` - Generate speech
- `GET /api/tts/voices` - List available voices

## Streaming Pattern

Most chat/research endpoints use Server-Sent Events (SSE):

```python
from fastapi.responses import StreamingResponse

@router.post("/stream")
async def stream_chat(request: ChatRequest):
    async def generate():
        async for event in process_chat(request):
            yield f"data: {event.json()}\n\n"
    return StreamingResponse(generate(), media_type="text/event-stream")
```

## Tool Execution Flow

1. Request arrives at `chat.py`
2. Coordinator model decides on tool use
3. Tool router (`mcp/tool_router.py`) dispatches to appropriate MCP client
4. Results fed back to model
5. Response streamed to client
