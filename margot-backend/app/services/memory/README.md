# Margot Memory System

Multi-layered memory architecture inspired by Mem0 and cognitive science principles.

## Overview

Margot's memory system distinguishes between four types of memory, mirroring human cognitive architecture:

1. **Short-term Memory** - Working memory for current conversation
2. **Semantic Memory** - Facts, preferences, and knowledge
3. **Episodic Memory** - Summaries of past conversations
4. **Procedural Memory** - Skills, workflows, and learned procedures

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      MemoryManager                           │
│                  (Orchestration Layer)                       │
└─────────────────────────────────────────────────────────────┘
         │            │            │            │
         ├────────────┼────────────┼────────────┤
         ▼            ▼            ▼            ▼
    ┌────────┐  ┌─────────┐  ┌─────────┐  ┌───────────┐
    │ Short  │  │Semantic │  │Episodic │  │Procedural │
    │  Term  │  │ Memory  │  │ Memory  │  │  Memory   │
    └────────┘  └─────────┘  └─────────┘  └───────────┘
         │            │            │            │
         └────────────┴────────────┴────────────┘
                           │
                    ┌──────────────┐
                    │  PostgreSQL  │
                    │  + pgvector  │
                    └──────────────┘
```

## Memory Types

### 1. Short-Term Memory

**Purpose**: Maintains context for the current conversation

**Storage**: PostgreSQL (conversations + messages tables)

**Retention**: Until conversation ends

**Key Features**:
- Conversation session management
- Message history tracking
- Configurable context window (typically 10-20 messages)
- Tool call/result tracking

**Usage**:
```python
from app.services.memory import MemoryManager

manager = MemoryManager(user_id="user123")

# Create conversation
conv_id = await manager.create_conversation(db, title="Project Discussion")

# Add messages
await manager.add_message(db, conv_id, "user", "Hello!")
await manager.add_message(db, conv_id, "assistant", "Hi! How can I help?")

# Get recent messages
messages = await manager.short_term.get_recent_messages(db, conv_id, limit=20)
```

### 2. Semantic Memory

**Purpose**: Stores facts, preferences, and contextual knowledge

**Storage**: PostgreSQL + pgvector (1536-dimensional embeddings)

**Retention**: Permanent (unless explicitly deleted)

**Key Features**:
- Vector similarity search
- Confidence scoring
- Category classification (preference, fact, context, entity)
- Mem0-style upsert (add/update/delete/noop)
- Deduplication via similarity threshold

**Usage**:
```python
# Store a preference
await manager.semantic.upsert(
    db,
    content="Patrick prefers FastAPI for backend development",
    category="preference",
    confidence=1.0
)

# Retrieve relevant facts
facts = await manager.semantic.retrieve(
    query="What does Patrick prefer for backend?",
    db=db,
    top_k=5
)
```

### 3. Episodic Memory

**Purpose**: Stores summaries of past conversations

**Storage**: PostgreSQL + pgvector

**Retention**: Permanent with periodic summarization

**Key Features**:
- Temporal + semantic search
- Key topic extraction
- Importance scoring
- Related conversation discovery

**Usage**:
```python
# Create episodic summary
await manager.episodic.create_summary(
    db,
    conversation_id=conv_id,
    summary="Discussed MCP server integration and GitHub workflows",
    key_topics=["MCP", "GitHub", "workflows"],
    importance_score=0.8
)

# Retrieve related past conversations
past_convs = await manager.episodic.retrieve(
    query="MCP servers",
    db=db,
    top_k=3
)
```

### 4. Procedural Memory

**Purpose**: Stores skills, workflows, and learned procedures

**Storage**: PostgreSQL + pgvector

**Retention**: Permanent, version-controlled

**Key Features**:
- Structured workflow templates (JSON)
- Tag-based categorization
- Usage tracking and success metrics
- Version management
- Semantic workflow discovery

**Usage**:
```python
# Create a workflow
workflow_id = await manager.procedural.create_workflow(
    db,
    name="Google Analytics Report",
    description="Generate comprehensive GA4 revenue report",
    workflow_template={
        "steps": [
            {"action": "authenticate", "service": "google_cloud"},
            {"action": "fetch_data", "metrics": ["revenue", "conversions"]},
            {"action": "generate_report", "format": "summary"}
        ]
    },
    tags=["analytics", "reporting", "revenue"]
)

# Retrieve applicable workflows
workflows = await manager.procedural.retrieve(
    query="analytics report",
    db=db,
    top_k=2
)

# Record usage
await manager.procedural.record_usage(workflow_id, db, success=True)
```

## MemoryManager - The Orchestration Layer

The `MemoryManager` is the primary interface for all memory operations.

### Initialization

```python
from app.services.memory import MemoryManager

manager = MemoryManager(user_id="user123")
```

### Get Comprehensive Context

Assembles context from all memory layers for LLM prompts:

```python
context = await manager.get_context(
    db,
    conversation_id=conv_id,
    query="current user query",
    max_messages=20,
    include_semantic=True,
    include_episodic=True,
    include_procedural=True
)

# Returns:
# {
#     "short_term": [...recent messages...],
#     "semantic": [...relevant facts...],
#     "episodic": [...past conversations...],
#     "procedural": [...applicable workflows...]
# }
```

### Format Context for LLM

```python
formatted = await manager.format_context_for_llm(context)
# Returns formatted string ready for LLM prompt
```

### Memory Extraction (Placeholder)

```python
# Extract and store memories from conversation
# Full implementation in ticket 01-memory-002
await manager.extract_and_store_memories(db, conv_id, messages)
```

## Database Schema

### Tables

- `conversations` - Conversation sessions
- `messages` - Individual messages
- `semantic_memories` - Facts and preferences
- `episodic_memories` - Conversation summaries
- `procedural_memories` - Workflows and skills
- `memory_operations` - Operations log (debugging)

### Vector Indexes

All memory tables use HNSW indexes for fast vector similarity search:

```sql
CREATE INDEX idx_semantic_embedding_hnsw ON semantic_memories
USING hnsw (embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64);
```

**Performance**: HNSW provides sub-linear search time for high-dimensional vectors.

## Performance Targets

- **Memory retrieval**: <100ms (p95)
- **Embedding generation**: <200ms
- **Context assembly**: <150ms
- **Memory extraction**: Background job, <5s

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

Required packages:
- `asyncpg` - Async PostgreSQL driver
- `sqlalchemy` - ORM
- `alembic` - Migrations
- `pgvector` - Vector support
- `openai` - Embeddings API

### 2. Configure Database

Add to `.env`:

```env
# PostgreSQL Database
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=margot
POSTGRES_USER=margot
POSTGRES_PASSWORD=your_password

# OpenAI for Embeddings
OPENAI_API_KEY=sk-...
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSIONS=1536
```

### 3. Setup PostgreSQL with pgvector

```bash
# Install pgvector extension
# On Ubuntu/Debian:
sudo apt-get install postgresql-15-pgvector

# Create database
createdb margot

# Enable pgvector (will be done by migration)
psql margot -c "CREATE EXTENSION vector;"
```

### 4. Run Migrations

```bash
cd margot-backend

# Run migration
alembic upgrade head
```

### 5. Verify Setup

```bash
# Run tests
pytest tests/test_memory_basic.py -v
```

## Integration with FastAPI

### Add to Lifespan

```python
# app/main.py
from app.database import init_db, close_db

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await init_db()
    logger.info("Database initialized")

    yield

    # Shutdown
    await close_db()
    logger.info("Database closed")
```

### Use in Routes

```python
from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.services.memory import MemoryManager

@router.post("/chat")
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db)
):
    # Initialize memory manager
    manager = MemoryManager(user_id=request.user_id)

    # Get context
    context = await manager.get_context(
        db,
        conversation_id=request.conversation_id,
        query=request.message
    )

    # Use context in LLM prompt
    # ...
```

## Memory Extraction Pipeline

The full memory extraction pipeline (using LLM to extract facts/preferences) will be implemented in **ticket 01-memory-002**.

Current placeholder in `MemoryManager.extract_and_store_memories()` will be replaced with:

1. **Analyze conversation** - Use LLM to identify facts, preferences, entities
2. **Update semantic memory** - Apply Mem0-style add/update/delete/noop
3. **Generate summary** - Create episodic memory with key topics
4. **Detect workflows** - Identify repeated patterns for procedural memory

## Best Practices

### 1. User ID Management

Always initialize `MemoryManager` with a user ID for personalized memories:

```python
manager = MemoryManager(user_id=request.user_id)
```

### 2. Context Assembly

Balance context size vs. relevance:

```python
# For simple queries - minimal context
context = await manager.get_context(
    db, conv_id, query,
    max_messages=10,
    include_episodic=False,
    include_procedural=False
)

# For complex tasks - comprehensive context
context = await manager.get_context(
    db, conv_id, query,
    max_messages=20,
    include_semantic=True,
    include_episodic=True,
    include_procedural=True
)
```

### 3. Memory Extraction Timing

Extract memories periodically (e.g., every 5 messages) or at conversation end:

```python
# After conversation ends
messages = await manager.short_term.get_recent_messages(db, conv_id)
await manager.extract_and_store_memories(db, conv_id, messages)
```

### 4. Error Handling

Wrap memory operations in try-except for graceful degradation:

```python
try:
    context = await manager.get_context(db, conv_id, query)
except Exception as e:
    logger.error(f"Memory retrieval failed: {e}")
    # Fallback to short-term only
    context = {
        "short_term": await manager.short_term.get_recent_messages(db, conv_id),
        "semantic": [],
        "episodic": [],
        "procedural": []
    }
```

## Troubleshooting

### pgvector Extension Not Found

```bash
# Install pgvector
git clone https://github.com/pgvector/pgvector.git
cd pgvector
make
sudo make install

# Restart PostgreSQL
sudo systemctl restart postgresql
```

### Slow Vector Search

Adjust HNSW index parameters in migration:

```sql
-- Increase m and ef_construction for better accuracy (slower indexing)
CREATE INDEX ... WITH (m = 32, ef_construction = 128);

-- Decrease for faster indexing (lower accuracy)
CREATE INDEX ... WITH (m = 8, ef_construction = 32);
```

### OpenAI Embedding Errors

Check API key and rate limits:

```python
# Test embedding generation
from app.services.memory.embeddings import generate_embedding

embedding = await generate_embedding("test")
print(f"Embedding dimensions: {len(embedding)}")
```

## References

- **Mem0 Paper**: https://arxiv.org/abs/2410.17764
- **pgvector Docs**: https://github.com/pgvector/pgvector
- **Ticket**: `claude_tickets/01-memory/01-memory-001-architecture-design.md`

## Next Steps

1. ✅ **01-memory-001**: Architecture Design (this ticket)
2. 🔲 **01-memory-002**: LLM-based Memory Extraction
3. 🔲 **01-memory-003**: Episodic Summarization
4. 🔲 **01-memory-004**: Procedural Workflow Learning

---

**Status**: ✅ Implemented
**Version**: 1.0
**Last Updated**: 2025-01-16
