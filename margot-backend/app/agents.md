# Backend Application (`margot-backend/app/`)

> Legacy note: this directory-local context file is retained for compatibility,
> but it is no longer the canonical backend architecture reference. Some details
> here may be stale or simplified. Use `documentation/architecture/backend-runtime.md`
> and `documentation/inventory/active-surfaces.md` for current backend guidance.

Core FastAPI application for the Margot AI Assistant.

## Directory Structure

```
app/
├── main.py           # FastAPI entry point, lifespan, middleware
├── config.py         # Application settings (Pydantic)
├── database.py       # SQLite/PostgreSQL database config
├── routers/          # API route handlers
├── mcp/              # MCP (Model Context Protocol) tool clients
├── models/           # Pydantic data models
└── services/         # Business logic services
```

## Key Components

### `main.py`
- FastAPI application with lifespan management
- CORS middleware configuration
- MCP client initialization (Desktop Commander, GitHub, Google Cloud)
- Tool schemas cache initialization
- Route registration for all API endpoints

### `config.py`
- Pydantic Settings for environment variables
- Model configurations (coordinator, writer, fast models)
- API keys (OpenRouter, ElevenLabs, Firecrawl)
- CORS origins and debug settings

### `database.py`
- SQLAlchemy async engine setup
- Session management
- Database migrations support via Alembic

## Registered Routers

| Router | Prefix | Description |
|--------|--------|-------------|
| `health` | `/api` | Health check endpoints |
| `chat` | `/api` | Main chat/streaming endpoint |
| `search` | `/api` | Web search functionality |
| `auth` | `/` | OAuth authentication |
| `google_cloud_connections` | `/` | Google Cloud multi-account management |
| `tts` | `/api` | Text-to-speech (ElevenLabs) |
| `conversations` | `/api` | Conversation persistence |
| `admin` | `/api` | Admin/debug endpoints |
| `uploads` | `/api` | File upload handling |
| `images` | `/` | Image generation (Nano Banana) |
| `specialized_research` | `/` | Legacy research (deprecated) |
| `light_research` | `/` | Light Research (4-agent, fast) |
| `deep_research_v2` | `/` | Deep Research V2 (premium) |

## MCP Clients

The application initializes three MCP clients at startup:

1. **Desktop Commander** - File system and terminal operations
2. **GitHub MCP** - Repository operations
3. **Google Cloud MCP** - Gmail, Calendar, Drive (OAuth required)

## Environment Variables

Key environment variables loaded via `config.py`:
- `OPENROUTER_API_KEY` - LLM API access
- `ELEVENLABS_API_KEY` - TTS service
- `FIRECRAWL_API_KEY` - Web scraping
- `GOOGLE_CLOUD_*` - OAuth credentials
- `CORS_ORIGINS` - Allowed origins

## Running the Server

```bash
cd margot-backend
source venv/bin/activate
uvicorn app.main:app --reload --port 8000
```
