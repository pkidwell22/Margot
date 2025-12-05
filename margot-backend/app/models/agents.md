# Data Models (`margot-backend/app/models/`)

Pydantic models for request/response validation and data structures.

## Directory Structure

```
models/
├── chat.py             # Chat message models
├── conversation.py     # Conversation persistence
├── research.py         # Research request/response models
├── memory.py           # Memory system models
├── coding_practice.py  # Freya coding practice models
├── coding_task.py      # Freya task models
├── file_attachment.py  # File upload models
├── google_cloud.py     # Google Cloud integration
└── image.py            # Image generation models
```

## Key Models

### Chat (`chat.py`)
```python
class ChatMessage:
    role: str  # "user" | "assistant" | "system"
    content: str
    tool_calls: Optional[List[ToolCall]]
    tool_results: Optional[List[ToolResult]]
```

### Conversation (`conversation.py`)
```python
class Conversation:
    id: str
    user_id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[ChatMessage]
```

### Research (`research.py`)
Deep Research and Light Research models:
```python
class ResearchRequest:
    query: str
    depth: Literal["light", "deep"]
    include_sources: bool

class ResearchSource:
    url: str
    title: str
    snippet: str
    credibility_tier: int  # 1-4

class ResearchFinding:
    content: str
    confidence: float
    sources: List[ResearchSource]

class ResearchReport:
    query: str
    findings: List[ResearchFinding]
    synthesis: str
    sources: List[ResearchSource]
```

### Memory (`memory.py`)
```python
class SemanticMemory:
    id: str
    user_id: str
    content: str
    category: str  # preference | fact | context | entity
    confidence: float
    embedding: List[float]

class EpisodicMemory:
    id: str
    conversation_id: str
    summary: str
    key_topics: List[str]
    importance_score: float

class ProceduralMemory:
    id: str
    name: str
    description: str
    workflow_template: dict
    usage_count: int
    success_rate: float
```

### Image (`image.py`)
```python
class ImageGenerationRequest:
    prompt: str
    negative_prompt: Optional[str]
    width: int = 1024
    height: int = 1024
    num_images: int = 1

class GeneratedImage:
    id: str
    url: str
    prompt: str
    created_at: datetime
```

## Usage Pattern

Models are used for API validation:

```python
from fastapi import APIRouter
from app.models.chat import ChatMessage, ChatRequest, ChatResponse

router = APIRouter()

@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    # Request automatically validated against ChatRequest
    # Response validated against ChatResponse
    pass
```

## Validation Features

Pydantic provides:
- Type validation
- Field constraints (min/max values, regex)
- Default values
- Serialization/deserialization
- OpenAPI schema generation
