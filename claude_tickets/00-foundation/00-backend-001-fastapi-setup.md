# 00-backend-001: FastAPI Backend Setup with SSE Streaming

**Status**: 🟡 READY  
**Phase**: 00 - Foundation  
**Priority**: P0 - Core infrastructure  
**Estimated Effort**: 6-8 hours

## Description

Set up the FastAPI backend server that will handle LLM requests, streaming responses, and orchestrate MCP servers. This is the core API server for Margot.

## Implementation Tasks

### 1. Project Structure
```
margot-backend/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app
│   ├── config.py            # Environment configuration
│   ├── models/              # Pydantic models
│   ├── routers/             # API endpoints
│   │   ├── chat.py          # Chat endpoints
│   │   └── health.py        # Health checks
│   ├── services/            # Business logic
│   │   ├── llm_service.py   # LLM provider interactions
│   │   └── stream_service.py # SSE streaming logic
│   └── middleware/          # Logging, CORS, etc.
├── tests/
├── requirements.txt
├── .env.example
└── README.md
```

### 2. Core Dependencies
```python
# requirements.txt
fastapi==0.109.0
uvicorn[standard]==0.27.0
pydantic==2.5.0
pydantic-settings==2.1.0
python-dotenv==1.0.0
tenacity==8.2.3  # Retry logic
```

### 3. FastAPI Application Setup
```python
# app/main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: Initialize connections, load models, etc.
    print("🚀 Margot backend starting up...")
    yield
    # Shutdown: Clean up resources
    print("👋 Margot backend shutting down...")

app = FastAPI(
    title="Margot API",
    description="AI Desktop Assistant Backend",
    version="0.1.0",
    lifespan=lifespan
)

# CORS for local desktop app
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:*", "tauri://localhost"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### 4. SSE Streaming Endpoint
```python
# app/routers/chat.py
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import asyncio

router = APIRouter(prefix="/api/chat", tags=["chat"])

class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None
    model: str = "gpt-4"

async def stream_response(message: str, model: str):
    """Generate SSE-formatted streaming response"""
    # Placeholder - will integrate with LiteLLM in next ticket
    chunks = message.split()
    
    for i, chunk in enumerate(chunks):
        # SSE format: "data: {content}\n\n"
        yield f"data: {chunk} \n\n"
        await asyncio.sleep(0.1)  # Simulate streaming
    
    # Send done signal
    yield "data: [DONE]\n\n"

@router.post("/stream")
async def stream_chat(request: ChatRequest):
    """Stream chat responses via SSE"""
    return StreamingResponse(
        stream_response(request.message, request.model),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Disable Nginx buffering
        }
    )
```

### 5. Configuration Management
```python
# app/config.py
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # API Configuration
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    debug: bool = False
    
    # LLM Provider Keys (will add in next ticket)
    openai_api_key: str = ""
    anthropic_api_key: str = ""
    
    # Database (for memory system - phase 01)
    database_url: str = "postgresql://localhost/margot"
    
    class Config:
        env_file = ".env"
        case_sensitive = False

settings = Settings()
```

### 6. Health Check Endpoint
```python
# app/routers/health.py
from fastapi import APIRouter

router = APIRouter(prefix="/health", tags=["health"])

@router.get("")
async def health_check():
    return {
        "status": "healthy",
        "service": "margot-api",
        "version": "0.1.0"
    }
```

## Testing Strategy

### 1. Basic Health Check
```bash
curl http://localhost:8000/health
```

### 2. SSE Streaming Test
```bash
curl -N http://localhost:8000/api/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello Margot", "model": "gpt-4"}'
```

### 3. Frontend Integration Test
```javascript
const eventSource = new EventSource(
  'http://localhost:8000/api/chat/stream?message=test'
);
eventSource.onmessage = (event) => {
  if (event.data === '[DONE]') {
    eventSource.close();
  } else {
    console.log(event.data);
  }
};
```

## Performance Requirements

- Startup time: \u003c2 seconds
- Time-to-first-token: \u003c500ms (placeholder, will optimize with real LLM)
- Memory usage: \u003c50 MB idle
- Support 10+ concurrent SSE connections

## Success Criteria

- [ ] FastAPI server starts and responds to health checks
- [ ] SSE streaming endpoint works with curl test
- [ ] CORS configured for desktop app communication
- [ ] Environment configuration loaded from .env
- [ ] Structured logging implemented (JSON format with trace IDs)
- [ ] Basic error handling for all endpoints
- [ ] README with setup instructions

## Dependencies

None - this is the foundation

## Blocks

- 00-backend-002: LiteLLM Integration
- 00-backend-003: Firecrawl MCP Server

## References

- Architectural guide: "Production infrastructure: Streaming, monitoring"
- FastAPI SSE: https://fastapi.tiangolo.com/advanced/custom-response/#streamingresponse
- SSE spec: https://html.spec.whatwg.org/multipage/server-sent-events.html

## Notes

Keep this simple for now - the streaming logic will be replaced with real LLM integration in the next ticket. Focus on getting the infrastructure right: SSE formatting, CORS, error handling, and configuration management.
