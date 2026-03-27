# Memory System (`margot-backend/app/services/memory/`)

> Legacy note: this directory-local context file is retained for compatibility,
> but it is no longer the canonical memory architecture reference. Use
> `documentation/architecture/memory-system.md` for the current system map and
> active-vs-compatibility guidance.

Multi-layered cognitive memory architecture inspired by Mem0.

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      MemoryManager                          │
│                  (Orchestration Layer)                      │
└─────────────────────────────────────────────────────────────┘
         │            │            │            │
         ▼            ▼            ▼            ▼
    ┌────────┐  ┌─────────┐  ┌─────────┐  ┌───────────┐
    │ Short  │  │Semantic │  │Episodic │  │Procedural │
    │  Term  │  │ Memory  │  │ Memory  │  │  Memory   │
    └────────┘  └─────────┘  └─────────┘  └───────────┘
                           │
                    ┌──────────────┐
                    │  PostgreSQL  │
                    │  + pgvector  │
                    └──────────────┘
```

## Memory Types

| Type | Purpose | Storage | Retention |
|------|---------|---------|-----------|
| **Short-term** | Current conversation context | PostgreSQL | Session |
| **Semantic** | Facts, preferences, knowledge | pgvector | Permanent |
| **Episodic** | Past conversation summaries | pgvector | Permanent |
| **Procedural** | Skills, workflows, procedures | pgvector | Permanent |

## Directory Structure

```
memory/
├── memory_manager.py   # Orchestration layer
├── short_term.py       # Working memory
├── semantic.py         # Facts/preferences (Mem0-style)
├── episodic.py         # Conversation summaries
├── procedural.py       # Workflows/skills
├── embeddings.py       # OpenAI embeddings
├── extractor.py        # LLM-based extraction
├── base.py             # Base memory class
├── db_helpers.py       # Database utilities
├── types.py            # Type definitions
└── README.md           # Comprehensive documentation
```

## Key Features

### Semantic Memory (Mem0-style)
- Vector similarity search
- Confidence scoring
- Category classification (preference, fact, context, entity)
- Deduplication via similarity threshold
- Upsert operations (add/update/delete/noop)

### Episodic Memory
- Temporal + semantic search
- Key topic extraction
- Importance scoring
- Related conversation discovery

### Procedural Memory
- Structured workflow templates (JSON)
- Tag-based categorization
- Usage tracking and success metrics
- Version management

## Usage

```python
from app.services.memory import MemoryManager

manager = MemoryManager(user_id="user123")

# Get comprehensive context
context = await manager.get_context(
    db,
    conversation_id=conv_id,
    query="current user query",
    max_messages=20,
    include_semantic=True,
    include_episodic=True,
    include_procedural=True
)

# Format for LLM
formatted = await manager.format_context_for_llm(context)
```

## Performance Targets

- **Memory retrieval**: <100ms (p95)
- **Embedding generation**: <200ms
- **Context assembly**: <150ms

## Database

Uses PostgreSQL with pgvector extension:
- 1536-dimensional embeddings
- HNSW indexes for fast similarity search
- Migrations via Alembic

See `README.md` for full documentation.
